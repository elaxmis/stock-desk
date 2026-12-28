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


def test_debt_parking_baseline_structure_and_benchmarks():
    base = _load_baseline()
    dp = base.get("debt_parking") or {}
    bm = dp.get("benchmarks") or {}
    assert bm["euribor_3m_pct"] == 2.971
    assert bm["euribor_12m_pct"] == 3.369
    assert bm["estr_pct"] == 2.697
    etfs = dp.get("etfs") or []
    assert dp["etf_count"] == len(etfs) == 10
    assert [x["rank"] for x in etfs] == list(range(1, 11))
    assert all(x["yahoo_ticker"].endswith(".DE") for x in etfs)
    assert all(x["yahoo_url"].startswith("https://finance.yahoo.com/quote/") for x in etfs)
    assert all(x["justetf_url"].startswith("https://www.justetf.com/en/etf-profile.html?isin=") for x in etfs)
    # Must include at least 2 EUR-hedged global/US short-duration bond ETFs
    hedged = [x for x in etfs if x.get("fx_profile") == "EUR-Hedged"]
    assert len(hedged) >= 2
    assert {x["ticker"] for x in hedged} >= {"PR1H", "CEBU"}


def test_debt_scoring_formula_matches_baseline_and_spread():
    base = _load_baseline()
    dp = base["debt_parking"]
    euribor_3m = float(dp["benchmarks"]["euribor_3m_pct"])
    for row in dp["etfs"]:
        scored = GE.score_debt_etf(row, euribor_3m_pct=euribor_3m)
        assert abs(scored["score"] - float(row["score"])) <= 0.11, (row["ticker"], scored["score"], row["score"])
        assert scored["verdict"] == row["verdict"], (row["ticker"], scored["verdict"], row["verdict"])
        expected_spread = round(float(row["cagr_1y_pct"]) - euribor_3m, 2)
        assert scored["spread_vs_euribor_3m_pct"] == expected_spread
        # Subscores sum to composite score
        sub = scored["subscores"]
        assert abs(sum(sub.values()) - scored["score"]) <= 0.11
    # High-yield crash fund must not rank in top 5
    euha = next(x for x in dp["etfs"] if x["ticker"] == "EUHA")
    assert euha["rank"] == 10
    assert euha["verdict"] == "Higher Yield / Watch DD"


def test_debt_refresh_offline_and_live_fallback(tmp_path):
    out_file = str(tmp_path / "global_etfs.json")
    # Offline preserves baseline debt_parking cleanly
    res = GE.refresh(baseline_path=BASELINE_PATH, out_path=out_file, offline=True)
    dp = res["debt_parking"]
    assert dp["etf_count"] == 10
    assert dp["live_count"] == 0
    assert dp["fallback_count"] == 10
    assert all(x["data_source"] == "baseline" for x in dp["etfs"])

    # Mock live fetcher for one debt ticker (XEON.DE) -> live=1, fallback=9
    today = dt.date(2026, 12, 23)
    dates = [today - dt.timedelta(days=i) for i in range(1500, -1, -1)]
    # Smooth +3.1%/yr series with zero drawdown
    closes = [100.0 * (1.031 ** (i / 365.25)) for i in range(len(dates))]

    def _fake_fetch(tk: str):
        return (dates, closes) if tk == "XEON.DE" else None

    res2 = GE.refresh(baseline_path=BASELINE_PATH, out_path=out_file, offline=False, fetcher=_fake_fetch)
    dp2 = res2["debt_parking"]
    assert dp2["live_count"] == 1
    assert dp2["fallback_count"] == 9
    xeon = next(x for x in dp2["etfs"] if x["ticker"] == "XEON")
    assert xeon["data_source"] == "live"
    assert xeon["spread_vs_euribor_3m_pct"] > 0.0
    assert xeon["max_dd_3y_pct"] == 0.0


def test_debt_parking_html_rendering_and_leak_safety():
    base = _load_baseline()
    html_out = GEV.render(base, panel_id="us")
    assert "EUR Idle Cash &amp; Debt Parking (vs. Euribor)" in html_out
    assert "Jump to EUR Idle Cash &amp; Debt Parking" in html_out
    assert "2.971%" in html_out  # 3m Euribor
    assert "3.369%" in html_out  # 12m Euribor
    assert "2.697%" in html_out  # ECB ESTR
    assert "Debt Parking selection framework" in html_out
    for tk in ("ERNX", "LYOR", "XG01", "XEON", "PR1H", "FRNE", "PJSR", "LYQ2", "CEBU", "EUHA"):
        assert f">{tk}<" in html_out
    # Leak safety: never expose private/guest/portfolio secrets
    for bad in ("CLOUDFLARE_API_TOKEN", "DASHBOARD_PASSWORD", "GH_DISPATCH_TOKEN", "GUEST_PASSWORD"):
        assert bad not in html_out


