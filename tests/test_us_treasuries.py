from __future__ import annotations

import datetime as dt
import json
import os
import re
import urllib.error

import global_etfs as GE
import global_etfs_view as GEV
import guest_view as GV
import us_treasuries as UST

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE_PATH = os.path.join(ROOT, "config", "global_etfs.json")

SAMPLE_CSV = (
    "\ufeffDate,\"1 Mo\",\"1.5 Month\",\"2 Mo\",\"3 Mo\",\"4 Mo\",\"6 Mo\",\"1 Yr\",\"2 Yr\",\"3 Yr\",\"5 Yr\",\"7 Yr\",\"10 Yr\",\"20 Yr\",\"30 Yr\"\n"
    "12/28/2026,4.36,4.45,4.49,4.50,4.57,4.64,4.75,4.85,4.85,4.87,4.94,5.04,5.47,5.44\n"
    "12/29/2026,4.34,4.43,4.45,4.47,4.57,4.63,4.75,4.85,4.86,4.89,4.97,5.07,5.49,5.46\n"
    "12/24/2026,4.35,4.44,4.48,4.46,4.57,4.66,4.77,4.85,4.85,4.86,4.93,5.04,5.46,5.43\n"
)


class _Resp:
    def __init__(self, body: str):
        self._b = body.encode("utf-8")

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _series(start: dt.date, n: int, v0: float, step: float):
    dates = [start + dt.timedelta(days=i) for i in range(n)]
    return dates, [v0 + i * step for i in range(n)]


def test_parse_treasury_csv_picks_latest_row_and_tenors():
    parsed = UST.parse_treasury_curve_csv(SAMPLE_CSV)
    assert parsed is not None
    assert parsed["as_of"] == "2026-12-29"
    assert parsed["yields"] == {
        "1M": 4.34, "3M": 4.47, "6M": 4.63, "1Y": 4.75, "2Y": 4.85,
        "5Y": 4.89, "10Y": 5.07, "20Y": 5.49, "30Y": 5.46,
    }


def test_parse_treasury_csv_handles_missing_and_bad_values():
    assert UST.parse_treasury_curve_csv("") is None
    assert UST.parse_treasury_curve_csv("<html>Access denied</html>") is None
    # N/A tenor is skipped, out-of-range values rejected, rows without 3M/10Y ignored
    csv_text = (
        "Date,1 Mo,3 Mo,6 Mo,1 Yr,2 Yr,5 Yr,10 Yr,20 Yr,30 Yr\n"
        "01/02/2026,N/A,4.10,4.20,4.30,4.40,4.50,4.60,4.90,99.0\n"
        "01/05/2026,4.00,,4.20,4.30,4.40,4.50,4.60,4.90,4.80\n"
    )
    parsed = UST.parse_treasury_curve_csv(csv_text)
    assert parsed["as_of"] == "2026-01-02"
    assert "1M" not in parsed["yields"] and "30Y" not in parsed["yields"]
    assert parsed["yields"]["3M"] == 4.10


def test_fetch_treasury_curve_live_and_previous_year_fallback():
    urls = []

    def opener(req, timeout=10):
        urls.append(req.full_url)
        if "/2027/" in req.full_url:
            return _Resp("Date,1 Mo\n")  # early January: header only, no rows yet
        return _Resp(SAMPLE_CSV)

    out = UST.fetch_treasury_curve({"yields": {"3M": 1.0}}, opener=opener, today=dt.date(2027, 1, 2))
    assert out["live_refreshed"] is True
    assert out["as_of"] == "2026-12-29"
    assert out["yields"]["10Y"] == 5.07
    assert any("/2027/" in u for u in urls) and any("/2026/" in u for u in urls)
    assert all("type=daily_treasury_yield_curve" in u and "_format=csv" in u for u in urls)


def test_fetch_treasury_curve_network_failure_falls_back_to_baseline():
    base = json.load(open(BASELINE_PATH, encoding="utf-8"))["us_treasuries"]["curve"]

    def boom(req, timeout=10):
        raise urllib.error.URLError("down")

    out = UST.fetch_treasury_curve(base, opener=boom, today=dt.date(2026, 12, 30))
    assert out["live_refreshed"] is False
    assert out["yields"] == base["yields"]
    assert out["as_of"] == base["as_of"]


def test_baseline_us_treasuries_structure_and_verified_fields():
    base = json.load(open(BASELINE_PATH, encoding="utf-8"))
    ust = base["us_treasuries"]
    assert ust["curve"]["yields"] == {
        "1M": 4.34, "3M": 4.47, "6M": 4.63, "1Y": 4.75, "2Y": 4.85,
        "5Y": 4.89, "10Y": 5.07, "20Y": 5.49, "30Y": 5.46,
    }
    etfs = ust["etfs"]
    assert 6 <= len(etfs) <= 10
    isins = [x["isin"] for x in etfs]
    assert len(set(isins)) == len(isins)
    for x in etfs:
        assert re.fullmatch(r"IE[0-9A-Z]{9}[0-9]", x["isin"]), x["isin"]
        assert x["fx_profile"] == "USD unhedged"
        assert x["justetf_url"].endswith(x["isin"])
        assert 0 < x["ter_pct"] <= 0.25
    assert {"IB01", "IBTA", "CSBGU7", "CSBGU0", "DTLA"} <= {x["ticker"] for x in etfs}
    # Hedged fund lives in the debt section, not here
    assert "PR1H" not in {x["ticker"] for x in etfs}


