"""India ETFs & NPS (Tier I) ranking, scoring, and live daily refresh (display only, no orders).

Universe 1: 24 NSE-listed (.NS) India Equity, Factor, Sector, Commodity & NSE-Global ETFs in INR.
Universe 2: 11 NSE-listed (.NS) INR Idle Cash & Debt Parking ETFs benchmarked against RBI Repo (6.00%)
            and the 91-Day India T-Bill (6.11%).
Universe 3: 40 PFRDA NPS Tier I schemes across all 10 Pension Fund Managers and all 4 official
            lettered asset classes — E (Equity), C (Corporate Debt), G (Government Bonds), and
            A (Alternative Assets, merged into C & E in Jan 2026; final historical returns shown).

Factual/educational ranking only — no buy/sell/hold advice or orders.
"""
from __future__ import annotations

import datetime as dt
import html.parser
import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

ROOT = os.path.dirname(os.path.abspath(__file__))
BASELINE_PATH = os.path.join(ROOT, "config", "india_etfs.json")
CACHE_PATH = os.path.join(ROOT, "data", "india_etfs.json")

YAHOO_CHART_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
    "?range=10y&interval=1d"
)
NPS_RETURNS_URL = "https://www.arthneeti.com/nps/returns"

EQUITY_ROLES = (
    "Core",
    "Mid & Small",
    "Factor",
    "Sector",
    "Commodity",
    "Global on NSE",
)

EQUITY_VERDICTS = (
    "Top Pick",
    "Core Hold",
    "Strong Satellite",
    "Watch / Cyclical",
    "Avoid / High Fee",
)

DEBT_TIERS = (
    "Growth Liquid (TREPS)",
    "Target Maturity (AAA PSU)",
    "Sovereign G-Sec",
    "Legacy Daily-IDCW Liquid",
)

DEBT_VERDICTS = (
    "Best Cash Park",
    "Core Parking",
    "Rate-Cycle Tactical",
    "Watch / Duration Risk",
    "Legacy / High Fee",
)

NPS_CATEGORIES = ("E", "C", "G", "A")

NPS_CATEGORY_LABELS = {
    "E": "E · Equity",
    "C": "C · Corporate Debt",
    "G": "G · Govt Bonds",
    "A": "A · Alternatives (Merged Jan 2026)",
}

NPS_VERDICTS = (
    "Top PFM",
    "Strong Core",
    "Solid",
    "Watch",
    "Merged (Historical)",
)
MFAPI_URL = "https://api.mfapi.in/mf/{scheme_code}"

MF_CATEGORIES = (
    "Flexi Cap",
    "Large & Index",
    "Large & Mid",
    "Mid Cap",
    "Small Cap",
    "ELSS",
    "Hybrid",
    "Arbitrage & Debt",
)

MF_VERDICTS = (
    "Top Pick",
    "Core Hold",
    "Strong Satellite",
    "Watch / High Vol",
    "Avoid / High Fee",
)


_PFM_ALIASES = {
    "icici prudential pension fund": "ICICI Prudential",
    "icici pension fund": "ICICI Prudential",
    "uti pension fund": "UTI",
    "kotak mahindra pension fund": "Kotak Mahindra",
    "aditya birla sun life pension fund": "Aditya Birla Sun Life",
    "aditya birla sunlife pension fund": "Aditya Birla Sun Life",
    "hdfc pension fund": "HDFC",
    "lic pension fund": "LIC",
    "sbi pension funds": "SBI",
    "axis pension fund": "Axis",
    "dsp pension fund": "DSP",
    "dsp pension fund managers": "DSP",
    "tata pension fund": "Tata",
}


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _lerp(x: float, x0: float, y0: float, x1: float, y1: float) -> float:
    if x1 == x0:
        return y0
    t = _clamp((x - x0) / (x1 - x0), 0.0, 1.0)
    return y0 + t * (y1 - y0)


def _subtract_years(day: dt.date, years: int) -> dt.date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(month=2, day=28, year=day.year - years)


def _years_between(start_iso: str | None, end_iso: str | None) -> float | None:
    if not start_iso or not end_iso:
        return None
    try:
        d0 = dt.date.fromisoformat(str(start_iso)[:10])
        d1 = dt.date.fromisoformat(str(end_iso)[:10])
    except ValueError:
        return None
    days = (d1 - d0).days
    return days / 365.25 if days > 0 else None


# ── Universe 1: India Equity / Factor / Sector / Commodity ETFs ──────────────

def classify_equity_verdict(score: float, ter_pct: float, role: str) -> str:
    """Assign verdict tier from composite score, TER %, and role."""
    if score < 35.0 or (ter_pct >= 0.70 and score < 50.0):
        return "Avoid / High Fee"
    if score >= 70.0 or (role == "Core" and score >= 63.0):
        return "Top Pick"
    if role == "Core" and score >= 52.0:
        return "Core Hold"
    if score >= 55.0:
        return "Strong Satellite"
    return "Watch / Cyclical"


