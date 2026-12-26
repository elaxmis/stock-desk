"""Global All-Countries Accumulating UCITS ETF ranking & daily Yahoo Finance refresh (display only).

Maintains the 30-ETF EUR-traded Xetra (.DE) UCITS Accumulating universe defined in
config/global_etfs.json, implements the exact 0-100 composite scoring formula and
verdict tiers, and optionally refreshes daily EUR adjusted closes from Yahoo Finance
with graceful fallback to the verified baseline snapshot.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from common import ROOT, log

BASELINE_PATH = os.path.join(ROOT, "config", "global_etfs.json")
CACHE_PATH = os.path.join(ROOT, "data", "global_etfs.json")
YAHOO_CHART_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_ticker}"
    "?range=12y&interval=1d"
)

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
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json",
        },
    )
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return None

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
                    return data
            except (OSError, ValueError, json.JSONDecodeError):
                continue
    return {"etf_count": 0, "etfs": [], "methodology": {}}


def refresh(
    baseline_path: str = BASELINE_PATH,
    out_path: str | None = CACHE_PATH,
    offline: bool = False,
    fetcher: Callable[[str], tuple[list[dt.date], list[float]] | None] | None = None,
) -> dict[str, Any]:
    """Refresh all 30 Global ETFs from Yahoo Finance with graceful baseline fallback."""
    base = load_baseline(baseline_path)
    base_etfs = base.get("etfs") or []
    fetch_fn = fetcher or fetch_yahoo_series

    live_count = 0
    fallback_count = 0
    updated_rows: list[dict[str, Any]] = []

    for orig in base_etfs:
        row = copy.deepcopy(orig)
        series = None
        if not offline:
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
    }

    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        tmp = f"{out_path}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        os.replace(tmp, out_path)

    return result


if __name__ == "__main__":
    offline_env = os.environ.get("GLOBAL_ETFS_OFFLINE", "").lower() in ("1", "true", "yes")
    res = refresh(offline=offline_env)
    log(
        f"global_etfs: {res['etf_count']} ETFs "
        f"({res['live_count']} live, {res['fallback_count']} baseline fallback)"
    )