def test_refresh_us_treasuries_live_fetch_and_eur_conversion():
    section = json.load(open(BASELINE_PATH, encoding="utf-8"))["us_treasuries"]
    start = dt.date(2025, 12, 1)

    def fetcher(t):
        if t == "EURUSD=X":
            # EURUSD from 1.20 down to 1.08 => USD +11.1% vs EUR
            d, _ = _series(start, 400, 0, 0)
            return d, [1.20 if x < dt.date(2026, 6, 1) else 1.08 for x in d]
        if t == "IB01.L":
            return _series(start, 400, 100.0, 0.01)
        return None  # others fall back

    res = UST.refresh_us_treasuries(
        section, offline=False, fetcher=fetcher,
        curve_fetcher=lambda fb: dict(fb, live_refreshed=True, as_of="2027-01-04"),
    )
    assert res["curve"]["live_refreshed"] is True
    ib01 = next(x for x in res["etfs"] if x["ticker"] == "IB01")
    assert ib01["data_source"] == "live"
    end_d = start + dt.timedelta(days=399)
    start_d = end_d.replace(year=end_d.year - 1)
    v_start = 100.0 + (start_d - start).days * 0.01
    v_end = 100.0 + 399 * 0.01
    exp_usd = round((v_end / v_start - 1) * 100, 2)
    assert ib01["return_1y_usd_pct"] == exp_usd
    assert ib01["return_1y_eur_pct"] == round(((1 + exp_usd / 100) * 1.20 / 1.08 - 1) * 100, 2)
    assert res["fx"]["data_source"] == "live"
    assert res["live_count"] == 1
    assert res["fallback_count"] == len(res["etfs"]) - 1
    dtla = next(x for x in res["etfs"] if x["ticker"] == "DTLA")
    base_dtla = next(x for x in section["etfs"] if x["ticker"] == "DTLA")
    assert dtla["data_source"] == "baseline"
    assert dtla["return_1y_eur_pct"] == base_dtla["return_1y_eur_pct"]


def test_refresh_us_treasuries_offline_and_failures_use_baseline():
    section = json.load(open(BASELINE_PATH, encoding="utf-8"))["us_treasuries"]

    def boom(_t):
        raise AssertionError("no network offline")

    off = UST.refresh_us_treasuries(section, offline=True, fetcher=boom, curve_fetcher=boom)
    assert off["curve"]["live_refreshed"] is False
    assert off["curve"]["yields"] == section["curve"]["yields"]
    assert off["live_count"] == 0

    def err(_x):
        raise RuntimeError("down")

    fail = UST.refresh_us_treasuries(section, offline=False, fetcher=err, curve_fetcher=err)
    assert fail["curve"]["live_refreshed"] is False
    assert fail["curve"]["yields"]["10Y"] == 5.07
    assert all(x["data_source"] == "baseline" for x in fail["etfs"])


def test_global_refresh_includes_us_treasuries_and_load_data_fallback(tmp_path):
    res = GE.refresh(baseline_path=BASELINE_PATH, out_path=str(tmp_path / "o.json"), offline=True)
    ust = res["us_treasuries"]
    assert ust["etf_count"] == len(ust["etfs"]) >= 6
    assert ust["curve"]["live_refreshed"] is False

    # Old cache without us_treasuries: load_data fills it from the baseline
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True)
    (root / "config").mkdir()
    cache = {k: v for k, v in res.items() if k != "us_treasuries"}
    (root / "data" / "global_etfs.json").write_text(json.dumps(cache), encoding="utf-8")
    (root / "config" / "global_etfs.json").write_text(open(BASELINE_PATH, encoding="utf-8").read(), encoding="utf-8")
    loaded = GE.load_data(str(root))
    assert loaded["us_treasuries"]["curve"]["yields"]["3M"] == 4.47


def test_us_treasuries_html_render():
    data = GE.refresh(baseline_path=BASELINE_PATH, out_path=None, offline=True)
    html_out = GEV.render(data, panel_id="us")
    assert "id='ge_ust_us'" in html_out
    assert "href='#ge_ust_us'" in html_out
    assert "US Treasuries (unhedged USD)" in html_out
    for tenor, val in (("1M", "4.34%"), ("3M", "4.47%"), ("10Y", "5.07%"), ("30Y", "5.46%")):
        assert f"<th class=ge-num>{tenor}</th>" in html_out
        assert val in html_out
    for tk in ("IB01", "ZPR1", "IBTA", "CSBGU7", "CSBGU0", "DTLA", "PR1H", "ERNX", "XEON"):
        assert tk in html_out
    assert "IE00BGSF1X88" in html_out
    assert "3m Euribor" in html_out and "€STR" in html_out
    assert "PRIIPs" in html_out and "SGOV" in html_out
    assert "30% up to €30,000" in html_out and "34%" in html_out
    assert "not investment advice" in html_out
    low = html_out.lower()
    for bad in ("strong buy", "buy now", "sell now", "price target"):
        assert bad not in low
    assert GV.leak_check(html_out, {"NVDA": {}}, {}, lambda t: {"NVDA": "NVIDIA"}.get(t)) == []
    # Section absent when no data
    assert GEV._render_us_treasuries({}, {}, "us") == ""
