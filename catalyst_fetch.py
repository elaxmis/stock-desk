"""Auto-refresh Catalyst Radar (display only): fetches upcoming earnings dates (next 30 days) via yfinance for
Stock Desk's top tracked US & India tickers and builds a fresh 'Moving the index today' banner from latest index
closes (S&P 500, Nasdaq, Dow, Nifty 50, Sensex) plus data/markets.json when available.
Writes data/catalyst_radar_auto.json. Never used by trading rules, ranking, alerts or backtest."""
import json, os, urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import yfinance as yf
from common import ROOT, log

OUT = os.path.join(ROOT, "data", "catalyst_radar_auto.json")
HEL = ZoneInfo("Europe/Helsinki")
NY = ZoneInfo("America/New_York")
IST = ZoneInfo("Asia/Kolkata")
WINDOW_DAYS = 30
MAX_US = 35
MAX_IN = 15
WORKERS = 8

# Core liquid US & India names (includes early-quarter reporters so the 30-day window stays populated year-round)
CORE_US = [
    "JPM", "BAC", "WFC", "C", "GS", "MS", "BLK", "UNH", "DAL", "TSM", "NFLX",
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "AMD",
    "ORCL", "COST", "WMT", "LLY", "XOM", "MU", "NKE", "FDX", "ACN", "DRI",
    "CCL", "KMX", "INTC", "IBM", "GE",
]
CORE_IN = [
    "TCS.NS", "INFY.NS", "RELIANCE.NS", "HDFCBANK.NS", "ICICIBANK.NS",
    "HCLTECH.NS", "WIPRO.NS", "BHARTIARTL.NS", "SBIN.NS", "LT.NS",
    "ITC.NS", "BAJFINANCE.NS", "SUNPHARMA.NS", "MARUTI.NS", "TITAN.NS",
]

INDEX_SPECS = [
    ("^GSPC", "S&P 500", "US"),
    ("^IXIC", "Nasdaq Composite", "US"),
    ("^DJI", "Dow", "US"),
    ("^NSEI", "Nifty 50", "IN"),
    ("^BSESN", "Sensex", "IN"),
]


def _load_json(path):
    try:
        return json.load(open(path)) if os.path.exists(path) else {}
    except Exception:
        return {}


def _fmt_rev(val, cur="$"):
    if val is None:
        return None
    try:
        v = float(val)
    except Exception:
        return None
    if v >= 1e12:
        return f"{cur}{v / 1e12:.2f}T"
    if v >= 1e9:
        return f"{cur}{v / 1e9:.1f}B"
    if v >= 1e6:
        return f"{cur}{v / 1e6:.0f}M"
    return None


def collect_tickers(root=ROOT, max_us=MAX_US, max_in=MAX_IN):
    """Gather up to max_us US tickers and max_in India (.NS) tickers from run outputs + core liquid lists."""
    us, ind = [], []

    def add_us(t):
        if not t or not isinstance(t, str):
            return
        t = t.strip().upper()
        if t and "." not in t and "^" not in t and t not in us:
            us.append(t)

    def add_in(t):
        if not t or not isinstance(t, str):
            return
        t = t.strip().upper()
        if not t:
            return
        if not t.endswith(".NS") and "." not in t:
            t = f"{t}.NS"
        if t.endswith(".NS") and t not in ind:
            ind.append(t)

    # US swing setups & recovery
    res_us = _load_json(os.path.join(root, "data", "results_us.json")) or _load_json(os.path.join(root, "results.json"))
    sb = res_us.get("swing_book")
    us_rows = (sb.get("setups") or sb.get("top") or []) if isinstance(sb, dict) else (sb if isinstance(sb, list) else [])
    if not us_rows and isinstance(res_us.get("setups"), list):
        us_rows = res_us["setups"]
    for row in us_rows[:15]:
        if isinstance(row, dict):
            add_us(row.get("ticker"))
    rec_us = _load_json(os.path.join(root, "data", "recovery.json"))
    for key in ("full", "near"):
        for row in (rec_us.get(key) or [])[:10]:
            if isinstance(row, dict):
                add_us(row.get("ticker"))

    # India setups & recovery
    res_in = _load_json(os.path.join(root, "data", "in", "results.json"))
    for row in (res_in.get("setups") or [])[:10]:
        if isinstance(row, dict):
            add_in(row.get("ticker"))
    rec_in = _load_json(os.path.join(root, "data", "in", "recovery.json"))
    for key in ("full", "near"):
        for row in (rec_in.get(key) or [])[:8]:
            if isinstance(row, dict):
                add_in(row.get("ticker"))

    for t in CORE_US:
        add_us(t)
    for t in CORE_IN:
        add_in(t)

    return us[:max_us], ind[:max_in]


