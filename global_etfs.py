"""Global All-Countries Accumulating UCITS ETF ranking & daily Yahoo Finance refresh (display only).

Maintains the 30-ETF EUR-traded Xetra (.DE) UCITS Accumulating universe defined in
config/global_etfs.json, implements the exact 0-100 composite scoring formula and
verdict tiers, and optionally refreshes daily EUR adjusted closes from Yahoo Finance
with graceful fallback to the verified baseline snapshot.
"""
from __future__ import annotations

import copy
import csv
import datetime as dt
import io
import json
import math
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from common import ROOT, log
import us_treasuries as UST

BASELINE_PATH = os.path.join(ROOT, "config", "global_etfs.json")
CACHE_PATH = os.path.join(ROOT, "data", "global_etfs.json")
YAHOO_CHART_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_ticker}"
    "?range=12y&interval=1d"
)
ECB_ESTR_URL = (
    "https://data-api.ecb.europa.eu/service/data/EST/B.EU000A2X2A25.WT"
    "?lastNObservations=1&format=csvdata"
)
EURIBOR_RATES_URL = "https://www.euribor-rates.eu/en/current-euribor-rates/"
_BENCHMARK_MIN_PCT = -2.0
_BENCHMARK_MAX_PCT = 15.0

ROLES = (
    "Core",
    "Growth / Factor",
    "Core / Regional",
    "Regional / Country Satellite",
)

VERDICTS = (
    "Top Pick",
    "Core Hold",
    "Strong Satellite",
    "Watch / Cyclical",
    "Avoid / High Fee",
)

_YOUNG_FUND_CUTOFF = "2022-01-15"

DEBT_TIERS = (
    "Overnight Cash",
    "Ultra-Short IG",
    "Global EUR-Hedged",
    "Short-Duration IG",
    "Short-Duration HY",
)

DEBT_VERDICTS = (
    "Safest Cash Park",
    "Best Euribor Beater",
    "Balanced Short Debt",
    "Higher Yield / Watch DD",
)

_DEBT_YOUNG_CUTOFF = "2022-07-01"



def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _subtract_years(day: dt.date, years: int) -> dt.date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        # Handle Feb 29 -> Feb 28
        return day.replace(month=2, day=28, year=day.year - years)


def _years_between(start_iso: str | None, end_iso: str | None) -> float | None:
    if not start_iso or not end_iso:
        return None
    try:
        s = dt.date.fromisoformat(str(start_iso)[:10])
        e = dt.date.fromisoformat(str(end_iso)[:10])
        return max(0.0, (e - s).days / 365.25)
    except ValueError:
        return None


def classify_verdict(score: float, ter_pct: float, role: str) -> str:
    """Assign verdict tier from composite score, TER %, and role."""
    if ter_pct >= 0.45 or score < 35.0:
        return "Avoid / High Fee"
    if score >= 71.5 or (role == "Core" and score >= 67.0):
        return "Top Pick"
    if role == "Core" and score >= 55.0:
        return "Core Hold"
    if score >= 55.0:
        return "Strong Satellite"
    return "Watch / Cyclical"


