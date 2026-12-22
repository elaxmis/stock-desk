"""Unit tests for IBKR-style per-share Daily Change & Today's P&L in US and India Paper Trade."""
import copy
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import paper_ledger as PL
import paper_trade as PT
import paper_trade_view as PTV
import india_paper_trade as IPT
import india_paper_trade_view as IPTV
from tests.test_paper_trade import _synthetic_data as _us_data
from tests.test_india_paper_trade import _synthetic_india_data as _in_data


def _write_parquet(path: str, bars: list[tuple[str, float]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    idx = pd.to_datetime([b[0] for b in bars])
    df = pd.DataFrame({"Close": [b[1] for b in bars]}, index=idx)
    df.to_parquet(path)


def test_parquet_prev_close_handles_post_close_intraday_and_edge_cases(tmp_path):
    p = str(tmp_path / "SWG1.parquet")
    _write_parquet(p, [("2026-12-18", 100.0), ("2026-12-21", 105.0)])

    # Post-close: current_price matches last bar (105.0) -> must use iloc[-2] (100.0), not compare against itself
    assert PL.parquet_prev_close(p, current_price=105.0, as_of_date="2026-12-21") == 100.0

    # Weekend / holiday stale check: even with later as_of_date, if current_price == last bar, use iloc[-2]
    assert PL.parquet_prev_close(p, current_price=105.0, as_of_date="2026-12-22") == 100.0

    # Intraday: Parquet only has bars up through 2026-12-21 (105.0) and live quote on 2026-12-22 is 108.25 -> use iloc[-1] (105.0)
    assert PL.parquet_prev_close(p, current_price=108.25, as_of_date="2026-12-22") == 105.0

    # Single-bar Parquet matching current_price -> None (never compare against itself)
    p1 = str(tmp_path / "ONE.parquet")
    _write_parquet(p1, [("2026-12-21", 50.0)])
    assert PL.parquet_prev_close(p1, current_price=50.0, as_of_date="2026-12-21") is None

    # Missing file -> None
    assert PL.parquet_prev_close(str(tmp_path / "NOPE.parquet"), current_price=10.0) is None


def test_compute_daily_metrics_gains_losses_and_missing():
    # Gain
    g = PL.compute_daily_metrics(current_price=105.0, prev_close=100.0, shares=50.0, live_fx=1.10)
    assert g["prev_close"] == 100.0
    assert g["day_chg_per_share"] == 5.0
    assert g["day_chg_pct"] == 5.0
    assert g["day_pnl_native"] == 250.0
    assert g["day_pnl_eur"] == round(250.0 / 1.10, 2)

    # Loss
    l = PL.compute_daily_metrics(current_price=96.0, prev_close=100.0, shares=25.0, live_fx=1.10)
    assert l["day_chg_per_share"] == -4.0
    assert l["day_chg_pct"] == -4.0
    assert l["day_pnl_native"] == -100.0
    assert l["day_pnl_eur"] == round(-100.0 / 1.10, 2)

    # Missing prev_close -> graceful None
    m = PL.compute_daily_metrics(current_price=100.0, prev_close=None, shares=10.0, live_fx=1.10)
    assert m["prev_close"] is None
    assert m["day_chg_per_share"] is None
    assert m["day_chg_pct"] is None
    assert m["day_pnl_native"] is None
    assert m["day_pnl_eur"] is None


def test_us_daily_change_and_todays_pnl_with_parquet_and_markets(tmp_path):
    # Prepare synthetic US data pointing root to tmp_path with Parquet history for SWG1 (up) and GOOG (down)
    d = _us_data()
    d["root"] = str(tmp_path)
    _write_parquet(str(tmp_path / "data" / "SWG1.parquet"), [("2026-12-17", 95.0), ("2026-12-18", 100.0)])
    _write_parquet(str(tmp_path / "data" / "GOOG.parquet"), [("2026-12-17", 185.0), ("2026-12-18", 180.0)])

    ledger_path = str(tmp_path / "data" / "paper_trade_us.json")
    res = PT.run_paper_strategy(d, use_parquet_prices=True, ledger_path=ledger_path, as_of_date="2026-12-18")
    pos_by_tk = {p["ticker"]: p for p in res["positions"]}

    # SWG1: prev_close=95.0, current=100.0 -> +$5.00/sh (+5.26%)
    swg = pos_by_tk["SWG1"]
    assert swg["prev_close"] == 95.0
    assert swg["day_chg_per_share"] == 5.0
    assert swg["day_chg_pct"] == 5.26
    assert swg["day_pnl_usd"] == round(5.0 * swg["shares"], 2)
    assert swg["day_pnl_eur"] == round(swg["day_pnl_usd"] / res["summary"]["eur_usd"], 2)
    assert swg["day_pnl_eur"] > 0

    # GOOG: prev_close=185.0, current=180.0 -> -$5.00/sh (-2.70%)
    goog = pos_by_tk["GOOG"]
    assert goog["prev_close"] == 185.0
    assert goog["day_chg_per_share"] == -5.0
    assert goog["day_chg_pct"] == -2.7
    assert goog["day_pnl_usd"] < 0
    assert goog["day_pnl_eur"] < 0

    # Metals / Crypto sleeve resolves prev_close via markets.json d1
    sleeve_pos = [p for p in res["positions"] if p["asset_class"] in ("Metals", "Crypto")]
    assert len(sleeve_pos) >= 2
    for sp in sleeve_pos:
        assert sp["prev_close"] is not None
        assert sp["day_chg_per_share"] is not None
        assert sp["day_pnl_eur"] is not None

    # Positions without Parquet or d1 gracefully fall back to None
    no_pq = [p for p in res["positions"] if p["asset_class"] == "Equity" and p["ticker"] not in ("SWG1", "GOOG")]
    assert len(no_pq) >= 1
    assert no_pq[0]["prev_close"] is None
    assert no_pq[0]["day_chg_per_share"] is None
    assert no_pq[0]["day_pnl_eur"] is None

    # Portfolio-level Today's P&L equals sum of covered position daily P&Ls
    expected_day_eur = round(sum(p["day_pnl_eur"] for p in res["positions"] if p["day_pnl_eur"] is not None), 2)
    assert abs(res["summary"]["day_pnl_eur"] - expected_day_eur) <= 0.02
    assert res["summary"]["day_pnl_covered"] >= 4

    # HTML rendering includes Today's P&L card, Day Chg / sh & Today's P&L columns, and preserves Open P&L
    html_out = PTV.render(res)
    assert "Today's P&amp;L" in html_out
    assert "<th>Day Chg / sh</th><th>Today's P&amp;L</th>" in html_out
    assert "+$5.00" in html_out
    assert "+5.26%" in html_out
    assert "-$5.00" in html_out
    assert "-2.70%" in html_out
    assert "Locked Entry $" in html_out
    assert "Open P&amp;L" in html_out
    assert "<td class='pt-num pt-nt'>–</td>" in html_out


def test_india_daily_change_and_todays_pnl_with_parquet_and_markets(tmp_path):
    d = _in_data()
    d["root"] = str(tmp_path)

    # Seed first to know exact equity tickers picked, or set Parquet for SWG1 and INFIN1
    _write_parquet(str(tmp_path / "data" / "in" / "SWG1.NS.parquet"), [("2026-12-17", 980.0), ("2026-12-18", 1000.0)])
    _write_parquet(str(tmp_path / "data" / "in" / "INFIN1.NS.parquet"), [("2026-12-17", 930.0), ("2026-12-18", 900.0)])

    ledger_path = str(tmp_path / "data" / "paper_trade_in.json")
    res = IPT.run_india_paper_strategy(data=d, root=str(tmp_path), use_parquet_prices=True, ledger_path=ledger_path, as_of_date="2026-12-18")
    pos_by_tk = {p["ticker"]: p for p in res["positions"]}

    # SWG1: prev_close=980.0, current=1000.0 -> +₹20.00/sh (+2.04%)
    swg = pos_by_tk["SWG1"]
    assert swg["prev_close"] == 980.0
    assert swg["day_chg_per_share"] == 20.0
    assert swg["day_chg_pct"] == 2.04
    assert swg["day_pnl_inr"] == round(20.0 * swg["shares"], 2)
    assert swg["day_pnl_eur"] > 0

    # INFIN1: prev_close=930.0, current=900.0 -> -₹30.00/sh (-3.23%)
    fin = pos_by_tk["INFIN1"]
    assert fin["prev_close"] == 930.0
    assert fin["day_chg_per_share"] == -30.0
    assert fin["day_chg_pct"] == -3.23
    assert fin["day_pnl_inr"] < 0
    assert fin["day_pnl_eur"] < 0

    # Metals & Crypto resolve prev_close via markets.json d1
    sleeves = [p for p in res["positions"] if p["asset_class"] in ("Metals", "Crypto")]
    assert len(sleeves) >= 2
    for sp in sleeves:
        assert sp["prev_close"] is not None
        assert sp["day_pnl_inr"] is not None
        assert sp["day_pnl_eur"] is not None

    # Missing prev_close graceful fallback on remaining NSE equities
    no_pq = [p for p in res["positions"] if p["asset_class"] == "Equity" and p["ticker"] not in ("SWG1", "INFIN1")]
    assert len(no_pq) >= 1
    assert no_pq[0]["prev_close"] is None
    assert no_pq[0]["day_chg_per_share"] is None

    # Portfolio-level Today's P&L equals sum of covered position daily P&Ls
    expected_day_eur = round(sum(p["day_pnl_eur"] for p in res["positions"] if p["day_pnl_eur"] is not None), 2)
    assert abs(res["summary"]["day_pnl_eur"] - expected_day_eur) <= 0.02

    # India HTML rendering includes Today's P&L card, Day Chg / sh & Today's P&L columns, and preserves Open P&L
    html_out = IPTV.render(res)
    assert "Today's P&amp;L" in html_out
    assert "<th>Day Chg / sh</th><th>Today's P&amp;L</th>" in html_out
    assert "+₹20.00" in html_out
    assert "+2.04%" in html_out
    assert "-₹30.00" in html_out
    assert "-3.23%" in html_out
    assert "Locked Entry ₹" in html_out
    assert "Open P&amp;L" in html_out
    assert "<td class='pt-num pt-nt'>–</td>" in html_out
