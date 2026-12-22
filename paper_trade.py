"""Simulated Dragon Portfolio Paper Trading Engine (display only, no real orders).

Multi-asset, sector-diversified confluence engine reading signals from ALL 13 Stock Desk tabs:
  1. Swing (results.json / data/results_us.json)
  2. Recovery (data/recovery.json)
  3. Most traded (data/screens.json -> US.traded)
  4. Analyst upside (data/analysts.json)
  5. Breakout watch (data/screens.json -> US.breakout)
  6. Dividends (data/dividends.json)
  7. Fundamentals (data/fundamentals.json)
  8. Metals & FX (data/markets.json)          [Metals + Crypto sleeves, macro regime & FX]
  9. World markets (data/world.json)          [global index breadth context]
 10. Global trending (data/trending.json)     [trending ticker confluence + global context]
 11. IPO calendar 2027 (config/ipo_calendar_2027.yaml) [listed IPO confluence; pre-IPO never traded]
 12. Catalyst radar (config/catalyst_radar.yaml)       [upcoming event confluence / caution]
 13. Backtest & Market (results/backtest.json, data/state.json, results.json light/regimes)

Dragon Portfolio Rules (simulated paper account only — never touches live rules.py / portfolio.yml):
  - Starting budget: EUR 100,000
  - Target shape: 12-15 positions (default 14) across >= 6 distinct sectors
  - Sleeves: US Equities + Metals (Gold/Silver/Copper/Platinum/Palladium/Aluminium from markets.json)
    + Crypto (BTC/ETH/SOL/BNB/XRP from markets.json), guaranteeing >= 1 Metals and >= 1 Crypto
  - Hard position cap: <= 5% of budget (EUR 5,000) per position
  - Hard sector cap: <= 25% of budget (EUR 25,000) per sector
  - Diversification-aware iterative re-ranking:
      base_score      = raw_score + 6 * max(0, confluence_count - 1)
      sector_penalty  = -10 * existing_positions_in_sector
      effective_score = base_score + sector_penalty
  - Preserves all risk filters: don't-chase-above (+2%), stop breach check, Fundamentals Avoid veto,
    Swing Bad news veto, dual-class deduplication, and pre-IPO never-traded rule.
"""
from __future__ import annotations

import json
import math
import os
import urllib.parse
from datetime import datetime, date
from typing import Any
import yaml

import copy
from common import ROOT, HEL, TV_CHART, tv_symbol, name as ticker_name
import paper_ledger as PL

STARTING_BUDGET_EUR = 100_000.0
MAX_POSITION_PCT = 5.0
MAX_SECTOR_PCT = 25.0
DEFAULT_TARGET_POSITIONS = 14
SECTOR_PENALTY_PER_POS = 10.0
DEFAULT_CHASE_MAX_PCT = 2.0
DEFAULT_STOP_PCT = 7.5
DEFAULT_TARGET_PCT = 15.0
METALS_STOP_PCT = 8.0
METALS_TARGET_PCT = 16.0
CRYPTO_STOP_PCT = 12.0
CRYPTO_TARGET_PCT = 30.0
SHARE_DECIMALS = 3
DEFAULT_EUR_USD = 1.08

# Dual-class share groups so we never allocate two slots to the same economic issuer
DUAL_CLASS_GROUPS = {
    "GOOG": "ALPHABET", "GOOGL": "ALPHABET",
    "BRK-A": "BERKSHIRE", "BRK-B": "BERKSHIRE", "BRK.A": "BERKSHIRE", "BRK.B": "BERKSHIRE",
    "FOX": "FOXCORP", "FOXA": "FOXCORP",
    "NWS": "NEWSCORP", "NWSA": "NEWSCORP",
    "BF-A": "BROWNFORMAN", "BF-B": "BROWNFORMAN",
    "HEI": "HEICO", "HEI-A": "HEICO",
}

# Canonical sector buckets for hard 25% sector cap & diversification penalty
SECTOR_MAP = {
    "Information Technology": "Technology",
    "Technology": "Technology",
    "Communication Services": "Communication & Media",
    "Communication & Media": "Communication & Media",
    "Health Care": "Healthcare",
    "Healthcare": "Healthcare",
    "Consumer Discretionary": "Consumer",
    "Consumer Staples": "Consumer",
    "Consumer": "Consumer",
    "Financials": "Financials",
    "Energy": "Energy",
    "Industrials": "Industrials",
    "Materials": "Materials & Metals",
    "Materials & Metals": "Materials & Metals",
    "Utilities": "Utilities & Real Estate",
    "Real Estate": "Utilities & Real Estate",
    "Utilities & Real Estate": "Utilities & Real Estate",
    "Crypto": "Crypto",
}

# Genuine Metals rows in data/markets.json -> canonical symbol & TradingView symbol
METALS_SPECS = {
    "gold": {"ticker": "XAU", "name": "Gold (Spot / troy oz)", "tv": "TVC:GOLD", "core": True, "precious": True},
    "silver": {"ticker": "XAG", "name": "Silver (Spot / troy oz)", "tv": "TVC:SILVER", "core": True, "precious": True},
    "copper": {"ticker": "HG", "name": "Copper (Industrial / lb)", "tv": "COMEX:HG1!", "core": True, "precious": False},
    "platinum": {"ticker": "XPT", "name": "Platinum (Spot / troy oz)", "tv": "TVC:PLATINUM", "core": False, "precious": True},
    "palladium": {"ticker": "XPD", "name": "Palladium (Spot / troy oz)", "tv": "TVC:PALLADIUM", "core": False, "precious": True},
    "aluminium": {"ticker": "ALI", "name": "Aluminium (Industrial / mt)", "tv": "COMEX:ALI1!", "core": False, "precious": False},
}

# Major liquid Crypto rows in data/markets.json -> canonical ticker & TradingView symbol
CRYPTO_SPECS = {
    "bitcoin": {"ticker": "BTC-USD", "name": "Bitcoin (BTC)", "tv": "COINBASE:BTCUSD", "base_pts": 26.0},
    "ethereum": {"ticker": "ETH-USD", "name": "Ethereum (ETH)", "tv": "COINBASE:ETHUSD", "base_pts": 20.0},
    "solana": {"ticker": "SOL-USD", "name": "Solana (SOL)", "tv": "COINBASE:SOLUSD", "base_pts": 18.0},
    "binancecoin": {"ticker": "BNB-USD", "name": "BNB (BNB)", "tv": "BINANCE:BNBUSDT", "base_pts": 14.0},
    "ripple": {"ticker": "XRP-USD", "name": "XRP (XRP)", "tv": "COINBASE:XRPUSD", "base_pts": 14.0},
}

ALL_13_TABS = [
    "Swing",
    "Recovery",
    "Most traded",
    "Analyst upside",
    "Breakout watch",
    "Dividends",
    "Fundamentals",
    "Metals & FX",
    "World markets",
    "Global trending",
    "IPO calendar 2027",
    "Catalyst radar",
    "Backtest & Market",
]


def normalize_sector(raw: str | None, asset_class: str = "Equity") -> str:
    """Map raw GICS sector or asset class to a canonical Dragon Portfolio sector bucket."""
    if asset_class == "Metals":
        return "Materials & Metals"
    if asset_class == "Crypto":
        return "Crypto"
    if not raw:
        return "Other"
    s = str(raw).strip()
    if s in SECTOR_MAP:
        return SECTOR_MAP[s]
    low = s.lower()
    if "tech" in low or "semi" in low or "software" in low:
        return "Technology"
    if "health" in low or "pharma" in low or "bio" in low:
        return "Healthcare"
    if "finan" in low or "bank" in low or "insur" in low:
        return "Financials"
    if "ener" in low or "oil" in low or "gas" in low:
        return "Energy"
    if "indus" in low or "aero" in low or "defen" in low:
        return "Industrials"
    if "mater" in low or "metal" in low or "mining" in low:
        return "Materials & Metals"
    if "consum" in low or "retail" in low or "food" in low:
        return "Consumer"
    if "comm" in low or "media" in low or "telecom" in low:
        return "Communication & Media"
    if "util" in low or "real estate" in low or "reit" in low:
        return "Utilities & Real Estate"
    return s


def _load_json(path: str, default: Any = None) -> Any:
    if not path or not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _load_yaml(path: str, default: Any = None) -> Any:
    if not path or not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return yaml.safe_load(f)
    except Exception:
        return default


