"""Regression tests for mobile / iPhone responsive layout, lazy tab fragments, frozen columns, and desktop scroll."""
import os
import re
import guest_view as GV
import paper_trade as PT
import paper_trade_view as PTV

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def test_viewport_meta_and_safe_area_padding():
    src = _read("s3_dashboard.py")
    assert 'name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"' in src
    assert "env(safe-area-inset-bottom" in src
    assert "env(safe-area-inset-left" in src
    assert "env(safe-area-inset-right" in src


def test_mobile_media_query_frozen_column_and_non_trapping_tables():
    src = _read("s3_dashboard.py")
    assert "@media (max-width:768px)" in src
    assert ".tw{max-height:none;overflow-y:visible;overflow-x:auto;-webkit-overflow-scrolling:touch;overscroll-behavior-x:contain" in src
    assert "td.stk,th.stk{position:sticky;left:0;z-index:3;background:#fff;min-width:72px;max-width:92px" in src
    assert "th.stk{z-index:4;background:#f0f0f0}" in src
    assert "overflow-x:clip" in src


def test_wider_desktop_container_and_top_scrollbar():
    s3 = _read("s3_dashboard.py")
    assert "max-width:min(1440px,96vw)" in s3
    assert ".tw-top-scroll{" in s3
    assert "overscroll-behavior-x:contain" in s3
    tjs = _read("dashboard_js/tables.js")
    assert "tw-top-scroll" in tjs
    assert "syncScrollbars" in tjs


def test_ios_16px_inputs_and_touch_targets():
    src = _read("s3_dashboard.py")
    assert ".fb select,.fb input,.pt-ctl select,.pt-ctl input{font-size:16px;min-height:40px" in src
    assert ".tabbar label{flex:0 0 auto;min-height:40px" in src
    assert ".topbar-act .lo{min-height:40px" in src
    pt_src = _read("paper_trade_view.py")
    assert "@media (max-width:720px)" in pt_src
    assert ".pt-ctl select{font-size:16px;min-height:40px" in pt_src
    assert ".pt-cards{grid-template-columns:repeat(2,minmax(0,1fr))}" in pt_src


def test_scrollable_tabbar_and_mobile_tab_jump_for_us_and_india():
    s3 = _read("s3_dashboard.py")
    iv = _read("india_view.py")
    for src in (s3, iv):
        assert '<div class=tabbar role=tablist>' in src
        assert 'role=tab' in src
        assert 'class=mob-tab-jump' in src
        assert 'class=mob-tab-sel' in src
        assert '.tabbar label[for=' in src
    assert ".tabbar{flex-wrap:nowrap;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;white-space:nowrap" in s3
    assert "scrollIntoView({behavior:'smooth',inline:'center',block:'nearest'})" in s3
    assert ".tabbar-wrap::after{" in s3


def test_lazy_tab_loading_plumbing_in_source():
    s3 = _read("s3_dashboard.py")
    iv = _read("india_view.py")
    assert 'tabs/{pid}.html?v={BUILD}' in s3
    assert 'tabs/{pid}.html{v_q}' in iv
    assert "credentials:'same-origin'" in s3
    assert "StockDeskTables.enhance" in s3
    assert "_write_tabs" in s3


def test_fundamentals_why_scoped_to_div_no_details_collision():
    fv = _read("fundamentals_view.py")
    assert "<style>.why{" not in fv
    assert "div.why{min-width:440px" in fv
    assert "@media (max-width:768px){div.why{" in fv


def test_guest_view_leak_check_with_mobile_shell():
    mobile_guest_html = (
        '<!doctype html><html><head>'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
        '</head><body>'
        '<header class=topbar><h1>Stock desk · guest view</h1>'
        '<div class=topbar-act><button id=rf class=lo>Refresh now</button>'
        '<a class=lo href=/login rel=nofollow>Owner login</a></div></header>'
        '<input type=radio name=tab id=t_swing checked>'
        '<div class=mob-tab-jump><select class=mob-tab-sel><option value=t_swing>Swing</option></select></div>'
        '<div class=tabbar-wrap><div class=tabbar role=tablist><label for=t_swing role=tab>Swing</label></div></div>'
        '<section class=pane id=p_swing><div class=tw><table><tr><td class=stk>MSFT</td></tr></table></div></section>'
        '<section class=pane id=p_mk data-src="tabs/p_mk.html?v=1"><div class="note tab-loading">Loading…</div></section>'
        '</body></html>'
    )
    hold = {"ARM": {}}
    lt = {"NVDA": {}}
    names = {"NVDA": "NVIDIA", "ARM": "Arm Holdings"}
    assert GV.leak_check(mobile_guest_html, hold, lt, names.get) == []
    assert "NVDA" in GV.leak_check(mobile_guest_html + "<td>NVDA</td>", hold, lt, names.get)


def test_paper_trade_render_mobile_classes_and_ticker_first():
    res = PT.run_paper_strategy({"setups": [], "fx": {"eur_usd": 1.08}})
    html = PTV.render(res)
    assert "@media (max-width:720px)" in html
    assert "env(safe-area-inset-bottom" in html
    assert "position:sticky;left:0;z-index:3" in html


def test_built_dashboards_lazy_and_mobile_ready_if_present():
    for rel, tab_dir in (
        ("dashboard/index.html", "dashboard/tabs"),
        ("dashboard/guest/index.html", "dashboard/guest/tabs"),
    ):
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        html = open(path, encoding="utf-8").read()
        assert 'name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"' in html
        assert "@media (max-width:768px)" in html
        assert "max-width:min(1440px,96vw)" in html
        assert 'class=tabbar role=tablist' in html
        assert 'class=mob-tab-sel' in html
        assert "env(safe-area-inset-bottom" in html
        assert re.search(r"font-size:\s*16px", html)
        # Initial index.html should stay compact (< 350 KB raw) because heavy tabs are lazy fragments
        assert len(html.encode("utf-8")) < 350 * 1024, f"{rel} too large: {len(html.encode('utf-8'))} bytes"
        # Every data-src="tabs/..." fragment must exist on disk
        srcs = re.findall(r'data-src="(tabs/[^"?]+)', html)
        assert len(srcs) >= 10
        base = os.path.dirname(path)
        for s in srcs:
            fp = os.path.join(base, s)
            assert os.path.exists(fp), f"Missing lazy fragment {fp}"
            assert os.path.getsize(fp) > 0, f"Empty lazy fragment {fp}"
        # Owner view mobile picker must expose Paper Trade directly
        if rel == "dashboard/index.html":
            assert "<option value=t_pt>Paper Trade</option>" in html
        else:
            assert "<option value=t_pt>Paper Trade</option>" not in html
            assert os.path.isdir(os.path.join(ROOT, tab_dir))