def score_equity_etf(row: dict[str, Any]) -> dict[str, Any]:
    """Compute deterministic 0-100 composite score and 5 subscores for an NSE equity ETF.

    Weights:
      - Long-term compounding: 35%
      - Medium-term momentum:  20%
      - Risk control:          20% (12 drawdown + 8 return/DD)
      - Cost efficiency:       15%
      - Structure & liquidity: 10%
    """
    cagr_10y = row.get("cagr_10y_pct")
    cagr_5y = row.get("cagr_5y_pct")
    cagr_3y = row.get("cagr_3y_pct")
    cagr_sl = row.get("cagr_since_launch_pct")
    max_dd = row.get("max_dd_pct")
    ter_pct = float(row.get("ter_pct") or 0.0)
    aum_cr = float(row.get("aum_inr_cr") or 0.0)
    role = str(row.get("role") or "")
    sebi_cap_caveat = bool(row.get("sebi_overseas_cap_caveat", False))
    hist_start = str(row.get("yahoo_history_start") or "")
    last_date = str(row.get("last_price_date") or "")

    years = _years_between(hist_start, last_date)

    # 1. Long-term compounding (35 pts; Indian INR equity scale: 20% CAGR -> full 35)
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
        comp_cap = 24.0
    else:
        eff_cagr = float(cagr_sl or 0.0) * 0.72
        comp_cap = 20.0
    compounding = _clamp(eff_cagr * 35.0 / 20.0, 0.0, comp_cap)

    # 2. Medium-term momentum (20 pts; 24% blended CAGR -> full 20)
    mom_cap = 20.0
    if cagr_3y is not None and cagr_5y is not None:
        mom_base = 0.6 * float(cagr_3y) + 0.4 * float(cagr_5y)
    elif cagr_3y is not None:
        mom_base = float(cagr_3y) * 0.88
        mom_cap = 17.5
    else:
        mom_base = float(cagr_sl or 0.0) * 0.78
        mom_cap = 15.0
    momentum = _clamp(mom_base * 20.0 / 24.0, 0.0, mom_cap)

    # 3. Risk control (20 pts = 12 drawdown + 8 return/DD ratio)
    abs_dd = abs(float(max_dd)) if max_dd is not None else 45.0
    dd_pts = _clamp(12.0 * (1.0 - (abs_dd - 12.0) / 48.0), 0.0, 12.0)
    ret_for_dd = (
        float(cagr_5y)
        if cagr_5y is not None
        else float(cagr_3y)
        if cagr_3y is not None
        else float(cagr_sl or 0.0)
    )
    ret_to_dd = round(ret_for_dd / abs_dd, 2) if abs_dd > 0 else 0.0
    ratio_pts = _clamp(ret_to_dd * 8.0 / 0.90, 0.0, 8.0)
    risk = dd_pts + ratio_pts

    # 4. Cost efficiency (15 pts; 0.04% -> ~14.3, 0.85%+ -> 0)
    cost = _clamp(15.0 * (1.0 - ter_pct / 0.85), 0.0, 15.0)

    # 5. Structure & liquidity (10 pts = AUM liquidity up to 5 + structure up to 5)
    if aum_cr >= 10000:
        aum_pts = 5.0
    elif aum_cr >= 3000:
        aum_pts = 4.2
    elif aum_cr >= 1000:
        aum_pts = 3.4
    elif aum_cr >= 300:
        aum_pts = 2.4
    else:
        aum_pts = 1.4
    struct_pts = 3.2 if sebi_cap_caveat else 5.0
    structure = _clamp(aum_pts + struct_pts, 0.0, 10.0)

    # Core diversification bonus (+3 pts for broad index core)
    core_bonus = 3.0 if role == "Core" else 0.0
    total = _clamp(round(compounding + momentum + risk + cost + structure + core_bonus, 1), 0.0, 100.0)

    out = dict(row)
    out["return_to_dd"] = ret_to_dd
    out["score"] = total
    out["subscores"] = {
        "compounding": round(compounding, 1),
        "momentum": round(momentum, 1),
        "risk": round(risk, 1),
        "cost": round(cost, 1),
        "structure": round(structure, 1),
    }
    out["verdict"] = classify_equity_verdict(total, ter_pct, role)
    return out


def rank_equity_etfs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    scored = [score_equity_etf(r) for r in rows]
    scored.sort(
        key=lambda x: (
            -float(x["score"]),
            float(x.get("ter_pct") or 99.0),
            -float(x.get("aum_inr_cr") or 0.0),
            str(x.get("ticker") or ""),
        )
    )
    for idx, item in enumerate(scored, start=1):
        item["rank"] = idx
    return scored


# ── Universe 2: INR Idle Cash & Debt Parking ETFs ───────────────────────────

def _debt_spread_pts(ret_pct: float, benchmark_pct: float) -> float:
    """Map INR debt return vs 91-day T-Bill / Repo spread onto 0-30 points."""
    spread = ret_pct - benchmark_pct
    if spread >= 1.0:
        return 30.0
    if spread >= 0.0:
        return _lerp(spread, 0.0, 25.0, 1.0, 30.0)
    if spread >= -1.2:
        return _lerp(spread, -1.2, 18.0, 0.0, 25.0)
    if spread >= -3.0:
        return _lerp(spread, -3.0, 8.0, -1.2, 18.0)
    return _clamp(_lerp(spread, -6.0, 0.0, -3.0, 8.0), 0.0, 8.0)


def classify_debt_verdict(
    score: float,
    abs_dd: float,
    nav_structure: str,
    ter_pct: float,
    tier: str,
) -> str:
    if nav_structure == "Daily IDCW" or ter_pct >= 0.65:
        return "Legacy / High Fee"
    if score >= 76.0 and abs_dd <= 0.5:
        return "Best Cash Park"
    if score >= 68.0 and abs_dd <= 2.5:
        return "Core Parking"
    if score >= 56.0:
        return "Rate-Cycle Tactical"
    return "Watch / Duration Risk"