def _extract_earnings_date(cal):
    """Extract earliest upcoming date from yfinance Ticker.calendar dict."""
    if not isinstance(cal, dict):
        return None
    raw = cal.get("Earnings Date")
    if not raw:
        return None
    items = raw if isinstance(raw, (list, tuple)) else [raw]
    dates = []
    for item in items:
        if isinstance(item, datetime):
            dates.append(item.date())
        elif isinstance(item, date):
            dates.append(item)
        elif isinstance(item, str):
            try:
                dates.append(date.fromisoformat(item[:10]))
            except Exception:
                pass
    return min(dates) if dates else None


def fetch_one_earnings(sym, market, today_d, end_d, names, exch_map):
    """Fetch upcoming earnings for a single ticker via yfinance. Returns event dict or None."""
    try:
        cal = yf.Ticker(sym).calendar
    except Exception:
        return None
    ed = _extract_earnings_date(cal)
    if not ed or ed < today_d or ed > end_d:
        return None

    is_in = market == "IN"
    disp = sym[:-3] if is_in and sym.endswith(".NS") else sym
    name = names.get(sym) or names.get(disp) or disp
    if is_in:
        tv = f"NSE:{disp}"
        px = f"in/{sym}"
        at = datetime(ed.year, ed.month, ed.day, 15, 30, tzinfo=IST).isoformat()
        session, ah, timing = "IN", False, "NSE earnings day (est., Yahoo Finance)"
        cur = "₹"
    else:
        ex = exch_map.get(disp)
        tv = f"{ex}:{disp}" if ex else disp
        px = disp
        at = datetime(ed.year, ed.month, ed.day, 16, 0, tzinfo=NY).isoformat()
        session, ah, timing = "AMC", True, "After US close (est., Yahoo Finance)"
        cur = "$"

    parts = []
    eps = cal.get("Earnings Average") if isinstance(cal, dict) else None
    rev = cal.get("Revenue Average") if isinstance(cal, dict) else None
    if eps is not None:
        try:
            parts.append(f"est. EPS {cur}{float(eps):.2f}")
        except Exception:
            pass
    rev_s = _fmt_rev(rev, cur)
    if rev_s:
        parts.append(f"est. rev {rev_s}")
    headline = f"Upcoming earnings ({', '.join(parts)})" if parts else "Upcoming earnings (Yahoo Finance calendar)"

    return {
        "name": name,
        "ticker": disp,
        "tv": tv,
        "px": px,
        "market": market,
        "at": at,
        "session": session,
        "timing": timing,
        "ah": ah,
        "headline": headline,
        "good": "",
        "bad": "",
        "last": "auto-fetched",
        "sources": [{"name": "Yahoo Finance", "url": f"https://finance.yahoo.com/quote/{urllib.parse.quote(sym)}"}],
        "auto": True,
    }


def fetch_index_quotes(downloader=None):
    """Fetch latest close, 1-day % change, and date for major US & India indexes via yfinance."""
    syms = [s for s, _, _ in INDEX_SPECS]
    try:
        fn = downloader or yf.download
        df = fn(syms, period="5d", progress=False, auto_adjust=False)
    except Exception:
        return []
    if df is None or getattr(df, "empty", True):
        return []
    close = df["Close"] if "Close" in df else df
    out = []
    for sym, label, mkt in INDEX_SPECS:
        try:
            ser = close[sym].dropna() if sym in close else None
        except Exception:
            ser = None
        if ser is None or len(ser) < 2:
            continue
        last_v = float(ser.iloc[-1])
        prev_v = float(ser.iloc[-2])
        if prev_v == 0:
            continue
        pct = (last_v / prev_v - 1.0) * 100.0
        dt_str = str(ser.index[-1].date())
        out.append({
            "symbol": sym,
            "label": label,
            "market": mkt,
            "close": round(last_v, 2),
            "pct": round(pct, 2),
            "date": dt_str,
        })
    return out