def score_etf(row: dict[str, Any]) -> dict[str, Any]:
    """Compute exact 0-100 composite score, 5 subscores, return_to_dd, and verdict.

    Weights:
      - Long-term compounding: 35%
      - Medium-term momentum:  20%
      - Risk control:          20%
      - Cost efficiency:       15%
      - Structure/liquidity:   10%
    """
    cagr_10y = row.get("cagr_10y_pct")
    cagr_5y = row.get("cagr_5y_pct")
    cagr_3y = row.get("cagr_3y_pct")
    cagr_sl = row.get("cagr_since_launch_pct")
    max_dd = row.get("max_dd_pct")
    ter_pct = float(row.get("ter_pct") or 0.0)
    aum_eur_m = float(row.get("aum_eur_m") or 0.0)
    replication = str(row.get("replication") or "Physical")
    role = str(row.get("role") or "")
    hist_start = str(row.get("yahoo_history_start") or "")
    last_date = str(row.get("last_price_date") or "")

    years = _years_between(hist_start, last_date)

    # 1. Long-term compounding (35 pts)
    comp_cap = 35.0
    if cagr_10y is not None:
        eff_cagr = float(cagr_10y)
    elif years is not None and years >= 7.0 and cagr_sl is not None:
        eff_cagr = float(cagr_sl) * 0.95
        comp_cap = 33.5
    elif cagr_5y is not None:
        eff_cagr = float(cagr_5y) * 0.92
        comp_cap = 32.0
    elif (years is not None and years >= 3.0) or cagr_3y is not None:
        base = float(cagr_sl) if cagr_sl is not None else float(cagr_3y or 0.0)
        eff_cagr = base * 0.80
        comp_cap = 23.0
    else:
        eff_cagr = float(cagr_sl or 0.0) * 0.75
        comp_cap = 20.0
    compounding = _clamp(eff_cagr * 35.0 / 20.0, 0.0, comp_cap)

    # 2. Medium-term momentum (20 pts)
    mom_cap = 20.0
    if cagr_3y is not None and cagr_5y is not None:
        mom_base = 0.6 * float(cagr_3y) + 0.4 * float(cagr_5y)
    elif cagr_3y is not None:
        mom_base = float(cagr_3y) * 0.88
        mom_cap = 17.5
    else:
        mom_base = float(cagr_sl or 0.0) * 0.80
        mom_cap = 15.0
    momentum = _clamp(mom_base * 20.0 / 22.0, 0.0, mom_cap)

    # 3. Risk control (20 pts = 12 drawdown + 8 return/drawdown ratio)
    abs_dd = abs(float(max_dd)) if max_dd is not None else 55.0
    dd_pts = _clamp(12.0 * (55.0 - abs_dd) / 40.0, 0.0, 12.0)
    return_to_dd = (eff_cagr / abs_dd) if abs_dd > 0 else 0.0
    ratio_pts = _clamp(8.0 * return_to_dd / 0.60, 0.0, 8.0)
    if hist_start and hist_start > _YOUNG_FUND_CUTOFF:
        dd_pts = min(dd_pts, 7.5)
        ratio_pts = min(ratio_pts, 5.0)
    risk = dd_pts + ratio_pts

    # 4. Cost efficiency (15 pts)
    cost = _clamp(15.0 * (0.75 - ter_pct) / 0.68, 0.0, 15.0)

    # 5. Structure, liquidity & portability (10 pts)
    rep_pts = 3.5 if replication.lower().startswith("phys") else 1.5
    if aum_eur_m >= 5000:
        aum_pts = 3.5
    elif aum_eur_m >= 1000:
        aum_pts = 3.0
    elif aum_eur_m >= 500:
        aum_pts = 2.2
    elif aum_eur_m >= 250:
        aum_pts = 1.5
    else:
        aum_pts = 0.8
    port_pts = 3.0  # Xetra EUR UCITS Accumulating portability
    structure = rep_pts + aum_pts + port_pts

    total = round(compounding + momentum + risk + cost + structure, 1)
    verdict = classify_verdict(total, ter_pct, role)

    out = dict(row)
    out["return_to_dd"] = round(return_to_dd, 2)
    out["score"] = total
    out["subscores"] = {
        "compounding": round(compounding, 1),
        "momentum": round(momentum, 1),
        "risk": round(risk, 1),
        "cost": round(cost, 1),
        "structure": round(structure, 1),
    }
    out["verdict"] = verdict
    return out