class _FakeHTTPResponse:
    def __init__(self, body: str):
        self._data = body.encode("utf-8")

    def read(self) -> bytes:
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


_SAMPLE_EURIBOR_HTML = """
<html><body>
<table class="table table-striped">
  <thead><tr><th></th><th class="text-right">29/12/2026</th><th class="text-right">24/12/2026</th></tr></thead>
  <tbody>
    <tr><th><a href="/en/current-euribor-rates/5/euribor-rate-1-week/">Euribor 1 week</a></th>
        <td class="text-right">2.641 %</td><td class="text-right">2.600 %</td></tr>
    <tr><th><a href="/en/current-euribor-rates/2/euribor-rate-3-months/">Euribor 3 months</a></th>
        <td class="text-right">3.125 %</td><td class="text-right">2.971 %</td></tr>
    <tr><th><a href="/en/current-euribor-rates/4/euribor-rate-12-months/">Euribor 12 months</a></th>
        <td class="text-right">3.480 %</td><td class="text-right">3.369 %</td></tr>
  </tbody>
</table>
</body></html>
"""

_SAMPLE_ECB_ESTR_CSV = (
    "KEY,FREQ,TIME_PERIOD,OBS_VALUE\n"
    "EST.B.EU000A2X2A25.WT,B,2026-12-28,2.815\n"
)


def test_fetch_live_euro_benchmarks_parses_live_responses_and_rescores_debt_etfs(tmp_path):
    base = _load_baseline()
    seeded_bm = base["debt_parking"]["benchmarks"]

    def fake_opener(req, timeout=10):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "euribor-rates.eu" in url:
            return _FakeHTTPResponse(_SAMPLE_EURIBOR_HTML)
        if "data-api.ecb.europa.eu" in url:
            return _FakeHTTPResponse(_SAMPLE_ECB_ESTR_CSV)
        raise AssertionError(f"Unexpected URL: {url}")

    live_bm = GE.fetch_live_euro_benchmarks(seeded_bm, opener=fake_opener)
    assert live_bm["live_refreshed"] is True
    assert live_bm["euribor_3m_pct"] == 3.125
    assert live_bm["euribor_12m_pct"] == 3.48
    assert live_bm["estr_pct"] == 2.815
    assert live_bm["benchmark_date"] == "2026-12-29"
    assert live_bm["estr_date"] == "2026-12-28"
    assert live_bm["as_of"] == "2026-12-29"
    assert "euribor-rates.eu" in live_bm["source"]
    assert "ECB Data Portal" in live_bm["source"]

    # Refresh with live benchmarks updates debt ETF spreads & scores against the new 3m Euribor
    out_file = tmp_path / "global_etfs.json"
    res = GE.refresh(
        baseline_path=GE.BASELINE_PATH,
        out_path=str(out_file),
        offline=False,
        fetcher=lambda _t: None,
        benchmark_fetcher=lambda fb: GE.fetch_live_euro_benchmarks(fb, opener=fake_opener),
    )
    debt = res["debt_parking"]
    assert debt["benchmarks"]["euribor_3m_pct"] == 3.125
    assert debt["benchmarks"]["live_refreshed"] is True
    # Every debt ETF with a 1Y CAGR should have spread computed vs 3.125% (not baseline 2.971%)
    for row in debt["etfs"]:
        if row.get("cagr_1y_pct") is not None:
            expected_spread = round(float(row["cagr_1y_pct"]) - 3.125, 2)
            assert row["spread_vs_euribor_3m_pct"] == expected_spread

    # View renders updated rates, dates, and live badge
    html_out = GEV.render(res, panel_id="us")
    assert "3.125%" in html_out
    assert "3.480%" in html_out
    assert "2.815%" in html_out
    assert "2026-12-29" in html_out
    assert "Live Euribor/€STR" in html_out