def score_debt_etf(
    row: dict[str, Any],
    tbill_91d_pct: float = 6.11,
    repo_rate_pct: float = 6.00,
) -> dict[str, Any]:
    """Compute deterministic 0-100 composite score for an INR cash/debt parking ETF.

    Weights:
      - Capital preservation (3Y Max DD):       35%
      - Return vs 91-Day T-Bill / RBI Repo:     30%
      - Credit quality & duration safety:       15%
      - Cost (TER):                             10%
      - Structure (Growth vs IDCW) & Liquidity: 10%
    """
    r1 = row.get("cagr_1y_pct")
    r3 = row.get("cagr_3y_pct")
    r5 = row.get("cagr_5y_pct")
    rsl = row.get("cagr_since_launch_pct")
    dd3 = row.get("max_dd_3y_pct")
    ter_pct = float(row.get("ter_pct") or 0.0)
    aum_cr = float(row.get("aum_inr_cr") or 0.0)
    tier = str(row.get("tier") or "")
    nav_structure = str(row.get("nav_structure") or "Growth NAV")
    credit_bucket = str(row.get("credit_bucket") or "Sovereign TREPS")

    # 1. Capital preservation (35 pts)
    abs_dd = abs(float(dd3)) if dd3 is not None else 4.0
    if abs_dd <= 0.15:
        preservation = 35.0
    elif abs_dd <= 0.6:
        preservation = _lerp(abs_dd, 0.15, 35.0, 0.6, 31.0)
    elif abs_dd <= 2.2:
        preservation = _lerp(abs_dd, 0.6, 31.0, 2.2, 22.0)
    elif abs_dd <= 4.0:
        preservation = _lerp(abs_dd, 2.2, 22.0, 4.0, 13.0)
    else:
        preservation = _clamp(_lerp(abs_dd, 4.0, 13.0, 8.0, 2.0), 0.0, 13.0)

    # 2. Return vs 91-day T-Bill / RBI Repo (30 pts)
    # Use 3Y CAGR when available (smooths single-month MPC rate shock); fall back to 1Y or since-launch.
    # For Daily-IDCW LIQUIDBEES, Yahoo price return stays ~0% because dividends pay as fractional units;
    # keep actual price-return transparency while crediting effective yield if explicitly supplied.
    bench = float(tbill_91d_pct or repo_rate_pct or 6.11)
    if r3 is not None and r1 is not None:
        eff_ret = 0.65 * float(r3) + 0.35 * float(r1)
    elif r3 is not None:
        eff_ret = float(r3)
    elif r1 is not None:
        eff_ret = float(r1)
    else:
        eff_ret = float(rsl or 0.0)
    return_pts = _debt_spread_pts(eff_ret, bench)

    # 3. Credit quality & duration safety (15 pts)
    credit_map = {
        "Sovereign TREPS": 15.0,
        "Sovereign 5Y G-Sec": 11.5,
        "AAA PSU Target Maturity": 10.5,
        "Sovereign 8-13Y G-Sec": 7.5,
    }
    safety = credit_map.get(credit_bucket, 9.0)

    # 4. Cost efficiency (10 pts; 0.02% -> ~9.7, 0.75%+ -> 0)
    cost = _clamp(10.0 * (1.0 - ter_pct / 0.75), 0.0, 10.0)

    # 5. Structure & liquidity (10 pts: Growth NAV 7.0 vs Daily IDCW 1.5, + AUM up to 3.0)
    struct_base = 7.0 if nav_structure == "Growth NAV" else 1.5
    if aum_cr >= 10000:
        liq_pts = 3.0
    elif aum_cr >= 1500:
        liq_pts = 2.5
    elif aum_cr >= 500:
        liq_pts = 2.0
    elif aum_cr >= 150:
        liq_pts = 1.5
    else:
        liq_pts = 1.0
    structure = _clamp(struct_base + liq_pts, 0.0, 10.0)

    total = _clamp(round(preservation + return_pts + safety + cost + structure, 1), 0.0, 100.0)
    spread_vs_tbill = round(eff_ret - bench, 2)
    spread_vs_repo = round(eff_ret - float(repo_rate_pct or 6.00), 2)

    out = dict(row)
    out["effective_return_pct"] = round(eff_ret, 2)
    out["spread_vs_tbill_pct"] = spread_vs_tbill
    out["spread_vs_repo_pct"] = spread_vs_repo
    out["score"] = total
    out["subscores"] = {
        "preservation": round(preservation, 1),
        "return_vs_bench": round(return_pts, 1),
        "safety": round(safety, 1),
        "cost": round(cost, 1),
        "structure": round(structure, 1),
    }
    out["verdict"] = classify_debt_verdict(total, abs_dd, nav_structure, ter_pct, tier)
    return out


def rank_debt_etfs(
    rows: list[dict[str, Any]],
    tbill_91d_pct: float = 6.11,
    repo_rate_pct: float = 6.00,
) -> list[dict[str, Any]]:
    scored = [score_debt_etf(r, tbill_91d_pct=tbill_91d_pct, repo_rate_pct=repo_rate_pct) for r in rows]
    scored.sort(
        key=lambda x: (
            -float(x["score"]),
            float(x.get("ter_pct") or 99.0),
            -float(x.get("aum_inr_cr") or 0.0),
            str(x.get("ticker") or ""),
        )
    )
    for idx, item in enumerate(scored, start=1):
        item["rank"] = idx
    return scored


# ── Universe 3: PFRDA NPS Tier I Schemes (E, C, G, A) ──────────────────────