def rank_etfs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort ETFs by composite score descending and assign 1..N rank."""
    ordered = sorted(
        rows,
        key=lambda r: (
            -float(r.get("score") or 0.0),
            -float((r.get("subscores") or {}).get("compounding") or 0.0),
            float(r.get("ter_pct") or 99.0),
            str(r.get("ticker") or ""),
        ),
    )
    ranked: list[dict[str, Any]] = []
    for idx, r in enumerate(ordered, start=1):
        item = dict(r)
        item["rank"] = idx
        ranked.append(item)
    return ranked




def _lerp(x: float, x0: float, y0: float, x1: float, y1: float) -> float:
    if x <= x0:
        return y0
    if x >= x1:
        return y1
    return y0 + ((x - x0) / (x1 - x0)) * (y1 - y0)


def _debt_spread_pts(ret_pct: float, benchmark_pct: float) -> float:
    """Map realized EUR return spread vs 3m Euribor to 0..15 pts."""
    s = float(ret_pct) - float(benchmark_pct)
    if s <= -3.0:
        return 0.0
    if s <= -1.0:
        return _lerp(s, -3.0, 0.0, -1.0, 8.5)
    if s <= 0.0:
        return _lerp(s, -1.0, 8.5, 0.0, 12.5)
    return _lerp(s, 0.0, 12.5, 1.0, 15.0)


def classify_debt_verdict(
    score: float,
    tier: str,
    max_dd_pct: float,
    cagr_1y_pct: float | None,
    cagr_3y_pct: float | None,
    euribor_3m_pct: float,
) -> str:
    """Assign Debt Parking verdict tier."""
    if tier == "Short-Duration HY" or abs(float(max_dd_pct)) >= 10.0 or score < 50.0:
        return "Higher Yield / Watch DD"
    if tier == "Overnight Cash" and score >= 75.0:
        return "Safest Cash Park"
    if score >= 75.0 and (
        (cagr_3y_pct is not None and float(cagr_3y_pct) >= euribor_3m_pct)
        or (cagr_1y_pct is not None and float(cagr_1y_pct) >= euribor_3m_pct)
    ):
        return "Best Euribor Beater"
    return "Balanced Short Debt"


def score_debt_etf(row: dict[str, Any], euribor_3m_pct: float = 2.971) -> dict[str, Any]:
    """Compute exact 0-100 composite Debt Parking score, 5 subscores, Euribor spread, and verdict.

    Weights:
      - Capital preservation / downside safety: 35%
      - Yield / return vs. 3m Euribor: 30%
      - Credit quality & rate-risk control: 15%
      - Cost efficiency (TER): 10%
      - Liquidity, structure & portability: 10%
    """
    dd10 = abs(float(row.get("max_dd_pct") or 0.0))
    dd3 = abs(float(row.get("max_dd_3y_pct") if row.get("max_dd_3y_pct") is not None else dd10))

    if dd10 <= 0.5:
        dd10_pts = 20.0
    elif dd10 <= 3.5:
        dd10_pts = _lerp(dd10, 0.5, 20.0, 3.5, 14.0)
    elif dd10 <= 10.0:
        dd10_pts = _lerp(dd10, 3.5, 14.0, 10.0, 4.0)
    else:
        dd10_pts = _lerp(dd10, 10.0, 4.0, 20.0, 0.0)

    y_start = str(row.get("yahoo_start") or row.get("yahoo_history_start") or "")
    if y_start and y_start > _DEBT_YOUNG_CUTOFF:
        dd10_pts = min(17.0, dd10_pts * 0.85)

    if dd3 <= 0.25:
        dd3_pts = 15.0
    elif dd3 <= 1.5:
        dd3_pts = _lerp(dd3, 0.25, 15.0, 1.5, 9.0)
    elif dd3 <= 4.0:
        dd3_pts = _lerp(dd3, 1.5, 9.0, 4.0, 2.0)
    else:
        dd3_pts = _lerp(dd3, 4.0, 2.0, 6.0, 0.0)
    safety = round(dd10_pts + dd3_pts, 2)

    c1y = row.get("cagr_1y_pct")
    c3y = row.get("cagr_3y_pct")
    csl = row.get("cagr_since_launch_pct")
    y1_pts = _debt_spread_pts(float(c1y), euribor_3m_pct) if c1y is not None else 0.0
    if c3y is not None:
        y3_pts = _debt_spread_pts(float(c3y), euribor_3m_pct)
    elif csl is not None:
        y3_pts = min(12.75, _debt_spread_pts(float(csl), euribor_3m_pct) * 0.85)
    else:
        y3_pts = 0.0
    yield_vs_euribor = round(y1_pts + y3_pts, 2)

    credit_rate = round(
        float(row.get("credit_pts") or 0.0) + float(row.get("duration_pts") or 0.0), 2
    )
    ter = float(row.get("ter_pct") or 0.0)
    cost = round(_lerp(ter, 0.07, 10.0, 0.45, 0.0), 2)

    aum = float(row.get("aum_eur_m") or 0.0)
    aum_pts = (
        6.0 if aum >= 5000 else 5.0 if aum >= 1000 else 4.0 if aum >= 250 else 3.0 if aum >= 100 else 2.0
    )
    liquidity = round(float(row.get("structure_pts") or 3.5) + aum_pts, 2)

    score = round(safety + yield_vs_euribor + credit_rate + cost + liquidity, 1)
    verdict = classify_debt_verdict(
        score=score,
        tier=str(row.get("tier") or ""),
        max_dd_pct=-dd10,
        cagr_1y_pct=float(c1y) if c1y is not None else None,
        cagr_3y_pct=float(c3y) if c3y is not None else None,
        euribor_3m_pct=euribor_3m_pct,
    )
    spread = round(float(c1y) - float(euribor_3m_pct), 2) if c1y is not None else None

    out = dict(row)
    out["score"] = score
    out["subscores"] = {
        "safety": safety,
        "yield_vs_euribor": yield_vs_euribor,
        "credit_rate": credit_rate,
        "cost": cost,
        "liquidity": liquidity,
    }
    out["spread_vs_euribor_3m_pct"] = spread
    out["verdict"] = verdict
    return out


def rank_debt_etfs(
    rows: list[dict[str, Any]], euribor_3m_pct: float = 2.971
) -> list[dict[str, Any]]:
    """Score (if needed) and sort Debt Parking ETFs by score descending and assign 1..N rank."""
    scored = [score_debt_etf(r, euribor_3m_pct=euribor_3m_pct) for r in rows]
    ordered = sorted(
        scored,
        key=lambda r: (
            -float(r.get("score") or 0.0),
            abs(float(r.get("max_dd_3y_pct") if r.get("max_dd_3y_pct") is not None else r.get("max_dd_pct") or 0.0)),
            float(r.get("ter_pct") or 99.0),
            str(r.get("ticker") or ""),
        ),
    )
    ranked: list[dict[str, Any]] = []
    for idx, r in enumerate(ordered, start=1):
        item = dict(r)
        item["rank"] = idx
        ranked.append(item)
    return ranked


def _price_on_or_before(
    dates: list[dt.date], closes: list[float], target: dt.date, max_gap_days: int = 15
) -> tuple[dt.date, float] | None:
    """Find the last (date, close) on or before target, or slightly after if near start."""
    best_idx = None
    for i, d in enumerate(dates):
        if d <= target:
            best_idx = i
        else:
            break
    if best_idx is not None:
        return dates[best_idx], closes[best_idx]
    # Allow small forward tolerance only when series starts right near target
    if dates and (dates[0] - target).days <= max_gap_days:
        return dates[0], closes[0]
    return None


def compute_metrics_from_series(
    dates: list[dt.date], closes: list[float]
) -> dict[str, Any]:
    """Compute EUR returns, CAGRs, and 10Y max drawdown from a daily adjusted close series."""
    clean = [
        (d, float(c))
        for d, c in zip(dates, closes)
        if d is not None and c is not None and math.isfinite(float(c)) and float(c) > 0
    ]
    clean.sort(key=lambda pair: pair[0])
    if len(clean) < 2:
        raise ValueError("Need at least 2 valid price points")

    d_list = [p[0] for p in clean]
    c_list = [p[1] for p in clean]

    first_date, first_close = d_list[0], c_list[0]
    last_date, last_close = d_list[-1], c_list[-1]

    # YTD for last_date's calendar year (from last close of prior year)
    ytd_base = None
    for d, c in reversed(clean):
        if d.year < last_date.year:
            ytd_base = c
            break
    ytd_pct = ((last_close / ytd_base) - 1.0) * 100.0 if ytd_base else None

    def _cagr(n_years: int) -> float | None:
        target = _subtract_years(last_date, n_years)
        # Require series to actually cover at least (n_years - 0.15) years
        if (first_date - target).days > 45:
            return None
        hit = _price_on_or_before(d_list, c_list, target, max_gap_days=45)
        if not hit:
            return None
        s_date, s_close = hit
        span_years = (last_date - s_date).days / 365.25
        if span_years < max(0.5, n_years - 0.15) or s_close <= 0:
            return None
        return ((last_close / s_close) ** (1.0 / span_years) - 1.0) * 100.0

    total_years = (last_date - first_date).days / 365.25
    cagr_sl = (
        (((last_close / first_close) ** (1.0 / total_years) - 1.0) * 100.0)
        if total_years >= 0.25
        else None
    )

    # 10Y max drawdown (or full history if shorter than 10Y)
    dd_cutoff = _subtract_years(last_date, 10)
    peak = 0.0
    max_dd = 0.0
    for d, c in clean:
        if d < dd_cutoff:
            continue
        if c > peak:
            peak = c
        if peak > 0:
            dd = (c / peak - 1.0) * 100.0
            if dd < max_dd:
                max_dd = dd

    # 3Y max drawdown (positive-rate era check for debt/cash ETFs)
    dd3_cutoff = _subtract_years(last_date, 3)
    peak3 = 0.0
    max_dd_3y = 0.0
    for d, c in clean:
        if d < dd3_cutoff:
            continue
        if c > peak3:
            peak3 = c
        if peak3 > 0:
            dd3 = (c / peak3 - 1.0) * 100.0
            if dd3 < max_dd_3y:
                max_dd_3y = dd3

    return {
        "yahoo_history_start": first_date.isoformat(),
        "last_price_date": last_date.isoformat(),
        "last_price_eur": last_close,
        "ytd_2026_pct": ytd_pct,
        "cagr_1y_pct": _cagr(1),
        "cagr_3y_pct": _cagr(3),
        "cagr_5y_pct": _cagr(5),
        "cagr_10y_pct": _cagr(10),
        "cagr_since_launch_pct": cagr_sl,
        "max_dd_pct": max_dd,
        "max_dd_3y_pct": max_dd_3y,
    }


def _round_metrics_for_display(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    if out.get("last_price_eur") is not None:
        out["last_price_eur"] = round(float(out["last_price_eur"]), 2)
    for k in (
        "ytd_2026_pct",
        "cagr_1y_pct",
        "cagr_3y_pct",
        "cagr_5y_pct",
        "cagr_10y_pct",
        "cagr_since_launch_pct",
        "max_dd_pct",
    ):
        if out.get(k) is not None:
            out[k] = round(float(out[k]), 1)
    return out


YAHOO_UA = "Mozilla/5.0 (compatible; StockDesk/1.0)"


def _parse_yahoo_chart_payload(payload: Any) -> tuple[list[dt.date], list[float]] | None:
    """Parse Yahoo Finance v8 chart JSON into (dates, adjusted_closes)."""
    try:
        result = payload["chart"]["result"][0]
        timestamps = result.get("timestamp") or []
        indicators = result.get("indicators") or {}
        adj = (indicators.get("adjclose") or [{}])[0].get("adjclose")
        closes = adj if adj else (indicators.get("quote") or [{}])[0].get("close")
        if not timestamps or not closes:
            return None
        dates: list[dt.date] = []
        vals: list[float] = []
        for ts, px in zip(timestamps, closes):
            if ts is None or px is None:
                continue
            fpx = float(px)
            if not math.isfinite(fpx) or fpx <= 0:
                continue
            dates.append(dt.datetime.fromtimestamp(int(ts), tz=dt.timezone.utc).date())
            vals.append(fpx)
        return (dates, vals) if len(dates) >= 20 else None
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def fetch_yahoo_series(
    yahoo_ticker: str,
    timeout: int = 15,
    opener: Callable[..., Any] | None = None,
) -> tuple[list[dt.date], list[float]] | None:
    """Fetch 12y daily EUR adjusted closes from Yahoo Finance chart API."""
    url = YAHOO_CHART_URL.format(yahoo_ticker=urllib.parse.quote(yahoo_ticker))
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": YAHOO_UA,
            "Accept": "application/json",
        },
    )
    open_fn = opener or urllib.request.urlopen
    payload = None
    try:
        with open_fn(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        payload = None

    if payload is None and opener is None:
        # Fallback to curl_cffi (Chrome TLS impersonation) if urllib hits 429/network error
        try:
            from curl_cffi import requests as creq  # type: ignore[import-untyped]
            resp = creq.get(url, impersonate="chrome", timeout=timeout)
            if resp.status_code == 200:
                payload = resp.json()
        except Exception:
            payload = None

    if payload is None:
        return None
    return _parse_yahoo_chart_payload(payload)


def _is_valid_rate_pct(val: float) -> bool:
    return math.isfinite(val) and _BENCHMARK_MIN_PCT <= val <= _BENCHMARK_MAX_PCT


def _parse_ecb_estr_csv(csv_text: str) -> tuple[float, str] | None:
    """Parse latest ECB €STR observation (rate_pct, YYYY-MM-DD) from ECB Data Portal CSV."""
    if not csv_text or "OBS_VALUE" not in csv_text:
        return None
    latest: tuple[float, str] | None = None
    try:
        reader = csv.DictReader(io.StringIO(csv_text))
        for row in reader:
            raw_val = (row.get("OBS_VALUE") or "").strip()
            raw_period = (row.get("TIME_PERIOD") or "").strip()
            if not raw_val or not raw_period:
                continue
            rate = float(raw_val)
            if not _is_valid_rate_pct(rate):
                continue
            iso_date = dt.date.fromisoformat(raw_period).isoformat()
            latest = (round(rate, 3), iso_date)
    except (ValueError, TypeError, csv.Error):
        return None
    return latest


def _parse_euribor_rates_html(html_text: str) -> dict[str, Any] | None:
    """Parse latest daily 3m and 12m Euribor fixings and date from euribor-rates.eu."""
    if not html_text:
        return None
    table_m = re.search(r"<table[^>]*>.*?</table>", html_text, re.S | re.I)
    if not table_m:
        return None
    table = table_m.group(0)

    out: dict[str, Any] = {}
    thead_m = re.search(r"<thead[^>]*>.*?</thead>", table, re.S | re.I)
    if thead_m:
        date_m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", thead_m.group(0))
        if date_m:
            try:
                day, month, year = int(date_m.group(1)), int(date_m.group(2)), int(date_m.group(3))
                out["benchmark_date"] = dt.date(year, month, day).isoformat()
            except ValueError:
                pass

    rows = re.findall(r"<tr[^>]*>.*?</tr>", table, re.S | re.I)
    for label, key in (
        ("Euribor 3 months", "euribor_3m_pct"),
        ("Euribor 12 months", "euribor_12m_pct"),
    ):
        label_lower = label.lower()
        row_html = next((r for r in rows if label_lower in r.lower()), None)
        if not row_html:
            continue
        td_m = re.search(r"<td[^>]*>\s*([-+]?\d+[.,]\d+)\s*%?\s*</td>", row_html, re.S | re.I)
        if not td_m:
            continue
        try:
            rate = float(td_m.group(1).replace(",", "."))
        except ValueError:
            continue
        if _is_valid_rate_pct(rate):
            out[key] = round(rate, 3)

    if "euribor_3m_pct" not in out and "euribor_12m_pct" not in out:
        return None
    return out


def fetch_live_euro_benchmarks(
    fallback: dict[str, Any],
    timeout: int = 10,
    opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Fetch live daily 3m/12m Euribor and ECB €STR with per-field fallback to baseline."""
    out = copy.deepcopy(fallback or {})
    open_fn = opener or urllib.request.urlopen
    ua = (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )

    refreshed_fields: list[str] = []
    sources: list[str] = []

    # 1. Daily EMMI Euribor 3m & 12m fixings
    try:
        req = urllib.request.Request(
            EURIBOR_RATES_URL,
            headers={"User-Agent": ua, "Accept": "text/html,application/xhtml+xml"},
        )
        with open_fn(req, timeout=timeout) as resp:
            html_body = resp.read().decode("utf-8", errors="replace")
        parsed_euribor = _parse_euribor_rates_html(html_body)
        if parsed_euribor:
            euribor_updated = False
            for key in ("euribor_3m_pct", "euribor_12m_pct"):
                if key in parsed_euribor:
                    out[key] = parsed_euribor[key]
                    refreshed_fields.append(key)
                    euribor_updated = True
            if euribor_updated:
                if parsed_euribor.get("benchmark_date"):
                    out["benchmark_date"] = parsed_euribor["benchmark_date"]
                sources.append("euribor-rates.eu (EMMI Euribor)")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError):
        pass

    # 2. Daily ECB €STR fixing
    try:
        req = urllib.request.Request(
            ECB_ESTR_URL,
            headers={"User-Agent": ua, "Accept": "*/*"},
        )
        with open_fn(req, timeout=timeout) as resp:
            csv_body = resp.read().decode("utf-8", errors="replace")
        parsed_estr = _parse_ecb_estr_csv(csv_body)
        if parsed_estr is not None:
            estr_rate, estr_date = parsed_estr
            out["estr_pct"] = estr_rate
            out["estr_date"] = estr_date
            refreshed_fields.append("estr_pct")
            sources.append("ECB Data Portal (€STR)")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError):
        pass

    live_refreshed = len(refreshed_fields) > 0
    out["live_refreshed"] = live_refreshed
    dates = [d for d in (out.get("benchmark_date"), out.get("estr_date")) if isinstance(d, str) and d]
    if dates:
        out["as_of"] = max(dates)
    if live_refreshed:
        out["source"] = " + ".join(sources)
        out["source_note"] = (
            f"Live daily fixings via {' and '.join(sources)} "
            f"(Euribor {out.get('benchmark_date', '')}, €STR ref {out.get('estr_date', '')})"
        )
    else:
        out["source"] = out.get("source") or "baseline"
    return out


