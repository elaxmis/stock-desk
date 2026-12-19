"""Simulated India Dragon Portfolio Paper Trading Engine (display only, no real orders).

Multi-asset, sector-diversified confluence engine for the India (NSE) view of Stock Desk,
using the SAME EUR 100,000 starting budget as the US Paper Trade tab, converted to INR via
the run's live EUR/INR rate from data/markets.json.

Reads signals from all available India Stock Desk tabs plus global Metals & Crypto sleeves:
  1. India Swing (data/in/results.json -> setups)
  2. India Recovery (data/in/recovery.json)
  3. India Most traded (data/screens.json -> IN.traded)
  4. India Analyst upside (data/analysts.json -> INR / .NS)
  5. India Breakout watch (data/screens.json -> IN.breakout)
  6. India Dividends (data/dividends.json -> INR / .NS & india_buybacks)
  7. India Fundamentals (data/fundamentals.json -> IN / .NS)
  8. Metals & FX (data/markets.json -> Metals & Crypto sleeves in INR, live EUR/INR & USD/INR)
  9. World markets (data/world.json)
 10. Global trending (data/trending.json -> IN / .NS)
 11. IPO calendar 2027 (config/ipo_calendar_2027.yaml -> IN; pre-IPO never traded)
 12. Catalyst radar (data/catalyst_radar_auto.json + config/catalyst_radar.yaml -> IN)
 13. India Backtest & Market (results/india_backtest.json, data/in/results.json light/NIFTY/INDIAVIX)

Dragon Portfolio Rules (simulated paper account only — never touches live rules.py / portfolio.yml):
  - Starting budget: EUR 100,000 (converted to INR at live EUR/INR rate)
  - Target shape: 12-15 positions (default 14) across >= 6 distinct sectors
  - Sleeves: NSE Equities (whole shares) + Metals + Crypto (guaranteeing >= 1 Metals and >= 1 Crypto)
  - Hard position cap: <= 5% of budget (EUR 5,000) per position
  - Hard sector cap: <= 25% of budget (EUR 25,000) per sector
  - Diversification-aware iterative re-ranking:
      base_score      = raw_score + 6 * max(0, confluence_count - 1)
      sector_penalty  = -10 * existing_positions_in_sector
      effective_score = base_score + sector_penalty
  - Preserves all risk filters: don't-chase-above (+2%), stop breach check, Fundamentals Avoid veto,
    Swing/Recovery Bad news veto, and pre-IPO never-traded rule.
"""
from __future__ import annotations

import math
import os
from datetime import datetime, date
from typing import Any

import india as IN
import paper_trade as PT
from common import ROOT, HEL

STARTING_BUDGET_EUR = PT.STARTING_BUDGET_EUR
MAX_POSITION_PCT = PT.MAX_POSITION_PCT
MAX_SECTOR_PCT = PT.MAX_SECTOR_PCT
DEFAULT_TARGET_POSITIONS = PT.DEFAULT_TARGET_POSITIONS
SECTOR_PENALTY_PER_POS = PT.SECTOR_PENALTY_PER_POS
DEFAULT_CHASE_MAX_PCT = PT.DEFAULT_CHASE_MAX_PCT
DEFAULT_STOP_PCT = PT.DEFAULT_STOP_PCT
DEFAULT_TARGET_PCT = PT.DEFAULT_TARGET_PCT
METALS_STOP_PCT = PT.METALS_STOP_PCT
METALS_TARGET_PCT = PT.METALS_TARGET_PCT
CRYPTO_STOP_PCT = PT.CRYPTO_STOP_PCT
CRYPTO_TARGET_PCT = PT.CRYPTO_TARGET_PCT
SHARE_DECIMALS = PT.SHARE_DECIMALS

DEFAULT_EUR_INR = 90.0
DEFAULT_USD_INR = 84.0

IN_SECTOR_MAP = {
    **PT.SECTOR_MAP,
    "Information Technology": "Technology",
    "Financial Services": "Financials",
    "Healthcare": "Healthcare",
    "Fast Moving Consumer Goods": "Consumer",
    "Consumer Durables": "Consumer",
    "Consumer Services": "Consumer",
    "Automobile and Auto Components": "Consumer",
    "Textiles": "Consumer",
    "Capital Goods": "Industrials",
    "Construction": "Industrials",
    "Services": "Industrials",
    "Diversified": "Industrials",
    "Metals & Mining": "Materials & Metals",
    "Chemicals": "Materials & Metals",
    "Construction Materials": "Materials & Metals",
    "Oil Gas & Consumable Fuels": "Energy",
    "Power": "Utilities & Real Estate",
    "Realty": "Utilities & Real Estate",
    "Telecommunication": "Communication & Media",
    "Media Entertainment & Publication": "Communication & Media",
}


def normalize_in_sector(raw: str | None, asset_class: str = "Equity") -> str:
    """Map NSE sector or asset class to a canonical Dragon Portfolio sector bucket."""
    if asset_class == "Metals":
        return "Materials & Metals"
    if asset_class == "Crypto":
        return "Crypto"
    if not raw:
        return "Other"
    s = str(raw).strip()
    if s in IN_SECTOR_MAP:
        return IN_SECTOR_MAP[s]
    low = s.lower()
    if "auto" in low or "fmcg" in low or "textile" in low or "consum" in low or "retail" in low:
        return "Consumer"
    if "capital" in low or "construct" in low or "service" in low or "diversif" in low or "indus" in low:
        return "Industrials"
    if "chemical" in low or "metal" in low or "mining" in low or "mater" in low:
        return "Materials & Metals"
    if "power" in low or "realty" in low or "real estate" in low or "util" in low:
        return "Utilities & Real Estate"
    if "oil" in low or "gas" in low or "fuel" in low or "ener" in low:
        return "Energy"
    if "telecom" in low or "media" in low or "comm" in low:
        return "Communication & Media"
    return PT.normalize_sector(s, asset_class)


def _in_parquet_last_close(ticker_nse: str, root: str = ROOT) -> tuple[float, str] | None:
    """Latest (close, YYYY-MM-DD) from data/in/<TICKER>.NS.parquet if available."""
    for sfx in (".NS", ".BO", ""):
        p = os.path.join(root, "data", "in", f"{ticker_nse}{sfx}.parquet")
        if os.path.exists(p):
            try:
                import pandas as pd
                df = pd.read_parquet(p, columns=["Close"])
                s = df["Close"].dropna()
                if not s.empty:
                    return round(float(s.iloc[-1]), 2), str(s.index[-1])[:10]
            except Exception:
                return None
    return None


def _is_in_ticker(key: str) -> bool:
    s = str(key or "").upper()
    return s.endswith(".NS") or s.endswith(".BO")


