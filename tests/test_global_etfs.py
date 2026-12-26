"""Tests for Global ETFs scoring, live refresh fallback, HTML rendering, and dashboard wiring."""
from __future__ import annotations

import datetime as dt
import json
import os
import re

import global_etfs as GE
import global_etfs_view as GEV
import guest_view as GV

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE_PATH = os.path.join(ROOT, "config", "global_etfs.json")


def _load_baseline():
    with open(BASELINE_PATH, encoding="utf-8") as f:
        return json.load(f)


def test_baseline_has_30_eur_ucits_etfs():
    base = _load_baseline()
    assert base["etf_count"] == 30
    assert len(base["etfs"]) == 30
    ranks = [x["rank"] for x in base["etfs"]]
    assert ranks == list(range(1, 31))
    assert all(x["yahoo_ticker"].endswith(".DE") for x in base["etfs"])
    assert all(x["yahoo_url"].startswith("https://finance.yahoo.com/quote/") for x in base["etfs"])
    assert all(x["justetf_url"].startswith("https://www.justetf.com/en/etf-profile.html?isin=") for x in base["etfs"])


def test_scoring_formula_matches_baseline_30_etfs():
    base = _load_baseline()
    for row in base["etfs"]:
        scored = GE.score_etf(row)
        # Baseline CAGRs are stored rounded to 0.1%, so recomputed score must be within 0.15 pts
        assert abs(scored["score"] - row["score"]) <= 0.15, (
            f"{row['ticker']}: got {scored['score']} vs baseline {row['score']}"
        )
        assert scored["verdict"] == row["verdict"], (
            f"{row['ticker']}: got verdict {scored['verdict']} vs {row['verdict']}"
        )
        for k in ("compounding", "momentum", "risk", "cost", "structure"):
            assert abs(scored["subscores"][k] - row["subscores"][k]) <= 0.2, (
                f"{row['ticker']} subscore {k}: {scored['subscores'][k]} vs {row['subscores'][k]}"
            )


def test_top_5_order_and_verdicts_match_spec():
    base = _load_baseline()
    top5 = [(x["rank"], x["ticker"], x["score"], x["verdict"]) for x in base["etfs"][:5]]
    assert top5 == [
        (1, "XDWT", 88.8, "Top Pick"),
        (2, "SXRV", 83.8, "Top Pick"),
        (3, "FLXK", 78.5, "Top Pick"),
        (4, "SXR8", 74.9, "Top Pick"),
        (5, "FLXT", 73.0, "Top Pick"),
    ]


def test_young_fund_caps_prevent_leapfrogging():
    young = {
        "ticker": "NEW1",
        "ter_pct": 0.10,
        "aum_eur_m": 6000,
        "replication": "Physical",
        "role": "Growth / Factor",
        "yahoo_history_start": "2024-06-01",
        "last_price_date": "2026-12-23",
        "cagr_10y_pct": None,
        "cagr_5y_pct": None,
        "cagr_3y_pct": None,
        "cagr_since_launch_pct": 40.0,
        "max_dd_pct": -10.0,
    }
    scored = GE.score_etf(young)
    assert scored["subscores"]["compounding"] <= 20.0
    assert scored["subscores"]["momentum"] <= 15.0
    assert scored["subscores"]["risk"] <= 12.5


def test_offline_and_failed_fetch_graceful_fallback(tmp_path):
    out_offline = tmp_path / "offline.json"
    res_off = GE.refresh(baseline_path=BASELINE_PATH, out_path=str(out_offline), offline=True)
    assert res_off["etf_count"] == 30
    assert res_off["live_count"] == 0
    assert res_off["fallback_count"] == 30
    assert res_off["etfs"][0]["ticker"] == "XDWT"
    assert res_off["etfs"][0]["data_source"] == "baseline"
    assert out_offline.exists()

    def boom(_ticker: str):
        raise RuntimeError("network down")

    out_fail = tmp_path / "fail.json"
    res_fail = GE.refresh(baseline_path=BASELINE_PATH, out_path=str(out_fail), offline=False, fetcher=boom)
    assert res_fail["etf_count"] == 30
    assert res_fail["live_count"] == 0
    assert res_fail["fallback_count"] == 30
    assert [x["ticker"] for x in res_fail["etfs"][:5]] == ["XDWT", "SXRV", "FLXK", "SXR8", "FLXT"]


