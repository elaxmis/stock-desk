"""Unit and integration tests for the display-only India Dragon Portfolio Paper Trade tab."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import india_paper_trade as IPT
import india_paper_trade_view as IPTV
import paper_trade_view as PTV
from common import ROOT


def _synthetic_india_data():
    """Build deterministic multi-asset, multi-sector India desk data covering all India tabs + Metals & Crypto."""
    setups = [
        {
            "ticker": "SWG1.NS",
            "name": "India Swing Tech 1",
            "sector": "Information Technology",
            "entry": 1000.0,
            "stop": 925.0,
            "first_profit": 1150.0,
            "status": "WATCH ONLY · PENDING close",
            "flag": "STRONG",
            "rule": "D",
            "repeats": "4/5",
            "factor": 88.0,
        },
        {
            "ticker": "BADIN.NS",
            "name": "Bad News India",
            "sector": "Healthcare",
            "entry": 500.0,
            "stop": 462.5,
            "first_profit": 575.0,
            "status": "WATCH ONLY · BLOCKED: bad news: downgrade",
            "flag": None,
            "rule": "D",
            "news_tag": "bad",
        },
    ]
    traded = [
        {"ticker": "SWG1.NS", "name": "India Swing Tech 1", "sector": "Information Technology", "close": 1000.0},
        {"ticker": "CHASEIN.NS", "name": "Chased India Name", "sector": "Capital Goods", "close": 1050.0},
        {"ticker": "AVOIDIN.NS", "name": "Avoid India Name", "sector": "Power", "close": 600.0},
        {"ticker": "PREIPO.NS", "name": "Pre IPO India", "sector": "Consumer Services", "close": 200.0},
    ]
    breakout = [
        {
            "ticker": "CHASEIN.NS",
            "name": "Chased India Name",
            "sector": "Capital Goods",
            "years": 5.0,
            "range_hi": 1000.0,
            "below_hi_pct": -5.0,
            "vol_ratio": 1.6,
            "close": 1050.0,
        },
    ]
    analysts = {
        "SWG1.NS": {"currency": "INR", "n": 18, "mean": 1.5, "upside_pct": 24.0, "target": 1240.0, "close": 1000.0},
        "CHASEIN.NS": {"currency": "INR", "n": 10, "mean": 1.8, "upside_pct": 18.0, "target": 1200.0, "close": 1050.0},
        "AVOIDIN.NS": {"currency": "INR", "n": 12, "mean": 1.6, "upside_pct": 30.0, "target": 780.0, "close": 600.0},
        "PREIPO.NS": {"currency": "INR", "n": 10, "mean": 1.5, "upside_pct": 25.0, "target": 250.0, "close": 200.0},
    }
    dividends = {
        "SWG1.NS": {"currency": "INR", "yield": 2.6, "payout": 35.0, "years": 5, "cut2y": False, "trap": [], "price": 1000.0},
    }
    fundamentals = {
        "SWG1.NS": {"market": "IN", "name": "India Swing Tech 1", "sector": "Information Technology", "sc": {"verdict": "Strong", "score": 85.0}},
        "CHASEIN.NS": {"market": "IN", "name": "Chased India Name", "sector": "Capital Goods", "sc": {"verdict": "Good", "score": 72.0}},
        "AVOIDIN.NS": {"market": "IN", "name": "Avoid India Name", "sector": "Power", "sc": {"verdict": "Avoid", "score": 30.0}},
        "PREIPO.NS": {"market": "IN", "name": "Pre IPO India", "sector": "Consumer Services", "sc": {"verdict": "Strong", "score": 80.0}},
    }

    # Add 7 high-scoring Tech names to test hard 25% sector cap & diversification penalty
    for i in range(1, 8):
        tk = f"INTECH{i}.NS"
        px = 800.0 + i * 100.0
        traded.append({"ticker": tk, "name": f"India Tech {i}", "sector": "Information Technology", "close": px})
        analysts[tk] = {"currency": "INR", "n": 15, "mean": 1.5, "upside_pct": 24.0, "target": round(px * 1.24, 2), "close": px}
        fundamentals[tk] = {"market": "IN", "name": f"India Tech {i}", "sector": "Information Technology", "sc": {"verdict": "Strong", "score": 84.0}}

    # Add strong candidates across 6 other NSE sectors
    other_sectors = [
        ("INFIN1.NS", "Financial Services", 900.0),
        ("INHC1.NS", "Healthcare", 1400.0),
        ("INCON1.NS", "Fast Moving Consumer Goods", 650.0),
        ("INENG1.NS", "Oil Gas & Consumable Fuels", 420.0),
        ("ININD1.NS", "Capital Goods", 1100.0),
        ("INTEL1.NS", "Telecommunication", 1800.0),
        ("INUTL1.NS", "Power", 340.0),
    ]
    for tk, sec, px in other_sectors:
        traded.append({"ticker": tk, "name": tk.replace(".NS", ""), "sector": sec, "close": px})
        analysts[tk] = {"currency": "INR", "n": 14, "mean": 1.6, "upside_pct": 22.0, "target": round(px * 1.22, 2), "close": px}
        fundamentals[tk] = {"market": "IN", "name": tk.replace(".NS", ""), "sector": sec, "sc": {"verdict": "Good", "score": 76.0}}

    return {
        "root": ROOT,
        "results": {
            "data_date": "2026-12-18",
            "light": {"today": "GREEN", "NIFTY": 25960.45, "NIFTY_sma50": 24016.16, "NIFTY_sma20": 25578.41, "INDIAVIX": 14.39},
            "fx": {"ecb_date": "2026-12-18", "EUR_INR": 100.75},
            "setups": setups,
        },
        "recovery": {
            "full": [{"ticker": "INREC1.NS", "name": "India Recovery 1", "sector": "Healthcare", "close": 520.0}],
            "near": [],
        },
        "fx_in": {"EUR_INR": 100.75},
        "names": {},
        "screens": {"IN": {"traded": traded, "breakout": breakout}},
        "analysts": {"items": analysts},
        "dividends": {"items": dividends},
        "fundamentals": {"items": fundamentals},
        "markets": {
            "usdinr": 92.705,
            "eurusd": 1.0853,
            "fx": {
                "rows": [
                    {"id": "USD", "item": "USD/INR", "price": 92.705},
                    {"id": "EUR", "item": "EUR/INR", "price": 100.5942},
                ]
            },
            "metals": {
                "rows": [
                    {"id": "gold", "item": "Gold", "unit": "troy oz", "price": 3787.6, "inr": 351129.47, "d1": 0.4, "w1": 1.2, "m1": 2.0, "y1": 18.0, "below_hi": 8.0, "date": "2026-12-18"},
                    {"id": "copper", "item": "Copper", "unit": "lb", "price": 5.61, "inr": 520.07, "d1": 0.5, "w1": 1.1, "m1": 3.0, "y1": 14.0, "below_hi": 10.0, "date": "2026-12-18"},
                ]
            },
            "crypto": {
                "rows": [
                    {"id": "bitcoin", "item": "Bitcoin (BTC)", "symbol": "BTC", "price": 48169.0, "inr": 4465507.23, "d1": 1.2, "w1": 3.5, "m1": 5.0, "y1": 25.0, "date": "2026-12-18"},
                    {"id": "ethereum", "item": "Ethereum (ETH)", "symbol": "ETH", "price": 1473.26, "inr": 136578.57, "d1": 0.9, "w1": 2.1, "m1": 4.0, "y1": 12.0, "date": "2026-12-18"},
                ]
            },
        },
        "world": {"rows": [{"d1": 0.5}, {"d1": -0.2}, {"d1": 0.8}]},
        "trending": {"rows": [{"ticker": "SWG1.NS", "market": "IN"}]},
        "ipo": {"upcoming": [{"ticker": "PREIPO.NS", "market": "IN", "status": "pre-IPO"}]},
        "catalyst_auto": {"events": [{"ticker": "SWG1", "market": "IN", "tv": "NSE:SWG1", "at": "2026-12-28T15:30:00+05:30"}]},
        "catalyst_yaml": {"events": []},
        "backtest": {"live": {"out_of_sample": {"cagr": 18.4, "max_dd": -11.2, "win_rate": 58.0}}},
    }


def test_eur_inr_extraction_priority():
    # Direct EUR/INR row in markets.json
    rate, src = IPT.extract_eur_inr({"markets": {"fx": {"rows": [{"id": "EUR", "item": "EUR/INR", "price": 100.5942}]}}})
    assert abs(rate - 100.5942) < 1e-4
    assert "markets.json" in src

    # Derived EUR/USD * USD/INR when direct row absent
    rate2, src2 = IPT.extract_eur_inr({"markets": {"eurusd": 1.1, "usdinr": 90.0}})
    assert abs(rate2 - 99.0) < 1e-4
    assert "EUR/USD" in src2

    # Fallback when empty
    rate3, src3 = IPT.extract_eur_inr({})
    assert rate3 == IPT.DEFAULT_EUR_INR
    assert "fallback" in src3


def test_india_dragon_portfolio_rules_and_caps():
    data = _synthetic_india_data()
    res = IPT.run_india_paper_strategy(data=data, use_parquet_prices=False)
    s = res["summary"]
    pos = res["positions"]
    tickers = {p["ticker"] for p in pos}

    # Budget is EUR 100,000 converted at live EUR/INR
    assert s["starting_budget_eur"] == 100_000.0
    assert abs(s["eur_inr"] - 100.5942) < 1e-4
    assert abs(s["starting_budget_inr"] - 10_059_420.0) < 1.0

    # Target shape: 14 positions, >= 6 sectors, >= 1 Metals, >= 1 Crypto
    assert s["open_positions"] == 14
    assert s["distinct_sectors"] >= 6
    assert s["metals_positions"] >= 1
    assert s["crypto_positions"] >= 1

    # Hard <= 5% position cap (EUR 5,000) and whole shares for NSE equities
    for p in pos:
        assert p["invested_eur"] <= 5_000.0 + 1e-6, f"{p['ticker']} exceeded 5% cap: {p['invested_eur']}"
        assert p["pct_of_budget"] <= 5.0 + 1e-6
        if p["asset_class"] == "Equity":
            assert p["qty"] == int(p["qty"]), f"NSE equity {p['ticker']} must use whole shares"
            assert p["tv_url"].startswith("https://www.tradingview.com/chart/?symbol=NSE%3A")
        else:
            assert p["tv_url"].startswith("https://www.tradingview.com/chart/?symbol=")

    # Hard <= 25% sector cap (EUR 25,000)
    for b in res["sector_breakdown"]:
        assert b["pct_of_budget"] <= 25.0 + 1e-6, f"Sector {b['sector']} exceeded 25% cap"
        assert not b["over_cap"]

    # Risk vetoes enforced
    assert "BADIN" not in tickers
    assert "AVOIDIN" not in tickers
    assert "CHASEIN" not in tickers
    assert "PREIPO" not in tickers

    # Cash + invested == starting budget
    assert abs((s["invested_eur"] + s["cash_eur"]) - s["starting_budget_eur"]) < 0.05


def test_india_paper_trade_view_renders_cleanly_and_isolated():
    data = _synthetic_india_data()
    res = IPT.run_india_paper_strategy(data=data, use_parquet_prices=False)
    html_out = IPTV.render(res)

    # Contains both EUR and INR formatting, display-only disclaimer, and distinct pi-pt-* IDs
    assert "€100,000.00" in html_out
    assert "₹1.01 Cr" in html_out
    assert "€1 = ₹100.59" in html_out
    assert "Display-only simulated India paper portfolio" in html_out
    assert "pt-foot" in html_out
    assert "id=pi-pt-data" in html_out
    assert "id=pi-pt-pos-table" in html_out
    assert "id=pi-pt-run" in html_out
    assert "window.__piPtInit" in html_out
    # Ticker is column 1 with stk class
    assert "<tr><th class=stk>Ticker</th><th>#</th>" in html_out

    # Ensure zero DOM ID collision with US Paper Trade view
    us_html = PTV.render({
        "summary": {
            "starting_budget_eur": 100000.0, "invested_eur": 0.0, "invested_pct": 0.0,
            "cash_eur": 100000.0, "open_pnl_eur": 0.0, "open_pnl_pct": 0.0,
            "total_equity_eur": 100000.0, "total_return_pct": 0.0, "open_positions": 0,
            "max_positions": 14, "max_position_pct": 5.0, "max_position_eur": 5000.0,
            "max_sector_pct": 25.0, "max_sector_eur": 25000.0, "sector_penalty_step": 10.0,
            "distinct_sectors": 0, "metals_positions": 0, "crypto_positions": 0, "min_confluence": 2,
            "eur_usd": 1.08, "fx_source": "test", "evaluated_at": "2026-12-18 12:00 EET",
        },
        "macro": {"market_light": "GREEN", "eur_usd": 1.08, "fx_source": "test"},
        "sector_breakdown": [], "positions": [], "skipped": [], "candidates": [],
    })
    in_ids = set(re.findall(r'\bid=([a-zA-Z0-9_-]+)', html_out))
    us_ids = set(re.findall(r'\bid=([a-zA-Z0-9_-]+)', us_html))
    assert not (in_ids & us_ids), f"DOM ID collision between US and India Paper Trade: {in_ids & us_ids}"


def test_india_paper_trade_live_snapshot_when_present():
    """Guarded integration check against live local data/in/results.json (skipped in clean CI checkouts)."""
    in_res_path = os.path.join(ROOT, "data", "in", "results.json")
    mkt_path = os.path.join(ROOT, "data", "markets.json")
    if not (os.path.exists(in_res_path) and os.path.exists(mkt_path)):
        return
    res = IPT.run_india_paper_strategy(IPT.load_india_desk_data(ROOT))
    s = res["summary"]
    assert s["starting_budget_eur"] == 100_000.0
    assert s["open_positions"] >= 12
    assert s["distinct_sectors"] >= 6
    assert s["metals_positions"] >= 1
    assert s["crypto_positions"] >= 1
    for p in res["positions"]:
        assert p["invested_eur"] <= 5_000.0 + 1e-6
    for b in res["sector_breakdown"]:
        assert b["pct_of_budget"] <= 25.0 + 1e-6
