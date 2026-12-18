"""Unit and integration tests for the display-only Dragon Portfolio Paper Trade tab."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import paper_trade as PT
import paper_trade_view as PTV
from common import ROOT


def _synthetic_data():
    """Build deterministic multi-asset, multi-sector desk data covering all 13 tabs."""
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
        {"ticker": "SWG1", "name": "Swing Tech 1", "sector": "Information Technology", "close": 100.0},
        {"ticker": "GOOG", "name": "Alphabet C", "sector": "Communication Services", "close": 180.0},
        {"ticker": "GOOGL", "name": "Alphabet A", "sector": "Communication Services", "close": 179.0},
        {"ticker": "CHASE", "name": "Chased Name", "sector": "Industrials", "close": 105.0},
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
        "SWG1": {"market": "US", "name": "Swing Tech 1", "sector": "Information Technology", "sc": {"verdict": "Strong", "score": 86.0}},
        "GOOG": {"market": "US", "name": "Alphabet C", "sector": "Communication Services", "sc": {"verdict": "Strong", "score": 84.0}},
        "GOOGL": {"market": "US", "name": "Alphabet A", "sector": "Communication Services", "sc": {"verdict": "Strong", "score": 84.0}},
        "CHASE": {"market": "US", "name": "Chased Name", "sector": "Industrials", "sc": {"verdict": "Good", "score": 72.0}},
        "AVOID": {"market": "US", "name": "Avoid Fund", "sector": "Utilities", "sc": {"verdict": "Avoid", "score": 32.0}},
    }

    # Add 7 high-scoring Tech names + 1 strong name in each of 6 other sectors
    for i in range(1, 8):
        tk = f"TCH{i}"
        px = 80.0 + i * 10.0
        traded.append({"ticker": tk, "name": f"Tech Co {i}", "sector": "Information Technology", "close": px})
        analysts[tk] = {"currency": "USD", "n": 20, "mean": 1.5, "upside_pct": 24.0, "target": round(px * 1.24, 2), "close": px}
        fundamentals[tk] = {"market": "US", "name": f"Tech Co {i}", "sector": "Information Technology", "sc": {"verdict": "Strong", "score": 85.0}}

    other_sectors = [
        ("HLTH1", "Health Care", 120.0),
        ("CONS1", "Consumer Staples", 65.0),
        ("FINL1", "Financials", 95.0),
        ("ENRG1", "Energy", 75.0),
        ("INDU1", "Industrials", 140.0),
        ("UTIL1", "Utilities", 55.0),
    ]
    for tk, sec, px in other_sectors:
        traded.append({"ticker": tk, "name": f"{sec} Leader", "sector": sec, "close": px})
        analysts[tk] = {"currency": "USD", "n": 15, "mean": 1.8, "upside_pct": 18.0, "target": round(px * 1.18, 2), "close": px}
        fundamentals[tk] = {"market": "US", "name": f"{sec} Leader", "sector": sec, "sc": {"verdict": "Good", "score": 72.0}}

    return {
        "root": "/nonexistent",
        "results": {
            "data_date": "2026-12-18",
            "run_at": "2026-12-18 19:48 EET",
            "fx": {"ecb_date": "2026-12-18", "EUR_USD": 1.10, "USD_EUR": 0.9091},
            "light": {"today": "RED", "VIX": 23.5, "SPY": 720.0, "SPY_sma50": 750.0, "QQQ": 644.0, "QQQ_sma50": 695.0},
            "setups": setups,
        },
        "recovery": {"full": [{"ticker": "HLTH1", "name": "Health Care Leader", "sector": "Health Care", "close": 120.0}], "near": []},
        "screens": {"US": {"traded": traded, "breakout": breakout}},
        "analysts": {"items": analysts},
        "dividends": {"items": dividends},
        "fundamentals": {"items": fundamentals},
        "markets": {
            "eurusd": 1.10,
            "metals": {
                "rows": [
                    {"id": "gold", "item": "Gold", "unit": "troy oz", "price": 3673.40, "d1": 0.4, "w1": 1.2, "m1": -2.0, "y1": 12.0, "below_hi": 10.0, "date": "2026-12-18"},
                    {"id": "copper", "item": "Copper", "unit": "lb", "price": 5.45, "d1": 0.75, "w1": 1.17, "m1": -5.0, "y1": 6.4, "below_hi": 17.8, "date": "2026-12-18"},
                ]
            },
            "crypto": {
                "rows": [
                    {"id": "bitcoin", "item": "Bitcoin (BTC)", "price": 48169.0, "d1": 1.5, "w1": -5.0, "m1": -22.0, "y1": -10.0, "date": "2026-12-18"},
                    {"id": "ethereum", "item": "Ethereum (ETH)", "price": 1473.26, "d1": 2.1, "w1": -4.0, "m1": -25.0, "y1": -20.0, "date": "2026-12-18"},
                ]
            },
            "eur": {"rows": [{"id": "EUR/USD", "m1": -2.75}]},
        },
        "world": {"indexes": {"rows": [{"id": "spx", "m1": -2.1}, {"id": "ndx", "m1": -3.0}, {"id": "stoxx", "m1": 1.2}]}},
        "trending": {"rows": [{"ticker": "ENRG1", "name": "Energy Leader", "currency": "USD", "close": 75.0, "m1": 14.0, "score": 91.0}]},
        "ipo": {
            "listed": [{"company": "Anthropic (ANT)", "px": "ANT", "issue_num": 83, "vs_issue": "+48%"}],
            "pipeline": {"US": [{"company": "OpenAI"}, {"company": "SpaceX"}]},
        },
        "catalyst": {"events": [{"ticker": "SWG1", "market": "US", "at": "2026-12-25T16:00:00-05:00", "session": "after close"}]},
        "backtest": {"passes": True, "chosen_metrics": {"full": {"cagr": 18.4, "max_dd": -12.1, "win_rate": 54.0}}},
        "state": {"light": "RED", "date": "2026-12-18"},
    }


def test_dragon_portfolio_shape_caps_and_sleeves():
    d = _synthetic_data()
    res = PT.run_paper_strategy(d, use_parquet_prices=False)
    s = res["summary"]
    positions = res["positions"]
    breakdown = res["sector_breakdown"]

    # 12-15 positions target shape (default 14)
    assert 12 <= len(positions) <= 15
    assert s["open_positions"] == len(positions)

    # >= 6 distinct sectors
    assert s["distinct_sectors"] >= 6
    assert len(breakdown) >= 6

    # >= 1 Metals and >= 1 Crypto guaranteed
    assert s["metals_positions"] >= 1
    assert s["crypto_positions"] >= 1
    assert any(p["asset_class"] == "Metals" for p in positions)
    assert any(p["asset_class"] == "Crypto" for p in positions)

    # Hard caps: <= 5% (EUR 5,000) per position and <= 25% (EUR 25,000) per sector
    for p in positions:
        assert p["invested_eur"] <= 5000.0
        assert p["qty"] > 0
    for sec in breakdown:
        assert sec["invested_eur"] <= 25000.0
        assert sec["pct_of_budget"] <= 25.0
        assert sec["within_cap"] is True


def test_diversification_penalty_reranks_vs_blind_raw_score():
    d = _synthetic_data()
    res = PT.run_paper_strategy(d, use_parquet_prices=False)
    positions = res["positions"]

    # Blind top-14 by raw score would pick 8 Technology stocks (SWG1 + TCH1..TCH7),
    # violating the 25% sector cap and crowding out other sectors.
    # Iterative -10/pos penalty must cap Technology <= 5 and promote other sectors earlier.
    tech_positions = [p for p in positions if p["sector"] == "Technology"]
    assert len(tech_positions) <= 5
    # Second Tech pick must carry a negative sector_penalty and lower effective_score than base_score
    assert any(p["sector_penalty"] <= -10.0 and p["effective_score"] < p["base_score"] for p in tech_positions)
    # Selection order must differ from blind raw_rank order
    assert [p["ticker"] for p in positions] != [p["ticker"] for p in sorted(positions, key=lambda x: x["raw_rank"])]


def test_risk_filters_and_account_math_preserved():
    d = _synthetic_data()
    # Give SWG1 a slight live move (+1.5%, within 2% chase cap) to test P&L math
    d["screens"]["US"]["traded"][0]["close"] = 101.5
    res = PT.run_paper_strategy(d, use_parquet_prices=False)
    s = res["summary"]
    pos_tks = {p["ticker"] for p in res["positions"]}
    skip_map = {x["ticker"]: x["reason"] for x in res["skipped"]}

    # Account summary math
    assert round(s["cash_eur"] + s["invested_eur"], 2) == s["starting_budget_eur"]
    assert round(s["cash_eur"] + s["market_value_eur"], 2) == s["total_equity_eur"]
    assert round(s["market_value_eur"] - s["invested_eur"], 2) == s["open_pnl_eur"]

    # Existing risk filters still enforced
    assert "CHASE" not in pos_tks and "don't-chase-above" in skip_map["CHASE"]
    assert "AVOID" not in pos_tks and "Avoid" in skip_map["AVOID"]
    assert "BADN" not in pos_tks and "Bad news" in skip_map["BADN"]
    assert not ("GOOG" in pos_tks and "GOOGL" in pos_tks)
    assert "OpenAI" not in pos_tks and "SpaceX" not in pos_tks

    # Swing stop & target preserved verbatim
    swg = next(p for p in res["positions"] if p["ticker"] == "SWG1")
    assert swg["stop"] == 93.0
    assert swg["target"] == 115.0
    assert swg["pnl_pct"] == 1.5
    assert swg["pnl_eur"] > 0


def test_render_layout_scroll_mobile_safety_and_tag_balance():
    """Regression test: no nested vertical scroll trap, mobile-safe sticky override, footer & balanced tags."""
    import re

    res = PT.run_paper_strategy(_synthetic_data(), use_parquet_prices=False)
    html_out = PTV.render(res)

    assert "Dragon Portfolio" in html_out
    assert "Sector Breakdown" in html_out
    assert "Simulated paper trading" in html_out
    assert "no real orders" in html_out
    assert "id=pt-refresh" in html_out
    assert "id=pt-sec-table" in html_out
    assert "id=pt-pos-table" in html_out
    assert "id=pt-skip-table" in html_out
    assert "https://www.tradingview.com/chart/?symbol=" in html_out
    assert "No paper-trading data available yet" in PTV.render(None)

    # Layout & mobile scroll regression assertions
    assert ".pt-wrap .tw{overflow-x:auto;overflow-y:visible;max-height:none;-webkit-overflow-scrolling:touch" in html_out
    assert "env(safe-area-inset-bottom" in html_out
    assert "@media (max-width:720px){.pt-wrap td.stk,.pt-wrap th.stk{position:sticky;left:0;z-index:3" in html_out
    assert ".pt-wrap td.stk,.pt-wrap th.stk{position:sticky;left:0;z-index:2" in html_out
    assert "<tr><th class=stk>Ticker</th><th>#</th>" in html_out
    assert "class='stk pt-tk'" in html_out
    assert "class=pt-tabs-col" in html_out
    assert "class=pt-why" in html_out
    assert "class='note pt-foot'" in html_out
    assert html_out.index("id=pt-skip-wrap") < html_out.index("class='note pt-foot'")
    assert "window.StockDeskTables.enhance" in html_out

    # Embedded JSON parses cleanly and includes sector & asset_class
    marker = "<script type=application/json id=pt-data>"
    i = html_out.index(marker) + len(marker)
    j = html_out.index("</" + "script>", i)
    payload = json.loads(html_out[i:j])
    assert payload["config"]["max_sector_pct"] == 25.0
    assert any(c["asset_class"] == "Metals" for c in payload["candidates"])
    assert any(c["asset_class"] == "Crypto" for c in payload["candidates"])

    # Verify balanced HTML tags (excluding <script> and <style> bodies)
    body = re.sub(r"<script[^>]*>.*?</script>", "", html_out, flags=re.S)
    body = re.sub(r"<style[^>]*>.*?</style>", "", body, flags=re.S)
    for tag in ("div", "table", "tr", "td", "th", "details", "ul", "li", "span", "a", "select", "button"):
        opens = len(re.findall(rf"<{tag}\b", body))
        closes = len(re.findall(rf"</{tag}\s*>", body))
        assert opens == closes, f"Unbalanced <{tag}>: opens={opens}, closes={closes}"


def test_real_data_dragon_portfolio_and_dashboard_integration():
    # Live data files under data/ and results/ are generated by the scheduled workflow
    # and are not committed to git in a clean CI checkout.
    has_live_data = (
        os.path.exists(os.path.join(ROOT, "results", "results.json"))
        and os.path.exists(os.path.join(ROOT, "data", "screens.json"))
    )
    if has_live_data:
        data = PT.load_desk_data(ROOT)
        res = PT.run_paper_strategy(data)
        s = res["summary"]
        assert s["starting_budget_eur"] == 100_000.0
        assert 12 <= len(res["positions"]) <= 15
        assert s["distinct_sectors"] >= 6
        assert s["metals_positions"] >= 1
        assert s["crypto_positions"] >= 1
        assert all(p["invested_eur"] <= 5000.0 for p in res["positions"])
        assert all(sec["invested_eur"] <= 25000.0 and sec["within_cap"] for sec in res["sector_breakdown"])

    # Owner vs guest dashboard checks when built locally
    owner_path = os.path.join(ROOT, "dashboard", "index.html")
    guest_path = os.path.join(ROOT, "dashboard", "guest", "index.html")
    if os.path.exists(owner_path) and os.path.exists(guest_path):
        owner_html = open(owner_path, encoding="utf-8").read()
        guest_html = open(guest_path, encoding="utf-8").read()
        pt_frag_path = os.path.join(ROOT, "dashboard", "tabs", "p_pt.html")
        pt_html = open(pt_frag_path, encoding="utf-8").read() if os.path.exists(pt_frag_path) else owner_html
        assert "id=t_pt" in owner_html and "Dragon Portfolio" in pt_html
        assert "id=t_pt" not in guest_html and "Dragon Portfolio" not in guest_html
