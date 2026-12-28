"""Tests for Catalyst Radar auto-refresh (catalyst_fetch.py + catalyst_view.merge) and 30-min market-hours schedule."""
import html, json, os, sys
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd, yaml

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import catalyst_fetch as CF
import catalyst_view as CRV
import gate as G
from guest_view import leak_check

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEL = ZoneInfo("Europe/Helsinki")


def _table(rows, cols, hdr=None, nolink=False, raw=()):
    return "<table>" + "".join(
        "<tr>" + "".join(f"<td>{r.get(c) if c in raw else html.escape(str(r.get(c)))}</td>" for c in cols) + "</tr>"
        for r in rows
    ) + "</table>"


def _ev(ticker, at, market="US", name=None, headline="Earnings", last="not verified"):
    return {
        "name": name or ticker,
        "ticker": ticker,
        "tv": f"NASDAQ:{ticker}" if market == "US" else f"NSE:{ticker}",
        "px": ticker if market == "US" else f"in/{ticker}.NS",
        "market": market,
        "at": at,
        "session": "AMC" if market == "US" else "IN",
        "timing": "After US close" if market == "US" else "NSE",
        "ah": market == "US",
        "headline": headline,
        "good": "",
        "bad": "",
        "last": last,
        "sources": [{"name": "Yahoo Finance", "url": f"https://finance.yahoo.com/quote/{ticker}"}],
    }


def test_merge_combines_curated_and_auto_dedupes_and_drops_past():
    curated = {
        "as_of": "2026-12-17",
        "banner": {"date": "2026-12-17", "title": "Old", "items": [{"text": "Old item", "sources": [{"name": "X", "url": "https://example.com"}]}]},
        "events": [
            _ev("MU", "2026-12-17T16:00:00-05:00", headline="Past event"),
            _ev("JPM", "2027-01-15T09:30:00-05:00", headline="Curated JPM note", last="Curated reaction"),
            _ev("QQQ", "2027-01-27T14:00:00-05:00", headline="FOMC decision"),
        ],
        "caution": {"text": "Curated caution"},
    }
    auto = {
        "as_of": "2026-12-19",
        "auto_refreshed": True,
        "banner": {"date": "2026-12-19", "title": "Moving the index today (Sat 19 Dec 2026)", "items": [{"text": "US close (2026-12-18): S&P 500 +1.46% to 7,301.33.", "sources": [{"name": "Yahoo Finance", "url": "https://finance.yahoo.com/quote/%5EGSPC"}]}]},
        "events": [
            _ev("OLD", "2026-12-18T16:00:00-05:00", headline="Stale auto"),
            _ev("JPM", "2027-01-15T16:00:00-05:00", headline="Auto JPM duplicate", last="auto-fetched"),
            _ev("TCS", "2027-01-11T15:30:00+05:30", market="IN", name="Tata Consultancy Services", headline="Upcoming earnings"),
        ],
    }
    merged = CRV.merge(curated, auto, today="2026-12-19")
    assert merged["as_of"] == "2026-12-19"
    tickers = [r["ticker"] for r in merged["events"]]
    assert tickers == ["TCS", "JPM", "QQQ"]   # sorted by timestamp; past MU & OLD dropped; JPM deduped
    jpm = [r for r in merged["events"] if r["ticker"] == "JPM"][0]
    assert jpm["headline"] == "Curated JPM note"   # curated preferred on collision
    assert "2026-12-18" in merged["banner"]["items"][0]["text"]


def test_clean_checkout_fallback_when_auto_json_missing(tmp_path):
    missing = str(tmp_path / "catalyst_radar_auto.json")
    d = CRV.load_merged(path=CRV.PATH, auto_path=missing, today="2026-12-17")
    assert d is not None and d["as_of"] == "2026-12-17" and len(d["events"]) >= 17