def score_nps_fund(
    row: dict[str, Any],
    benchmarks: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute deterministic 0-100 composite score for an NPS Tier I scheme (E, C, G, or A).

    Weights:
      - Long-term compounding (5Y / 10Y / Since-Launch): 35%
      - Medium-term 3Y return & benchmark alpha:         25%
      - 1Y momentum & consistency:                       15%
      - Track record & maturity:                         15%
      - Cost efficiency (PFRDA 0.09% FMC cap):           10%
    """
    cat = str(row.get("category") or "E").upper()
    r1 = row.get("ret_1y_pct")
    r3 = row.get("ret_3y_pct")
    r5 = row.get("ret_5y_pct")
    r10 = row.get("ret_10y_pct")
    rsl = row.get("ret_since_launch_pct")
    fmc_pct = float(row.get("fmc_pct") or 0.09)
    closed = bool(row.get("closed", False))

    bm = (benchmarks or {}).get(cat) or {}

    # Category-specific return scaling bounds (lo, hi)
    scales = {
        "E": {"lt": (7.5, 13.5), "m3": (5.5, 10.0), "m1": (-3.0, 1.0)},
        "C": {"lt": (5.5, 7.6), "m3": (6.4, 7.4), "m1": (2.5, 4.2)},
        "G": {"lt": (5.2, 7.4), "m3": (5.4, 6.5), "m1": (2.2, 3.5)},
        "A": {"lt": (7.0, 11.5), "m3": (8.5, 14.2), "m1": (7.0, 27.0)},
    }
    sc = scales.get(cat, scales["E"])

    # 1. Long-term compounding (35 pts)
    if r5 is not None and r10 is not None:
        lt_val = 0.6 * float(r5) + 0.4 * float(r10)
        lt_pts = _lerp(lt_val, sc["lt"][0], 10.0, sc["lt"][1], 35.0)
    elif r5 is not None:
        lt_pts = _lerp(float(r5), sc["lt"][0], 10.0, sc["lt"][1], 33.0)
    elif rsl is not None:
        lt_pts = _lerp(float(rsl), sc["lt"][0], 8.0, sc["lt"][1], 24.0)
    else:
        lt_pts = 10.0

    # 2. Medium-term 3Y return + benchmark alpha (25 pts)
    if r3 is not None:
        base_m3 = _lerp(float(r3), sc["m3"][0], 6.0, sc["m3"][1], 22.0)
        bm3 = bm.get("ret_3y_pct")
        alpha_bonus = _clamp((float(r3) - float(bm3)) * 2.5, -2.5, 3.0) if bm3 is not None else 0.0
        m3_pts = _clamp(base_m3 + alpha_bonus, 0.0, 25.0)
    elif rsl is not None:
        m3_pts = _lerp(float(rsl), sc["m3"][0], 5.0, sc["m3"][1], 16.0)
    else:
        m3_pts = 6.0

    # 3. 1Y momentum & consistency (15 pts)
    if r1 is not None:
        m1_pts = _lerp(float(r1), sc["m1"][0], 3.0, sc["m1"][1], 15.0)
    else:
        m1_pts = 5.0

    # 4. Track record & maturity (15 pts)
    if r10 is not None:
        track_pts = 15.0
    elif r5 is not None:
        track_pts = 12.0
    elif r3 is not None:
        track_pts = 7.5
    else:
        track_pts = 4.0

    # 5. Cost efficiency (10 pts — PFRDA cap is 0.09%)
    cost_pts = _clamp(10.0 * (1.0 - max(0.0, fmc_pct - 0.03) / 0.30), 0.0, 10.0)

    total = _clamp(round(lt_pts + m3_pts + m1_pts + track_pts + cost_pts, 1), 0.0, 100.0)

    out = dict(row)
    out["score"] = total
    out["subscores"] = {
        "long_term": round(lt_pts, 1),
        "medium_3y": round(m3_pts, 1),
        "momentum_1y": round(m1_pts, 1),
        "track_record": round(track_pts, 1),
        "cost": round(cost_pts, 1),
    }
    if closed:
        out["verdict"] = "Merged (Historical)"
    elif total >= 80.0:
        out["verdict"] = "Top PFM"
    elif total >= 70.0:
        out["verdict"] = "Strong Core"
    elif total >= 58.0:
        out["verdict"] = "Solid"
    else:
        out["verdict"] = "Watch"
    return out


def rank_nps_funds(
    rows: list[dict[str, Any]],
    benchmarks: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Score and rank NPS funds within each category (E, C, G, A) and overall."""
    scored = [score_nps_fund(r, benchmarks=benchmarks) for r in rows]
    cat_order = {c: i for i, c in enumerate(NPS_CATEGORIES)}
    # Rank within each category
    by_cat: dict[str, list[dict[str, Any]]] = {c: [] for c in NPS_CATEGORIES}
    for item in scored:
        by_cat.setdefault(str(item.get("category") or "E").upper(), []).append(item)

    ranked_all: list[dict[str, Any]] = []
    for cat in NPS_CATEGORIES:
        group = by_cat.get(cat) or []
        group.sort(
            key=lambda x: (
                -float(x["score"]),
                -(float(x["ret_5y_pct"]) if x.get("ret_5y_pct") is not None else -999.0),
                -(float(x["ret_3y_pct"]) if x.get("ret_3y_pct") is not None else -999.0),
                str(x.get("pfm") or ""),
            )
        )
        for idx, item in enumerate(group, start=1):
            item["cat_rank"] = idx
            if idx == 1 and not item.get("closed"):
                item["verdict"] = "Top PFM"
            ranked_all.append(item)

    ranked_all.sort(key=lambda x: (cat_order.get(str(x.get("category")), 9), int(x.get("cat_rank") or 99)))
    return ranked_all


# ── Live Yahoo Finance .NS Series & Metrics ─────────────────────────────────

def _price_on_or_before(
    series: list[tuple[dt.date, float]],
    target: dt.date,
) -> tuple[dt.date, float] | None:
    best: tuple[dt.date, float] | None = None
    for d, p in series:
        if d <= target:
            best = (d, p)
        else:
            break
    return best


def compute_metrics_from_series(
    series: list[tuple[dt.date, float]],
    *,
    is_debt: bool = False,
) -> dict[str, Any]:
    """Compute 1Y/3Y/5Y/10Y/Since-Launch CAGR and max drawdown from daily INR closes."""
    if len(series) < 2:
        return {}
    first_d, first_p = series[0]
    last_d, last_p = series[-1]

    def _cagr(years: int) -> float | None:
        target = _subtract_years(last_d, years)
        base = _price_on_or_before(series, target)
        if not base:
            return None
        b_d, b_p = base
        span = (last_d - b_d).days / 365.25
        if span < years * 0.85 or b_p <= 0:
            return None
        return round(((last_p / b_p) ** (1.0 / span) - 1.0) * 100.0, 2)

    span_all = (last_d - first_d).days / 365.25
    cagr_sl = (
        round(((last_p / first_p) ** (1.0 / span_all) - 1.0) * 100.0, 2)
        if span_all >= 0.5 and first_p > 0
        else None
    )

    def _max_dd(since_years: int | None) -> float | None:
        if since_years is not None:
            cutoff = _subtract_years(last_d, since_years)
            pts = [p for d, p in series if d >= cutoff]
        else:
            pts = [p for _, p in series]
        if len(pts) < 2:
            return None
        peak = pts[0]
        dd = 0.0
        for p in pts:
            if p > peak:
                peak = p
            cur = (p / peak - 1.0) * 100.0
            if cur < dd:
                dd = cur
        return round(dd, 2)

    out: dict[str, Any] = {
        "last_price_inr": round(last_p, 2),
        "last_price_date": last_d.isoformat(),
        "yahoo_history_start": first_d.isoformat(),
        "cagr_1y_pct": _cagr(1),
        "cagr_3y_pct": _cagr(3),
        "cagr_5y_pct": _cagr(5),
        "cagr_10y_pct": _cagr(10),
        "cagr_since_launch_pct": cagr_sl,
    }
    if is_debt:
        out["max_dd_3y_pct"] = _max_dd(3)
    else:
        out["max_dd_pct"] = _max_dd(5)
    return out


def fetch_yahoo_series(
    ticker: str,
    timeout: int = 12,
) -> list[tuple[dt.date, float]] | None:
    """Fetch 10Y daily adjusted closes from Yahoo Finance for an NSE .NS ticker."""
    url = YAHOO_CHART_URL.format(ticker=ticker)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; StockDesk/1.0)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None
    try:
        res = payload["chart"]["result"][0]
        ts = res.get("timestamp") or []
        adj = (res["indicators"].get("adjclose") or [{}])[0].get("adjclose")
        closes = adj or (res["indicators"].get("quote") or [{}])[0].get("close") or []
    except (KeyError, IndexError, TypeError):
        return None

    pts: list[tuple[dt.date, float]] = []
    seen: set[dt.date] = set()
    for t, p in zip(ts, closes):
        if p is None:
            continue
        try:
            pf = float(p)
        except (TypeError, ValueError):
            continue
        if pf <= 0:
            continue
        day = dt.datetime.fromtimestamp(int(t), dt.timezone.utc).date()
        if day in seen:
            continue
        seen.add(day)
        pts.append((day, pf))
    pts.sort(key=lambda x: x[0])
    return pts if len(pts) >= 2 else None


