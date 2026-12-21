"""Unit tests for persistent US and India Paper Trade ledgers, mark-to-market P&L, exits, and rebalancing."""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import paper_ledger as PL
import paper_trade as PT
import paper_trade_view as PTV
import india_paper_trade as IPT
import india_paper_trade_view as IPTV
from tests.test_paper_trade import _synthetic_data as _us_data
from tests.test_india_paper_trade import _synthetic_india_data as _in_data


def test_ledger_round_trip_and_corrupt_handling(tmp_path):
    p = str(tmp_path / "ledger_us.json")
    assert PL.load_ledger(p, expected_market="US") is None

    led = PL.new_ledger("US", "USD", 100_000.0, "2026-12-18", 1.08)
    led["open_positions"].append({"ticker": "SWG1", "entry_price": 100.0, "shares": 50.0})
    PL.save_ledger(led, p)

    loaded = PL.load_ledger(p, expected_market="US")
    assert loaded is not None
    assert loaded["market"] == "US"
    assert loaded["starting_budget_eur"] == 100_000.0
    assert loaded["open_positions"][0]["ticker"] == "SWG1"

    # Market mismatch returns None
    assert PL.load_ledger(p, expected_market="IN") is None

    # Corrupt JSON returns None instead of crashing
    with open(p, "w", encoding="utf-8") as f:
        f.write("{corrupt json")
    assert PL.load_ledger(p, expected_market="US") is None

    # Days held helper
    assert PL.days_held("2026-12-18", "2026-12-21") == 3
    assert PL.days_held("2026-12-21", "2026-12-18") == 0


def test_us_persistence_mark_to_market_gains_and_losses(tmp_path):
    ledger_file = str(tmp_path / "paper_trade_us.json")
    d1 = _us_data()

    # Run 1: Seed portfolio on 2026-12-18
    r1 = PT.run_paper_strategy(d1, use_parquet_prices=False, ledger_path=ledger_file, as_of_date="2026-12-18")
    assert os.path.exists(ledger_file)
    assert r1["summary"]["run_count"] == 1
    assert r1["summary"]["inception_date"] == "2026-12-18"
    assert r1["summary"]["open_pnl_eur"] == 0.0
    assert r1["summary"]["persisted"] is True
    assert len(r1["positions"]) >= 6

    locked_map = {
        p["ticker"]: (p["entry_date"], p["entry"], p["entry_fx"], p["shares"], p["cost_eur"], p["stop"], p["target"])
        for p in r1["positions"]
    }

    # Run 2: Next trading day (2026-12-21) with real price moves (up & down, within stop/target)
    d2 = copy.deepcopy(d1)
    # Move SWG1 up +6% (entry 100, stop 93, target 115 -> 106 stays open with gain)
    for row in d2["results"]["setups"]:
        if row["ticker"] == "SWG1":
            row["entry"] = 106.0
    for row in d2["screens"]["US"]["traded"]:
        if row["ticker"] == "SWG1":
            row["close"] = 106.0
        elif row["ticker"] == "GOOG":
            # Move GOOG down -4% (entry 180 -> 172.80, above 7.5% stop 166.50 -> stays open with loss)
            row["close"] = 172.80
    d2["analysts"]["items"]["SWG1"]["close"] = 106.0
    d2["analysts"]["items"]["GOOG"]["close"] = 172.80
    d2["dividends"]["items"]["GOOG"]["price"] = 172.80

    r2 = PT.run_paper_strategy(d2, use_parquet_prices=False, ledger_path=ledger_file, as_of_date="2026-12-21")
    assert r2["summary"]["run_count"] == 2
    assert r2["summary"]["inception_date"] == "2026-12-18"

    pos_by_tk = {p["ticker"]: p for p in r2["positions"]}
    assert "SWG1" in pos_by_tk
    assert "GOOG" in pos_by_tk

    # Verify locked fields stayed identical
    for tk in ("SWG1", "GOOG"):
        p = pos_by_tk[tk]
        e_date, e_px, e_fx, sh, c_eur, stp, tgt = locked_map[tk]
        assert p["entry_date"] == e_date == "2026-12-18"
        assert p["entry"] == e_px
        assert p["entry_fx"] == e_fx
        assert p["shares"] == sh
        assert p["cost_eur"] == c_eur
        assert p["stop"] == stp
        assert p["target"] == tgt
        assert p["days_held"] == 3

    # Verify non-zero gain on SWG1 and non-zero loss on GOOG
    assert pos_by_tk["SWG1"]["current_price"] == 106.0
    assert pos_by_tk["SWG1"]["pnl_eur"] > 0
    assert pos_by_tk["SWG1"]["pnl_usd"] > 0
    assert pos_by_tk["SWG1"]["pnl_pct"] == 6.0

    assert pos_by_tk["GOOG"]["current_price"] == 172.80
    assert pos_by_tk["GOOG"]["pnl_eur"] < 0
    assert pos_by_tk["GOOG"]["pnl_usd"] < 0
    assert pos_by_tk["GOOG"]["pnl_pct"] == -4.0

    # Portfolio-level Open P&L and Equity reflect real market changes
    assert r2["summary"]["open_pnl_eur"] != 0.0
    expected_eq = round(r2["summary"]["cash_eur"] + r2["summary"]["market_value_eur"], 2)
    assert abs(r2["summary"]["total_equity_eur"] - expected_eq) <= 0.02

    # View renders non-zero P&L, entry date, days held, and closed trades section
    html_out = PTV.render(r2)
    assert "2026-12-18" in html_out
    assert "3d held" in html_out
    assert "Realized P&amp;L" in html_out
    assert "Closed Trades / Trade History" in html_out
    assert "Reset to Persisted" in html_out