def _parse_repeats(row: dict[str, Any]) -> tuple[int, int]:
    rw = row.get("repeat_worked")
    rt = row.get("repeat_total")
    if rw is not None and rt is not None:
        try:
            return int(rw), int(rt)
        except Exception:
            pass
    rep = str(row.get("repeats") or "")
    if "/" in rep:
        parts = rep.split("/", 1)
        try:
            return int(parts[0].strip()), int(parts[1].strip())
        except Exception:
            pass
    return 0, 0


def load_india_desk_data(root: str = ROOT) -> dict[str, Any]:
    """Load all India tabs' data snapshots plus global Metals/FX/World/Catalyst files."""
    cat_auto = PT._load_json(os.path.join(root, "data", "catalyst_radar_auto.json"), {}) or {}
    cat_yaml = PT._load_yaml(os.path.join(root, "config", "catalyst_radar.yaml"), {}) or {}
    return {
        "root": root,
        "results": PT._load_json(os.path.join(root, "data", "in", "results.json"), {}) or {},
        "recovery": PT._load_json(os.path.join(root, "data", "in", "recovery.json"), {}) or {},
        "fx_in": PT._load_json(os.path.join(root, "data", "in", "fx.json"), {}) or {},
        "names": PT._load_json(os.path.join(root, "data", "in", "names.json"), {}) or {},
        "screens": PT._load_json(os.path.join(root, "data", "screens.json"), {}) or {},
        "analysts": PT._load_json(os.path.join(root, "data", "analysts.json"), {}) or {},
        "dividends": PT._load_json(os.path.join(root, "data", "dividends.json"), {}) or {},
        "fundamentals": PT._load_json(os.path.join(root, "data", "fundamentals.json"), {}) or {},
        "markets": PT._load_json(os.path.join(root, "data", "markets.json"), {}) or {},
        "world": PT._load_json(os.path.join(root, "data", "world.json"), {}) or {},
        "trending": PT._load_json(os.path.join(root, "data", "trending.json"), {}) or {},
        "ipo": PT._load_yaml(os.path.join(root, "config", "ipo_calendar_2027.yaml"), {}) or {},
        "catalyst_auto": cat_auto,
        "catalyst_yaml": cat_yaml,
        "backtest": PT._load_json(os.path.join(root, "results", "india_backtest.json"), {}) or {},
    }


def extract_eur_inr(data: dict[str, Any]) -> tuple[float, str]:
    """Extract live EUR/INR rate from data/markets.json (direct row or EUR/USD * USD/INR), with clean fallbacks."""
    mkt = data.get("markets") or {}

    # 1. Direct EUR/INR row in data/markets.json -> fx.rows
    for row in (mkt.get("fx") or {}).get("rows") or []:
        rid = str(row.get("id") or "").upper()
        item = str(row.get("item") or "").upper()
        if rid == "EUR" or "EUR/INR" in item:
            px = PT._safe_float(row.get("price"))
            if px and 40.0 < px < 300.0:
                return round(px, 4), "markets.json EUR/INR"

    # 2. Derived EUR/USD * USD/INR from data/markets.json
    eurusd = PT._safe_float(mkt.get("eurusd"))
    usdinr = PT._safe_float(mkt.get("usdinr"))
    if eurusd and usdinr and 0.5 < eurusd < 2.0 and 40.0 < usdinr < 250.0:
        return round(eurusd * usdinr, 4), "markets.json EUR/USD × USD/INR"

    # 3. ECB EUR/INR from data/in/results.json or data/in/fx.json
    for src, label in (
        ((data.get("results") or {}).get("fx") or {}, "in/results.json ECB EUR/INR"),
        (data.get("fx_in") or {}, "in/fx.json ECB EUR/INR"),
    ):
        px = PT._safe_float(src.get("EUR_INR") or src.get("eur_inr"))
        if px and 40.0 < px < 300.0:
            return round(px, 4), label

    return DEFAULT_EUR_INR, f"fallback {DEFAULT_EUR_INR:.2f}"


def extract_usd_inr(data: dict[str, Any], eur_inr: float) -> float:
    """Extract USD/INR rate from data/markets.json for converting USD-quoted Metals/Crypto to INR."""
    mkt = data.get("markets") or {}
    usdinr = PT._safe_float(mkt.get("usdinr"))
    if usdinr and 40.0 < usdinr < 250.0:
        return round(usdinr, 4)
    for row in (mkt.get("fx") or {}).get("rows") or []:
        rid = str(row.get("id") or "").upper()
        item = str(row.get("item") or "").upper()
        if rid == "USD" or "USD/INR" in item:
            px = PT._safe_float(row.get("price"))
            if px and 40.0 < px < 250.0:
                return round(px, 4)
    eurusd = PT._safe_float(mkt.get("eurusd"))
    if eurusd and 0.5 < eurusd < 2.0:
        return round(eur_inr / eurusd, 4)
    return DEFAULT_USD_INR


def build_india_macro_context(data: dict[str, Any]) -> dict[str, Any]:
    """Summarize India Market Light, Nifty 50, India VIX, FX (EUR/INR & USD/INR), World Markets, and India Backtest."""
    R = data.get("results") or {}
    L = R.get("light") or {}
    mkt = data.get("markets") or {}
    wld = data.get("world") or {}
    bt = data.get("backtest") or {}

    eur_inr, fx_source = extract_eur_inr(data)
    usd_inr = extract_usd_inr(data, eur_inr)

    metals_rows = (mkt.get("metals") or {}).get("rows") or []
    gold = next((r for r in metals_rows if str(r.get("id") or "").lower() == "gold"), None)
    silver = next((r for r in metals_rows if str(r.get("id") or "").lower() == "silver"), None)
    copper = next((r for r in metals_rows if str(r.get("id") or "").lower() == "copper"), None)
    crypto_rows = (mkt.get("crypto") or {}).get("rows") or []
    btc = next((r for r in crypto_rows if str(r.get("id") or "").lower() == "bitcoin"), None)

    w_rows = wld.get("rows") or []
    w_up = sum(1 for r in w_rows if (PT._safe_float(r.get("d1")) or 0) > 0)
    w_dn = sum(1 for r in w_rows if (PT._safe_float(r.get("d1")) or 0) < 0)

    bt_live = (bt.get("live") or {}).get("out_of_sample") or (bt.get("live") or {}).get("full") or {}

    return {
        "data_date": R.get("data_date") or "–",
        "market_light": L.get("today") or "UNKNOWN",
        "nifty": PT._safe_float(L.get("NIFTY")),
        "nifty_sma50": PT._safe_float(L.get("NIFTY_sma50")),
        "nifty_sma20": PT._safe_float(L.get("NIFTY_sma20")),
        "india_vix": PT._safe_float(L.get("INDIAVIX")),
        "eur_inr": eur_inr,
        "usd_inr": usd_inr,
        "fx_source": fx_source,
        "gold_inr": PT._safe_float(gold.get("inr")) if gold else None,
        "gold_d1": PT._safe_float(gold.get("d1")) if gold else None,
        "silver_inr": PT._safe_float(silver.get("inr")) if silver else None,
        "copper_usd": PT._safe_float(copper.get("price")) if copper else None,
        "btc_inr": PT._safe_float(btc.get("inr")) if btc else None,
        "btc_d1": PT._safe_float(btc.get("d1")) if btc else None,
        "world_up": w_up,
        "world_dn": w_dn,
        "world_total": len(w_rows),
        "bt_cagr": PT._safe_float(bt_live.get("cagr")),
        "bt_max_dd": PT._safe_float(bt_live.get("max_dd")),
        "bt_win_rate": PT._safe_float(bt_live.get("win_rate")),
    }


