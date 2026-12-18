"""Regression tests for mobile / iPhone responsive layout across owner and guest views."""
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


def test_mobile_media_query_and_non_trapping_tables():
    src = _read("s3_dashboard.py")
    assert "@media (max-width:768px)" in src
    assert ".tw{max-height:none;overflow-y:visible;overflow-x:auto;-webkit-overflow-scrolling:touch" in src
    assert "td.stk,th.stk,th{position:static;left:auto;top:auto;z-index:auto;box-shadow:none}" in src
    assert "overflow-x:clip" in src


def test_ios_16px_inputs_and_touch_targets():
    src = _read("s3_dashboard.py")
    assert ".fb select,.fb input,.pt-ctl select,.pt-ctl input{font-size:16px;min-height:40px" in src
    assert ".tabbar label{flex:0 0 auto;min-height:40px" in src
    assert ".topbar-act .lo{min-height:40px" in src
    pt_src = _read("paper_trade_view.py")
    assert "@media (max-width:720px)" in pt_src
    assert ".pt-ctl select{font-size:16px;min-height:40px" in pt_src
    assert ".pt-cards{grid-template-columns:repeat(2,minmax(0,1fr))}" in pt_src


def test_scrollable_tabbar_and_auto_scroll_js_for_us_and_india():
    s3 = _read("s3_dashboard.py")
    iv = _read("india_view.py")
    for src in (s3, iv):
        assert '<div class=tabbar role=tablist>' in src
        assert 'role=tab' in src
        assert '.tabbar label[for=' in src
    assert ".tabbar{flex-wrap:nowrap;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;white-space:nowrap" in s3
    assert "scrollIntoView({behavior:'smooth',inline:'center',block:'nearest'})" in s3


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
        '<div class=tabbar role=tablist><label for=t_swing role=tab>Swing</label></div>'
        '<section class=pane id=p_swing><div class=tw><table><tr><td class=stk>MSFT</td></tr></table></div></section>'
        '</body></html>'
    )
    hold = {"ARM": {}}
    lt = {"NVDA": {}}
    names = {"NVDA": "NVIDIA", "ARM": "Arm Holdings"}
    assert GV.leak_check(mobile_guest_html, hold, lt, names.get) == []
    assert "NVDA" in GV.leak_check(mobile_guest_html + "<td>NVDA</td>", hold, lt, names.get)


def test_paper_trade_render_mobile_classes_present():
    res = PT.run_paper_strategy({"setups": [], "fx": {"eur_usd": 1.08}})
    html = PTV.render(res)
    assert "@media (max-width:720px)" in html
    assert "env(safe-area-inset-bottom" in html


def test_built_dashboards_mobile_ready_if_present():
    for rel in ("dashboard/index.html", "dashboard/guest/index.html"):
        path = os.path.join(ROOT, rel)
        if not os.path.exists(path):
            continue
        html = open(path, encoding="utf-8").read()
        assert 'name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"' in html
        assert "@media (max-width:768px)" in html
        assert 'class=tabbar role=tablist' in html
        assert "env(safe-area-inset-bottom" in html
        assert re.search(r"font-size:s*16px", html)