def test_us_exits_realized_pnl_and_cash_redeployment(tmp_path):
    ledger_file = str(tmp_path / "paper_trade_us_exits.json")
    d1 = _us_data()
    r1 = PT.run_paper_strategy(d1, use_parquet_prices=False, ledger_path=ledger_file, as_of_date="2026-12-18")
    initial_tickers = {p["ticker"] for p in r1["positions"]}
    assert "SWG1" in initial_tickers
    assert "GOOG" in initial_tickers

    # Run 2: Trigger Target Hit on SWG1 (>= 115), Stop-Loss Hit on GOOG (<= stop),
    # and Fundamentals Avoid on another open equity position
    d2 = copy.deepcopy(d1)
    swg_target = next(p["target"] for p in r1["positions"] if p["ticker"] == "SWG1")
    goog_stop = next(p["stop"] for p in r1["positions"] if p["ticker"] == "GOOG")
    avoid_tk = next(
        p["ticker"] for p in r1["positions"]
        if p["asset_class"] == "Equity" and p["ticker"] not in ("SWG1", "GOOG")
    )

    # Set SWG1 above target, GOOG below stop, avoid_tk -> Avoid
    for row in d2["results"]["setups"]:
        if row["ticker"] == "SWG1":
            row["entry"] = swg_target + 3.0
    for row in d2["screens"]["US"]["traded"]:
        if row["ticker"] == "SWG1":
            row["close"] = swg_target + 3.0
        elif row["ticker"] == "GOOG":
            row["close"] = goog_stop - 2.0
    d2["analysts"]["items"]["SWG1"]["close"] = swg_target + 3.0
    d2["analysts"]["items"]["GOOG"]["close"] = goog_stop - 2.0
    d2["dividends"]["items"]["GOOG"]["price"] = goog_stop - 2.0
    d2["fundamentals"]["items"][avoid_tk]["sc"]["verdict"] = "Avoid"

    # Also add a brand-new qualifying candidate NEW1 so freed cash deploys into it
    d2["screens"]["US"]["traded"].append({"ticker": "NEW1", "name": "New Co 1", "sector": "Energy", "close": 50.0})
    d2["analysts"]["items"]["NEW1"] = {"currency": "USD", "n": 18, "mean": 1.5, "upside_pct": 25.0, "target": 62.5, "close": 50.0}
    d2["fundamentals"]["items"]["NEW1"] = {"market": "US", "name": "New Co 1", "sector": "Energy", "sc": {"verdict": "Strong", "score": 88.0}}

    r2 = PT.run_paper_strategy(d2, use_parquet_prices=False, ledger_path=ledger_file, as_of_date="2026-12-21")

    closed_by_tk = {t["ticker"]: t for t in r2["closed_trades"]}
    assert "SWG1" in closed_by_tk
    assert "GOOG" in closed_by_tk
    assert avoid_tk in closed_by_tk

    assert "Target hit" in closed_by_tk["SWG1"]["exit_reason"]
    assert closed_by_tk["SWG1"]["realized_pnl_eur"] > 0
    assert closed_by_tk["SWG1"]["days_held"] == 3

    assert "Stop-loss hit" in closed_by_tk["GOOG"]["exit_reason"]
    assert closed_by_tk["GOOG"]["realized_pnl_eur"] < 0

    assert "Rule exit" in closed_by_tk[avoid_tk]["exit_reason"]

    # Realized P&L matches sum of closed trades
    expected_realized = round(sum(t["realized_pnl_eur"] for t in r2["closed_trades"]), 2)
    assert abs(r2["summary"]["realized_pnl_eur"] - expected_realized) <= 0.02
    assert r2["summary"]["closed_trades_count"] == 3

    # Exited tickers were NOT immediately re-entered on the same run
    open_tks = {p["ticker"] for p in r2["positions"]}
    assert "SWG1" not in open_tks
    assert "GOOG" not in open_tks
    assert avoid_tk not in open_tks
    # Freed cash deployed into NEW1
    assert "NEW1" in open_tks
    new1_pos = next(p for p in r2["positions"] if p["ticker"] == "NEW1")
    assert new1_pos["entry_date"] == "2026-12-21"
    assert new1_pos["days_held"] == 0

    # Accounting identity: Total Equity - Starting Budget == Open P&L + Realized P&L
    delta_eq = round(r2["summary"]["total_equity_eur"] - r2["summary"]["starting_budget_eur"], 2)
    sum_pnl = round(r2["summary"]["open_pnl_eur"] + r2["summary"]["realized_pnl_eur"], 2)
    assert abs(delta_eq - sum_pnl) <= 0.05

    # Closed trades table renders cleanly
    html_out = PTV.render(r2)
    assert "id=pt-hist-table" in html_out
    assert "Target hit" in html_out
    assert "Stop-loss hit" in html_out