def load_baseline(path: str = BASELINE_PATH) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_data(root: str = ROOT) -> dict[str, Any]:
    """Load refreshed data/global_etfs.json if present, else fall back to config/global_etfs.json."""
    cache = os.path.join(root, "data", "global_etfs.json")
    baseline = os.path.join(root, "config", "global_etfs.json")
    for p in (cache, baseline):
        if os.path.exists(p):
            try:
                data = json.load(open(p, encoding="utf-8"))
                if data.get("etfs"):
                    missing = [k for k in ("debt_parking", "us_treasuries") if not data.get(k)]
                    if missing and p == cache and os.path.exists(baseline):
                        try:
                            base_data = json.load(open(baseline, encoding="utf-8"))
                            for k in missing:
                                if base_data.get(k):
                                    data[k] = base_data[k]
                        except (OSError, ValueError, json.JSONDecodeError):
                            pass
                    return data
            except (OSError, ValueError, json.JSONDecodeError):
                continue
    return {"etf_count": 0, "etfs": [], "methodology": {}}


def refresh(
    baseline_path: str = BASELINE_PATH,
    out_path: str | None = CACHE_PATH,
    offline: bool = False,
    fetcher: Callable[[str], tuple[list[dt.date], list[float]] | None] | None = None,
    benchmark_fetcher: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    treasury_curve_fetcher: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Refresh all 30 Global ETFs from Yahoo Finance with graceful baseline fallback."""
    base = load_baseline(baseline_path)
    base_etfs = base.get("etfs") or []
    fetch_fn = fetcher or fetch_yahoo_series
    is_offline = offline or os.environ.get("STOCK_DESK_OFFLINE", "").lower() in ("1", "true", "yes")

    live_count = 0
    fallback_count = 0
    updated_rows: list[dict[str, Any]] = []

    for orig in base_etfs:
        row = copy.deepcopy(orig)
        series = None
        if not is_offline:
            try:
                series = fetch_fn(str(row.get("yahoo_ticker") or ""))
            except Exception:
                series = None

        if series is not None and len(series[0]) >= 20:
            try:
                metrics = compute_metrics_from_series(series[0], series[1])
                merged = dict(row, **metrics)
                scored = score_etf(merged)
                scored = _round_metrics_for_display(scored)
                scored["data_source"] = "live"
                updated_rows.append(scored)
                live_count += 1
                continue
            except Exception:
                pass

        row["data_source"] = "baseline"
        updated_rows.append(row)
        fallback_count += 1

    # Preserve exact verified baseline ranking when all rows fell back;
    # re-rank whenever any ticker refreshed live.
    if live_count > 0:
        final_rows = rank_etfs(updated_rows)
    else:
        final_rows = sorted(updated_rows, key=lambda r: int(r.get("rank") or 999))


    # Refresh EUR Debt & Cash Parking ETFs (vs. Euribor) with graceful baseline fallback
    debt_base = base.get("debt_parking") or {}
    debt_etfs_base = debt_base.get("etfs") or []
    base_benchmarks = copy.deepcopy(debt_base.get("benchmarks") or {})
    if not is_offline:
        bm_fn = benchmark_fetcher or fetch_live_euro_benchmarks
        try:
            benchmarks = bm_fn(base_benchmarks)
        except Exception:
            benchmarks = copy.deepcopy(base_benchmarks)
            benchmarks["live_refreshed"] = False
            benchmarks["source"] = benchmarks.get("source") or "baseline"
    else:
        benchmarks = base_benchmarks
        benchmarks.setdefault("live_refreshed", False)
        benchmarks.setdefault("source", "baseline")
    base_euribor_3m = float(base_benchmarks.get("euribor_3m_pct") or 2.971)
    euribor_3m = float(benchmarks.get("euribor_3m_pct") or 2.971)
    debt_live_count = 0
    debt_fallback_count = 0
    debt_updated: list[dict[str, Any]] = []

    for orig in debt_etfs_base:
        row = copy.deepcopy(orig)
        series = None
        if not is_offline:
            try:
                series = fetch_fn(str(row.get("yahoo_ticker") or ""))
            except Exception:
                series = None

        if series is not None and len(series[0]) >= 20:
            try:
                metrics = compute_metrics_from_series(series[0], series[1])
                merged = dict(row, **metrics)
                for k in (
                    "ytd_2026_pct",
                    "cagr_1y_pct",
                    "cagr_3y_pct",
                    "cagr_5y_pct",
                    "cagr_since_launch_pct",
                    "max_dd_pct",
                    "max_dd_3y_pct",
                ):
                    if merged.get(k) is not None:
                        merged[k] = round(float(merged[k]), 2)
                scored = score_debt_etf(merged, euribor_3m_pct=euribor_3m)
                scored["data_source"] = "live"
                debt_updated.append(scored)
                debt_live_count += 1
                continue
            except Exception:
                pass

        row["data_source"] = "baseline"
        debt_updated.append(row)
        debt_fallback_count += 1

    if debt_live_count > 0 or (
        benchmarks.get("live_refreshed") and abs(euribor_3m - base_euribor_3m) > 1e-9
    ):
        final_debt = rank_debt_etfs(debt_updated, euribor_3m_pct=euribor_3m)
    else:
        final_debt = sorted(debt_updated, key=lambda r: int(r.get("rank") or 999))

    debt_section = (
        {
            "benchmarks": benchmarks,
            "methodology": debt_base.get("methodology") or {},
            "live_count": debt_live_count,
            "fallback_count": debt_fallback_count,
            "etf_count": len(final_debt),
            "etfs": final_debt,
        }
        if debt_etfs_base
        else {}
    )

    # US Treasuries (unhedged USD) comparison: live US curve + ETF 1Y returns, baseline fallback
    try:
        ust_section = UST.refresh_us_treasuries(
            base.get("us_treasuries") or {},
            offline=is_offline,
            fetcher=fetch_fn,
            curve_fetcher=treasury_curve_fetcher,
        )
    except Exception:
        ust_section = copy.deepcopy(base.get("us_treasuries") or {})

    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    result = {
        "generated_at": base.get("generated_at"),
        "updated_at": now_iso,
        "live_count": live_count,
        "fallback_count": fallback_count,
        "investor_context": base.get("investor_context"),
        "methodology": base.get("methodology") or {},
        "etf_count": len(final_rows),
        "etfs": final_rows,
        "debt_parking": debt_section,
        "us_treasuries": ust_section,
    }

    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        tmp = f"{out_path}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        os.replace(tmp, out_path)

    return result


if __name__ == "__main__":
    offline_env = (
        os.environ.get("GLOBAL_ETFS_OFFLINE", "").lower() in ("1", "true", "yes")
        or os.environ.get("STOCK_DESK_OFFLINE", "").lower() in ("1", "true", "yes")
    )
    res = refresh(offline=offline_env)
    dp = res.get("debt_parking") or {}
    bm = dp.get("benchmarks") or {}
    bm_tag = "live" if bm.get("live_refreshed") else "baseline"
    log(
        f"global_etfs: {res['etf_count']} ETFs "
        f"({res['live_count']} live, {res['fallback_count']} baseline fallback), "
        f"debt {dp.get('live_count', 0)}/{dp.get('etf_count', 0)} live; "
        f"benchmarks ({bm_tag}): 3m={bm.get('euribor_3m_pct')}%, "
        f"12m={bm.get('euribor_12m_pct')}%, €STR={bm.get('estr_pct')}%"
    )
    ust = res.get("us_treasuries") or {}
    uc = ust.get("curve") or {}
    log(
        f"us_treasuries: curve {'live' if uc.get('live_refreshed') else 'baseline'} "
        f"{uc.get('as_of')} 3M={(uc.get('yields') or {}).get('3M')}% "
        f"10Y={(uc.get('yields') or {}).get('10Y')}%; "
        f"ETFs {ust.get('live_count', 0)}/{ust.get('etf_count', 0)} live"
    )
