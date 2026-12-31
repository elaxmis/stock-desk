"""US Treasuries (unhedged USD) comparison for the Global ETFs tab (display only, no orders).

Fetches the live US Treasury daily par yield curve CSV, refreshes 1Y returns for a
verified shortlist of unhedged USD Treasury UCITS ETFs from Yahoo Finance (in USD and
converted to EUR via EURUSD=X), and falls back gracefully to the verified baseline in
config/global_etfs.json ("us_treasuries") whenever a fetch fails or the run is offline.
Educational comparison only: not a recommendation to buy or sell anything.
"""
from __future__ import annotations

import copy
import csv
import datetime as dt
import io
import math
import urllib.error
import urllib.request
from typing import Any, Callable

TREASURY_CSV_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve"
    "&field_tdr_date_value={year}&page&_format=csv"
)
TREASURY_SOURCE_PAGE = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "TextView?type=daily_treasury_yield_curve"
)
FX_YAHOO_TICKER = "EURUSD=X"

# Display tenor -> column header in the Treasury CSV
TENORS: tuple[tuple[str, str], ...] = (
    ("1M", "1 Mo"),
    ("3M", "3 Mo"),
    ("6M", "6 Mo"),
    ("1Y", "1 Yr"),
    ("2Y", "2 Yr"),
    ("5Y", "5 Yr"),
    ("10Y", "10 Yr"),
    ("20Y", "20 Yr"),
    ("30Y", "30 Yr"),
)
_MIN_YIELD = -1.0
_MAX_YIELD = 25.0


def _parse_us_date(raw: str) -> dt.date | None:
    raw = (raw or "").strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def parse_treasury_curve_csv(csv_text: str) -> dict[str, Any] | None:
    """Return {"as_of": ISO date, "yields": {tenor: pct}} for the latest row of the CSV.

    Returns None when the CSV is empty/malformed or no row has a valid 3M and 10Y yield.
    """
    if not csv_text or "Date" not in csv_text:
        return None
    best: tuple[dt.date, dict[str, float]] | None = None
    try:
        reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
        for row in reader:
            clean = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
            day = _parse_us_date(clean.get("Date", ""))
            if day is None:
                continue
            yields: dict[str, float] = {}
            for tenor, col in TENORS:
                raw = clean.get(col, "")
                if not raw or raw.upper() == "N/A":
                    continue
                try:
                    val = float(raw)
                except ValueError:
                    continue
                if math.isfinite(val) and _MIN_YIELD <= val <= _MAX_YIELD:
                    yields[tenor] = round(val, 2)
            if "3M" not in yields or "10Y" not in yields:
                continue
            if best is None or day > best[0]:
                best = (day, yields)
    except csv.Error:
        return None
    if best is None:
        return None
    return {"as_of": best[0].isoformat(), "yields": best[1]}


def fetch_treasury_curve(
    fallback: dict[str, Any] | None,
    timeout: int = 10,
    opener: Callable[..., Any] | None = None,
    today: dt.date | None = None,
) -> dict[str, Any]:
    """Fetch the latest US Treasury par yield curve; fall back to the baseline curve on failure.

    Tries the current year's CSV first, then the previous year's (early January has no rows yet).
    """
    out = copy.deepcopy(fallback or {})
    out.setdefault("yields", {})
    open_fn = opener or urllib.request.urlopen
    year = (today or dt.date.today()).year
    ua = "Mozilla/5.0 (compatible; StockDesk/1.0)"
    for y in (year, year - 1):
        try:
            req = urllib.request.Request(
                TREASURY_CSV_URL.format(year=y),
                headers={"User-Agent": ua, "Accept": "text/csv,*/*"},
            )
            with open_fn(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, UnicodeDecodeError):
            continue
        parsed = parse_treasury_curve_csv(body)
        if parsed:
            merged = dict(out.get("yields") or {})
            merged.update(parsed["yields"])
            out["yields"] = merged
            out["as_of"] = parsed["as_of"]
            out["live_refreshed"] = True
            out["source"] = "US Treasury daily par yield curve (live)"
            return out
    out["live_refreshed"] = False
    out["source"] = out.get("source") or "baseline"
    return out


def _value_on_or_before(dates: list[dt.date], vals: list[float], target: dt.date) -> float | None:
    found = None
    for d, v in zip(dates, vals):
        if d <= target:
            found = v
        else:
            break
    return found


