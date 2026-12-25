"""Unit tests for the standalone public Paper Trade page (US + India, no password)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import india_view as IV
import india_paper_trade as IPT
import paper_trade as PT
import paper_trade_public as PTP
from tests.test_paper_trade import _synthetic_data as _us_data
from tests.test_india_paper_trade import _synthetic_india_data as _in_data

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_public_paper_trade_renders_us_and_india_without_private_leaks():
    paper_us = PT.run_paper_strategy(_us_data(), use_parquet_prices=False)
    paper_in = IPT.run_india_paper_strategy(data=_in_data(), use_parquet_prices=False)

    guest_rf = "<button id=rf class=lo>Refresh now</button><script>fetch('/api/refresh',{method:'POST',headers:{'X-Refresh':'1'}})</script>"
    page = PTP.render_page(
        paper_us,
        paper_in,
        build_id="2026-12-25T14:55:00Z",
        last_run="2026-12-25 16:55 EET",
        slot="manual",
        data_date="2026-12-24",
        guest_refresh_html=guest_rf,
        switch_css=IV.SWITCH_CSS,
    )

    # Contains both US and India Paper Trade views behind the US | India switcher
    assert "Stock desk · Paper Trade" in page
    assert "id=m_us" in page and "id=m_in" in page
    assert "id=pt-pos-table" in page
    assert "id=pi-pt-pos-table" in page
    assert "window.__ptInit" in page
    assert "window.__piPtInit" in page

    # Uses public auto-reload endpoint and clean public navigation
    assert "'/paper-trade/version.json'" in page or '"/paper-trade/version.json"' in page
    assert "href=/guest/" in page
    assert "href=/login" in page
    assert "method:'POST'" in page

    # Zero private portfolio/dashboard leaks
    assert PTP.leak_check(page) == []


def test_public_paper_trade_leak_check_catches_private_assets_and_endpoints():
    for bad in (
        "<img src=holdings.png>",
        "<img src=longterm.png>",
        "<p>Your holdings summary</p>",
        "<a href=/tabs/p_lt.html>Long-term</a>",
        "<script>fetch('/version.json')</script>",
        "<script>fetch('/api/refresh'+'?id=1')</script>",
        "heartbeat.json",
    ):
        assert PTP.leak_check(bad), f"Expected leak_check to flag: {bad}"


def test_s3_dashboard_and_workflow_wire_public_paper_trade_cleanly():
    s3_src = open(os.path.join(ROOT, "s3_dashboard.py"), encoding="utf-8").read()
    assert "import paper_trade_public as PTP" in s3_src
    assert 'dashboard/paper-trade' in s3_src
    assert "PTP.leak_check(pt_pub_html)" in s3_src
    assert "href=/paper-trade/" in s3_src

    wf_src = open(os.path.join(ROOT, ".github", "workflows", "stock-desk.yml"), encoding="utf-8").read()
    assert "dashboard/paper-trade/index.html" in wf_src