def test_fetch_live_euro_benchmarks_partial_and_full_failure_fallback():
    base = _load_baseline()
    seeded_bm = base["debt_parking"]["benchmarks"]

    # Partial failure: Euribor fails, ECB €STR succeeds
    def partial_opener(req, timeout=10):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "euribor-rates.eu" in url:
            raise OSError("euribor host unreachable")
        return _FakeHTTPResponse(_SAMPLE_ECB_ESTR_CSV)

    partial_bm = GE.fetch_live_euro_benchmarks(seeded_bm, opener=partial_opener)
    assert partial_bm["live_refreshed"] is True
    assert partial_bm["euribor_3m_pct"] == seeded_bm["euribor_3m_pct"]
    assert partial_bm["euribor_12m_pct"] == seeded_bm["euribor_12m_pct"]
    assert partial_bm["benchmark_date"] == seeded_bm["benchmark_date"]
    assert partial_bm["estr_pct"] == 2.815
    assert partial_bm["estr_date"] == "2026-12-28"

    # Full failure + out-of-range garbage falls back cleanly without raising
    def full_fail_opener(req, timeout=10):
        raise TimeoutError("network timeout")

    fallback_bm = GE.fetch_live_euro_benchmarks(seeded_bm, opener=full_fail_opener)
    assert fallback_bm["live_refreshed"] is False
    assert fallback_bm["euribor_3m_pct"] == seeded_bm["euribor_3m_pct"]
    assert fallback_bm["euribor_12m_pct"] == seeded_bm["euribor_12m_pct"]
    assert fallback_bm["estr_pct"] == seeded_bm["estr_pct"]
    assert fallback_bm["source"] == "baseline"

    # Out-of-range rate values are rejected and fall back to seeded values
    bad_csv = "KEY,TIME_PERIOD,OBS_VALUE\nEST.B.EU000A2X2A25.WT,2026-12-28,99.5\n"
    assert GE._parse_ecb_estr_csv(bad_csv) is None


def test_refresh_offline_skips_benchmark_network_calls(tmp_path, monkeypatch):
    called = {"yahoo": 0, "bench": 0}

    def boom_yahoo(_t):
        called["yahoo"] += 1
        raise AssertionError("Yahoo fetcher should not run offline")

    def boom_bench(_fb):
        called["bench"] += 1
        raise AssertionError("Benchmark fetcher should not run offline")

    out_file = tmp_path / "offline.json"
    res = GE.refresh(
        baseline_path=GE.BASELINE_PATH,
        out_path=str(out_file),
        offline=True,
        fetcher=boom_yahoo,
        benchmark_fetcher=boom_bench,
    )
    assert called == {"yahoo": 0, "bench": 0}
    assert res["debt_parking"]["benchmarks"]["live_refreshed"] is False

    # Also verify STOCK_DESK_OFFLINE=1 skips network calls even when offline=False
    monkeypatch.setenv("STOCK_DESK_OFFLINE", "1")
    res_env = GE.refresh(
        baseline_path=GE.BASELINE_PATH,
        out_path=str(tmp_path / "offline_env.json"),
        offline=False,
        fetcher=boom_yahoo,
        benchmark_fetcher=boom_bench,
    )
    assert called == {"yahoo": 0, "bench": 0}
    assert res_env["debt_parking"]["benchmarks"]["live_refreshed"] is False
def test_fetch_yahoo_series_uses_stockdesk_ua_and_parses_chart():
    seen_ua = []
    ts_base = 1700000000
    payload = {
        "chart": {
            "result": [
                {
                    "timestamp": [ts_base + i * 86400 for i in range(25)],
                    "indicators": {
                        "adjclose": [{"adjclose": [100.0 + i * 0.5 for i in range(25)]}]
                    },
                }
            ]
        }
    }

    def fake_opener(req, timeout=15):
        seen_ua.append(req.get_header("User-agent"))
        return _FakeHTTPResponse(json.dumps(payload))

    res = GE.fetch_yahoo_series("EUNL.DE", opener=fake_opener)
    assert res is not None
    dates, vals = res
    assert len(dates) == 25 and len(vals) == 25
    assert seen_ua == [GE.YAHOO_UA]
    assert "StockDesk" in seen_ua[0]

    def fail_opener(req, timeout=15):
        raise OSError("429 simulated")

    assert GE.fetch_yahoo_series("EUNL.DE", opener=fail_opener) is None