def _safe_float(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(v)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except Exception:
        return None


def _parquet_last_close(ticker: str, root: str = ROOT) -> tuple[float, str] | None:
    """Latest (close, YYYY-MM-DD) from data/<ticker>.parquet if available."""
    p = os.path.join(root, "data", f"{ticker}.parquet")
    if not os.path.exists(p):
        return None
    try:
        import pandas as pd
        df = pd.read_parquet(p, columns=["Close"])
        s = df["Close"].dropna()
        if s.empty:
            return None
        return round(float(s.iloc[-1]), 2), str(s.index[-1])[:10]
    except Exception:
        return None


def tv_url(ticker: str, market: str | None = None, explicit_tv: str | None = None) -> str:
    """TradingView chart URL matching https://www.tradingview.com/chart/?symbol=EXCHANGE%3ATICKER."""
    sym = explicit_tv if explicit_tv else tv_symbol(ticker, market)
    return TV_CHART + urllib.parse.quote(sym, safe=".")


def load_desk_data(root: str = ROOT) -> dict[str, Any]:
    """Load all 13 tabs' data snapshots from the Stock Desk directory."""
    results = _load_json(os.path.join(root, "results.json")) or _load_json(
        os.path.join(root, "data", "results_us.json"), {}
    )
    return {
        "root": root,
        "results": results or {},
        "recovery": _load_json(os.path.join(root, "data", "recovery.json"), {}) or {},
        "screens": _load_json(os.path.join(root, "data", "screens.json"), {}) or {},
        "analysts": _load_json(os.path.join(root, "data", "analysts.json"), {}) or {},
        "dividends": _load_json(os.path.join(root, "data", "dividends.json"), {}) or {},
        "fundamentals": _load_json(os.path.join(root, "data", "fundamentals.json"), {}) or {},
        "markets": _load_json(os.path.join(root, "data", "markets.json"), {}) or {},
        "world": _load_json(os.path.join(root, "data", "world.json"), {}) or {},
        "trending": _load_json(os.path.join(root, "data", "trending.json"), {}) or {},
        "ipo": _load_yaml(os.path.join(root, "config", "ipo_calendar_2027.yaml"), {}) or {},
        "catalyst": _load_yaml(os.path.join(root, "config", "catalyst_radar.yaml"), {}) or {},
        "backtest": _load_json(os.path.join(root, "results", "backtest.json"), {}) or {},
        "state": _load_json(os.path.join(root, "data", "state.json"), {}) or {},
    }


def _extract_eur_usd(data: dict[str, Any]) -> tuple[float, str]:
    """Resolve EUR/USD rate from results.json ECB FX, else markets.json, else default."""
    fx = (data.get("results") or {}).get("fx") or {}
    eur_usd = _safe_float(fx.get("EUR_USD"))
    if eur_usd and eur_usd > 0:
        return eur_usd, f"ECB {fx.get('ecb_date', '')}".strip()
    usd_eur = _safe_float(fx.get("USD_EUR"))
    if usd_eur and usd_eur > 0:
        return round(1.0 / usd_eur, 4), f"ECB {fx.get('ecb_date', '')}".strip()
    mkt_fx = _safe_float((data.get("markets") or {}).get("eurusd"))
    if mkt_fx and mkt_fx > 0:
        return round(mkt_fx, 4), "Metals & FX"
    return DEFAULT_EUR_USD, "default"


def build_macro_context(data: dict[str, Any]) -> dict[str, Any]:
    """Summarize macro/regime signals across Market, Backtest, Metals & FX, World Markets,
    Global Trending, IPO Calendar 2027, and Catalyst Radar."""
    R = data.get("results") or {}
    light = R.get("light") or {}
    state = data.get("state") or {}
    mkt = data.get("markets") or {}
    wld = data.get("world") or {}
    trd = data.get("trending") or {}
    bt = data.get("backtest") or {}
    ipo = data.get("ipo") or {}
    cat = data.get("catalyst") or {}

    eur_usd, fx_source = _extract_eur_usd(data)
    light_today = light.get("today") or state.get("light") or "UNKNOWN"
    vix = _safe_float(light.get("VIX"))
    spy = _safe_float(light.get("SPY"))
    spy_sma50 = _safe_float(light.get("SPY_sma50"))
    qqq = _safe_float(light.get("QQQ"))
    qqq_sma50 = _safe_float(light.get("QQQ_sma50"))

    metals_rows = (mkt.get("metals") or {}).get("rows") or []
    crypto_rows = (mkt.get("crypto") or {}).get("rows") or []
    gold_row = next((r for r in metals_rows if r.get("id") == "gold"), None)
    btc_row = next((r for r in crypto_rows if r.get("id") == "bitcoin"), None)
    eur_row = next((r for r in (mkt.get("eur") or {}).get("rows") or [] if r.get("id") == "EUR/USD"), None)

    idx_rows = (wld.get("indexes") or {}).get("rows") or []
    wld_pos_1m = sum(1 for r in idx_rows if (_safe_float(r.get("m1")) or 0) > 0)
    wld_total = len(idx_rows)

    trd_rows = trd.get("rows") or []
    us_trending_n = sum(1 for r in trd_rows if r.get("currency") == "USD")

    pipe = ipo.get("pipeline") or {}
    ipo_pipeline_count = sum(len(v) for v in pipe.values() if isinstance(v, list))
    ipo_listed_count = len(ipo.get("listed") or [])

    cat_events = cat.get("events") or []
    cat_us_count = sum(1 for ev in cat_events if ev.get("market") == "US")

    bt_full = ((bt.get("chosen_metrics") or {}).get("full") or {})

    if light_today == "GREEN" and (vix is None or vix < 20):
        regime = "Risk-On"
    elif light_today == "RED" or (vix is not None and vix >= 25):
        regime = "Defensive"
    else:
        regime = "Cautious"

    return {
        "data_date": R.get("data_date") or state.get("date") or "",
        "run_at": R.get("run_at") or "",
        "eur_usd": round(eur_usd, 4),
        "fx_source": fx_source,
        "market_light": light_today,
        "regime": regime,
        "vix": vix,
        "spy": spy,
        "spy_sma50": spy_sma50,
        "qqq": qqq,
        "qqq_sma50": qqq_sma50,
        "gold_price": _safe_float(gold_row.get("price")) if gold_row else None,
        "gold_1m_pct": _safe_float(gold_row.get("m1")) if gold_row else None,
        "btc_price": _safe_float(btc_row.get("price")) if btc_row else None,
        "btc_1m_pct": _safe_float(btc_row.get("m1")) if btc_row else None,
        "metals_count": len(metals_rows),
        "crypto_count": len(crypto_rows),
        "eurusd_1m_pct": _safe_float(eur_row.get("m1")) if eur_row else None,
        "world_positive_1m": wld_pos_1m,
        "world_total": wld_total,
        "global_trending_total": len(trd_rows),
        "global_trending_us": us_trending_n,
        "ipo_pipeline_count": ipo_pipeline_count,
        "ipo_listed_count": ipo_listed_count,
        "catalyst_us_count": cat_us_count,
        "backtest_cagr": _safe_float(bt_full.get("cagr")),
        "backtest_max_dd": _safe_float(bt_full.get("max_dd")),
        "backtest_win_rate": _safe_float(bt_full.get("win_rate")),
        "backtest_passes": bt.get("passes"),
        "tabs_loaded": ALL_13_TABS,
    }


def _ensure_cand(pool: dict[str, dict[str, Any]], ticker: str, asset_class: str = "Equity") -> dict[str, Any]:
    if ticker not in pool:
        pool[ticker] = {
            "ticker": ticker,
            "name": ticker_name(ticker) or ticker,
            "asset_class": asset_class,
            "raw_sector": None,
            "sector": normalize_sector(None, asset_class),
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
    return pool[ticker]


def _add_tab_signal(c: dict[str, Any], tab: str, pts: float, note: str, positive: bool = True) -> None:
    c["raw_score"] = round(c["raw_score"] + pts, 2)
    if positive and tab not in c["tabs"]:
        c["tabs"].append(tab)
    if positive:
        c["signals"].append(f"{tab}: {note} ({pts:+g})")
    else:
        c["warnings"].append(f"{tab}: {note} ({pts:+g})")


def _score_metals_and_crypto(
    pool: dict[str, dict[str, Any]],
    data: dict[str, Any],
    macro: dict[str, Any],
    chase_max_pct: float,
) -> None:
    """Ingest genuine Metals & Crypto candidates from data/markets.json into the confluence pool."""
    mkt = data.get("markets") or {}
    light = macro.get("market_light") or "UNKNOWN"
    vix = macro.get("vix")
    defensive_regime = (light == "RED") or (vix is not None and vix >= 20.0)

    # Metals sleeve from data/markets.json -> metals.rows
    for row in (mkt.get("metals") or {}).get("rows") or []:
        rid = str(row.get("id") or "").lower()
        spec = METALS_SPECS.get(rid)
        px = _safe_float(row.get("price"))
        if not spec or not px or px <= 0:
            continue
        c = _ensure_cand(pool, spec["ticker"], asset_class="Metals")
        c["name"] = spec["name"]
        c["raw_sector"] = "Materials & Metals"
        c["sector"] = "Materials & Metals"
        c["explicit_tv"] = spec["tv"]
        c["entry"] = round(px, 2)
        c["current_price"] = round(px, 2)
        c["price_date"] = row.get("date")
        c["stop"] = round(px * (1.0 - METALS_STOP_PCT / 100.0), 2)
        c["stop_source"] = f"Metals sleeve -{METALS_STOP_PCT:g}%"
        c["target"] = round(px * (1.0 + METALS_TARGET_PCT / 100.0), 2)
        c["target_source"] = f"Metals sleeve +{METALS_TARGET_PCT:g}%"
        c["dont_chase_above"] = round(px * (1.0 + chase_max_pct / 100.0), 2)
        c["chase_source"] = f"Metals +{chase_max_pct:g}%"

        base_pts = 22.0 if spec["core"] else 16.0
        _add_tab_signal(c, "Metals & FX", base_pts, f"Dragon hard-asset sleeve ({row.get('unit', 'spot')})", positive=True)

        d1 = _safe_float(row.get("d1"))
        w1 = _safe_float(row.get("w1"))
        m1 = _safe_float(row.get("m1"))
        y1 = _safe_float(row.get("y1"))
        below_hi = _safe_float(row.get("below_hi"))

        if y1 is not None and y1 > 0:
            _add_tab_signal(c, "Metals & FX", 8.0, f"positive 1y trend ({y1:+.1f}%)", positive=True)
        if w1 is not None and w1 > 0:
            _add_tab_signal(c, "Metals & FX", 6.0, f"positive 1w momentum ({w1:+.2f}%)", positive=True)
        if d1 is not None and d1 > 0:
            _add_tab_signal(c, "Metals & FX", 4.0, f"green session ({d1:+.2f}%)", positive=True)
        if below_hi is not None and below_hi <= 25.0:
            _add_tab_signal(c, "Metals & FX", 6.0, f"relative strength ({below_hi:.1f}% below 52w high)", positive=True)
        elif below_hi is not None and below_hi >= 30.0:
            _add_tab_signal(c, "Metals & FX", 4.0, f"mean-reversion discount ({below_hi:.1f}% below 52w high)", positive=True)
        if m1 is not None and m1 < -15.0:
            _add_tab_signal(c, "Metals & FX", -4.0, f"steep 1m pullback ({m1:+.1f}%)", positive=False)

        # Macro regime confirmation from Backtest & Market tab
        if spec["precious"] and defensive_regime:
            _add_tab_signal(c, "Backtest & Market", 14.0, f"defensive hedge in {light} regime", positive=True)
        elif (not spec["precious"]) and light == "GREEN":
            _add_tab_signal(c, "Backtest & Market", 12.0, "industrial reflation in GREEN regime", positive=True)
        else:
            _add_tab_signal(c, "World markets", 8.0, "global commodity diversification", positive=True)

    # Crypto sleeve from data/markets.json -> crypto.rows (top 5 major liquid coins)
    for row in (mkt.get("crypto") or {}).get("rows") or []:
        rid = str(row.get("id") or "").lower()
        spec = CRYPTO_SPECS.get(rid)
        px = _safe_float(row.get("price"))
        if not spec or not px or px <= 0:
            continue
        c = _ensure_cand(pool, spec["ticker"], asset_class="Crypto")
        c["name"] = spec["name"]
        c["raw_sector"] = "Crypto"
        c["sector"] = "Crypto"
        c["explicit_tv"] = spec["tv"]
        px_round = round(px, 4) if px < 5.0 else round(px, 2)
        c["entry"] = px_round
        c["current_price"] = px_round
        c["price_date"] = row.get("date")
        c["stop"] = round(px_round * (1.0 - CRYPTO_STOP_PCT / 100.0), 4 if px < 5.0 else 2)
        c["stop_source"] = f"Crypto sleeve -{CRYPTO_STOP_PCT:g}%"
        c["target"] = round(px_round * (1.0 + CRYPTO_TARGET_PCT / 100.0), 4 if px < 5.0 else 2)
        c["target_source"] = f"Crypto sleeve +{CRYPTO_TARGET_PCT:g}%"
        c["dont_chase_above"] = round(px_round * (1.0 + chase_max_pct / 100.0), 4 if px < 5.0 else 2)
        c["chase_source"] = f"Crypto +{chase_max_pct:g}%"

        _add_tab_signal(c, "Metals & FX", spec["base_pts"], "Dragon convex digital-asset sleeve", positive=True)

        d1 = _safe_float(row.get("d1"))
        w1 = _safe_float(row.get("w1"))
        m1 = _safe_float(row.get("m1"))
        y1 = _safe_float(row.get("y1"))

        if d1 is not None and d1 > 0:
            _add_tab_signal(c, "Metals & FX", 6.0, f"positive 24h momentum ({d1:+.2f}%)", positive=True)
        if w1 is not None and w1 > 0:
            _add_tab_signal(c, "Metals & FX", 6.0, f"positive 1w momentum ({w1:+.1f}%)", positive=True)
        if y1 is not None and y1 > 0:
            _add_tab_signal(c, "Metals & FX", 8.0, f"positive 1y trend ({y1:+.1f}%)", positive=True)
        if m1 is not None and m1 <= -20.0 and d1 is not None and d1 > 0:
            _add_tab_signal(c, "Metals & FX", 5.0, f"pullback bounce ({m1:+.1f}% 1m, {d1:+.2f}% 1d)", positive=True)

        # Global macro / non-correlated sleeve confirmation
        _add_tab_signal(c, "World markets", 8.0, "non-equity global liquidity sleeve", positive=True)


def score_candidates(
    data: dict[str, Any],
    chase_max_pct: float = DEFAULT_CHASE_MAX_PCT,
    use_parquet_prices: bool = True,
) -> list[dict[str, Any]]:
    """Aggregate and score all US equities + Metals + Crypto candidates across all 13 Stock Desk tabs."""
    root = data.get("root") or ROOT
    macro = build_macro_context(data)
    R = data.get("results") or {}
    RCV = data.get("recovery") or {}
    SCR = (data.get("screens") or {}).get("US") or {}
    AN = (data.get("analysts") or {}).get("items") or {}
    DIV = (data.get("dividends") or {}).get("items") or {}
    FUN = (data.get("fundamentals") or {}).get("items") or {}
    TRD = (data.get("trending") or {}).get("rows") or []
    IPO = data.get("ipo") or {}
    CAT = data.get("catalyst") or {}

    data_date_str = R.get("data_date") or (data.get("state") or {}).get("date") or ""
    try:
        ref_date = date.fromisoformat(data_date_str[:10]) if data_date_str else date.today()
    except Exception:
        ref_date = date.today()

    pool: dict[str, dict[str, Any]] = {}

    # 1. Swing tab (results.json -> setups)
    for s in R.get("setups") or []:
        t = s.get("ticker")
        if not t:
            continue
        c = _ensure_cand(pool, t, asset_class="Equity")
        if s.get("sector"):
            c["raw_sector"] = s["sector"]
        entry = _safe_float(s.get("entry"))
        stop = _safe_float(s.get("stop"))
        fp = _safe_float(s.get("first_profit"))
        if entry and entry > 0:
            c["entry"] = round(entry, 2)
            c["current_price"] = round(entry, 2)
            c["price_date"] = data_date_str or None
        if stop and stop > 0:
            c["stop"] = round(stop, 2)
            c["stop_source"] = "Swing desk stop"
        if fp and fp > 0:
            c["target"] = round(fp, 2)
            c["target_source"] = "Swing +15% target"
        chase = _safe_float(s.get("chase_max")) or (round(entry * (1 + chase_max_pct / 100.0), 2) if entry else None)
        if chase:
            c["dont_chase_above"] = round(chase, 2)
            c["chase_source"] = f"Swing +{chase_max_pct:g}%"

        status = str(s.get("status") or "")
        c["swing_status"] = status
        flag = str(s.get("flag") or "")
        rule = s.get("rule") or ""
        news_tag = str(s.get("news_tag") or "").lower()

        if "bad news" in status.lower() or news_tag == "bad":
            _add_tab_signal(c, "Swing", -40, f"bad news blocked ({status})", positive=False)
            c["hard_reject"].append("Bad news block on Swing tab")
        elif flag == "STRONG" or ("OK" in status and "STRONG" in status):
            _add_tab_signal(c, "Swing", 35, f"STRONG Rule {rule}", positive=True)
        elif status.startswith("OK") or "PENDING" in status:
            _add_tab_signal(c, "Swing", 28, f"Rule {rule} ({status})", positive=True)
        else:
            _add_tab_signal(c, "Swing", 18, f"Rule {rule} setup (RED/filter: {status})", positive=True)

        rw = s.get("repeat_worked") or 0
        rt = s.get("repeat_total") or 0
        if rt >= 2 and rw >= 2 and (rw / rt) >= 0.6:
            _add_tab_signal(c, "Swing", 6, f"repeats {rw}/{rt} worked", positive=True)
        fpct = _safe_float(s.get("factor_pct"))
        if fpct is not None and fpct >= 80:
            _add_tab_signal(c, "Swing", 4, f"factor top {100 - fpct:.0f}%", positive=True)

    # 2. Recovery tab (data/recovery.json)
    for bucket, pts, lbl in (("full", 25, "passes all 7 recovery checks"), ("near", 12, "near-miss recovery setup")):
        for r in RCV.get(bucket) or []:
            t = r.get("ticker")
            if not t:
                continue
            c = _ensure_cand(pool, t, asset_class="Equity")
            if r.get("name"):
                c["name"] = r["name"]
            if r.get("sector") and not c["raw_sector"]:
                c["raw_sector"] = r["sector"]
            px = _safe_float(r.get("close") or r.get("price"))
            if px and px > 0 and c["entry"] is None:
                c["entry"] = round(px, 2)
                c["current_price"] = round(px, 2)
            _add_tab_signal(c, "Recovery", pts, lbl, positive=True)

    # 3. Most traded tab (data/screens.json -> US.traded)
    traded_rows = SCR.get("traded") or []
    for idx, r in enumerate(traded_rows[:30]):
        t = r.get("ticker")
        if not t:
            continue
        c = _ensure_cand(pool, t, asset_class="Equity")
        if r.get("name"):
            c["name"] = r["name"]
        if r.get("sector") and not c["raw_sector"]:
            c["raw_sector"] = r["sector"]
        px = _safe_float(r.get("close"))
        if px and px > 0:
            if c["entry"] is None:
                c["entry"] = round(px, 2)
            c["current_price"] = round(px, 2)
        pts = 12 if idx < 10 else 10
        _add_tab_signal(c, "Most traded", pts, f"top #{idx + 1} US liquidity", positive=True)

    traded_price_map = {
        r["ticker"]: (_safe_float(r.get("close")), r.get("name"), r.get("sector"))
        for r in traded_rows
        if r.get("ticker")
    }

    # 4. Breakout watch tab (data/screens.json -> US.breakout)
    for r in SCR.get("breakout") or []:
        t = r.get("ticker")
        if not t:
            continue
        c = _ensure_cand(pool, t, asset_class="Equity")
        if r.get("name"):
            c["name"] = r["name"]
        if r.get("sector") and not c["raw_sector"]:
            c["raw_sector"] = r["sector"]
        px = _safe_float(r.get("close"))
        if px and px > 0:
            if c["entry"] is None:
                c["entry"] = round(px, 2)
            c["current_price"] = round(px, 2)
        rhi = _safe_float(r.get("range_hi"))
        if rhi and rhi > 0 and c["dont_chase_above"] is None:
            c["dont_chase_above"] = round(rhi * (1 + chase_max_pct / 100.0), 2)
            c["chase_source"] = f"Breakout range high +{chase_max_pct:g}%"
        below = _safe_float(r.get("below_hi_pct"))
        volr = _safe_float(r.get("vol_ratio"))
        pts = 20 if (below is not None and below <= 5.0 and volr is not None and volr >= 1.2) else 16
        _add_tab_signal(
            c,
            "Breakout watch",
            pts,
            f"{r.get('years', '?')}y base, {below if below is not None else '?'}% below high",
            positive=True,
        )

    # 5. Analyst upside tab (data/analysts.json)
    for t, a in AN.items():
        if a.get("currency") != "USD":
            continue
        n_an = a.get("n") or 0
        mean = _safe_float(a.get("mean"))
        upside = _safe_float(a.get("upside_pct"))
        target = _safe_float(a.get("target"))
        px = _safe_float(a.get("close"))
        if mean is None or upside is None or n_an < 5:
            continue

        qualifies = (mean <= 2.2 and upside >= 10.0)
        if qualifies or t in pool:
            c = _ensure_cand(pool, t, asset_class="Equity")
            c["analyst_upside"] = round(upside, 1)
            c["analyst_mean"] = round(mean, 2)
            c["analyst_target"] = round(target, 2) if target else None
            if px and px > 0:
                if c["entry"] is None:
                    c["entry"] = round(px, 2)
                if c["current_price"] is None:
                    c["current_price"] = round(px, 2)
            if mean <= 1.7 and upside >= 20.0:
                _add_tab_signal(c, "Analyst upside", 18, f"Strong Buy ({mean:.2f}, {n_an} analysts, +{upside:.1f}% upside)", positive=True)
            elif mean <= 2.2 and upside >= 15.0:
                _add_tab_signal(c, "Analyst upside", 14, f"Buy ({mean:.2f}, {n_an} analysts, +{upside:.1f}% upside)", positive=True)
            elif mean <= 2.2 and upside >= 10.0:
                _add_tab_signal(c, "Analyst upside", 9, f"Buy ({mean:.2f}, {n_an} analysts, +{upside:.1f}% upside)", positive=True)
            elif mean >= 3.5 or upside < -5.0:
                _add_tab_signal(c, "Analyst upside", -10, f"Weak consensus ({mean:.2f}, {upside:+.1f}%)", positive=False)

    # 6. Dividends tab (data/dividends.json)
    for t, d in DIV.items():
        if not isinstance(d, dict) or d.get("currency") != "USD":
            continue
        yld = _safe_float(d.get("yield"))
        payout = _safe_float(d.get("payout"))
        cut2y = bool(d.get("cut2y"))
        traps = d.get("trap") or []
        years = d.get("years") or 0
        sh_yld = _safe_float(d.get("shareholder_yield")) or 0.0
        px = _safe_float(d.get("price"))

        red_flag = (payout is not None and payout > 100.0) or cut2y or bool(traps)
        quality = (yld is not None and yld >= 1.5 and (payout is None or payout <= 85.0) and not red_flag)

        if quality or (t in pool and red_flag):
            c = _ensure_cand(pool, t, asset_class="Equity")
            c["div_yield"] = round(yld, 2) if yld is not None else None
            if px and px > 0:
                if c["entry"] is None:
                    c["entry"] = round(px, 2)
                if c["current_price"] is None:
                    c["current_price"] = round(px, 2)
            if red_flag:
                why = []
                if payout is not None and payout > 100:
                    why.append(f"payout {payout:.0f}%")
                if cut2y:
                    why.append("dividend cut")
                if traps:
                    why.append("trap flag")
                _add_tab_signal(c, "Dividends", -12, ", ".join(why), positive=False)
            elif quality:
                pts = 13 if (years >= 10 or sh_yld >= 3.0) else 10
                _add_tab_signal(
                    c,
                    "Dividends",
                    pts,
                    f"yield {yld:.2f}%, payout {f'{payout:.0f}%' if payout is not None else 'n/a'}",
                    positive=True,
                )

    # 7. Fundamentals tab (data/fundamentals.json)
    for t, f in FUN.items():
        if not isinstance(f, dict) or f.get("market") != "US":
            continue
        sc = f.get("sc") or {}
        verdict = sc.get("verdict")
        sc_score = _safe_float(sc.get("score"))
        if verdict not in ("Strong", "Good", "Watchlist", "Avoid"):
            continue
        if verdict in ("Strong", "Good") or t in pool:
            c = _ensure_cand(pool, t, asset_class="Equity")
            if f.get("name"):
                c["name"] = f["name"]
            if f.get("sector") and not c["raw_sector"]:
                c["raw_sector"] = f["sector"]
            c["fund_verdict"] = verdict
            c["fund_score"] = round(sc_score, 1) if sc_score is not None else None
            if verdict == "Strong":
                _add_tab_signal(c, "Fundamentals", 22, f"Strong scorecard ({sc_score:.0f}/100)" if sc_score is not None else "Strong scorecard", positive=True)
            elif verdict == "Good":
                _add_tab_signal(c, "Fundamentals", 15, f"Good scorecard ({sc_score:.0f}/100)" if sc_score is not None else "Good scorecard", positive=True)
            elif verdict == "Watchlist":
                _add_tab_signal(c, "Fundamentals", 4, f"Watchlist ({sc_score:.0f}/100)" if sc_score is not None else "Watchlist", positive=True)
            elif verdict == "Avoid":
                _add_tab_signal(c, "Fundamentals", -25, f"Avoid ({sc_score:.0f}/100)" if sc_score is not None else "Avoid", positive=False)
                c["hard_reject"].append("Fundamentals scorecard verdict is Avoid")

    # 8. Metals & Crypto sleeves from data/markets.json
    _score_metals_and_crypto(pool, data, macro, chase_max_pct)

    # 10. Global trending tab (data/trending.json -> US/USD rows)
    for r in TRD:
        if r.get("currency") != "USD":
            continue
        t = r.get("ticker")
        if not t:
            continue
        c = _ensure_cand(pool, t, asset_class="Equity")
        if r.get("name"):
            c["name"] = r["name"]
        if r.get("sector") and not c["raw_sector"]:
            c["raw_sector"] = r["sector"]
        px = _safe_float(r.get("close"))
        if px and px > 0:
            if c["entry"] is None:
                c["entry"] = round(px, 2)
            c["current_price"] = round(px, 2)
        m1 = _safe_float(r.get("m1"))
        _add_tab_signal(c, "Global trending", 14, f"trending score {r.get('score', '?')}, 1m {m1:+.1f}%" if m1 is not None else "global trending leader", positive=True)

    # 11. IPO calendar 2027 tab (listed recent US IPOs only; pre-IPO pipeline never buyable)
    for r in IPO.get("listed") or []:
        t = r.get("px")
        if not t or "/" in str(t) or str(t).endswith(".NS"):
            continue
        c = _ensure_cand(pool, str(t), asset_class="Equity")
        if r.get("company"):
            c["name"] = r["company"]
        issue = _safe_float(r.get("issue_num"))
        vs = str(r.get("vs_issue") or "")
        pts = 6 if vs.startswith("+") else 3
        issue_note = f", issue USD {issue:g}" if issue else ""
        _add_tab_signal(c, "IPO calendar 2027", pts, f"listed IPO ({vs or 'tracked'}){issue_note}", positive=True)

    # 12. Catalyst radar tab (US ticker events)
    for ev in CAT.get("events") or []:
        if ev.get("market") != "US":
            continue
        t = ev.get("ticker")
        if not t or t in ("SPY", "QQQ"):
            continue
        c = _ensure_cand(pool, t, asset_class="Equity")
        at = str(ev.get("at") or "")
        ev_date_str = at[:10]
        imminent = False
        try:
            d_ev = date.fromisoformat(ev_date_str)
            imminent = 0 <= (d_ev - ref_date).days <= 3
        except Exception:
            pass
        sess = ev.get("session") or "event"
        note = f"{sess} on {ev_date_str}" + (" (imminent event risk)" if imminent else "")
        _add_tab_signal(c, "Catalyst radar", 6, note, positive=True)
        if imminent:
            c["warnings"].append(f"Catalyst radar: imminent event {ev_date_str}")

    # Finalize prices, normalized sectors, stops, targets, chase caps, and base confluence score
    candidates: list[dict[str, Any]] = []
    for t, c in pool.items():
        if c["asset_class"] == "Equity":
            if t in traded_price_map:
                tpx, tname, tsec = traded_price_map[t]
                if c["name"] == t and tname:
                    c["name"] = tname
                if not c["raw_sector"] and tsec:
                    c["raw_sector"] = tsec
                if c["entry"] is None and tpx:
                    c["entry"] = round(tpx, 2)
                if c["current_price"] is None and tpx:
                    c["current_price"] = round(tpx, 2)

            if use_parquet_prices:
                lc = _parquet_last_close(t, root)
                if lc:
                    px_val, px_dt = lc
                    if c["entry"] is None:
                        c["entry"] = px_val
                    if c["current_price"] is None or (px_dt and (not data_date_str or px_dt >= data_date_str)):
                        c["current_price"] = px_val
                        c["price_date"] = px_dt

        c["sector"] = normalize_sector(c["raw_sector"], c["asset_class"])

        entry = c["entry"]
        cur = c["current_price"] or entry
        if not entry or entry <= 0 or not cur or cur <= 0:
            continue
        if c["asset_class"] == "Equity":
            c["entry"] = round(entry, 2)
            c["current_price"] = round(cur, 2)

        if c["stop"] is None:
            c["stop"] = round(entry * (1.0 - DEFAULT_STOP_PCT / 100.0), 2)
            c["stop_source"] = f"Desk baseline -{DEFAULT_STOP_PCT:g}%"
        if c["target"] is None:
            an_t = c.get("analyst_target")
            if an_t and entry * 1.10 <= an_t <= entry * 1.35:
                c["target"] = round(an_t, 2)
                c["target_source"] = "Analyst mean target"
            else:
                c["target"] = round(entry * (1.0 + DEFAULT_TARGET_PCT / 100.0), 2)
                c["target_source"] = f"Desk baseline +{DEFAULT_TARGET_PCT:g}%"
        if c["dont_chase_above"] is None:
            c["dont_chase_above"] = round(entry * (1.0 + chase_max_pct / 100.0), 2)
            c["chase_source"] = f"Entry +{chase_max_pct:g}%"

        n_tabs = len(c["tabs"])
        c["confluence_count"] = n_tabs
        confluence_bonus = round(6.0 * max(0, n_tabs - 1), 2)
        c["confluence_bonus"] = confluence_bonus
        c["score"] = round(c["raw_score"] + confluence_bonus, 2)
        c["tv_url"] = tv_url(t, "US", explicit_tv=c.get("explicit_tv"))

        reject_reasons = list(c["hard_reject"])
        if cur > c["dont_chase_above"]:
            reject_reasons.append(f"Current USD {cur:.2f} exceeds don't-chase-above USD {c['dont_chase_above']:.2f}")
        if cur <= c["stop"]:
            reject_reasons.append(f"Current USD {cur:.2f} at/below stop USD {c['stop']:.2f}")
        if n_tabs < 1 or c["score"] <= 0:
            reject_reasons.append("No positive multi-tab confluence score")

        c["eligible"] = len(reject_reasons) == 0
        c["reject_reasons"] = reject_reasons
        candidates.append(c)

    candidates.sort(key=lambda x: (-x["score"], -x["confluence_count"], x["ticker"]))
    for idx, c in enumerate(candidates, 1):
        c["raw_rank"] = idx
    return candidates


def default_ledger_path(root: str = ROOT) -> str:
    return os.path.join(root, PL.US_LEDGER_REL)


def load_ledger(path: str | None = None) -> dict[str, Any] | None:
    return PL.load_ledger(path or default_ledger_path(), expected_market="US")


def save_ledger(ledger: dict[str, Any], path: str | None = None) -> None:
    PL.save_ledger(ledger, path or default_ledger_path())


def _lookup_us_live_price(
    ticker: str,
    asset_class: str,
    data: dict[str, Any],
    cand_by_ticker: dict[str, dict[str, Any]],
    use_parquet_prices: bool = True,
) -> tuple[float | None, str]:
    """Resolve latest USD price for an open US position even if it dropped out of top candidates."""
    c = cand_by_ticker.get(ticker)
    if c and _safe_float(c.get("current_price")) and float(c["current_price"]) > 0:
        return round(float(c["current_price"]), 4), "candidates"

    markets = data.get("markets") or {}
    if asset_class == "Metals":
        rows = (markets.get("metals") or {}).get("rows") or []
        by_id = {str(r.get("id") or "").lower(): r for r in rows}
        for mid, spec in METALS_SPECS.items():
            if spec["ticker"] == ticker:
                r = by_id.get(mid)
                px = _safe_float((r or {}).get("price"))
                if px and px > 0:
                    return round(px, 4), "markets.metals"
    elif asset_class == "Crypto":
        rows = (markets.get("crypto") or {}).get("rows") or []
        by_id = {str(r.get("id") or "").lower(): r for r in rows}
        for cid, spec in CRYPTO_SPECS.items():
            if spec["ticker"] == ticker:
                r = by_id.get(cid)
                px = _safe_float((r or {}).get("price"))
                if px and px > 0:
                    return round(px, 4), "markets.crypto"

    root = data.get("root") or ROOT
    if use_parquet_prices and asset_class == "Equity":
        pq = _parquet_last_close(ticker, root)
        if pq and pq[0] > 0:
            return round(float(pq[0]), 4), "parquet"

    # Desk JSON fallbacks
    R = data.get("results") or {}
    for row in R.get("setups") or []:
        if str(row.get("ticker") or "").upper() == ticker:
            px = _safe_float(row.get("close") or row.get("price") or row.get("entry"))
            if px and px > 0:
                return round(px, 4), "results.setups"
    for grp_key in ("holdings", "long_term"):
        h = (R.get(grp_key) or {}).get(ticker)
        if isinstance(h, dict):
            px = _safe_float(h.get("close") or h.get("price") or h.get("last"))
            if px and px > 0:
                return round(px, 4), f"results.{grp_key}"

    scr_us = (data.get("screens") or {}).get("US") or {}
    for bucket in ("traded", "most_traded", "breakout", "upside"):
        for row in scr_us.get(bucket) or []:
            if str(row.get("ticker") or "").upper() == ticker:
                px = _safe_float(row.get("close") or row.get("price"))
                if px and px > 0:
                    return round(px, 4), f"screens.{bucket}"

    an_map = (data.get("analysts") or {}).get("items") or (data.get("analysts") or {})
    an = an_map.get(ticker) if isinstance(an_map, dict) else None
    if isinstance(an, dict):
        px = _safe_float(an.get("close") or an.get("price"))
        if px and px > 0:
            return round(px, 4), "analysts"

    dv_map = (data.get("dividends") or {}).get("items") or (data.get("dividends") or {})
    dv = dv_map.get(ticker) if isinstance(dv_map, dict) else None
    if isinstance(dv, dict):
        px = _safe_float(dv.get("price") or dv.get("close"))
        if px and px > 0:
            return round(px, 4), "dividends"

    rec = data.get("recovery") or {}
    for bucket in ("full", "near", "rows"):
        for row in rec.get(bucket) or []:
            if str(row.get("ticker") or "").upper() == ticker:
                px = _safe_float(row.get("close") or row.get("price"))
                if px and px > 0:
                    return round(px, 4), "recovery"

    return None, "missing"


def _lookup_us_prev_close(
    ticker: str,
    asset_class: str,
    current_price: float,
    data: dict[str, Any],
    run_date: str | None = None,
    use_parquet_prices: bool = True,
) -> float | None:
    """Resolve previous trading day's USD close for an open US position."""
    markets = data.get("markets") or {}
    if asset_class == "Metals":
        rows = (markets.get("metals") or {}).get("rows") or []
        by_id = {str(r.get("id") or "").lower(): r for r in rows}
        for mid, spec in METALS_SPECS.items():
            if spec["ticker"] == ticker:
                r = by_id.get(mid) or {}
                pc = _safe_float(r.get("prev_close") or r.get("previous_close"))
                if pc and pc > 0:
                    return pc
                d1 = _safe_float(r.get("d1"))
                if d1 is not None and (1.0 + d1 / 100.0) > 0 and current_price > 0:
                    return current_price / (1.0 + d1 / 100.0)
    elif asset_class == "Crypto":
        rows = (markets.get("crypto") or {}).get("rows") or []
        by_id = {str(r.get("id") or "").lower(): r for r in rows}
        for cid, spec in CRYPTO_SPECS.items():
            if spec["ticker"] == ticker:
                r = by_id.get(cid) or {}
                pc = _safe_float(r.get("prev_close") or r.get("previous_close"))
                if pc and pc > 0:
                    return pc
                d1 = _safe_float(r.get("d1"))
                if d1 is not None and (1.0 + d1 / 100.0) > 0 and current_price > 0:
                    return current_price / (1.0 + d1 / 100.0)

    root = data.get("root") or ROOT
    if use_parquet_prices and asset_class == "Equity":
        pq_path = os.path.join(root, "data", f"{ticker}.parquet")
        pc = PL.parquet_prev_close(pq_path, current_price=current_price, as_of_date=run_date)
        if pc and pc > 0:
            return pc

    def _row_prev(row: dict[str, Any]) -> float | None:
        pc = _safe_float(row.get("prev_close") or row.get("previous_close"))
        if pc and pc > 0:
            return pc
        pct = _safe_float(row.get("d1") if row.get("d1") is not None else (row.get("chg_pct") if row.get("chg_pct") is not None else row.get("day_chg_pct")))
        if pct is not None and (1.0 + pct / 100.0) > 0 and current_price > 0:
            return current_price / (1.0 + pct / 100.0)
        return None

    R = data.get("results") or {}
    for row in R.get("setups") or []:
        if str(row.get("ticker") or "").upper() == ticker:
            pc = _row_prev(row)
            if pc:
                return pc
    for grp_key in ("holdings", "long_term"):
        h = (R.get(grp_key) or {}).get(ticker)
        if isinstance(h, dict):
            pc = _row_prev(h)
            if pc:
                return pc

    scr_us = (data.get("screens") or {}).get("US") or {}
    for bucket in ("traded", "most_traded", "breakout", "upside"):
        for row in scr_us.get(bucket) or []:
            if str(row.get("ticker") or "").upper() == ticker:
                pc = _row_prev(row)
                if pc:
                    return pc

    rec = data.get("recovery") or {}
    for bucket in ("full", "near", "rows"):
        for row in rec.get(bucket) or []:
            if str(row.get("ticker") or "").upper() == ticker:
                pc = _row_prev(row)
                if pc:
                    return pc

    for row in (data.get("trending") or {}).get("rows") or []:
        if str(row.get("ticker") or "").upper() == ticker:
            pc = _row_prev(row)
            if pc:
                return pc

    return None


def _us_disqualifying_reason(
    ticker: str,
    data: dict[str, Any],
    cand_by_ticker: dict[str, dict[str, Any]],
) -> str | None:
    """Return a disqualifying exit reason if Fundamentals Avoid or Bad news triggers."""
    c = cand_by_ticker.get(ticker)
    if c:
        for r in c.get("reject_reasons") or []:
            low = str(r).lower()
            if "bad news" in low or "fundamentals avoid" in low:
                return str(r)

    fun_map = (data.get("fundamentals") or {}).get("items") or (data.get("fundamentals") or {})
    fun = fun_map.get(ticker) if isinstance(fun_map, dict) else None
    if isinstance(fun, dict):
        verdict = str(((fun.get("sc") or {}).get("verdict")) or "").strip()
        if verdict.lower() == "avoid":
            return "Fundamentals Avoid"

    for row in (data.get("results") or {}).get("setups") or []:
        if str(row.get("ticker") or "").upper() == ticker:
            status = str(row.get("status") or "")
            if "bad news" in status.lower() or str(row.get("news_tag") or "").lower() == "bad":
                return f"Bad news ({status or 'blocked'})"
    return None


def _fmt_usd_plain(v: float) -> str:
    return f"${v:,.4f}" if abs(v) < 5.0 else f"${v:,.2f}"


def run_paper_strategy(
    data: dict[str, Any],
    budget_eur: float = STARTING_BUDGET_EUR,
    max_position_pct: float = MAX_POSITION_PCT,
    max_sector_pct: float = MAX_SECTOR_PCT,
    max_positions: int = DEFAULT_TARGET_POSITIONS,
    min_confluence: int = 2,
    sector_penalty_step: float = SECTOR_PENALTY_PER_POS,
    chase_max_pct: float = DEFAULT_CHASE_MAX_PCT,
    use_parquet_prices: bool = True,
    ledger: dict[str, Any] | None = None,
    ledger_path: str | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Execute Dragon Portfolio paper strategy with persistent ledger & mark-to-market P&L.

    When `ledger` or `ledger_path` is provided, existing open positions keep their locked
    entry_date, entry_price, entry_fx, shares, cost_eur, stop, and target across runs;
    each run marks open positions to live prices/FX, evaluates deterministic exits
    (stop-loss, target hit, Fundamentals Avoid / Bad news), records closed trades and
    Realized P&L, and deploys available cash into new top-ranked qualifying candidates.
    When neither is provided, runs from a fresh in-memory ledger (backward-compatible).
    """
    macro = build_macro_context(data)
    eur_usd = macro["eur_usd"]
    run_date = PL.normalize_date(as_of_date or macro.get("data_date"))
    candidates = score_candidates(data, chase_max_pct=chase_max_pct, use_parquet_prices=use_parquet_prices)
    cand_by_ticker = {c["ticker"]: c for c in candidates}

    persisted_mode = (ledger is not None) or (ledger_path is not None)
    state: dict[str, Any] | None = None
    if ledger is not None:
        state = copy.deepcopy(ledger)
    elif ledger_path is not None:
        state = PL.load_ledger(ledger_path, expected_market="US")

    if state is None:
        state = PL.new_ledger(
            market="US",
            currency="USD",
            starting_budget_eur=budget_eur,
            inception_date=run_date,
            inception_fx=eur_usd,
        )

    starting_budget = float(state.get("starting_budget_eur") or budget_eur)
    cash_eur = round(float(state.get("cash_eur", starting_budget)), 2)
    realized_pnl_eur = round(float(state.get("realized_pnl_eur", 0.0)), 2)
    realized_pnl_usd = round(float(state.get("realized_pnl_native", 0.0)), 2)
    closed_trades: list[dict[str, Any]] = list(state.get("closed_trades") or [])

    max_pos_eur = round(starting_budget * (max_position_pct / 100.0), 2)
    max_sector_eur = round(starting_budget * (max_sector_pct / 100.0), 2)

    # ---------------- Step 1: Mark-to-Market & Exit Evaluation on Open Positions ----------------
    positions: list[dict[str, Any]] = []
    next_open_ledger: list[dict[str, Any]] = []
    seen_groups: set[str] = set()
    held_tickers: set[str] = set()
    exited_this_run: set[str] = set()
    sector_counts: dict[str, int] = {}
    sector_invested: dict[str, float] = {}
    invested_eur_total = 0.0
    market_value_eur_total = 0.0
    open_pnl_usd_total = 0.0
    metals_picked = 0
    crypto_picked = 0

    for lp in list(state.get("open_positions") or []):
        tk = str(lp["ticker"]).upper()
        asset_class = str(lp.get("asset_class") or "Equity")
        sec = str(lp.get("sector") or normalize_sector(None, asset_class))
        entry_date = PL.normalize_date(lp.get("entry_date"), fallback=run_date)
        entry_usd = float(lp["entry_price"])
        entry_fx = float(lp.get("entry_fx") or eur_usd)
        shares = float(lp["shares"])
        cost_usd = round(float(lp.get("cost_native", round(shares * entry_usd, 2))), 2)
        cost_eur = round(float(lp.get("cost_eur", round(cost_usd / entry_fx, 2))), 2)
        stop = float(lp["stop"])
        target = float(lp["target"])
        held_days = PL.days_held(entry_date, run_date)

        live_px, px_src = _lookup_us_live_price(tk, asset_class, data, cand_by_ticker, use_parquet_prices=use_parquet_prices)
        stale_warning = None
        if live_px is None or live_px <= 0:
            live_px = float(lp.get("last_price") or entry_usd)
            stale_warning = "Price fallback (using last known close)"

        # Check deterministic exit triggers
        exit_reason: str | None = None
        if stop > 0 and live_px <= stop:
            exit_reason = f"Stop-loss hit ({_fmt_usd_plain(live_px)} <= {_fmt_usd_plain(stop)})"
        elif target > 0 and live_px >= target:
            exit_reason = f"Target hit ({_fmt_usd_plain(live_px)} >= {_fmt_usd_plain(target)})"
        else:
            disq = _us_disqualifying_reason(tk, data, cand_by_ticker)
            if disq:
                exit_reason = f"Rule exit: {disq}"

        if exit_reason:
            proceeds_usd = round(shares * live_px, 2)
            proceeds_eur = round(proceeds_usd / eur_usd, 2)
            r_pnl_eur = round(proceeds_eur - cost_eur, 2)
            r_pnl_usd = round(proceeds_usd - cost_usd, 2)
            r_pnl_pct = round(((live_px - entry_usd) / entry_usd) * 100.0, 2) if entry_usd > 0 else 0.0
            cash_eur = round(cash_eur + proceeds_eur, 2)
            realized_pnl_eur = round(realized_pnl_eur + r_pnl_eur, 2)
            realized_pnl_usd = round(realized_pnl_usd + r_pnl_usd, 2)
            closed_trades.append({
                "ticker": tk,
                "name": lp.get("name") or ticker_name(tk) or tk,
                "sector": sec,
                "asset_class": asset_class,
                "tv_url": lp.get("tv_url") or tv_url(tk),
                "entry_date": entry_date,
                "exit_date": run_date,
                "days_held": held_days,
                "entry_price": entry_usd,
                "exit_price": live_px,
                "entry_fx": entry_fx,
                "exit_fx": eur_usd,
                "shares": shares,
                "cost_eur": cost_eur,
                "cost_usd": cost_usd,
                "proceeds_eur": proceeds_eur,
                "proceeds_usd": proceeds_usd,
                "realized_pnl_eur": r_pnl_eur,
                "realized_pnl_usd": r_pnl_usd,
                "realized_pnl_pct": r_pnl_pct,
                "exit_reason": exit_reason,
            })
            exited_this_run.add(tk)
            continue

        # Keep position open & mark to market
        value_usd = round(shares * live_px, 2)
        value_eur = round(value_usd / eur_usd, 2)
        pnl_usd = round(value_usd - cost_usd, 2)
        pnl_eur = round(value_eur - cost_eur, 2)
        pnl_pct = round(((live_px - entry_usd) / entry_usd) * 100.0, 2) if entry_usd > 0 else 0.0
        to_stop_pct = round(((stop - live_px) / live_px) * 100.0, 1) if live_px > 0 else 0.0
        to_target_pct = round(((target - live_px) / live_px) * 100.0, 1) if live_px > 0 else 0.0

        c_live = cand_by_ticker.get(tk)
        base_score = float(c_live["score"]) if c_live else float(lp.get("entry_score", 0.0))
        pen = round(-sector_penalty_step * sector_counts.get(sec, 0), 2)
        eff = round(base_score + pen, 2)
        tabs = list(c_live["tabs"]) if c_live else list(lp.get("entry_tabs") or [])
        signals = list(c_live["signals"]) if c_live else list(lp.get("entry_signals") or [])
        warnings = list(c_live["warnings"]) if c_live else []
        if stale_warning:
            warnings.append(stale_warning)

        grp = DUAL_CLASS_GROUPS.get(tk, tk)
        seen_groups.add(grp)
        held_tickers.add(tk)
        sector_counts[sec] = sector_counts.get(sec, 0) + 1
        sector_invested[sec] = round(sector_invested.get(sec, 0.0) + cost_eur, 2)
        invested_eur_total = round(invested_eur_total + cost_eur, 2)
        market_value_eur_total = round(market_value_eur_total + value_eur, 2)
        open_pnl_usd_total = round(open_pnl_usd_total + pnl_usd, 2)
        if asset_class == "Metals":
            metals_picked += 1
        elif asset_class == "Crypto":
            crypto_picked += 1

        lp_updated = dict(lp)
        lp_updated["last_price"] = live_px
        next_open_ledger.append(lp_updated)

        prev_close = _lookup_us_prev_close(tk, asset_class, live_px, data, run_date=run_date, use_parquet_prices=use_parquet_prices)
        dm = PL.compute_daily_metrics(live_px, prev_close, shares, eur_usd, native_decimals=2)

        positions.append({
            "rank": len(positions) + 1,
            "raw_rank": c_live.get("raw_rank") if c_live else None,
            "ticker": tk,
            "name": (c_live or {}).get("name") or lp.get("name") or ticker_name(tk) or tk,
            "sector": sec,
            "asset_class": asset_class,
            "tv_url": (c_live or {}).get("tv_url") or lp.get("tv_url") or tv_url(tk),
            "raw_score": (c_live or {}).get("raw_score", base_score),
            "confluence_bonus": (c_live or {}).get("confluence_bonus", 0.0),
            "base_score": base_score,
            "sector_penalty": pen,
            "effective_score": eff,
            "score": eff,
            "confluence_count": (c_live or {}).get("confluence_count", lp.get("entry_confluence", len(tabs))),
            "tabs": tabs,
            "signals": signals,
            "warnings": warnings,
            "entry_date": entry_date,
            "days_held": held_days,
            "entry_fx": entry_fx,
            "entry": entry_usd,
            "current_price": live_px,
            "price_source": px_src,
            "qty": shares,
            "shares": shares,
            "cost_usd": cost_usd,
            "value_usd": value_usd,
            "invested_eur": cost_eur,
            "cost_eur": cost_eur,
            "value_eur": value_eur,
            "pnl_eur": pnl_eur,
            "pnl_usd": pnl_usd,
            "pnl_pct": pnl_pct,
            "prev_close": dm["prev_close"],
            "day_chg_per_share": dm["day_chg_per_share"],
            "day_chg_pct": dm["day_chg_pct"],
            "day_pnl_usd": dm["day_pnl_native"],
            "day_pnl_eur": dm["day_pnl_eur"],
            "stop": stop,
            "stop_source": lp.get("stop_source") or "",
            "to_stop_pct": to_stop_pct,
            "target": target,
            "target_source": lp.get("target_source") or "",
            "to_target_pct": to_target_pct,
            "dont_chase_above": lp.get("dont_chase_above") or (c_live or {}).get("dont_chase_above"),
            "chase_source": lp.get("chase_source") or (c_live or {}).get("chase_source") or "",
            "rationale": " + ".join(tabs) if tabs else str(lp.get("entry_rationale") or ""),
        })

    # ---------------- Step 2: Partition Candidates & Deploy Available Cash ----------------
    eligible_pool: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for c in candidates:
        if c["ticker"] in held_tickers:
            continue
        reasons = list(c["reject_reasons"])
        if c["ticker"] in exited_this_run and not reasons:
            reasons.append("Exited on this run (cooldown)")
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
                "entry": c["entry"],
                "current_price": c["current_price"],
                "dont_chase_above": c["dont_chase_above"],
                "stop": c["stop"],
                "target": c["target"],
                "reason": "; ".join(reasons),
            })
        else:
            eligible_pool.append(c)

    remaining = list(eligible_pool)

    while len(positions) < max_positions and remaining and cash_eur >= 50.0:
        slots_left = max_positions - len(positions)
        need_metals = (metals_picked == 0) and any(x["asset_class"] == "Metals" for x in remaining)
        need_crypto = (crypto_picked == 0) and any(x["asset_class"] == "Crypto" for x in remaining)
        reserved_slots = (1 if need_metals else 0) + (1 if need_crypto else 0)
        must_pick_sleeve = slots_left <= reserved_slots and reserved_slots > 0

        best_idx = None
        best_key = None
        best_meta = None

        next_remaining: list[dict[str, Any]] = []
        for c in remaining:
            grp = DUAL_CLASS_GROUPS.get(c["ticker"], c["ticker"])
            sec = c["sector"]
            if grp in seen_groups:
                skipped.append({
                    "ticker": c["ticker"],
                    "name": c["name"],
                    "sector": sec,
                    "asset_class": c["asset_class"],
                    "tv_url": c["tv_url"],
                    "score": c["score"],
                    "confluence_count": c["confluence_count"],
                    "tabs": c["tabs"],
                    "entry": c["entry"],
                    "current_price": c["current_price"],
                    "dont_chase_above": c["dont_chase_above"],
                    "stop": c["stop"],
                    "target": c["target"],
                    "reason": f"Duplicate share class already held ({grp})",
                })
                continue
            sec_room = round(max_sector_eur - sector_invested.get(sec, 0.0), 2)
            alloc_check = min(max_pos_eur, sec_room, cash_eur)
            if sec_room < 50.0 or round(sector_invested.get(sec, 0.0) + min(max_pos_eur, cash_eur), 2) > max_sector_eur + 0.01 and sec_room < 50.0:
                skipped.append({
                    "ticker": c["ticker"],
                    "name": c["name"],
                    "sector": sec,
                    "asset_class": c["asset_class"],
                    "tv_url": c["tv_url"],
                    "score": c["score"],
                    "confluence_count": c["confluence_count"],
                    "tabs": c["tabs"],
                    "entry": c["entry"],
                    "current_price": c["current_price"],
                    "dont_chase_above": c["dont_chase_above"],
                    "stop": c["stop"],
                    "target": c["target"],
                    "reason": f"Sector cap ({max_sector_pct:g}% / EUR {max_sector_eur:,.0f}) reached for {sec}",
                })
                continue
            if alloc_check < 50.0:
                skipped.append({
                    "ticker": c["ticker"],
                    "name": c["name"],
                    "sector": sec,
                    "asset_class": c["asset_class"],
                    "tv_url": c["tv_url"],
                    "score": c["score"],
                    "confluence_count": c["confluence_count"],
                    "tabs": c["tabs"],
                    "entry": c["entry"],
                    "current_price": c["current_price"],
                    "dont_chase_above": c["dont_chase_above"],
                    "stop": c["stop"],
                    "target": c["target"],
                    "reason": "Insufficient cash available",
                })
                continue
            next_remaining.append(c)

        remaining = next_remaining
        if not remaining:
            break

        for idx, c in enumerate(remaining):
            if must_pick_sleeve:
                allowed = (need_metals and c["asset_class"] == "Metals") or (need_crypto and c["asset_class"] == "Crypto")
                if not allowed:
                    continue
            sec = c["sector"]
            pen = round(-sector_penalty_step * sector_counts.get(sec, 0), 2)
            eff = round(c["score"] + pen, 2)
            key = (eff, c["confluence_count"], c["score"], c["ticker"])
            if best_key is None or (eff, c["confluence_count"], c["score"]) > (best_key[0], best_key[1], best_key[2]) or (
                (eff, c["confluence_count"], c["score"]) == (best_key[0], best_key[1], best_key[2]) and c["ticker"] < best_key[3]
            ):
                best_idx = idx
                best_key = key
                best_meta = (pen, eff)

        if best_idx is None:
            break

        chosen = remaining.pop(best_idx)
        pen, eff = best_meta
        sec = chosen["sector"]
        sec_room = round(max_sector_eur - sector_invested.get(sec, 0.0), 2)
        alloc_eur = min(max_pos_eur, sec_room, cash_eur)

        entry_usd = chosen["entry"]
        cur_usd = chosen["current_price"]
        raw_qty = (alloc_eur * eur_usd) / entry_usd
        qty = math.floor(raw_qty * (10 ** SHARE_DECIMALS)) / (10 ** SHARE_DECIMALS)
        if qty <= 0:
            skipped.append({
                "ticker": chosen["ticker"],
                "name": chosen["name"],
                "sector": sec,
                "asset_class": chosen["asset_class"],
                "tv_url": chosen["tv_url"],
                "score": chosen["score"],
                "confluence_count": chosen["confluence_count"],
                "tabs": chosen["tabs"],
                "entry": entry_usd,
                "current_price": cur_usd,
                "dont_chase_above": chosen["dont_chase_above"],
                "stop": chosen["stop"],
                "target": chosen["target"],
                "reason": "Share quantity rounds to 0",
            })
            continue

        cost_usd = round(qty * entry_usd, 2)
        cost_eur = round(cost_usd / eur_usd, 2)
        value_usd = round(qty * cur_usd, 2)
        value_eur = round(value_usd / eur_usd, 2)
        pnl_usd = round(value_usd - cost_usd, 2)
        pnl_eur = round(value_eur - cost_eur, 2)
        pnl_pct = round(((cur_usd - entry_usd) / entry_usd) * 100.0, 2) if entry_usd else 0.0
        to_stop_pct = round(((chosen["stop"] - cur_usd) / cur_usd) * 100.0, 1)
        to_target_pct = round(((chosen["target"] - cur_usd) / cur_usd) * 100.0, 1)

        grp = DUAL_CLASS_GROUPS.get(chosen["ticker"], chosen["ticker"])
        seen_groups.add(grp)
        held_tickers.add(chosen["ticker"])
        sector_counts[sec] = sector_counts.get(sec, 0) + 1
        sector_invested[sec] = round(sector_invested.get(sec, 0.0) + cost_eur, 2)
        cash_eur = round(cash_eur - cost_eur, 2)
        invested_eur_total = round(invested_eur_total + cost_eur, 2)
        market_value_eur_total = round(market_value_eur_total + value_eur, 2)
        open_pnl_usd_total = round(open_pnl_usd_total + pnl_usd, 2)
        if chosen["asset_class"] == "Metals":
            metals_picked += 1
        elif chosen["asset_class"] == "Crypto":
            crypto_picked += 1

        next_open_ledger.append({
            "ticker": chosen["ticker"],
            "name": chosen["name"],
            "sector": sec,
            "asset_class": chosen["asset_class"],
            "tv_url": chosen["tv_url"],
            "entry_date": run_date,
            "entry_price": entry_usd,
            "last_price": cur_usd,
            "entry_fx": eur_usd,
            "cost_eur": cost_eur,
            "cost_native": cost_usd,
            "shares": qty,
            "stop": chosen["stop"],
            "stop_source": chosen["stop_source"],
            "target": chosen["target"],
            "target_source": chosen["target_source"],
            "dont_chase_above": chosen["dont_chase_above"],
            "chase_source": chosen["chase_source"],
            "entry_score": chosen["score"],
            "entry_confluence": chosen["confluence_count"],
            "entry_tabs": chosen["tabs"],
            "entry_signals": chosen["signals"],
            "entry_rationale": " + ".join(chosen["tabs"]),
        })

        prev_close = _lookup_us_prev_close(chosen["ticker"], chosen["asset_class"], cur_usd, data, run_date=run_date, use_parquet_prices=use_parquet_prices)
        dm = PL.compute_daily_metrics(cur_usd, prev_close, qty, eur_usd, native_decimals=2)

        positions.append({
            "rank": len(positions) + 1,
            "raw_rank": chosen.get("raw_rank"),
            "ticker": chosen["ticker"],
            "name": chosen["name"],
            "sector": sec,
            "asset_class": chosen["asset_class"],
            "tv_url": chosen["tv_url"],
            "raw_score": chosen["raw_score"],
            "confluence_bonus": chosen["confluence_bonus"],
            "base_score": chosen["score"],
            "sector_penalty": pen,
            "effective_score": eff,
            "score": eff,
            "confluence_count": chosen["confluence_count"],
            "tabs": chosen["tabs"],
            "signals": chosen["signals"],
            "warnings": chosen["warnings"],
            "entry_date": run_date,
            "days_held": 0,
            "entry_fx": eur_usd,
            "entry": entry_usd,
            "current_price": cur_usd,
            "price_source": "candidates",
            "qty": qty,
            "shares": qty,
            "cost_usd": cost_usd,
            "value_usd": value_usd,
            "invested_eur": cost_eur,
            "cost_eur": cost_eur,
            "value_eur": value_eur,
            "pnl_eur": pnl_eur,
            "pnl_usd": pnl_usd,
            "pnl_pct": pnl_pct,
            "prev_close": dm["prev_close"],
            "day_chg_per_share": dm["day_chg_per_share"],
            "day_chg_pct": dm["day_chg_pct"],
            "day_pnl_usd": dm["day_pnl_native"],
            "day_pnl_eur": dm["day_pnl_eur"],
            "stop": chosen["stop"],
            "stop_source": chosen["stop_source"],
            "to_stop_pct": to_stop_pct,
            "target": chosen["target"],
            "target_source": chosen["target_source"],
            "to_target_pct": to_target_pct,
            "dont_chase_above": chosen["dont_chase_above"],
            "chase_source": chosen["chase_source"],
            "rationale": " + ".join(chosen["tabs"]),
        })

    # Any remaining eligible candidates after max_positions reached go to skipped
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
            "entry": c["entry"],
            "current_price": c["current_price"],
            "dont_chase_above": c["dont_chase_above"],
            "stop": c["stop"],
            "target": c["target"],
            "reason": f"Target position count ({max_positions}) reached" if len(positions) >= max_positions else "Insufficient cash available",
        })

    skipped.sort(key=lambda x: (-x["score"], x["ticker"]))

    # Build Sector Breakdown table
    sector_breakdown = []
    for sec, cnt in sorted(sector_counts.items(), key=lambda kv: (-sector_invested[kv[0]], kv[0])):
        inv = sector_invested[sec]
        pct = round((inv / starting_budget) * 100.0, 2) if starting_budget > 0 else 0.0
        sector_breakdown.append({
            "sector": sec,
            "positions": cnt,
            "invested_eur": inv,
            "pct_of_budget": pct,
            "cap_pct": max_sector_pct,
            "within_cap": pct <= max_sector_pct + 1e-6,
            "tickers": [p["ticker"] for p in positions if p["sector"] == sec],
        })

    open_pnl_eur = round(market_value_eur_total - invested_eur_total, 2)
    day_pnl_eur_total = round(sum(float(p["day_pnl_eur"]) for p in positions if p.get("day_pnl_eur") is not None), 2)
    day_pnl_usd_total = round(sum(float(p["day_pnl_usd"]) for p in positions if p.get("day_pnl_usd") is not None), 2)
    day_pnl_covered = sum(1 for p in positions if p.get("prev_close") is not None)
    prev_mv_eur_total = sum((float(p["shares"]) * float(p["prev_close"])) / eur_usd for p in positions if p.get("prev_close"))
    day_pnl_pct = round((day_pnl_eur_total / prev_mv_eur_total) * 100.0, 2) if prev_mv_eur_total > 0 else 0.0
    total_equity_eur = round(cash_eur + market_value_eur_total, 2)
    open_pnl_pct = round((open_pnl_eur / invested_eur_total) * 100.0, 2) if invested_eur_total > 0 else 0.0
    total_return_pct = round(((total_equity_eur - starting_budget) / starting_budget) * 100.0, 2) if starting_budget > 0 else 0.0
    invested_pct = round((invested_eur_total / starting_budget) * 100.0, 1) if starting_budget > 0 else 0.0
    evaluated_at = datetime.now(HEL).strftime("%Y-%m-%d %H:%M %Z")

    updated_ledger = {
        "schema_version": PL.SCHEMA_VERSION,
        "market": "US",
        "currency": "USD",
        "starting_budget_eur": round(starting_budget, 2),
        "inception_date": state.get("inception_date") or run_date,
        "inception_fx": float(state.get("inception_fx") or eur_usd),
        "cash_eur": cash_eur,
        "realized_pnl_eur": realized_pnl_eur,
        "realized_pnl_native": realized_pnl_usd,
        "last_updated": evaluated_at,
        "last_data_date": run_date,
        "run_count": int(state.get("run_count", 0)) + 1,
        "open_positions": next_open_ledger,
        "closed_trades": closed_trades,
    }
    if ledger_path is not None:
        PL.save_ledger(updated_ledger, ledger_path)

    summary = {
        "strategy": "Dragon Portfolio (Multi-Asset Sector-Diversified)",
        "starting_budget_eur": round(starting_budget, 2),
        "cash_eur": cash_eur,
        "invested_eur": invested_eur_total,
        "invested_pct": invested_pct,
        "market_value_eur": market_value_eur_total,
        "total_equity_eur": total_equity_eur,
        "open_pnl_eur": open_pnl_eur,
        "open_pnl_usd": open_pnl_usd_total,
        "open_pnl_pct": open_pnl_pct,
        "day_pnl_eur": day_pnl_eur_total,
        "day_pnl_usd": day_pnl_usd_total,
        "day_pnl_pct": day_pnl_pct,
        "day_pnl_covered": day_pnl_covered,
        "realized_pnl_eur": realized_pnl_eur,
        "realized_pnl_usd": realized_pnl_usd,
        "closed_trades_count": len(closed_trades),
        "total_return_pct": total_return_pct,
        "open_positions": len(positions),
        "max_positions": max_positions,
        "max_position_pct": max_position_pct,
        "max_position_eur": max_pos_eur,
        "max_sector_pct": max_sector_pct,
        "max_sector_eur": max_sector_eur,
        "sector_penalty_step": sector_penalty_step,
        "distinct_sectors": len(sector_counts),
        "metals_positions": metals_picked,
        "crypto_positions": crypto_picked,
        "min_confluence": min_confluence,
        "eur_usd": eur_usd,
        "fx_source": macro["fx_source"],
        "inception_date": updated_ledger["inception_date"],
        "as_of_date": run_date,
        "run_count": updated_ledger["run_count"],
        "persisted": persisted_mode,
        "evaluated_at": evaluated_at,
    }

    return {
        "summary": summary,
        "macro": macro,
        "sector_breakdown": sector_breakdown,
        "positions": positions,
        "closed_trades": list(reversed(closed_trades)),
        "skipped": skipped[:25],
        "candidates": candidates[:120],
        "ledger": updated_ledger,
    }