def test_us_fallback_price_lookup_when_open_ticker_drops_out_of_candidates(tmp_path):
    ledger_file = str(tmp_path / "paper_trade_us_fb.json")
    d1 = _us_data()
    r1 = PT.run_paper_strategy(d1, use_parquet_prices=False, ledger_path=ledger_file, as_of_date="2026-12-18")
    assert any(p["ticker"] == "GOOG" for p in r1["positions"])

    # Run 2: Remove GOOG from screens & analysts & fundamentals so it drops out of candidates,
    # leaving only dividends price at 189.0 (+5%)
    d2 = copy.deepcopy(d1)
    d2["screens"]["US"]["traded"] = [x for x in d2["screens"]["US"]["traded"] if x["ticker"] != "GOOG"]
    d2["analysts"]["items"].pop("GOOG", None)
    d2["fundamentals"]["items"].pop("GOOG", None)
    d2["dividends"]["items"]["GOOG"]["price"] = 189.0

    r2 = PT.run_paper_strategy(d2, use_parquet_prices=False, ledger_path=ledger_file, as_of_date="2026-12-21")
    goog = next(p for p in r2["positions"] if p["ticker"] == "GOOG")
    assert goog["current_price"] == 189.0
    assert goog["pnl_pct"] == 5.0
    assert goog["pnl_eur"] > 0