def _ensure_in_cand(
    pool: dict[str, dict[str, Any]],
    ticker_nse: str,
    names_map: dict[str, str],
    asset_class: str = "Equity",
) -> dict[str, Any]:
    if ticker_nse not in pool:
        nm = names_map.get(ticker_nse) or names_map.get(f"{ticker_nse}.NS") or ticker_nse
        pool[ticker_nse] = {
            "ticker": ticker_nse,
            "name": nm,
            "asset_class": asset_class,
            "raw_sector": None,
            "sector": normalize_in_sector(None, asset_class),
            "explicit_tv": None,
            "score": 0.0,
            "raw_score": 0.0,
            "confluence_bonus": 0.0,
            "tabs": [],
            "signals": [],
            "warnings": [],
            "entry": None,
            "current_price": None,
            "price_date": None,
            "stop": None,
            "stop_source": None,
            "target": None,
            "target_source": None,
            "dont_chase_above": None,
            "chase_source": None,
            "swing_status": None,
            "fund_verdict": None,
            "fund_score": None,
            "analyst_upside": None,
            "analyst_mean": None,
            "analyst_target": None,
            "div_yield": None,
            "hard_reject": [],
        }
    return pool[ticker_nse]


def _score_metals_and_crypto_inr(
    pool: dict[str, dict[str, Any]],
    data: dict[str, Any],
    macro: dict[str, Any],
    names_map: dict[str, str],
    chase_max_pct: float,
) -> None:
    """Ingest Metals & Crypto sleeves from data/markets.json priced in INR."""
    mkt = data.get("markets") or {}
    usd_inr = macro.get("usd_inr") or DEFAULT_USD_INR
    light = macro.get("market_light") or "UNKNOWN"
    vix = macro.get("india_vix")
    defensive_regime = (light == "RED") or (vix is not None and vix >= 20.0)

    # Metals sleeve in INR
    for row in (mkt.get("metals") or {}).get("rows") or []:
        rid = str(row.get("id") or "").lower()
        spec = PT.METALS_SPECS.get(rid)
        px_inr = PT._safe_float(row.get("inr"))
        if not px_inr or px_inr <= 0:
            px_usd = PT._safe_float(row.get("price"))
            px_inr = (px_usd * usd_inr) if (px_usd and px_usd > 0) else None
        if not spec or not px_inr or px_inr <= 0:
            continue
        c = _ensure_in_cand(pool, spec["ticker"], names_map, asset_class="Metals")
        c["name"] = spec["name"]
        c["raw_sector"] = "Materials & Metals"
        c["sector"] = "Materials & Metals"
        c["explicit_tv"] = spec["tv"]
        px_r = round(px_inr, 2)
        c["entry"] = px_r
        c["current_price"] = px_r
        c["price_date"] = row.get("date")
        c["stop"] = round(px_r * (1.0 - METALS_STOP_PCT / 100.0), 2)
        c["stop_source"] = f"Metals sleeve -{METALS_STOP_PCT:g}%"
        c["target"] = round(px_r * (1.0 + METALS_TARGET_PCT / 100.0), 2)
        c["target_source"] = f"Metals sleeve +{METALS_TARGET_PCT:g}%"
        c["dont_chase_above"] = round(px_r * (1.0 + chase_max_pct / 100.0), 2)
        c["chase_source"] = f"Metals +{chase_max_pct:g}%"

        base_pts = 22.0 if spec["core"] else 16.0
        PT._add_tab_signal(c, "Metals & FX", base_pts, f"Dragon hard-asset sleeve ({row.get('unit', 'spot')})", positive=True)

        d1 = PT._safe_float(row.get("d1"))
        w1 = PT._safe_float(row.get("w1"))
        m1 = PT._safe_float(row.get("m1"))
        y1 = PT._safe_float(row.get("y1"))
        below_hi = PT._safe_float(row.get("below_hi"))

        if y1 is not None and y1 > 0:
            PT._add_tab_signal(c, "Metals & FX", 8.0, f"positive 1y trend ({y1:+.1f}%)", positive=True)
        if w1 is not None and w1 > 0:
            PT._add_tab_signal(c, "Metals & FX", 6.0, f"positive 1w momentum ({w1:+.2f}%)", positive=True)
        if d1 is not None and d1 > 0:
            PT._add_tab_signal(c, "Metals & FX", 4.0, f"green session ({d1:+.2f}%)", positive=True)
        if below_hi is not None and below_hi <= 25.0:
            PT._add_tab_signal(c, "Metals & FX", 6.0, f"relative strength ({below_hi:.1f}% below 52w high)", positive=True)
        elif below_hi is not None and below_hi >= 30.0:
            PT._add_tab_signal(c, "Metals & FX", 4.0, f"mean-reversion discount ({below_hi:.1f}% below 52w high)", positive=True)
        if m1 is not None and m1 < -15.0:
            PT._add_tab_signal(c, "Metals & FX", -4.0, f"steep 1m pullback ({m1:+.1f}%)", positive=False)

        if spec["precious"] and defensive_regime:
            PT._add_tab_signal(c, "Backtest & Market", 14.0, f"defensive hedge in {light} regime", positive=True)
        elif (not spec["precious"]) and light == "GREEN":
            PT._add_tab_signal(c, "Backtest & Market", 12.0, "industrial reflation in GREEN regime", positive=True)
        else:
            PT._add_tab_signal(c, "World markets", 8.0, "global commodity diversification", positive=True)

    # Crypto sleeve in INR
    for row in (mkt.get("crypto") or {}).get("rows") or []:
        rid = str(row.get("id") or "").lower()
        spec = PT.CRYPTO_SPECS.get(rid)
        px_inr = PT._safe_float(row.get("inr"))
        if not px_inr or px_inr <= 0:
            px_usd = PT._safe_float(row.get("price"))
            px_inr = (px_usd * usd_inr) if (px_usd and px_usd > 0) else None
        if not spec or not px_inr or px_inr <= 0:
            continue
        c = _ensure_in_cand(pool, spec["ticker"], names_map, asset_class="Crypto")
        c["name"] = spec["name"]
        c["raw_sector"] = "Crypto"
        c["sector"] = "Crypto"
        c["explicit_tv"] = spec["tv"]
        px_r = round(px_inr, 2)
        c["entry"] = px_r
        c["current_price"] = px_r
        c["price_date"] = row.get("date")
        c["stop"] = round(px_r * (1.0 - CRYPTO_STOP_PCT / 100.0), 2)
        c["stop_source"] = f"Crypto sleeve -{CRYPTO_STOP_PCT:g}%"
        c["target"] = round(px_r * (1.0 + CRYPTO_TARGET_PCT / 100.0), 2)
        c["target_source"] = f"Crypto sleeve +{CRYPTO_TARGET_PCT:g}%"
        c["dont_chase_above"] = round(px_r * (1.0 + chase_max_pct / 100.0), 2)
        c["chase_source"] = f"Crypto +{chase_max_pct:g}%"

        PT._add_tab_signal(c, "Metals & FX", spec["base_pts"], "Dragon convex digital-asset sleeve", positive=True)

        d1 = PT._safe_float(row.get("d1"))
        w1 = PT._safe_float(row.get("w1"))
        m1 = PT._safe_float(row.get("m1"))
        y1 = PT._safe_float(row.get("y1"))

        if d1 is not None and d1 > 0:
            PT._add_tab_signal(c, "Metals & FX", 6.0, f"positive 24h momentum ({d1:+.2f}%)", positive=True)
        if w1 is not None and w1 > 0:
            PT._add_tab_signal(c, "Metals & FX", 6.0, f"positive 1w momentum ({w1:+.1f}%)", positive=True)
        if y1 is not None and y1 > 0:
            PT._add_tab_signal(c, "Metals & FX", 8.0, f"positive 1y trend ({y1:+.1f}%)", positive=True)
        if m1 is not None and m1 <= -20.0 and d1 is not None and d1 > 0:
            PT._add_tab_signal(c, "Metals & FX", 5.0, f"pullback bounce ({m1:+.1f}% 1m, {d1:+.2f}% 1d)", positive=True)

        PT._add_tab_signal(c, "World markets", 8.0, "non-equity global liquidity sleeve", positive=True)