# ── Live NPS Trust Tier I Returns Parser (arthneeti.com mirror) ─────────────

class _SimpleTableParser(html.parser.HTMLParser):
    """Minimal stdlib HTML parser extracting <h2> headings and subsequent <table> rows."""

    def __init__(self) -> None:
        super().__init__()
        self._in_h2 = False
        self._h2_buf: list[str] = []
        self._cur_h2 = ""
        self._in_table = False
        self._in_cell = False
        self._cell_buf: list[str] = []
        self._cur_row: list[str] = []
        self._cur_rows: list[list[str]] = []
        self.sections: list[tuple[str, list[list[str]]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "h2":
            self._in_h2 = True
            self._h2_buf = []
        elif t == "table":
            self._in_table = True
            self._cur_rows = []
        elif self._in_table and t == "tr":
            self._cur_row = []
        elif self._in_table and t in ("td", "th"):
            self._in_cell = True
            self._cell_buf = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "h2" and self._in_h2:
            self._in_h2 = False
            self._cur_h2 = "".join(self._h2_buf).strip()
        elif self._in_table and t in ("td", "th") and self._in_cell:
            self._in_cell = False
            self._cur_row.append("".join(self._cell_buf).strip())
        elif self._in_table and t == "tr":
            if self._cur_row:
                self._cur_rows.append(self._cur_row)
            self._cur_row = []
        elif t == "table" and self._in_table:
            self._in_table = False
            self.sections.append((self._cur_h2, self._cur_rows))

    def handle_data(self, data: str) -> None:
        if self._in_h2:
            self._h2_buf.append(data)
        elif self._in_cell:
            self._cell_buf.append(data)


def _parse_num(raw: str) -> float | None:
    s = raw.replace("₹", "").replace("%", "").replace(",", "").replace("+", "").strip()
    if not s or s in ("—", "-", "–", "n/a", "N/A"):
        return None
    try:
        return round(float(s), 4)
    except ValueError:
        return None


def parse_nps_returns_html(html_text: str) -> dict[str, Any]:
    """Parse Tier I Schemes E, C, G tables from NPS Trust mirror HTML."""
    parser = _SimpleTableParser()
    parser.feed(html_text)

    as_of_iso: str | None = None
    m = re.search(r"(\d{1,2}\s+[A-Z][a-z]+\s+20\d\d)", html_text)
    if m:
        for fmt in ("%d %b %Y", "%d %B %Y"):
            try:
                as_of_iso = dt.datetime.strptime(m.group(1), fmt).date().isoformat()
                break
            except ValueError:
                pass

    funds: dict[tuple[str, str], dict[str, Any]] = {}
    benchmarks: dict[str, dict[str, Any]] = {}

    for heading, rows in parser.sections:
        hl = heading.lower()
        if "tier i:" not in hl and "tier i " not in hl:
            continue
        if "tier ii" in hl:
            continue
        cat: str | None = None
        if hl.startswith("scheme e"):
            cat = "E"
        elif hl.startswith("scheme c"):
            cat = "C"
        elif hl.startswith("scheme g"):
            cat = "G"
        if not cat or len(rows) < 2:
            continue

        for r in rows[1:]:
            if len(r) < 6:
                continue
            name_raw = r[0].strip()
            nl = name_raw.lower()
            nav = _parse_num(r[1])
            r1 = _parse_num(r[2])
            r3 = _parse_num(r[3])
            r5 = _parse_num(r[4])
            r10 = _parse_num(r[6]) if len(r) >= 7 else None
            if "benchmark" in nl:
                benchmarks[cat] = {
                    "ret_1y_pct": r1,
                    "ret_3y_pct": r3,
                    "ret_5y_pct": r5,
                    "ret_10y_pct": r10,
                }
                continue
            pfm = _PFM_ALIASES.get(nl)
            if not pfm:
                continue
            funds[(cat, pfm)] = {
                "nav_inr": nav,
                "ret_1y_pct": r1,
                "ret_3y_pct": r3,
                "ret_5y_pct": r5,
                "ret_10y_pct": r10,
            }

    return {"as_of": as_of_iso, "funds": funds, "benchmarks": benchmarks}


def fetch_live_nps_returns(timeout: int = 12) -> dict[str, Any] | None:
    """Fetch live daily NPS Trust Tier I NAV & returns for Schemes E, C, G."""
    req = urllib.request.Request(
        NPS_RETURNS_URL,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; StockDesk/1.0)",
            "Accept": "text/html",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    parsed = parse_nps_returns_html(body)
    return parsed if parsed.get("funds") else None



# ── Universe 4: Best Indian Mutual Funds (Direct Plan – Growth) ─────────────

def classify_mf_verdict(
    score: float,
    ter_pct: float,
    max_dd_5y_pct: float | None,
    category: str,
) -> str:
    """Assign verdict tier for a Direct Plan – Growth Indian Mutual Fund."""
    if score < 40.0 or (ter_pct >= 1.35 and score < 55.0):
        return "Avoid / High Fee"
    if score >= 76.0:
        return "Top Pick"
    if score >= 66.0:
        return "Core Hold"
    dd_abs = abs(float(max_dd_5y_pct)) if max_dd_5y_pct is not None else 18.0
    if category != "Arbitrage & Debt" and dd_abs >= 24.0 and score < 66.0:
        return "Watch / High Vol"
    if score >= 54.0:
        return "Strong Satellite"
    return "Watch / High Vol"


def score_india_mf(row: dict[str, Any]) -> dict[str, Any]:
    """Compute deterministic 0–100 composite score for a Direct Plan – Growth Indian Mutual Fund.

    Weights (total 100 pts):
      - 35 pts Long-Term Compounding (5Y / 10Y INR CAGR, category-band scaled)
      - 20 pts Medium-Term & Recent Execution (3Y & 1Y INR CAGR)
      - 20 pts Downside Control (5Y Max Drawdown, scaled fairly across Equity / Hybrid / Arbitrage & Debt)
      - 15 pts Cost Efficiency (Direct Plan TER — lower is better)
      - 10 pts Scale & Track Record (AUM ₹ Cr + multi-year history)
    """
    cat = str(row.get("category") or "Flexi Cap")
    r1 = row.get("ret_1y_pct")
    r3 = row.get("ret_3y_pct")
    r5 = row.get("ret_5y_pct")
    r10 = row.get("ret_10y_pct")
    sl = row.get("since_launch_cagr_pct")
    dd5 = row.get("max_dd_5y_pct")
    ter = float(row.get("ter_pct") or 0.75)
    aum = float(row.get("aum_inr_cr") or 0.0)

    # Long-term compounding basis
    if r5 is not None and r10 is not None:
        lt_cagr = 0.55 * float(r5) + 0.45 * float(r10)
    elif r5 is not None:
        lt_cagr = 0.75 * float(r5) + 0.25 * float(sl if sl is not None else r5)
    elif sl is not None:
        lt_cagr = float(sl)
    elif r3 is not None:
        lt_cagr = float(r3)
    else:
        lt_cagr = 0.0

    r3_val = float(r3) if r3 is not None else lt_cagr
    r1_val = float(r1) if r1 is not None else r3_val
    dd_abs = abs(float(dd5)) if dd5 is not None else (1.5 if cat == "Arbitrage & Debt" else 18.0)

    if cat == "Arbitrage & Debt":
        comp_pts = _lerp(lt_cagr, 4.0, 5.0, 8.0, 35.0)
        exec_pts = _lerp(r3_val, 4.5, 1.0, 8.0, 13.0) + _lerp(r1_val, 3.0, 0.5, 7.5, 7.0)
        risk_pts = _lerp(dd_abs, 4.0, 2.0, 0.2, 20.0)
    elif cat == "Hybrid":
        comp_pts = _lerp(lt_cagr, 7.0, 5.0, 17.0, 35.0)
        exec_pts = _lerp(r3_val, 5.0, 1.0, 14.0, 13.0) + _lerp(r1_val, -2.0, 0.5, 10.0, 7.0)
        risk_pts = _lerp(dd_abs, 22.0, 2.0, 5.0, 20.0)
    else:
        comp_pts = _lerp(lt_cagr, 8.0, 5.0, 22.0, 35.0)
        exec_pts = _lerp(r3_val, 5.0, 1.0, 18.0, 13.0) + _lerp(r1_val, -5.0, 0.5, 14.0, 7.0)
        risk_pts = _lerp(dd_abs, 35.0, 2.0, 10.0, 20.0)

    cost_pts = _lerp(ter, 1.40, 1.0, 0.15, 15.0)
    aum_pts = _lerp(min(aum, 80000.0), 1000.0, 1.0, 60000.0, 6.0)
    hist_pts = 4.0 if r10 is not None else (3.0 if r5 is not None else 1.5)
    scale_pts = aum_pts + hist_pts

    total = round(_clamp(comp_pts + exec_pts + risk_pts + cost_pts + scale_pts, 0.0, 100.0), 1)
    verdict = classify_mf_verdict(total, ter, dd5, cat)

    out = dict(row)
    out["score"] = total
    out["verdict"] = verdict
    out["subscores"] = {
        "compounding": round(comp_pts, 1),
        "execution": round(exec_pts, 1),
        "downside": round(risk_pts, 1),
        "cost": round(cost_pts, 1),
        "scale": round(scale_pts, 1),
    }
    return out


def rank_india_mfs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Score and rank Indian Direct Plan – Growth Mutual Funds overall and within each SEBI category."""
    scored = [score_india_mf(r) for r in rows]
    scored.sort(
        key=lambda r: (
            -float(r.get("score") or 0.0),
            float(r.get("ter_pct") or 99.0),
            -float(r.get("aum_inr_cr") or 0.0),
            int(r.get("scheme_code") or 0),
        )
    )
    cat_counts: dict[str, int] = {}
    for idx, r in enumerate(scored, start=1):
        r["rank"] = idx
        c = str(r.get("category") or "")
        cat_counts[c] = cat_counts.get(c, 0) + 1
        r["cat_rank"] = cat_counts[c]
    return scored


def parse_amfi_mf_json(payload: dict[str, Any]) -> list[tuple[dt.date, float]] | None:
    """Parse api.mfapi.in JSON payload into sorted (date, nav) daily points."""
    raw_rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(raw_rows, list) or len(raw_rows) < 2:
        return None
    pts: list[tuple[dt.date, float]] = []
    seen: set[dt.date] = set()
    for item in raw_rows:
        if not isinstance(item, dict):
            continue
        d_raw = str(item.get("date") or "").strip()
        n_raw = item.get("nav")
        if not d_raw or n_raw is None:
            continue
        try:
            nav = float(n_raw)
            day = dt.datetime.strptime(d_raw, "%d-%m-%Y").date()
        except (TypeError, ValueError):
            continue
        if nav <= 0 or day in seen:
            continue
        seen.add(day)
        pts.append((day, nav))
    pts.sort(key=lambda x: x[0])
    return pts if len(pts) >= 2 else None


def fetch_amfi_mf_series(
    scheme_code: int | str,
    timeout: int = 10,
) -> list[tuple[dt.date, float]] | None:
    """Fetch live daily official AMFI NAV history from api.mfapi.in."""
    url = MFAPI_URL.format(scheme_code=int(scheme_code))
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; StockDesk/1.0)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None
    return parse_amfi_mf_json(payload)


def compute_mf_metrics_from_series(
    pts: list[tuple[dt.date, float]],
) -> dict[str, Any] | None:
    """Compute latest NAV, 1Y/3Y/5Y/10Y/Since-Launch INR CAGR, and 5Y Max DD from AMFI NAV series."""
    if not pts or len(pts) < 2:
        return None
    last_day, last_nav = pts[-1]
    first_day, first_nav = pts[0]
    if last_nav <= 0 or first_nav <= 0:
        return None

    def _cagr(years: int) -> float | None:
        ref = _price_on_or_before(pts, _subtract_years(last_day, years))
        if not ref or ref[1] <= 0:
            return None
        span = (last_day - ref[0]).days / 365.25
        if span < years * 0.85:
            return None
        return round(((last_nav / ref[1]) ** (1.0 / span) - 1.0) * 100.0, 2)

    total_span = (last_day - first_day).days / 365.25
    since_launch = (
        round(((last_nav / first_nav) ** (1.0 / total_span) - 1.0) * 100.0, 2)
        if total_span >= 0.5
        else None
    )

    cutoff_5y = _subtract_years(last_day, 5)
    window = [p for d, p in pts if d >= cutoff_5y]
    if len(window) < 2:
        window = [p for _, p in pts]
    peak = window[0]
    max_dd = 0.0
    for p in window:
        if p > peak:
            peak = p
        if peak > 0:
            dd = (p - peak) / peak
            if dd < max_dd:
                max_dd = dd

    return {
        "nav_inr": round(last_nav, 4),
        "nav_date": last_day.isoformat(),
        "ret_1y_pct": _cagr(1),
        "ret_3y_pct": _cagr(3),
        "ret_5y_pct": _cagr(5),
        "ret_10y_pct": _cagr(10),
        "since_launch_cagr_pct": since_launch,
        "max_dd_5y_pct": round(max_dd * 100.0, 2),
    }

# ── Load & Refresh Pipeline ─────────────────────────────────────────────────

def load_baseline(path: str = BASELINE_PATH) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _apply_scoring(data: dict[str, Any]) -> dict[str, Any]:
    out = dict(data)
    out["etfs"] = rank_equity_etfs(list(data.get("etfs") or []))

    debt = dict(data.get("debt_parking") or {})
    bm = debt.get("benchmarks") or {}
    tbill = float(bm.get("tbill_91d_pct") or 6.11)
    repo = float(bm.get("rbi_repo_pct") or 6.00)
    debt["etfs"] = rank_debt_etfs(list(debt.get("etfs") or []), tbill_91d_pct=tbill, repo_rate_pct=repo)
    out["debt_parking"] = debt

    nps = dict(data.get("nps") or {})
    nps_bm = nps.get("benchmarks") or {}
    nps["funds"] = rank_nps_funds(list(nps.get("funds") or []), benchmarks=nps_bm)
    out["nps"] = nps

    mfs = dict(data.get("mutual_funds") or {})
    mfs["funds"] = rank_india_mfs(list(mfs.get("funds") or []))
    out["mutual_funds"] = mfs
    return out


def load_data(root: str = ROOT) -> dict[str, Any]:
    """Load refreshed data/india_etfs.json if present, else fall back to config/india_etfs.json."""
    cache = os.path.join(root, "data", "india_etfs.json")
    baseline = os.path.join(root, "config", "india_etfs.json")
    path = cache if os.path.exists(cache) else baseline
    if not os.path.exists(path):
        return {"etfs": [], "debt_parking": {"etfs": []}, "nps": {"funds": []}, "mutual_funds": {"funds": []}}
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    if path == cache and not ((raw.get("mutual_funds") or {}).get("funds")) and os.path.exists(baseline):
        with open(baseline, "r", encoding="utf-8") as bfh:
            base = json.load(bfh)
        if base.get("mutual_funds"):
            raw["mutual_funds"] = base["mutual_funds"]
    return _apply_scoring(raw)


def refresh(
    root: str = ROOT,
    *,
    offline: bool = False,
    timeout: int = 12,
) -> dict[str, Any]:
    """Refresh NSE Equity & Debt ETFs from Yahoo Finance + NPS Tier I returns, then write data/india_etfs.json."""
    if not offline and (
        os.environ.get("STOCK_DESK_OFFLINE") == "1"
        or os.environ.get("INDIA_ETFS_OFFLINE") == "1"
    ):
        offline = True
    baseline = load_baseline(os.path.join(root, "config", "india_etfs.json"))

    live_eq = 0
    eq_rows: list[dict[str, Any]] = []
    for row in baseline.get("etfs") or []:
        r = dict(row)
        if not offline:
            series = fetch_yahoo_series(str(r["yahoo_ticker"]), timeout=timeout)
            if series:
                metrics = compute_metrics_from_series(series, is_debt=False)
                if metrics:
                    r.update({k: v for k, v in metrics.items() if v is not None})
                    r["source"] = "live"
                    live_eq += 1
        eq_rows.append(r)

    debt = dict(baseline.get("debt_parking") or {})
    live_debt = 0
    debt_rows: list[dict[str, Any]] = []
    for row in debt.get("etfs") or []:
        r = dict(row)
        if not offline:
            series = fetch_yahoo_series(str(r["yahoo_ticker"]), timeout=timeout)
            if series:
                metrics = compute_metrics_from_series(series, is_debt=True)
                if metrics:
                    # Keep seeded effective note for Daily-IDCW LIQUIDBEES while updating price/date
                    for k, v in metrics.items():
                        if v is not None:
                            r[k] = v
                    r["source"] = "live"
                    live_debt += 1
        debt_rows.append(r)
    debt["etfs"] = debt_rows
    debt["live_count"] = live_debt

    nps = dict(baseline.get("nps") or {})
    live_nps = 0
    nps_rows = [dict(r) for r in (nps.get("funds") or [])]
    if not offline:
        live_nps_payload = fetch_live_nps_returns(timeout=timeout)
        if live_nps_payload:
            lf = live_nps_payload.get("funds") or {}
            for r in nps_rows:
                if r.get("closed"):
                    continue
                key = (str(r.get("category") or "").upper(), str(r.get("pfm") or ""))
                upd = lf.get(key)
                if upd:
                    for k, v in upd.items():
                        if v is not None:
                            r[k] = v
                    r["source"] = "live"
                    live_nps += 1
            if live_nps_payload.get("as_of"):
                nps["as_of"] = live_nps_payload["as_of"]
            if live_nps_payload.get("benchmarks"):
                bm_merged = dict(nps.get("benchmarks") or {})
                for c, vals in live_nps_payload["benchmarks"].items():
                    bm_merged[c] = {**(bm_merged.get(c) or {}), **{k: v for k, v in vals.items() if v is not None}}
                nps["benchmarks"] = bm_merged
    nps["funds"] = nps_rows
    nps["live_count"] = live_nps

    mfs = dict(baseline.get("mutual_funds") or {})
    live_mf = 0
    mf_rows: list[dict[str, Any]] = []
    latest_mf_date: str | None = None
    for row in mfs.get("funds") or []:
        r = dict(row)
        if not offline:
            series = fetch_amfi_mf_series(r["scheme_code"], timeout=min(timeout, 10))
            if series:
                metrics = compute_mf_metrics_from_series(series)
                if metrics:
                    for k, v in metrics.items():
                        if v is not None:
                            r[k] = v
                    r["source"] = "live"
                    live_mf += 1
                    nd = str(metrics.get("nav_date") or "")
                    if nd and (latest_mf_date is None or nd > latest_mf_date):
                        latest_mf_date = nd
        mf_rows.append(r)
    mfs["funds"] = mf_rows
    mfs["live_count"] = live_mf
    if latest_mf_date:
        mfs["as_of"] = latest_mf_date

    payload = dict(baseline)
    payload["etfs"] = eq_rows
    payload["live_count"] = live_eq
    payload["debt_parking"] = debt
    payload["nps"] = nps
    payload["mutual_funds"] = mfs
    payload["refreshed_utc"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = _apply_scoring(payload)

    out_dir = os.path.join(root, "data")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "india_etfs.json"), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
    return payload


if __name__ == "__main__":
    res = refresh()
    print(
        f"india_etfs: {res.get('live_count', 0)}/{len(res.get('etfs') or [])} equity live, "
        f"{(res.get('debt_parking') or {}).get('live_count', 0)}/{len((res.get('debt_parking') or {}).get('etfs') or [])} debt live, "
        f"{(res.get('nps') or {}).get('live_count', 0)}/{len((res.get('nps') or {}).get('funds') or [])} NPS live, "
        f"{(res.get('mutual_funds') or {}).get('live_count', 0)}/{len((res.get('mutual_funds') or {}).get('funds') or [])} MFs live"
    )
