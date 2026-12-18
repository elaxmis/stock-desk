"""Unit and integration tests for the display-only Paper Trade tab."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import paper_trade as PT
import paper_trade_view as PTV
from common import ROOT


def _synthetic_data(n_candidates=12):
    """Build deterministic multi-tab desk data covering all 13 tab sources."""
    setups = [
        {
            "ticker": "SWG1",
            "sector": "Information Technology",
            "entry": 100.0,
            "stop": 93.0,
            "first_profit": 115.0,
            "status": "OK",
            "flag": "STRONG",
            "rule": "D",
            "repeat_worked": 4,
            "repeat_total": 5,
            "factor_pct": 92.0,
        },
        {
            "ticker": "BADN",
            "sector": "Health Care",
            "entry": 50.0,
            "stop": 46.5,
            "first_profit": 57.5,
            "status": "BLOCKED: bad news: analyst downgrade",
            "flag": None,
            "rule": "D",
            "news_tag": "bad",
        },
    ]
    traded = [
        {"ticker": "SWG1", "name": "Swing Leader", "sector": "Information Technology", "close": 100.0},
        {"ticker": "GOOG", "name": "Alphabet C", "sector": "Communication Services", "close": 180.0},
        {"ticker": "GOOGL", "name": "Alphabet A", "sector": "Communication Services", "close": 179.0},
        {"ticker": "CHASE", "name": "Chased Name", "sector": "Industrials", "close": 105.0},
        {"ticker": "STOPD", "name": "Stopped Name", "sector": "Energy", "close": 90.0},
        {"ticker": "AVOID", "name": "Avoid Fund", "sector": "Utilities", "close": 60.0},
    ]
    breakout = [
        {"ticker": "CHASE", "name": "Chased Name", "sector": "Industrials", "years": 4.0, "range_hi": 100.0, "below_hi_pct": 0.0, "vol_ratio": 1.5, "close": 105.0},
    ]
    analysts = {
        "SWG1": {"currency": "USD", "n": 20, "mean": 1.5, "upside_pct": 25.0, "target": 125.0, "close": 100.0},
        "GOOG": {"currency": "USD", "n": 30, "mean": 1.6, "upside_pct": 22.0, "target": 220.0, "close": 180.0},
        "GOOGL": {"currency": "USD", "n": 30, "mean": 1.6, "upside_pct": 22.0, "target": 218.0, "close": 179.0},
        "CHASE": {"currency": "USD", "n": 12, "mean": 1.8, "upside_pct": 18.0, "target": 120.0, "close": 105.0},
        "AVOID": {"currency": "USD", "n": 15, "mean": 1.6, "upside_pct": 30.0, "target": 78.0, "close": 60.0},
    }
    dividends = {
        "GOOG": {"currency": "USD", "yield": 2.0, "payout": 30.0, "years": 5, "cut2y": False, "trap": [], "price": 180.0},
        "GOOGL": {"currency": "USD", "yield": 2.0, "payout": 30.0, "years": 5, "cut2y": False, "trap": [], "price": 179.0},
        "AVOID": {"currency": "USD", "yield": 5.0, "payout": 135.0, "years": 2, "cut2y": True, "trap": ["high_payout"], "price": 60.0},
    }
    fundamentals = {
        "SWG1": {"market": "US", "name": "Swing Leader", "sector": "Information Technology", "sc": {"verdict": "Strong", "score": 86.0}},
        "GOOG": {"market": "US", "name": "Alphabet C", "sector": "Communication Services", "sc": {"verdict": "Strong", "score": 84.0}},
        "GOOGL": {"market": "US", "name": "Alphabet A", "sector": "Communication Services", "sc": {"verdict": "Strong", "score": 84.0}},
        "CHASE": {"market": "US", "name": "Chased Name", "sector": "Industrials", "sc": {"verdict": "Good", "score": 72.0}},
        "AVOID": {"market": "US", "name": "Avoid Fund", "sector": "Utilities", "sc": {"verdict": "Avoid", "score": 32.0}},
    }

    # Add extra clean multi-tab candidates to test the 10-position cap
    for i in range(1, n_candidates + 1):
        tk = f"SYM{i:02d}"
        px = 50.0 + i * 5.0
        traded.append({"ticker": tk, "name": f"Company {i}", "sector": "Industrials", "close": px})
        analysts[tk] = {"currency": "USD", "n": 15, "mean": 1.8, "upside_pct": 18.0, "target": round(px * 1.18, 2), "close": px}
        fundamentals[tk] = {"market": "US", "name": f"Company {i}", "sector": "Industrials", "sc": {"verdict": "Good", "score": 70.0}}

    return {
        "root": "/nonexistent",
        "results": {
            "data_date": "2026-12-18",
            "run_at": "2026-12-18 19:48 EET",
            "fx": {"ecb_date": "2026-12-18", "EUR_USD": 1.10, "USD_EUR": 0.9091},
            "light": {"today": "GREEN", "VIX": 16.5, "SPY": 730.0, "SPY_sma50": 710.0, "QQQ": 660.0, "QQQ_sma50": 640.0},
            "setups": setups,
        },
        "recovery": {"full": [{"ticker": "SYM01", "name": "Company 1", "sector": "Industrials", "close": 55.0}], "near": []},
        "screens": {"US": {"traded": traded, "breakout": breakout}},
        "analysts": {"items": analysts},
        "dividends": {"items": dividends},
        "fundamentals": {"items": fundamentals},
        "markets": {"eurusd": 1.10, "metals": {"rows": [{"id": "gold", "price": 3800.0, "m1": 1.2}]}, "eur": {"rows": [{"id": "EUR/USD", "m1": 0.5}]}},
        "world": {"indexes": {"rows": [{"id": "spx", "m1": 2.1}, {"id": "ndx", "m1": 3.0}, {"id": "stoxx", "m1": -0.5}]}},
        "trending": {"rows": [{"ticker": "SYM02", "name": "Company 2", "currency": "USD", "close": 60.0, "m1": 14.0, "score": 91.0}]},
        "ipo": {
            "listed": [{"company": "Anthropic (ANT)", "px": "ANT", "issue_num": 83, "vs_issue": "+48%"}],
            "pipeline": {"US": [{"company": "OpenAI"}, {"company": "SpaceX"}]},
        },
        "catalyst": {"events": [{"ticker": "SWG1", "market": "US", "at": "2026-12-25T16:00:00-05:00", "session": "after close"}]},
        "backtest": {"passes": True, "chosen_metrics": {"full": {"cagr": 18.4, "max_dd": -12.1, "win_rate": 54.0}}},
        "state": {"light": "GREEN", "date": "2026-12-18"},
    }


def test_confluence_ranking_and_all_13_tabs():
    d = _synthetic_data()
    res = PT.run_paper_strategy(d, use_parquet_prices=False)
    # SWG1 has Swing STRONG + Most traded + Analyst upside + Fundamentals Strong + Catalyst radar -> rank #1
    assert res["positions"][0]["ticker"] == "SWG1"
    assert res["positions"][0]["confluence_count"] >= 4
    assert "Swing" in res["positions"][0]["tabs"]
    assert "Fundamentals" in res["positions"][0]["tabs"]
    assert "Analyst upside" in res["positions"][0]["tabs"]
    assert "Catalyst radar" in res["positions"][0]["tabs"]
    # All 13 tabs are recorded in macro context
    assert len(res["macro"]["tabs_loaded"]) == 13
    assert res["macro"]["market_light"] == "GREEN"
    assert res["macro"]["regime"] == "Risk-On"
    assert res["macro"]["ipo_pipeline_count"] == 2
    # Unlisted pre-IPO names must never be traded
    pos_tks = {p["ticker"] for p in res["positions"]}
    assert "OpenAI" not in pos_tks and "SpaceX" not in pos_tks


def test_risk_rules_caps_chase_vetoes_and_dedup():
    d = _synthetic_data(n_candidates=14)
    res = PT.run_paper_strategy(d, use_parquet_prices=False)
    s = res["summary"]
    positions = res["positions"]
    pos_tks = {p["ticker"] for p in positions}
    skip_map = {x["ticker"]: x["reason"] for x in res["skipped"]}

    # Budget & caps
    assert s["starting_budget_eur"] == 100_000.0
    assert len(positions) <= 10
    assert s["open_positions"] == len(positions)
    for p in positions:
        assert p["invested_eur"] <= 5000.0
        assert p["qty"] > 0

    # Don't-chase-above filter: CHASE has range_hi 100 -> cap 102, current 105 -> skipped
    assert "CHASE" not in pos_tks
    assert "CHASE" in skip_map and "don't-chase-above" in skip_map["CHASE"]

    # Fundamentals Avoid & Bad news rejected
    assert "AVOID" not in pos_tks
    assert "AVOID" in skip_map and "Avoid" in skip_map["AVOID"]
    assert "BADN" not in pos_tks
    assert "BADN" in skip_map and "Bad news" in skip_map["BADN"]

    # Dual-class deduplication: only one of GOOG / GOOGL can be held
    assert not ("GOOG" in pos_tks and "GOOGL" in pos_tks)

    # Swing stop & first_profit preserved verbatim for SWG1
    swg = next(p for p in positions if p["ticker"] == "SWG1")
    assert swg["stop"] == 93.0
    assert swg["target"] == 115.0
    assert swg["stop_source"] == "Swing desk stop"


def test_account_summary_math_and_pnl_calculation():
    d = _synthetic_data(n_candidates=3)
    # Give SWG1 a Swing entry of 100.0 and a newer current_price of 101.5 (within 2% chase cap!)
    d["screens"]["US"]["traded"][0]["close"] = 101.5
    res = PT.run_paper_strategy(d, use_parquet_prices=False)
    s = res["summary"]

    assert round(s["cash_eur"] + s["invested_eur"], 2) == s["starting_budget_eur"]
    assert round(s["cash_eur"] + s["market_value_eur"], 2) == s["total_equity_eur"]
    assert round(s["market_value_eur"] - s["invested_eur"], 2) == s["open_pnl_eur"]

    swg = next(p for p in res["positions"] if p["ticker"] == "SWG1")
    assert swg["entry"] == 100.0
    assert swg["current_price"] == 101.5
    assert swg["pnl_pct"] == 1.5
    assert swg["pnl_eur"] > 0


def test_real_data_render_and_dashboard_integration():
    data = PT.load_desk_data(ROOT)
    res = PT.run_paper_strategy(data)
    assert res["summary"]["starting_budget_eur"] == 100_000.0
    assert 1 <= len(res["positions"]) <= 10
    assert all(p["invested_eur"] <= 5000.0 for p in res["positions"])

    html_out = PTV.render(res)
    assert "Paper Trade" in html_out
    assert "Simulated paper trading" in html_out
    assert "no real orders" in html_out
    assert "id=pt-refresh" in html_out
    assert "id=pt-data" in html_out
    assert "https://www.tradingview.com/chart/?symbol=" in html_out
    assert "No paper-trading data available yet" in PTV.render(None)

    # Verify embedded JSON parses cleanly
    marker = "<script type=application/json id=pt-data>"
    i = html_out.index(marker) + len(marker)
    j = html_out.index("</" + "script>", i)
    payload = json.loads(html_out[i:j])
    assert payload["config"]["starting_budget_eur"] == 100_000.0
    assert len(payload["candidates"]) >= len(res["positions"])

    # Verify generated owner vs guest dashboards when built locally
    owner_path = os.path.join(ROOT, "dashboard", "index.html")
    guest_path = os.path.join(ROOT, "dashboard", "guest", "index.html")
    if os.path.exists(owner_path) and os.path.exists(guest_path):
        owner_html = open(owner_path, encoding="utf-8").read()
        guest_html = open(guest_path, encoding="utf-8").read()
        assert "id=t_pt" in owner_html and "id=p_pt" in owner_html
        assert "id=t_pt" not in guest_html and "id=p_pt" not in guest_html
