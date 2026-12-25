"""Standalone public Paper Trade page renderer (US + India, no password required).

Builds dashboard/paper-trade/index.html showing BOTH the persisted US Paper Trade
and India Paper Trade Dragon Portfolio tabs behind a US | India market switch, with
zero owner holdings, real portfolio, trades, or authenticated asset dependencies.
"""
from __future__ import annotations

import html
import re
from typing import Any

import autoreload as AR
import india_view as IV
import india_paper_trade_view as IPTV
import paper_trade_view as PTV

e = html.escape

PUBLIC_FORBIDDEN_RE = re.compile(
    r"your holdings|holdings\.png|longterm\.png|heartbeat\.json|/tabs/p_|/tabs/pi_|fetch\('/api/refresh'\+",
    re.IGNORECASE,
)


def leak_check(page_html: str) -> list[str]:
    """Return any forbidden private-dashboard references found in the public Paper Trade HTML."""
    hits: list[str] = []
    for m in PUBLIC_FORBIDDEN_RE.finditer(page_html or ""):
        token = m.group(0)
        if token not in hits:
            hits.append(token)
    if "'/version.json'" in (page_html or "") or '"/version.json"' in (page_html or ""):
        hits.append("/version.json (must use /paper-trade/version.json)")
    return hits


def render_page(
    paper_us: dict[str, Any] | None,
    paper_in: dict[str, Any] | None,
    *,
    build_id: str,
    last_run: str = "",
    slot: str = "",
    data_date: str = "",
    guest_refresh_html: str = "",
    tables_js: str = "",
    mobile_js: str = "",
    switch_css: str = "",
    filter_css: str = "",
    mobile_css: str = "",
) -> str:
    """Render the complete standalone public Paper Trade page (US + India, no login)."""
    us_body = PTV.render(paper_us)
    in_body = IPTV.render(paper_in)
    switched = IV.market_switch(us_body, in_body)

    meta_parts = []
    if last_run:
        meta_parts.append(f"Last run {e(last_run)}" + (f" ({e(slot)})" if slot else ""))
    if data_date:
        meta_parts.append(f"prices to {e(data_date)}")
    meta_parts.append("simulated EUR 100k paper portfolios only · no real orders · no private holdings")
    meta_line = " · ".join(meta_parts)

    nav_links = (
        f"{guest_refresh_html}"
        "<a class=lo href=/guest/ style='margin-right:6px'>Public Stock Desk</a>"
        "<a class=lo href=/login rel=nofollow>Owner login</a>"
    )

    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name=apple-mobile-web-app-capable content=yes><title>Stock desk · Paper Trade</title><style>
body{{font:15px/1.45 -apple-system,system-ui,sans-serif;margin:0 auto;padding:12px 16px calc(24px + env(safe-area-inset-bottom,0px));max-width:min(1440px,96vw);color:#222;background:#fafafa}}
h1{{margin:0 0 8px;font-size:22px}} h2{{margin:18px 0 6px;font-size:18px;border-bottom:1px solid #ddd}} h3{{margin:16px 0 6px;font-size:16px}}
.tw{{overflow:auto;max-height:80vh;overscroll-behavior-x:contain}} th{{position:sticky;top:0;z-index:2}} td.stk,th.stk{{position:sticky;left:0;z-index:1;background:#fff;box-shadow:2px 0 6px rgba(0,0,0,0.14)}} th.stk{{z-index:3;background:#f0f0f0}} tr:hover td.stk{{background:#f5f8ff}}
table{{border-collapse:collapse;font-size:13px;width:100%;background:#fff}} td,th{{border:1px solid #e3e3e3;padding:4px 6px;white-space:nowrap;text-align:left}} th{{background:#f0f0f0}}
.tag{{font-size:11px;padding:1px 5px;border-radius:6px}} .ok{{background:#d7f5dd}} .no{{background:#fde2e1}} .note{{color:#555;font-size:13px}}
.lo{{float:right;margin-top:4px;padding:6px 12px;border:1px solid #ccc;border-radius:8px;background:#fff;color:#333;text-decoration:none;font-weight:600}}
{switch_css}{filter_css}{mobile_css}
</style></head><body>
<header class=topbar><h1>Stock desk · Paper Trade</h1><div class=topbar-act>{nav_links}</div></header>
<div class=note style="margin-bottom:8px">{meta_line}</div>
{AR.script(build_id, '/paper-trade/version.json')}
{switched}
<script>{tables_js}</script><script>{mobile_js}</script>
</body></html>"""
