"""Unit and integration tests for India ETFs & NPS (Tier I) tab."""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from unittest import mock

import pytest

import india_etfs as IE
import india_etfs_view as IEV

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_baseline_schema_and_counts():
    data = IE.load_baseline()
    etfs = data["etfs"]
    debt = data["debt_parking"]["etfs"]
    nps = data["nps"]["funds"]

    assert len(etfs) == 24
    assert len(debt) == 11
    assert len(nps) == 40

    # All equity tickers unique and .NS
    eq_tickers = [x["ticker"] for x in etfs]
    assert len(eq_tickers) == len(set(eq_tickers))
    for x in etfs:
        assert x["yahoo_ticker"].endswith(".NS")
        assert x["role"] in IE.EQUITY_ROLES
        assert x["ter_pct"] > 0
        assert x["aum_inr_cr"] > 0

    # Debt benchmarks verified Dec 2026
    bm = data["debt_parking"]["benchmarks"]
    assert bm["rbi_repo_pct"] == pytest.approx(6.00)
    assert bm["tbill_91d_pct"] == pytest.approx(6.11)
    assert len({x["ticker"] for x in debt}) == len(debt)

    # NPS covers all 4 official categories E, C, G, A (10 PFMs each)
    cats = [f["category"] for f in nps]
    for c in ("E", "C", "G", "A"):
        assert cats.count(c) == 10


def test_equity_scoring_deterministic_and_ranked():
    data = IE.load_data(ROOT)
    etfs = data["etfs"]
    assert len(etfs) == 24
    scores = [x["score"] for x in etfs]
    assert scores == sorted(scores, reverse=True)
    for idx, x in enumerate(etfs, start=1):
        assert x["rank"] == idx
        assert 0.0 <= x["score"] <= 100.0
        assert x["verdict"] in IE.EQUITY_VERDICTS
        assert set(x["subscores"].keys()) == {"compounding", "momentum", "risk", "cost", "structure"}

    # SEBI overseas cap caveat applied to MON100 and MAFANG
    by_tk = {x["ticker"]: x for x in etfs}
    assert by_tk["MON100"]["sebi_overseas_cap_caveat"] is True
    assert by_tk["MAFANG"]["sebi_overseas_cap_caveat"] is True
    assert by_tk["NIFTYBEES"]["ter_pct"] == pytest.approx(0.04)


def test_debt_scoring_growth_vs_idcw_and_benchmarks():
    data = IE.load_data(ROOT)
    debt = data["debt_parking"]["etfs"]
    scores = [x["score"] for x in debt]
    assert scores == sorted(scores, reverse=True)

    by_tk = {x["ticker"]: x for x in debt}
    # Growth-NAV liquid ETFs outscore legacy Daily-IDCW LIQUIDBEES
    assert by_tk["LIQUIDCASE"]["score"] > by_tk["LIQUIDBEES"]["score"]
    assert by_tk["LIQUIDPLUS"]["score"] > by_tk["LIQUIDBEES"]["score"]
    assert by_tk["LIQUIDBEES"]["verdict"] == "Legacy / High Fee"
    assert by_tk["LIQUIDCASE"]["verdict"] == "Best Cash Park"
    assert by_tk["LIQUIDPLUS"]["verdict"] == "Best Cash Park"

    # Re-scoring responds dynamically to benchmark changes
    low_bm = IE.score_debt_etf(by_tk["LIQUIDCASE"], tbill_91d_pct=4.50, repo_rate_pct=4.25)
    high_bm = IE.score_debt_etf(by_tk["LIQUIDCASE"], tbill_91d_pct=7.50, repo_rate_pct=7.25)
    assert low_bm["score"] > high_bm["score"]


def test_nps_scoring_and_all_four_categories():
    data = IE.load_data(ROOT)
    funds = data["nps"]["funds"]
    assert len(funds) == 40

    for cat in ("E", "C", "G", "A"):
        group = [f for f in funds if f["category"] == cat]
        assert len(group) == 10
        assert [f["cat_rank"] for f in group] == list(range(1, 11))
        assert [f["score"] for f in group] == sorted([f["score"] for f in group], reverse=True)
        if cat == "A":
            assert all(f["verdict"] == "Merged (Historical)" for f in group)
        else:
            assert group[0]["verdict"] == "Top PFM"


def test_parse_nps_returns_html():
    sample_html = """
    <html><body><p>As of 24 Dec 2026</p>
    <h2>Scheme E (shares), Tier I: NAV and returns</h2>
    <table><thead><tr><th>Pension fund</th><th>NAV</th><th>1 year</th><th>3 years</th><th>5 years</th><th>7 years</th><th>10 years</th></tr></thead>
    <tbody>
      <tr><td>ICICI Prudential Pension Fund</td><td>₹75.9675</td><td>-1.43%</td><td>8.66%</td><td>11.28%</td><td>13.53%</td><td>13.71%</td></tr>
      <tr><td>NPS Trust's benchmark</td><td>—</td><td>-1.18%</td><td>8.07%</td><td>10.79%</td><td>13.41%</td><td>14.10%</td></tr>
    </tbody></table>
    <h2>Scheme E (shares), Tier II: NAV and returns</h2>
    <table><tr><td>ICICI Prudential Pension Fund</td><td>₹60.15</td><td>-1.10%</td><td>8.48%</td><td>11.29%</td><td>13.59%</td><td>13.77%</td></tr></table>
    </body></html>
    """
    parsed = IE.parse_nps_returns_html(sample_html)
    assert parsed["as_of"] == "2026-12-24"
    assert ("E", "ICICI Prudential") in parsed["funds"]
    assert parsed["funds"][("E", "ICICI Prudential")]["nav_inr"] == pytest.approx(75.9675)
    assert parsed["funds"][("E", "ICICI Prudential")]["ret_5y_pct"] == pytest.approx(11.28)
    assert parsed["benchmarks"]["E"]["ret_5y_pct"] == pytest.approx(10.79)