def test_build_banner_from_index_quotes_and_markets():
    quotes = [
        {"symbol": "^GSPC", "label": "S&P 500", "market": "US", "close": 7301.33, "pct": 1.46, "date": "2026-12-18"},
        {"symbol": "^IXIC", "label": "Nasdaq Composite", "market": "US", "close": 24888.18, "pct": 1.92, "date": "2026-12-18"},
        {"symbol": "^DJI", "label": "Dow", "market": "US", "close": 49574.63, "pct": 1.23, "date": "2026-12-18"},
        {"symbol": "^NSEI", "label": "Nifty 50", "market": "IN", "close": 25660.25, "pct": -0.03, "date": "2026-12-17"},
        {"symbol": "^BSESN", "label": "Sensex", "market": "IN", "close": 83586.55, "pct": 0.06, "date": "2026-12-17"},
    ]
    markets = {"usdinr": 92.71, "eurusd": 1.0853, "metals": {"rows": [{"id": "gold", "last": 2650.0, "d1": 0.45}]}}
    now_hel = datetime(2026, 12, 19, 1, 45, tzinfo=HEL)
    ban = CF.build_banner(quotes, "2026-12-19", markets_data=markets, now_hel=now_hel)
    assert ban["date"] == "2026-12-19"
    assert "Sat 19 Dec 2026" in ban["title"]
    joined = " ".join(i["text"] for i in ban["items"])
    assert "S&P 500 +1.46% to 7,301.33" in joined
    assert "Nifty 50 -0.03% to 25,660.25" in joined
    assert "USD/INR 92.71" in joined and "Gold $2,650 (+0.45%)" in joined
    h = CRV.render({"as_of": "2026-12-19", "banner": ban, "events": [], "caution": {"text": "Test"}}, _table, today="2026-12-19")
    assert "not updated since" not in h and "As of 2026-12-19" in h


def test_guest_view_filters_holdings_in_merged_auto_data():
    auto = {
        "as_of": "2026-12-19",
        "auto_refreshed": True,
        "banner": {
            "date": "2026-12-19",
            "title": "Moving the index today (Sat 19 Dec 2026)",
            "items": [
                {"text": "US close (2026-12-18): S&P 500 +1.46% to 7,301.33.", "sources": [{"name": "Yahoo Finance", "url": "https://finance.yahoo.com/quote/%5EGSPC"}]},
                {"text": "NVIDIA rallied on chip demand.", "sources": [{"name": "Yahoo Finance", "url": "https://finance.yahoo.com/quote/NVDA"}]},
            ],
        },
        "events": [
            _ev("NVDA", "2027-01-12T16:00:00-05:00", name="NVIDIA Corporation", headline="Upcoming earnings"),
            _ev("TCS", "2027-01-11T15:30:00+05:30", market="IN", name="Tata Consultancy Services", headline="Upcoming earnings"),
        ],
        "caution": {"text": "Verify dates before acting."},
    }
    merged = CRV.merge(CRV.load(), auto, today="2026-12-19")
    h = CRV.render(merged, _table, guest=True, held=["ANT", "NVDA", "ARM"], held_names=["Anthropic", "NVIDIA", "Arm Holdings"], today="2026-12-19")
    assert not leak_check(h, {"ANT": {}, "ARM": {}}, {"NVDA": {}}, lambda t: {"ANT": "Anthropic", "ARM": "Arm Holdings", "NVDA": "NVIDIA"}[t])
    assert "NVIDIA" not in h and "NVDA" not in h and "Tata Consultancy Services" in h


def test_thirty_minute_schedule_and_workflow_concurrency():
    wf = yaml.safe_load(open(os.path.join(ROOT, ".github", "workflows", "stock-desk.yml")))
    on_cfg = wf.get("on") or wf.get(True)
    crons = [c["cron"] for c in on_cfg["schedule"]]
    at = {(int(h), int(m)) for c in crons for m in c.split()[0].split(",") for a, _, b in [c.split()[1].partition("-")] for h in range(int(a), int(b or a) + 1)}
    assert {(h, m // 30) for h, m in at} >= {(h, k) for h in [*range(4, 12), *range(13, 23)] for k in (0, 1)}, crons   # a trigger in every 30-minute slot
    assert not any(m in (0, 30) for _, m in at), crons   # GitHub drops many triggers at the busy minutes
    assert "workflow_dispatch" in on_cfg
    assert wf["concurrency"]["group"] == "stock-desk"
    assert wf["concurrency"]["cancel-in-progress"] is False
    # Distinct 30-min buckets in active US and India hours, skipping weekends/holidays
    U = lambda s: pd.Timestamp(s, tz="UTC")
    us = (U("2026-12-08 14:30"), U("2026-12-08 21:00"))
    ind = (U("2026-12-08 03:45"), U("2026-12-08 10:00"))
    assert G.route(U("2026-12-08 15:00"), "schedule", us, ind)[:3] == (True, "us-1500", "ALL")
    assert G.route(U("2026-12-08 15:30"), "schedule", us, ind)[:3] == (True, "us-1530", "ALL")
    assert G.route(U("2026-12-08 06:00"), "schedule", us, ind)[:3] == (True, "in-0600", "IN")
    assert G.route(U("2026-12-08 06:30"), "schedule", us, ind)[:3] == (True, "in-0630", "IN")
    assert G.route(U("2026-12-08 15:00"), "schedule", None, None)[0] is False