def test_live_refresh_recomputes_metrics_and_ranks(tmp_path):
    # Build a synthetic 11-year daily series (~15% CAGR, -20% mid drawdown) for SXR8.DE only
    start = dt.date(2015, 12, 23)
    end = dt.date(2026, 12, 23)
    dates = []
    closes = []
    cur = start
    px = 100.0
    daily_g = (1.15) ** (1.0 / 252.0)
    while cur <= end:
        if cur.weekday() < 5:
            dates.append(cur)
            # Inject a 20% drawdown in March 2020
            if dt.date(2020, 3, 1) <= cur <= dt.date(2020, 3, 31):
                closes.append(px * 0.80)
            else:
                closes.append(px)
            px *= daily_g
        cur += dt.timedelta(days=1)

    def fake_fetcher(yticker: str):
        if yticker == "SXR8.DE":
            return dates, closes
        return None  # All other 29 fall back to baseline

    out = tmp_path / "mixed.json"
    res = GE.refresh(baseline_path=BASELINE_PATH, out_path=str(out), offline=False, fetcher=fake_fetcher)
    assert res["live_count"] == 1
    assert res["fallback_count"] == 29
    sxr8 = next(x for x in res["etfs"] if x["ticker"] == "SXR8")
    assert sxr8["data_source"] == "live"
    assert 13.5 <= sxr8["cagr_10y_pct"] <= 16.5
    assert -25.0 <= sxr8["max_dd_pct"] <= -18.0
    assert sxr8["score"] > 75.0
    assert [x["rank"] for x in res["etfs"]] == list(range(1, 31))


def test_html_render_contains_all_columns_links_pills_and_methodology():
    data = GE.load_data(ROOT)
    html_out = GEV.render(data, panel_id="us")

    # Required columns
    for col in (
        "Rank",
        "Score",
        "Ticker",
        "Name",
        "Region / Country",
        "Role",
        "TER %",
        "AUM",
        "Replication",
        "2026 YTD",
        "1Y",
        "3Y CAGR",
        "5Y CAGR",
        "10Y CAGR",
        "Since-Launch CAGR",
        "10Y MaxDD",
        "Verdict",
    ):
        assert f">{col}</th>" in html_out, f"Missing column header: {col}"

    # Role filter pills
    for role in ("All (30)", "Core", "Growth / Factor", "Core / Regional", "Regional / Country Satellite"):
        assert role in html_out

    # Clickable Yahoo + JustETF links for all 30 ETFs
    for x in data["etfs"]:
        assert x["yahoo_url"] in html_out
        assert x["justetf_url"] in html_out
        assert f">{x['ticker']}</a>" in html_out

    # All 5 verdict badges present across the 30 ETFs
    for v in ("Top Pick", "Core Hold", "Strong Satellite", "Watch / Cyclical", "Avoid / High Fee"):
        assert v in html_out

    # Methodology footnote & no broken placeholders
    assert "Long-term compounding (35%)" in html_out
    assert "Risk control (20%)" in html_out
    assert not any(bad in html_out for bad in ("undefined", "nan%", ">None<"))

    # Guest leak check safety (no owner holdings or position sizes)
    assert GV.leak_check(html_out, {"NVDA": {}, "ARM": {}}, {}, lambda t: {"NVDA": "NVIDIA", "ARM": "Arm"}.get(t)) == []


def test_dashboard_and_pipeline_wiring():
    s3_src = open(os.path.join(ROOT, "s3_dashboard.py"), encoding="utf-8").read()
    assert "import global_etfs as GE, global_etfs_view as GEV" in s3_src
    assert "GETF=GE.load_data(ROOT)" in s3_src
    assert "('ge','Global ETFs',GEV.render(GETF,panel_id='us'))" in s3_src
    assert "('ge','Global ETFs',GEV.render(GETF,panel_id='in'))" in s3_src

    run_all_src = open(os.path.join(ROOT, "run_all.sh"), encoding="utf-8").read()
    assert "$PY global_etfs.py || true" in run_all_src