def one_year_return_pct(
    dates: list[dt.date], vals: list[float]
) -> tuple[float, str] | None:
    """1Y total return (%) ending on the last observation, and that end date (ISO)."""
    pairs = sorted(
        (d, float(v)) for d, v in zip(dates, vals)
        if d is not None and v is not None and math.isfinite(float(v)) and float(v) > 0
    )
    if len(pairs) < 20:
        return None
    ds = [p[0] for p in pairs]
    vs = [p[1] for p in pairs]
    end_d, end_v = ds[-1], vs[-1]
    try:
        start_target = end_d.replace(year=end_d.year - 1)
    except ValueError:  # 29 Feb
        start_target = end_d.replace(year=end_d.year - 1, day=28)
    if (ds[0] - start_target).days > 10:
        return None
    start_v = _value_on_or_before(ds, vs, start_target) or vs[0]
    return round((end_v / start_v - 1.0) * 100.0, 2), end_d.isoformat()


def usd_return_to_eur(
    ret_usd_pct: float,
    fx_dates: list[dt.date],
    fx_vals: list[float],
    end_iso: str,
) -> float | None:
    """Convert a 1Y USD return to EUR using EURUSD (USD per EUR) over the same window."""
    end_d = dt.date.fromisoformat(end_iso)
    try:
        start_d = end_d.replace(year=end_d.year - 1)
    except ValueError:
        start_d = end_d.replace(year=end_d.year - 1, day=28)
    pairs = sorted(zip(fx_dates, fx_vals))
    ds = [p[0] for p in pairs]
    vs = [float(p[1]) for p in pairs]
    fx_start = _value_on_or_before(ds, vs, start_d)
    fx_end = _value_on_or_before(ds, vs, end_d)
    if not fx_start or not fx_end:
        return None
    # EUR value = USD value / EURUSD, so EUR return = (1+r_usd) * fx_start / fx_end - 1
    return round(((1.0 + ret_usd_pct / 100.0) * fx_start / fx_end - 1.0) * 100.0, 2)


def refresh_us_treasuries(
    section: dict[str, Any] | None,
    offline: bool = False,
    fetcher: Callable[[str], tuple[list[dt.date], list[float]] | None] | None = None,
    curve_fetcher: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Refresh the US Treasuries section (curve + ETF 1Y returns) with baseline fallback."""
    base = copy.deepcopy(section or {})
    if not base:
        return {}
    base_curve = copy.deepcopy(base.get("curve") or {})

    if offline:
        curve = base_curve
        curve["live_refreshed"] = False
        curve.setdefault("source", "baseline")
    else:
        try:
            curve = (curve_fetcher or fetch_treasury_curve)(base_curve)
        except Exception:
            curve = copy.deepcopy(base_curve)
            curve["live_refreshed"] = False
            curve.setdefault("source", "baseline")
    base["curve"] = curve

    fx_series = None
    fx = copy.deepcopy(base.get("fx") or {})
    if not offline and fetcher is not None:
        try:
            fx_series = fetcher(FX_YAHOO_TICKER)
        except Exception:
            fx_series = None
    if fx_series is not None and len(fx_series[0]) >= 20:
        fx_ret = one_year_return_pct(fx_series[0], fx_series[1])
        if fx_ret is not None:
            fx["eurusd"] = round(float(fx_series[1][-1]), 4)
            fx["eurusd_1y_change_pct"] = fx_ret[0]
            fx["as_of"] = fx_ret[1]
            fx["data_source"] = "live"
    else:
        fx_series = None
        fx["data_source"] = "baseline"
    base["fx"] = fx

    live = 0
    rows: list[dict[str, Any]] = []
    for orig in base.get("etfs") or []:
        row = copy.deepcopy(orig)
        series = None
        if not offline and fetcher is not None:
            try:
                series = fetcher(str(row.get("yahoo_ticker") or ""))
            except Exception:
                series = None
        res = one_year_return_pct(series[0], series[1]) if series else None
        if res is not None:
            row["return_1y_usd_pct"], row["return_as_of"] = res
            row["return_1y_eur_pct"] = (
                usd_return_to_eur(res[0], fx_series[0], fx_series[1], res[1])
                if fx_series is not None
                else None
            )
            row["data_source"] = "live"
            live += 1
        else:
            row["data_source"] = "baseline"
        rows.append(row)
    base["etfs"] = rows
    base["live_count"] = live
    base["fallback_count"] = len(rows) - live
    base["etf_count"] = len(rows)
    return base