def score_india_candidates(
    data: dict[str, Any],
    chase_max_pct: float = DEFAULT_CHASE_MAX_PCT,
    use_parquet_prices: bool = True,
) -> list[dict[str, Any]]:
    """Aggregate and score all India (NSE) equities + Metals + Crypto across all available India tabs."""
    root = data.get("root") or ROOT
    macro = build_india_macro_context(data)
    R = data.get("results") or {}
    RCV = data.get("recovery") or {}
    SCR = (data.get("screens") or {}).get("IN") or {}
    AN = (data.get("analysts") or {}).get("items") or {}
    DIV_ROOT = data.get("dividends") or {}
    DIV = DIV_ROOT.get("items") or {}
    FUN = (data.get("fundamentals") or {}).get("items") or {}
    TRD = (data.get("trending") or {}).get("rows") or []
    IPO = data.get("ipo") or {}
    CAT_AUTO = data.get("catalyst_auto") or {}
    CAT_YAML = data.get("catalyst_yaml") or {}
    names_map = data.get("names") or {}

    data_date_str = R.get("data_date") or ""
    try:
        ref_date = date.fromisoformat(data_date_str[:10]) if data_date_str else date.today()
    except Exception:
        ref_date = date.today()

    pool: dict[str, dict[str, Any]] = {}

    # 1. India Swing tab (data/in/results.json -> setups)
    for s in R.get("setups") or []:
        raw_t = s.get("ticker")
        if not raw_t:
            continue
        t = IN.nse(raw_t)
        c = _ensure_in_cand(pool, t, names_map, asset_class="Equity")
        if s.get("name"):
            c["name"] = s["name"]
        if s.get("sector"):
            c["raw_sector"] = s["sector"]
        entry = PT._safe_float(s.get("entry"))
        stop = PT._safe_float(s.get("stop"))
        fp = PT._safe_float(s.get("first_profit"))
        if entry and entry > 0:
            c["entry"] = round(entry, 2)
            c["current_price"] = round(entry, 2)
            c["price_date"] = data_date_str or None
        if stop and stop > 0:
            c["stop"] = round(stop, 2)
            c["stop_source"] = "India Swing stop"
        if fp and fp > 0:
            c["target"] = round(fp, 2)
            c["target_source"] = "India Swing +15% target"
        chase = PT._safe_float(s.get("chase_max")) or (round(entry * (1 + chase_max_pct / 100.0), 2) if entry else None)
        if chase:
            c["dont_chase_above"] = round(chase, 2)
            c["chase_source"] = f"Swing +{chase_max_pct:g}%"

        status = str(s.get("status") or "")
        c["swing_status"] = status
        flag = str(s.get("flag") or "")
        rule = s.get("rule") or ""
        news_tag = str(s.get("news_tag") or "").lower()

        if "bad news" in status.lower() or news_tag == "bad":
            PT._add_tab_signal(c, "Swing", -40, f"bad news blocked ({status})", positive=False)
            c["hard_reject"].append("Bad news block on India Swing tab")
        elif flag == "STRONG":
            PT._add_tab_signal(c, "Swing", 35, f"STRONG Rule {rule}", positive=True)
        elif "OK" in status or "PENDING" in status or "WATCH ONLY" in status:
            PT._add_tab_signal(c, "Swing", 26, f"Rule {rule} ({status})", positive=True)
        else:
            PT._add_tab_signal(c, "Swing", 18, f"Rule {rule} setup ({status})", positive=True)

        rw, rt = _parse_repeats(s)
        if rt >= 2 and rw >= 2 and (rw / rt) >= 0.55:
            PT._add_tab_signal(c, "Swing", 6, f"repeats {rw}/{rt} worked", positive=True)
        fpct = PT._safe_float(s.get("factor_pct") if s.get("factor_pct") is not None else s.get("factor"))
        if fpct is not None and fpct >= 75:
            PT._add_tab_signal(c, "Swing", 4, f"factor {fpct:.0f}", positive=True)

    # 2. India Recovery tab (data/in/recovery.json)
    for bucket, pts, lbl in (("full", 25, "passes all 7 recovery checks"), ("near", 12, "near-miss recovery setup")):
        for r in RCV.get(bucket) or []:
            raw_t = r.get("ticker")
            if not raw_t:
                continue
            t = IN.nse(raw_t)
            c = _ensure_in_cand(pool, t, names_map, asset_class="Equity")
            if r.get("name"):
                c["name"] = r["name"]
            if r.get("sector") and not c["raw_sector"]:
                c["raw_sector"] = r["sector"]
            px = PT._safe_float(r.get("close") or r.get("price"))
            if px and px > 0 and c["entry"] is None:
                c["entry"] = round(px, 2)
                c["current_price"] = round(px, 2)
            nt = str((r.get("news") or {}).get("tag") or "").lower()
            if nt == "bad":
                PT._add_tab_signal(c, "Recovery", -30, "bad news on Recovery tab", positive=False)
                c["hard_reject"].append("Bad news block on India Recovery tab")
            else:
                PT._add_tab_signal(c, "Recovery", pts, lbl, positive=True)

    # 3. India Most traded tab (data/screens.json -> IN.traded)
    traded_rows = SCR.get("traded") or []
    for idx, r in enumerate(traded_rows[:30]):
        raw_t = r.get("ticker")
        if not raw_t:
            continue
        t = IN.nse(raw_t)
        c = _ensure_in_cand(pool, t, names_map, asset_class="Equity")
        if r.get("name"):
            c["name"] = r["name"]
        if r.get("sector") and not c["raw_sector"]:
            c["raw_sector"] = r["sector"]
        px = PT._safe_float(r.get("close"))
        if px and px > 0:
            if c["entry"] is None:
                c["entry"] = round(px, 2)
            c["current_price"] = round(px, 2)
        pts = 12 if idx < 10 else 10
        PT._add_tab_signal(c, "Most traded", pts, f"top #{idx + 1} NSE liquidity", positive=True)

    traded_price_map = {
        IN.nse(r["ticker"]): (PT._safe_float(r.get("close")), r.get("name"), r.get("sector"))
        for r in traded_rows
        if r.get("ticker")
    }

    # 4. India Breakout watch tab (data/screens.json -> IN.breakout)
    for r in SCR.get("breakout") or []:
        raw_t = r.get("ticker")
        if not raw_t:
            continue
        t = IN.nse(raw_t)
        c = _ensure_in_cand(pool, t, names_map, asset_class="Equity")
        if r.get("name"):
            c["name"] = r["name"]
        if r.get("sector") and not c["raw_sector"]:
            c["raw_sector"] = r["sector"]
        px = PT._safe_float(r.get("close"))
        if px and px > 0:
            if c["entry"] is None:
                c["entry"] = round(px, 2)
            c["current_price"] = round(px, 2)
        rhi = PT._safe_float(r.get("range_hi"))
        if rhi and rhi > 0 and c["dont_chase_above"] is None:
            c["dont_chase_above"] = round(rhi * (1 + chase_max_pct / 100.0), 2)
            c["chase_source"] = f"Breakout range high +{chase_max_pct:g}%"
        below = PT._safe_float(r.get("below_hi_pct"))
        volr = PT._safe_float(r.get("vol_ratio"))
        pts = 20 if (below is not None and below <= 5.0 and volr is not None and volr >= 1.2) else 16
        PT._add_tab_signal(
            c,
            "Breakout watch",
            pts,
            f"{r.get('years', '?')}y base, {below if below is not None else '?'}% below high",
            positive=True,
        )

    # 5. India Analyst upside tab (data/analysts.json -> INR / .NS)
    for raw_t, a in AN.items():
        if not isinstance(a, dict):
            continue
        if a.get("currency") != "INR" and not _is_in_ticker(raw_t):
            continue
        t = IN.nse(raw_t)
        n_an = a.get("n") or 0
        mean = PT._safe_float(a.get("mean"))
        upside = PT._safe_float(a.get("upside_pct"))
        target = PT._safe_float(a.get("target"))
        px = PT._safe_float(a.get("close"))
        if mean is None or upside is None or n_an < 3:
            continue

        qualifies = (mean <= 2.2 and upside >= 10.0)
        if qualifies or t in pool:
            c = _ensure_in_cand(pool, t, names_map, asset_class="Equity")
            c["analyst_upside"] = round(upside, 1)
            c["analyst_mean"] = round(mean, 2)
            c["analyst_target"] = round(target, 2) if target else None
            if px and px > 0:
                if c["entry"] is None:
                    c["entry"] = round(px, 2)
                if c["current_price"] is None:
                    c["current_price"] = round(px, 2)
            if mean <= 1.7 and upside >= 20.0:
                PT._add_tab_signal(c, "Analyst upside", 18, f"Strong Buy ({mean:.2f}, {n_an} analysts, +{upside:.1f}% upside)", positive=True)
            elif mean <= 2.2 and upside >= 15.0:
                PT._add_tab_signal(c, "Analyst upside", 14, f"Buy ({mean:.2f}, {n_an} analysts, +{upside:.1f}% upside)", positive=True)
            elif mean <= 2.2 and upside >= 10.0:
                PT._add_tab_signal(c, "Analyst upside", 9, f"Buy ({mean:.2f}, {n_an} analysts, +{upside:.1f}% upside)", positive=True)
            elif mean >= 3.5 or upside < -5.0:
                PT._add_tab_signal(c, "Analyst upside", -10, f"Weak consensus ({mean:.2f}, {upside:+.1f}%)", positive=False)

    # 6. India Dividends tab (data/dividends.json -> INR / .NS)
    for raw_t, d in DIV.items():
        if not isinstance(d, dict):
            continue
        if d.get("currency") != "INR" and not _is_in_ticker(raw_t):
            continue
        t = IN.nse(raw_t)
        yld = PT._safe_float(d.get("yield"))
        payout = PT._safe_float(d.get("payout"))
        cut2y = bool(d.get("cut2y"))
        traps = d.get("trap") or []
        years = d.get("years") or 0
        px = PT._safe_float(d.get("price"))

        red_flag = (payout is not None and payout > 100.0) or cut2y or bool(traps)
        quality = (yld is not None and yld >= 1.5 and (payout is None or payout <= 85.0) and not red_flag)
        if quality or t in pool:
            c = _ensure_in_cand(pool, t, names_map, asset_class="Equity")
            c["div_yield"] = round(yld, 2) if yld is not None else None
            if px and px > 0 and c["entry"] is None:
                c["entry"] = round(px, 2)
                c["current_price"] = round(px, 2)
            if red_flag:
                PT._add_tab_signal(c, "Dividends", -12, f"dividend risk (yield {yld or 0:.1f}%, payout {payout or 0:.0f}%)", positive=False)
            elif quality:
                pts = 12 if (yld >= 2.5 and years >= 3) else 8
                PT._add_tab_signal(c, "Dividends", pts, f"quality yield {yld:.1f}% (payout {payout or 0:.0f}%)", positive=True)

    # 7. India Fundamentals tab (data/fundamentals.json -> IN / .NS)
    for raw_t, f in FUN.items():
        if not isinstance(f, dict):
            continue
        if f.get("market") != "IN" and not _is_in_ticker(raw_t):
            continue
        t = IN.nse(raw_t)
        sc = f.get("sc") or {}
        verdict = sc.get("verdict")
        sc_score = PT._safe_float(sc.get("score"))
        comp_score = PT._safe_float(f.get("score"))
        is_strong = verdict in ("Strong", "Good") or (verdict == "Incomplete" and comp_score is not None and comp_score >= 60.0)
        if is_strong or t in pool:
            c = _ensure_in_cand(pool, t, names_map, asset_class="Equity")
            if f.get("name") and c["name"] == t:
                c["name"] = f["name"]
            if f.get("sector") and not c["raw_sector"]:
                c["raw_sector"] = f["sector"]
            c["fund_verdict"] = verdict
            c["fund_score"] = round(sc_score if sc_score is not None else (comp_score or 0.0), 1)
            if verdict == "Avoid":
                PT._add_tab_signal(c, "Fundamentals", -40, f"Avoid verdict (score {c['fund_score']})", positive=False)
                c["hard_reject"].append(f"Fundamentals Avoid ({c['fund_score']})")
            elif verdict == "Strong":
                PT._add_tab_signal(c, "Fundamentals", 18, f"Strong scorecard ({c['fund_score']})", positive=True)
            elif verdict == "Good":
                PT._add_tab_signal(c, "Fundamentals", 12, f"Good scorecard ({c['fund_score']})", positive=True)
            elif verdict == "Mixed":
                PT._add_tab_signal(c, "Fundamentals", 4, f"Mixed scorecard ({c['fund_score']})", positive=True)
            elif verdict == "Incomplete" and comp_score is not None:
                if comp_score >= 70.0:
                    PT._add_tab_signal(c, "Fundamentals", 10, f"Top fundamental rank ({comp_score:.0f}/100)", positive=True)
                elif comp_score >= 55.0:
                    PT._add_tab_signal(c, "Fundamentals", 6, f"Solid fundamentals ({comp_score:.0f}/100)", positive=True)

    # 8. Global trending tab (any NSE rows)
    for r in TRD:
        if not isinstance(r, dict):
            continue
        raw_t = str(r.get("ticker") or "")
        if r.get("market") != "IN" and not _is_in_ticker(raw_t):
            continue
        t = IN.nse(raw_t)
        if t in pool:
            PT._add_tab_signal(pool[t], "Global trending", 8, "trending momentum", positive=True)

    # 9. IPO calendar 2027 (pre-IPO NEVER traded)
    for grp in ("upcoming", "filed", "watchlist", "listed", "rows"):
        for r in (IPO.get(grp) or []) if isinstance(IPO, dict) else []:
            if not isinstance(r, dict):
                continue
            raw_t = str(r.get("ticker") or "").strip()
            if not raw_t or raw_t.upper() in ("TBD", "TBA", "N/A"):
                continue
            mkt_tag = str(r.get("market") or r.get("exchange") or "").upper()
            if mkt_tag not in ("IN", "NSE", "BSE") and not _is_in_ticker(raw_t):
                continue
            t = IN.nse(raw_t)
            status_s = str(r.get("status") or grp).lower()
            is_listed = ("listed" in status_s or "trading" in status_s) and "pre" not in status_s
            if t in pool:
                if not is_listed:
                    pool[t]["hard_reject"].append("Pre-IPO / not yet listed")
                else:
                    PT._add_tab_signal(pool[t], "IPO calendar 2027", 6, "recently listed NSE IPO", positive=True)

    # 10. Catalyst radar (IN events from auto JSON + curated YAML)
    cat_events = list(CAT_AUTO.get("events") or []) + list(CAT_YAML.get("events") or [])
    seen_cat: set[str] = set()
    for ev in cat_events:
        if not isinstance(ev, dict):
            continue
        mkt_tag = str(ev.get("market") or "").upper()
        tv_tag = str(ev.get("tv") or "").upper()
        raw_t = str(ev.get("ticker") or "").strip()
        if not raw_t:
            continue
        if mkt_tag != "IN" and not tv_tag.startswith("NSE:") and not _is_in_ticker(raw_t):
            continue
        t = IN.nse(raw_t)
        if t in seen_cat:
            continue
        seen_cat.add(t)
        if "ipo" in str(ev.get("session") or "").lower() or "not trading yet" in str(ev.get("price_note") or "").lower():
            if t in pool:
                pool[t]["hard_reject"].append("Pre-IPO / not yet trading (Catalyst radar)")
            continue
        if t in pool:
            at_str = str(ev.get("at") or "")[:10]
            try:
                ev_dt = date.fromisoformat(at_str)
                days = (ev_dt - ref_date).days
            except Exception:
                days = None
            if days is not None and 0 <= days <= 30:
                PT._add_tab_signal(pool[t], "Catalyst radar", 6, f"upcoming event in {days}d ({at_str})", positive=True)

    # 11. Metals & Crypto sleeves (priced in INR from data/markets.json)
    _score_metals_and_crypto_inr(pool, data, macro, names_map, chase_max_pct)

    # Finalize every candidate: fill missing prices/sectors, parquet refresh, confluence bonus, risk checks
    out: list[dict[str, Any]] = []
    for t, c in pool.items():
        ac = c["asset_class"]
        if ac == "Equity":
            if t in traded_price_map:
                tpx, tnm, tsec = traded_price_map[t]
                if tnm and c["name"] == t:
                    c["name"] = tnm
                if tsec and not c["raw_sector"]:
                    c["raw_sector"] = tsec
                if tpx and tpx > 0:
                    if c["entry"] is None:
                        c["entry"] = round(tpx, 2)
                    if c["current_price"] is None:
                        c["current_price"] = round(tpx, 2)
            if use_parquet_prices:
                pq = _in_parquet_last_close(t, root=root)
                if pq:
                    pq_px, pq_dt = pq
                    if c["entry"] is None:
                        c["entry"] = pq_px
                    c["current_price"] = pq_px
                    c["price_date"] = pq_dt

        c["sector"] = normalize_in_sector(c["raw_sector"], ac)
        c["tv_url"] = PT.tv_url(t, market="IN" if ac == "Equity" else None, explicit_tv=c["explicit_tv"])

        entry = c["entry"]
        cur = c["current_price"] if c["current_price"] is not None else entry
        c["current_price"] = cur

        if entry is None or entry <= 0 or cur is None or cur <= 0:
            c["hard_reject"].append("No valid INR price available")
        else:
            if c["stop"] is None:
                c["stop"] = round(entry * (1.0 - DEFAULT_STOP_PCT / 100.0), 2)
                c["stop_source"] = f"Default -{DEFAULT_STOP_PCT:g}%"
            if c["target"] is None:
                if c["analyst_target"] and c["analyst_target"] > entry * 1.05:
                    c["target"] = round(c["analyst_target"], 2)
                    c["target_source"] = "Analyst target"
                else:
                    c["target"] = round(entry * (1.0 + DEFAULT_TARGET_PCT / 100.0), 2)
                    c["target_source"] = f"Default +{DEFAULT_TARGET_PCT:g}%"
            if c["dont_chase_above"] is None:
                c["dont_chase_above"] = round(entry * (1.0 + chase_max_pct / 100.0), 2)
                c["chase_source"] = f"Entry +{chase_max_pct:g}%"

            # Don't-chase check
            if c["dont_chase_above"] and cur > c["dont_chase_above"]:
                c["hard_reject"].append(
                    f"Above don't-chase cap (₹{cur:,.2f} > ₹{c['dont_chase_above']:,.2f})"
                )
            # Stop breach check
            if c["stop"] and cur <= c["stop"]:
                c["hard_reject"].append(f"At/below stop (₹{cur:,.2f} <= ₹{c['stop']:,.2f})")

        conf = len(c["tabs"])
        c["confluence_count"] = conf
        c["confluence_bonus"] = round(6.0 * max(0, conf - 1), 2)
        c["score"] = round(c["raw_score"] + c["confluence_bonus"], 2)
        c["reject_reasons"] = list(dict.fromkeys(c["hard_reject"]))
        out.append(c)

    out.sort(key=lambda x: (-x["score"], -x["confluence_count"], x["ticker"]))
    return out