def test_compute_metrics_from_series():
    start = dt.date(2020, 1, 1)
    # Linearly rising series from 100 to 200 over ~6 years
    series = [(start + dt.timedelta(days=i * 30), 100.0 * (1.12 ** ((i * 30) / 365.25))) for i in range(74)]
    m = IE.compute_metrics_from_series(series, is_debt=False)
    assert m["cagr_1y_pct"] == pytest.approx(12.0, abs=0.2)
    assert m["cagr_3y_pct"] == pytest.approx(12.0, abs=0.2)
    assert m["cagr_5y_pct"] == pytest.approx(12.0, abs=0.2)
    assert m["max_dd_pct"] == pytest.approx(0.0)


def test_refresh_offline_and_mocked_live(tmp_path):
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    shutil.copy(IE.BASELINE_PATH, cfg_dir / "india_etfs.json")

    # Offline mode: zero live fetches, writes cache cleanly
    off = IE.refresh(str(tmp_path), offline=True)
    assert off["live_count"] == 0
    assert off["debt_parking"]["live_count"] == 0
    assert off["nps"]["live_count"] == 0
    assert (tmp_path / "data" / "india_etfs.json").exists()

    # Mocked live mode: Yahoo succeeds, NPS succeeds
    fake_series = [
        (dt.date(2021, 1, 1), 100.0),
        (dt.date(2023, 12, 24), 130.0),
        (dt.date(2025, 12, 24), 150.0),
        (dt.date(2026, 12, 24), 165.0),
    ]
    fake_nps = {
        "as_of": "2026-12-26",
        "funds": {("E", "ICICI Prudential"): {"nav_inr": 76.5, "ret_1y_pct": -0.5, "ret_3y_pct": 8.9, "ret_5y_pct": 11.5, "ret_10y_pct": 13.8}},
        "benchmarks": {"E": {"ret_1y_pct": -1.0, "ret_3y_pct": 8.1, "ret_5y_pct": 10.8, "ret_10y_pct": 14.1}},
    }
    with mock.patch.object(IE, "fetch_yahoo_series", return_value=fake_series), \
         mock.patch.object(IE, "fetch_live_nps_returns", return_value=fake_nps):
        live = IE.refresh(str(tmp_path), offline=False)

    assert live["live_count"] == 24
    assert live["debt_parking"]["live_count"] == 11
    assert live["nps"]["live_count"] == 1
    assert live["nps"]["as_of"] == "2026-12-26"

    # Mocked failure falls back cleanly to baseline without crashing
    with mock.patch.object(IE, "fetch_yahoo_series", return_value=None), \
         mock.patch.object(IE, "fetch_live_nps_returns", return_value=None):
        fb = IE.refresh(str(tmp_path), offline=False)
    assert fb["live_count"] == 0
    assert len(fb["etfs"]) == 24
    assert len(fb["nps"]["funds"]) == 40


def test_view_renders_all_three_sections_and_badges():
    data = IE.load_data(ROOT)
    html_out = IEV.render(data, panel_id="in")
    assert "India ETFs &amp; NPS (Tier I)" in html_out
    assert "NIFTYBEES" in html_out
    assert "LIQUIDCASE" in html_out
    assert "RBI Policy Repo:" in html_out
    assert "91-Day T-Bill:" in html_out
    assert "Best Indian NPS Funds" in html_out
    assert "no B or D categories" in html_out
    assert "Merged Jan 2026" in html_out
    assert "ICICI Prudential" in html_out
    assert "E · Equity" in html_out
    assert "C · Corporate Debt" in html_out
    assert "G · Govt Bonds" in html_out
    assert "A · Alternatives" in html_out
    assert "SEBI Cap" in html_out

    # Empty data handled gracefully
    assert "No India ETFs" in IEV.render({})


def test_s3_dashboard_wires_india_etfs_on_india_view_only():
    with open(os.path.join(ROOT, "s3_dashboard.py"), "r", encoding="utf-8") as fh:
        src = fh.read()
    assert "import india_etfs as IE, india_etfs_view as IEV" in src
    assert "IETF=IE.load_data(ROOT)" in src
    assert "('ie','India ETFs & NPS',IEV.render(IETF,panel_id='in'))" in src
    # US view does not register the India ETFs tab
    assert "IEV.render(IETF,panel_id='us')" not in src

    with open(os.path.join(ROOT, "run_all.sh"), "r", encoding="utf-8") as fh:
        sh = fh.read()
    assert "$PY india_etfs.py || true" in sh