def build_banner(quotes, today_str, markets_data=None, now_hel=None):
    """Build 'Moving the index today' banner from genuine index quotes + optional data/markets.json snapshot."""
    now_hel = now_hel or datetime.now(HEL)
    items = []

    us_q = [q for q in (quotes or []) if q["market"] == "US"]
    if us_q:
        dt_us = max(q["date"] for q in us_q)
        parts = [f"{q['label']} {q['pct']:+.2f}% to {q['close']:,.2f}" for q in us_q]
        items.append({
            "text": f"US close ({dt_us}): {', '.join(parts)}.",
            "sources": [{"name": "Yahoo Finance", "url": "https://finance.yahoo.com/quote/%5EGSPC"}],
        })

    in_q = [q for q in (quotes or []) if q["market"] == "IN"]
    if in_q:
        dt_in = max(q["date"] for q in in_q)
        parts = [f"{q['label']} {q['pct']:+.2f}% to {q['close']:,.2f}" for q in in_q]
        items.append({
            "text": f"India close ({dt_in}): {', '.join(parts)}.",
            "sources": [{"name": "Yahoo Finance", "url": "https://finance.yahoo.com/quote/%5ENSEI"}],
        })

    # Optional macro/FX pulse from freshly run data/markets.json (genuine numbers only)
    if isinstance(markets_data, dict):
        m_parts = []
        usdinr = markets_data.get("usdinr")
        eurusd = markets_data.get("eurusd")
        if isinstance(usdinr, (int, float)) and usdinr > 0:
            m_parts.append(f"USD/INR {usdinr:.2f}")
        if isinstance(eurusd, (int, float)) and eurusd > 0:
            m_parts.append(f"EUR/USD {eurusd:.4f}")
        for row in (markets_data.get("metals") or {}).get("rows") or []:
            if row.get("id") == "gold" and isinstance(row.get("last"), (int, float)):
                d1 = row.get("d1")
                d1_s = f" ({d1:+.2f}%)" if isinstance(d1, (int, float)) else ""
                m_parts.append("Gold $" + f"{row['last']:,.0f}{d1_s}")
                break
        if m_parts:
            items.append({
                "text": f"FX & metals snapshot: {', '.join(m_parts)}.",
                "sources": [{"name": "Yahoo Finance", "url": "https://finance.yahoo.com/markets/commodities/"}],
            })

    if not items:
        return None
    return {
        "date": today_str,
        "title": f"Moving the index today ({now_hel.strftime('%a %d %b %Y')})",
        "items": items,
    }


def run(root=ROOT, out_path=OUT, window_days=WINDOW_DAYS, today_d=None):
    """Fetch upcoming earnings + live index closes and write data/catalyst_radar_auto.json."""
    now_hel = datetime.now(HEL)
    today_d = today_d or now_hel.date()
    today_str = today_d.isoformat()
    end_d = today_d + timedelta(days=window_days)

    us_tks, in_tks = collect_tickers(root)
    names = {}
    names.update(_load_json(os.path.join(root, "data", "names.json")))
    names.update(_load_json(os.path.join(root, "data", "in", "names.json")))
    exch_map = (_load_json(os.path.join(root, "data", "us_exchanges.json")) or {}).get("map") or {}
    markets_data = _load_json(os.path.join(root, "data", "markets.json"))

    quotes = fetch_index_quotes()
    banner = build_banner(quotes, today_str, markets_data=markets_data, now_hel=now_hel)

    tasks = [(t, "US") for t in us_tks] + [(t, "IN") for t in in_tks]
    events = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futs = {
            pool.submit(fetch_one_earnings, sym, mkt, today_d, end_d, names, exch_map): sym
            for sym, mkt in tasks
        }
        for fut in as_completed(futs):
            try:
                ev = fut.result(timeout=15)
                if ev:
                    events.append(ev)
            except Exception:
                pass

    events.sort(key=lambda r: (datetime.fromisoformat(r["at"]), r["ticker"]))
    payload = {
        "as_of": today_str,
        "fetched_at": now_hel.isoformat(timespec="seconds"),
        "auto_refreshed": True,
        "banner": banner,
        "events": events,
        "caution": {
            "text": "Upcoming earnings dates and consensus estimates are auto-fetched from Yahoo Finance on each run "
                    "(merged with curated catalysts) and may shift; verify before acting. Options-implied and GMP-implied "
                    "moves on curated rows are market estimates, not forecasts."
        },
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = f"{out_path}.tmp"
    with open(tmp, "w") as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp, out_path)
    log(f"catalyst_fetch: {len(events)} upcoming earnings ({window_days}d window), {len(quotes)} index quotes -> {out_path}")
    return payload


if __name__ == "__main__":
    run()