def run_india_paper_strategy(
    data: dict[str, Any] | None = None,
    root: str = ROOT,
    budget_eur: float = STARTING_BUDGET_EUR,
    max_position_pct: float = MAX_POSITION_PCT,
    max_sector_pct: float = MAX_SECTOR_PCT,
    max_positions: int = DEFAULT_TARGET_POSITIONS,
    min_confluence: int = 2,
    sector_penalty_step: float = SECTOR_PENALTY_PER_POS,
    chase_max_pct: float = DEFAULT_CHASE_MAX_PCT,
    use_parquet_prices: bool = True,
) -> dict[str, Any]:
    """Run the India Dragon Portfolio engine on the same EUR 100,000 budget (converted to INR at live EUR/INR)."""
    if data is None:
        data = load_india_desk_data(root=root)

    macro = build_india_macro_context(data)
    eur_inr = macro["eur_inr"]
    budget_inr = round(budget_eur * eur_inr, 2)
    max_pos_eur = round(budget_eur * (max_position_pct / 100.0), 2)
    max_pos_inr = round(max_pos_eur * eur_inr, 2)
    max_sec_eur = round(budget_eur * (max_sector_pct / 100.0), 2)
    max_sec_inr = round(max_sec_eur * eur_inr, 2)

    candidates = score_india_candidates(data, chase_max_pct=chase_max_pct, use_parquet_prices=use_parquet_prices)

    remaining: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for c in candidates:
        reasons = list(c["reject_reasons"])
        if c["confluence_count"] < min_confluence and not reasons:
            reasons.append(f"Below min confluence ({c['confluence_count']} < {min_confluence} tabs)")
        if reasons:
            skipped.append({
                "ticker": c["ticker"],
                "name": c["name"],
                "sector": c["sector"],
                "asset_class": c["asset_class"],
                "tv_url": c["tv_url"],
                "score": c["score"],
                "confluence_count": c["confluence_count"],
                "tabs": c["tabs"],
                "current_price": c["current_price"],
                "dont_chase_above": c["dont_chase_above"],
                "reason": "; ".join(reasons),
            })
        else:
            remaining.append(c)

    positions: list[dict[str, Any]] = []
    sector_counts: dict[str, int] = {}
    sector_invested_eur: dict[str, float] = {}
    sector_invested_inr: dict[str, float] = {}
    invested_eur_total = 0.0
    invested_inr_total = 0.0
    market_value_eur_total = 0.0
    market_value_inr_total = 0.0
    metals_picked = 0
    crypto_picked = 0

    while len(positions) < max_positions and remaining:
        slots_left = max_positions - len(positions)
        has_metals_avail = any(c["asset_class"] == "Metals" for c in remaining)
        has_crypto_avail = any(c["asset_class"] == "Crypto" for c in remaining)
        need_metals = (metals_picked == 0) and has_metals_avail
        need_crypto = (crypto_picked == 0) and has_crypto_avail
        reserved_slots = (1 if need_metals else 0) + (1 if need_crypto else 0)

        next_rem: list[dict[str, Any]] = []
        eligible: list[tuple[float, float, dict[str, Any]]] = []

        for c in remaining:
            sec = c["sector"]
            sec_used = sector_invested_eur.get(sec, 0.0)
            sec_room = round(max_sec_eur - sec_used, 2)
            cash_room = round(budget_eur - invested_eur_total, 2)
            alloc_eur = min(max_pos_eur, sec_room, cash_room)

            if alloc_eur < 50.0:
                reason = (
                    f"Sector cap reached ({sec}: €{sec_used:,.0f} / €{max_sec_eur:,.0f} max)"
                    if sec_room < 50.0
                    else "Budget fully deployed"
                )
                skipped.append({
                    "ticker": c["ticker"],
                    "name": c["name"],
                    "sector": sec,
                    "asset_class": c["asset_class"],
                    "tv_url": c["tv_url"],
                    "score": c["score"],
                    "confluence_count": c["confluence_count"],
                    "tabs": c["tabs"],
                    "current_price": c["current_price"],
                    "dont_chase_above": c["dont_chase_above"],
                    "reason": reason,
                })
                continue

            entry = c["entry"]
            alloc_inr = alloc_eur * eur_inr
            if c["asset_class"] == "Equity":
                qty = float(math.floor(alloc_inr / entry))
                if qty < 1.0:
                    skipped.append({
                        "ticker": c["ticker"],
                        "name": c["name"],
                        "sector": sec,
                        "asset_class": c["asset_class"],
                        "tv_url": c["tv_url"],
                        "score": c["score"],
                        "confluence_count": c["confluence_count"],
                        "tabs": c["tabs"],
                        "current_price": c["current_price"],
                        "dont_chase_above": c["dont_chase_above"],
                        "reason": f"Share price ₹{entry:,.0f} exceeds 5% cap (₹{alloc_inr:,.0f})",
                    })
                    continue

            next_rem.append(c)
            if reserved_slots >= slots_left:
                if (need_metals and c["asset_class"] == "Metals") or (need_crypto and c["asset_class"] == "Crypto"):
                    pass
                else:
                    continue

            existing_in_sec = sector_counts.get(sec, 0)
            penalty = -sector_penalty_step * existing_in_sec
            eff_score = round(c["score"] + penalty, 2)
            eligible.append((eff_score, c["score"], c))

        if not eligible:
            remaining = next_rem
            break

        eligible.sort(key=lambda x: (-x[0], -x[1], x[2]["ticker"]))
        eff_score, _, pick = eligible[0]
        remaining = [c for c in next_rem if c["ticker"] != pick["ticker"]]

        sec = pick["sector"]
        existing_in_sec = sector_counts.get(sec, 0)
        penalty = round(-sector_penalty_step * existing_in_sec, 2)

        sec_room = round(max_sec_eur - sector_invested_eur.get(sec, 0.0), 2)
        cash_room = round(budget_eur - invested_eur_total, 2)
        alloc_eur = min(max_pos_eur, sec_room, cash_room)
        alloc_inr = alloc_eur * eur_inr

        entry = pick["entry"]
        cur = pick["current_price"]
        if pick["asset_class"] == "Equity":
            qty = float(math.floor(alloc_inr / entry))
        else:
            qty = math.floor((alloc_inr / entry) * (10 ** SHARE_DECIMALS)) / (10 ** SHARE_DECIMALS)

        inv_inr = round(qty * entry, 2)
        inv_eur = round(inv_inr / eur_inr, 2)
        mv_inr = round(qty * cur, 2)
        mv_eur = round(mv_inr / eur_inr, 2)
        pnl_inr = round(mv_inr - inv_inr, 2)
        pnl_eur = round(mv_eur - inv_eur, 2)
        pnl_pct = round(((cur - entry) / entry) * 100.0, 2) if entry > 0 else 0.0

        to_stop_pct = round(((pick["stop"] - cur) / cur) * 100.0, 1) if (pick["stop"] and cur > 0) else 0.0
        to_target_pct = round(((pick["target"] - cur) / cur) * 100.0, 1) if (pick["target"] and cur > 0) else 0.0

        sector_counts[sec] = existing_in_sec + 1
        sector_invested_eur[sec] = round(sector_invested_eur.get(sec, 0.0) + inv_eur, 2)
        sector_invested_inr[sec] = round(sector_invested_inr.get(sec, 0.0) + inv_inr, 2)
        invested_eur_total = round(invested_eur_total + inv_eur, 2)
        invested_inr_total = round(invested_inr_total + inv_inr, 2)
        market_value_eur_total = round(market_value_eur_total + mv_eur, 2)
        market_value_inr_total = round(market_value_inr_total + mv_inr, 2)
        if pick["asset_class"] == "Metals":
            metals_picked += 1
        elif pick["asset_class"] == "Crypto":
            crypto_picked += 1

        positions.append({
            "rank": len(positions) + 1,
            "ticker": pick["ticker"],
            "name": pick["name"],
            "asset_class": pick["asset_class"],
            "sector": sec,
            "tv_url": pick["tv_url"],
            "base_score": pick["score"],
            "div_penalty": penalty,
            "effective_score": eff_score,
            "confluence_count": pick["confluence_count"],
            "tabs": pick["tabs"],
            "signals": pick["signals"],
            "warnings": pick["warnings"],
            "entry": entry,
            "current_price": cur,
            "price_date": pick["price_date"],
            "qty": qty,
            "whole_shares": pick["asset_class"] == "Equity",
            "invested_eur": inv_eur,
            "invested_inr": inv_inr,
            "market_value_eur": mv_eur,
            "market_value_inr": mv_inr,
            "pnl_eur": pnl_eur,
            "pnl_inr": pnl_inr,
            "pnl_pct": pnl_pct,
            "stop": pick["stop"],
            "stop_source": pick["stop_source"],
            "to_stop_pct": to_stop_pct,
            "target": pick["target"],
            "target_source": pick["target_source"],
            "to_target_pct": to_target_pct,
            "dont_chase_above": pick["dont_chase_above"],
            "pct_of_budget": round((inv_eur / budget_eur) * 100.0, 2) if budget_eur > 0 else 0.0,
        })

    # Remaining unpicked candidates go to skipped/watchlist
    for c in remaining:
        skipped.append({
            "ticker": c["ticker"],
            "name": c["name"],
            "sector": c["sector"],
            "asset_class": c["asset_class"],
            "tv_url": c["tv_url"],
            "score": c["score"],
            "confluence_count": c["confluence_count"],
            "tabs": c["tabs"],
            "current_price": c["current_price"],
            "dont_chase_above": c["dont_chase_above"],
            "reason": f"Outside top {max_positions} after diversification re-ranking",
        })

    sector_breakdown = []
    for sec, cnt in sorted(sector_counts.items(), key=lambda kv: (-sector_invested_eur[kv[0]], kv[0])):
        s_eur = sector_invested_eur[sec]
        s_inr = sector_invested_inr[sec]
        pct = round((s_eur / budget_eur) * 100.0, 1) if budget_eur > 0 else 0.0
        sector_breakdown.append({
            "sector": sec,
            "positions": cnt,
            "invested_eur": s_eur,
            "invested_inr": s_inr,
            "pct_of_budget": pct,
            "cap_pct": max_sector_pct,
            "cap_eur": max_sec_eur,
            "cap_inr": max_sec_inr,
            "over_cap": pct > max_sector_pct + 0.01,
        })

    cash_eur = round(budget_eur - invested_eur_total, 2)
    cash_inr = round(budget_inr - invested_inr_total, 2)
    open_pnl_eur = round(market_value_eur_total - invested_eur_total, 2)
    open_pnl_inr = round(market_value_inr_total - invested_inr_total, 2)
    open_pnl_pct = round((open_pnl_eur / invested_eur_total) * 100.0, 2) if invested_eur_total > 0 else 0.0
    total_equity_eur = round(cash_eur + market_value_eur_total, 2)
    total_equity_inr = round(cash_inr + market_value_inr_total, 2)
    total_return_pct = round(((total_equity_eur - budget_eur) / budget_eur) * 100.0, 2) if budget_eur > 0 else 0.0
    invested_pct = round((invested_eur_total / budget_eur) * 100.0, 1) if budget_eur > 0 else 0.0

    summary = {
        "strategy": "India Dragon Portfolio (NSE + Metals + Crypto)",
        "starting_budget_eur": round(budget_eur, 2),
        "starting_budget_inr": budget_inr,
        "cash_eur": cash_eur,
        "cash_inr": cash_inr,
        "invested_eur": invested_eur_total,
        "invested_inr": invested_inr_total,
        "invested_pct": invested_pct,
        "market_value_eur": market_value_eur_total,
        "market_value_inr": market_value_inr_total,
        "total_equity_eur": total_equity_eur,
        "total_equity_inr": total_equity_inr,
        "open_pnl_eur": open_pnl_eur,
        "open_pnl_inr": open_pnl_inr,
        "open_pnl_pct": open_pnl_pct,
        "total_return_pct": total_return_pct,
        "open_positions": len(positions),
        "max_positions": max_positions,
        "max_position_pct": max_position_pct,
        "max_position_eur": max_pos_eur,
        "max_position_inr": max_pos_inr,
        "max_sector_pct": max_sector_pct,
        "max_sector_eur": max_sec_eur,
        "max_sector_inr": max_sec_inr,
        "sector_penalty_step": sector_penalty_step,
        "distinct_sectors": len(sector_counts),
        "metals_positions": metals_picked,
        "crypto_positions": crypto_picked,
        "min_confluence": min_confluence,
        "eur_inr": eur_inr,
        "usd_inr": macro["usd_inr"],
        "fx_source": macro["fx_source"],
        "evaluated_at": datetime.now(HEL).strftime("%Y-%m-%d %H:%M %Z"),
    }

    return {
        "summary": summary,
        "macro": macro,
        "sector_breakdown": sector_breakdown,
        "positions": positions,
        "skipped": skipped[:25],
        "candidates": candidates[:120],
    }