def test_india_persistence_mark_to_market_exits_and_redeployment(tmp_path):
    ledger_file = str(tmp_path / "paper_trade_in.json")
    d1 = _in_data()

    # Run 1: Seed India portfolio on 2026-12-18
    r1 = IPT.run_india_paper_strategy(data=d1, use_parquet_prices=False, ledger_path=ledger_file, as_of_date="2026-12-18")
    assert os.path.exists(ledger_file)
    assert r1["summary"]["run_count"] == 1
    assert r1["summary"]["open_pnl_eur"] == 0.0
    assert r1["summary"]["open_pnl_inr"] == 0.0
    assert any(p["ticker"] == "SWG1" for p in r1["positions"])

    swg1_r1 = next(p for p in r1["positions"] if p["ticker"] == "SWG1")
    eq_others = [p for p in r1["positions"] if p["asset_class"] == "Equity" and p["ticker"] != "SWG1"]
    assert len(eq_others) >= 2
    loser_tk = eq_others[0]["ticker"]
    stop_tk = eq_others[1]["ticker"]
    stop_px = eq_others[1]["stop"]

    # Run 2: 2026-12-21 — SWG1 rallies +5%, loser_tk drops -3%, stop_tk hits stop-loss
    d2 = copy.deepcopy(d1)
    for row in d2["results"]["setups"]:
        if row["ticker"] == "SWG1":
            row["entry"] = round(swg1_r1["entry"] * 1.05, 2)
    for row in d2["screens"]["IN"]["traded"]:
        tk_nse = row["ticker"].replace(".NS", "")
        if tk_nse == "SWG1":
            row["close"] = round(swg1_r1["entry"] * 1.05, 2)
        elif tk_nse == loser_tk:
            row["close"] = round(eq_others[0]["entry"] * 0.97, 2)
        elif tk_nse == stop_tk:
            row["close"] = round(stop_px - 10.0, 2)
    for tk, new_px in [
        ("SWG1", round(swg1_r1["entry"] * 1.05, 2)),
        (loser_tk, round(eq_others[0]["entry"] * 0.97, 2)),
        (stop_tk, round(stop_px - 10.0, 2)),
    ]:
        if f"{tk}.NS" in d2["analysts"]["items"]:
            d2["analysts"]["items"][f"{tk}.NS"]["close"] = new_px

    # Add a fresh India candidate NEWIN to absorb freed cash
    d2["screens"]["IN"]["traded"].append({"ticker": "NEWIN.NS", "name": "New India Co", "sector": "Energy", "close": 500.0})
    d2["analysts"]["items"]["NEWIN.NS"] = {"currency": "INR", "n": 15, "mean": 1.6, "upside_pct": 24.0, "target": 620.0, "close": 500.0}
    d2["fundamentals"]["items"]["NEWIN.NS"] = {"market": "IN", "name": "New India Co", "sector": "Energy", "sc": {"verdict": "Strong", "score": 87.0}}

    r2 = IPT.run_india_paper_strategy(data=d2, use_parquet_prices=False, ledger_path=ledger_file, as_of_date="2026-12-21")
    assert r2["summary"]["run_count"] == 2
    assert r2["summary"]["inception_date"] == "2026-12-18"

    pos_by_tk = {p["ticker"]: p for p in r2["positions"]}
    assert pos_by_tk["SWG1"]["entry"] == swg1_r1["entry"]
    assert pos_by_tk["SWG1"]["entry_date"] == "2026-12-18"
    assert pos_by_tk["SWG1"]["days_held"] == 3
    assert pos_by_tk["SWG1"]["pnl_eur"] > 0
    assert pos_by_tk["SWG1"]["pnl_inr"] > 0
    assert pos_by_tk["SWG1"]["pnl_pct"] == 5.0

    assert pos_by_tk[loser_tk]["pnl_eur"] < 0
    assert pos_by_tk[loser_tk]["pnl_inr"] < 0

    # Stop-loss exit recorded in closed_trades with negative Realized P&L
    closed_by_tk = {t["ticker"]: t for t in r2["closed_trades"]}
    assert stop_tk in closed_by_tk
    assert "Stop-loss hit" in closed_by_tk[stop_tk]["exit_reason"]
    assert closed_by_tk[stop_tk]["realized_pnl_eur"] < 0
    assert closed_by_tk[stop_tk]["realized_pnl_inr"] < 0
    assert r2["summary"]["realized_pnl_eur"] < 0
    assert r2["summary"]["closed_trades_count"] == 1

    # Whole NSE shares preserved on all open equity positions
    for p in r2["positions"]:
        if p["asset_class"] == "Equity":
            assert p["qty"] == float(int(p["qty"]))
            assert p["qty"] >= 1.0

    # Accounting identity: Total Equity - Starting Budget == Open P&L + Realized P&L
    delta_eq = round(r2["summary"]["total_equity_eur"] - r2["summary"]["starting_budget_eur"], 2)
    sum_pnl = round(r2["summary"]["open_pnl_eur"] + r2["summary"]["realized_pnl_eur"], 2)
    assert abs(delta_eq - sum_pnl) <= 0.05

    # India view renders persisted P&L, Realized P&L, Closed Trades table, and Reset to Persisted
    html_out = IPTV.render(r2)
    assert "id=pi-pt-hist-table" in html_out
    assert "2026-12-18" in html_out
    assert "3d held" in html_out
    assert "Realized P&amp;L" in html_out
    assert "Stop-loss hit" in html_out
    assert "Reset to Persisted" in html_out
