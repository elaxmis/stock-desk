"""India ETFs & NPS (Tier I) ranked tab renderer (display only, no orders).

Renders three sections inside the India view:
  1. India NSE Equity, Factor, Sector, Commodity & NSE-Global ETFs (24 .NS ETFs in INR)
  2. INR Idle Cash & Debt Parking ETFs vs RBI Repo (6.00%) & 91-Day T-Bill (6.11%)
  3. Best Indian NPS Funds (PFRDA Tier I — Schemes E, C, G, A across all 10 PFMs)
"""
from __future__ import annotations

import html
from typing import Any

from india_etfs import (
    DEBT_TIERS,
    EQUITY_ROLES,
    NPS_CATEGORIES,
    MF_CATEGORIES,
    NPS_CATEGORY_LABELS,
)

e = html.escape

CSS = (
    "<style>"
    ".ie-wrap{margin:6px 0;padding-bottom:calc(32px + env(safe-area-inset-bottom,0px))}"
    ".ie-banner{background:#eef5ff;border:1px solid #9cc0ef;border-radius:10px;padding:10px 12px;margin:8px 0;font-size:13px;line-height:1.45}"
    ".ie-warn{background:#fff8e6;border:1px solid #e6c66d;border-radius:10px;padding:10px 12px;margin:8px 0;font-size:13px;line-height:1.45}"
    ".ie-sec{margin-top:24px;padding-top:14px;border-top:2px solid #e5e7eb}"
    ".ie-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:8px;margin:10px 0}"
    ".ie-card{background:#fff;border:1px solid #e0e0e0;border-radius:10px;padding:10px 12px}"
    ".ie-card .k{font-size:11px;text-transform:uppercase;letter-spacing:.03em;color:#666}"
    ".ie-card .v{font-size:17px;font-weight:700;margin-top:2px;font-variant-numeric:tabular-nums}"
    ".ie-card .s{font-size:12px;color:#666;margin-top:2px}"
    ".ie-bm-strip{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}"
    ".ie-bm{background:#f8fafc;border:1px solid #dbe4f0;border-radius:8px;padding:6px 10px;font-size:12px}"
    ".ie-bm b{font-variant-numeric:tabular-nums;color:#0b57d0}"
    ".ie-pills{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:10px 0}"
    ".ie-pill{font:13px system-ui,sans-serif;font-weight:600;padding:6px 12px;border:1px solid #ccc;border-radius:999px;background:#fff;color:#333;cursor:pointer;min-height:34px}"
    ".ie-pill:hover{background:#f3f6fb;border-color:#9cc0ef}"
    ".ie-pill.active{background:#0b57d0;color:#fff;border-color:#0b57d0}"
    ".ie-search{font:13px system-ui,sans-serif;padding:5px 10px;border:1px solid #ccc;border-radius:8px;min-width:170px;background:#fff}"
    ".ie-cnt{font-size:12px;color:#555;margin-left:auto}"
    ".ie-num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}"
    ".ie-up{color:#137333;font-weight:600}.ie-dn{color:#b3261e;font-weight:600}"
    ".ie-name{white-space:normal;min-width:190px;max-width:290px;line-height:1.3}"
    ".ie-sub{font-size:11px;color:#666;margin-top:2px}"
    ".ie-tk-cell{white-space:nowrap}"
    ".ie-ext{display:inline-block;margin-left:5px;font-size:11px;font-weight:600;padding:1px 5px;border-radius:5px;border:1px solid #cfe0fc;background:#eef5ff;color:#0b57d0;text-decoration:none}"
    ".ie-ext:hover{background:#dceaff;text-decoration:none}"
    ".ie-sc{display:inline-block;font-weight:700;padding:2px 7px;border-radius:6px;font-variant-numeric:tabular-nums;min-width:42px;text-align:center}"
    ".ie-sc-hi{background:#d7f5dd;color:#137333;border:1px solid #a8e6b4}"
    ".ie-sc-md{background:#eef5ff;color:#0b57d0;border:1px solid #cfe0fc}"
    ".ie-sc-lo{background:#fff4ce;color:#7a4f01;border:1px solid #e0c060}"
    ".ie-sc-bad{background:#fde2e1;color:#9b1c1c;border:1px solid #f5b7b1}"
    ".ie-bdg{display:inline-block;font-size:11px;font-weight:600;padding:2px 7px;border-radius:6px;white-space:nowrap;border:1px solid transparent}"
    ".ie-v-top{background:#d7f5dd;color:#137333;border-color:#a8e6b4}"
    ".ie-v-core{background:#eef5ff;color:#0b57d0;border-color:#cfe0fc}"
    ".ie-v-sat{background:#f3e8fd;color:#6a1b9a;border-color:#d7b4f3}"
    ".ie-v-watch{background:#fff4ce;color:#7a4f01;border-color:#e0c060}"
    ".ie-v-avoid{background:#fde2e1;color:#9b1c1c;border-color:#f5b7b1}"
    ".ie-v-closed{background:#f1f3f4;color:#4b5563;border-color:#d1d5db}"
    ".ie-role{display:inline-block;font-size:11px;padding:1px 6px;border-radius:6px;background:#f3f4f6;color:#333;border:1px solid #e0e0e0;white-space:nowrap}"
    ".ie-cat{display:inline-block;font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px;min-width:22px;text-align:center}"
    ".ie-cat-E{background:#eef5ff;color:#0b57d0;border:1px solid #cfe0fc}"
    ".ie-cat-C{background:#d7f5dd;color:#137333;border:1px solid #a8e6b4}"
    ".ie-cat-G{background:#f3e8fd;color:#6a1b9a;border:1px solid #d7b4f3}"
    ".ie-cat-A{background:#fff4ce;color:#7a4f01;border:1px solid #e0c060}"
    ".ie-foot{margin-top:10px;font-size:12px;color:#555;line-height:1.5}"
    ".ie-tbl-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch}"
    "@media (max-width:768px){.ie-cards{grid-template-columns:repeat(2,minmax(0,1fr))}.ie-pill{min-height:40px;font-size:14px}}"
    "</style>"
)

_EQ_VERDICT_CLS = {
    "Top Pick": "ie-v-top",
    "Core Hold": "ie-v-core",
    "Strong Satellite": "ie-v-sat",
    "Watch / Cyclical": "ie-v-watch",
    "Avoid / High Fee": "ie-v-avoid",
}

_DEBT_VERDICT_CLS = {
    "Best Cash Park": "ie-v-top",
    "Core Parking": "ie-v-core",
    "Rate-Cycle Tactical": "ie-v-sat",
    "Watch / Duration Risk": "ie-v-watch",
    "Legacy / High Fee": "ie-v-avoid",
}

_NPS_VERDICT_CLS = {
    "Top PFM": "ie-v-top",
    "Strong Core": "ie-v-core",
    "Solid": "ie-v-sat",
    "Watch": "ie-v-watch",
    "Merged (Historical)": "ie-v-closed",
}

_MF_VERDICT_CLS = {
    "Top Pick": "ie-v-top",
    "Core Hold": "ie-v-core",
    "Strong Satellite": "ie-v-sat",
    "Watch / High Vol": "ie-v-watch",
    "Avoid / High Fee": "ie-v-avoid",
}


def _fmt_pct(val: float | None, signed: bool = True) -> str:
    if val is None:
        return "<span style='color:#888'>–</span>"
    cls = "ie-up" if val > 0 else ("ie-dn" if val < 0 else "")
    prefix = "+" if (signed and val > 0) else ""
    return f"<span class='{cls}'>{prefix}{val:.2f}%</span>"


def _fmt_dd(val: float | None) -> str:
    if val is None:
        return "<span style='color:#888'>–</span>"
    cls = "ie-dn" if val <= -25.0 else ""
    return f"<span class='{cls}'>{val:.2f}%</span>"


def _fmt_aum_cr(val: float | int | None) -> str:
    if val is None:
        return "–"
    v = float(val)
    if v >= 10000:
        return f"₹{v / 1000:.1f}k Cr"
    return f"₹{v:,.0f} Cr"


def _fmt_score(score: float | None, subscores: dict[str, Any] | None) -> str:
    if score is None:
        return "–"
    s = float(score)
    cls = "ie-sc-hi" if s >= 75 else ("ie-sc-md" if s >= 62 else ("ie-sc-lo" if s >= 45 else "ie-sc-bad"))
    tip = ""
    if subscores:
        tip = " · ".join(f"{k.replace('_', ' ').title()}: {v}" for k, v in subscores.items())
    return f"<span class='ie-sc {cls}' title='{e(tip)}'>{s:.1f}</span>"


def _fmt_verdict(verdict: str | None, mapping: dict[str, str]) -> str:
    v = str(verdict or "")
    cls = mapping.get(v, "ie-v-watch")
    return f"<span class='ie-bdg {cls}'>{e(v)}</span>"


def _render_debt_section(debt: dict[str, Any] | None, panel_id: str) -> str:
    etfs = (debt or {}).get("etfs") or []
    if not etfs:
        return ""

    bm = (debt or {}).get("benchmarks") or {}
    repo_pct = float(bm.get("rbi_repo_pct") or 6.00)
    tbill91 = float(bm.get("tbill_91d_pct") or 6.11)
    tbill364 = float(bm.get("tbill_364d_pct") or 6.73)
    mibor = float(bm.get("fbil_mibor_pct") or 6.13)
    live_n = int((debt or {}).get("live_count") or 0)
    total = len(etfs)

    badge = (
        f"<span class='tag ok'>✓ Live Yahoo Finance ({live_n}/{total})</span>"
        if live_n > 0
        else f"<span class='tag nt'>Verified baseline ({e(str(bm.get('tbill_91d_date') or '2026-12-23'))})</span>"
    )

    bm_strip = (
        "<div class=ie-bm-strip>"
        f"<div class=ie-bm>RBI Policy Repo: <b>{repo_pct:.2f}%</b> ({e(str(bm.get('rbi_repo_date') or 'Dec 2026'))})</div>"
        f"<div class=ie-bm>91-Day T-Bill: <b>{tbill91:.2f}%</b> ({e(str(bm.get('tbill_91d_date') or 'Dec 2026'))})</div>"
        f"<div class=ie-bm>364-Day T-Bill: <b>{tbill364:.2f}%</b> ({e(str(bm.get('tbill_364d_date') or 'Dec 2026'))})</div>"
        f"<div class=ie-bm>FBIL Overnight MIBOR: <b>{mibor:.2f}%</b> ({e(str(bm.get('fbil_mibor_date') or 'Dec 2026'))})</div>"
        "</div>"
    )

    top_cash = etfs[0]
    best_tm = next((x for x in etfs if x.get("tier") == "Target Maturity (AAA PSU)"), etfs[0])
    best_gsec = next((x for x in etfs if x.get("tier") == "Sovereign G-Sec"), etfs[0])
    growth_n = sum(1 for x in etfs if x.get("nav_structure") == "Growth NAV")

    cards = (
        "<div class=ie-cards>"
        f"<div class=ie-card><div class=k>#1 INR Cash Park</div>"
        f"<div class=v>{e(str(top_cash.get('ticker', '')))} · {float(top_cash.get('score') or 0):.1f}</div>"
        f"<div class=s>TER {float(top_cash.get('ter_pct') or 0):.2f}% · DD {float(top_cash.get('max_dd_3y_pct') or 0):.2f}%</div></div>"
        f"<div class=ie-card><div class=k>Top Target Maturity</div>"
        f"<div class=v>{e(str(best_tm.get('ticker', '')))} · {float(best_tm.get('score') or 0):.1f}</div>"
        f"<div class=s>TER {float(best_tm.get('ter_pct') or 0):.2f}% · {_fmt_aum_cr(best_tm.get('aum_inr_cr'))}</div></div>"
        f"<div class=ie-card><div class=k>Top Sovereign G-Sec</div>"
        f"<div class=v>{e(str(best_gsec.get('ticker', '')))} · {float(best_gsec.get('score') or 0):.1f}</div>"
        f"<div class=s>3Y {float(best_gsec.get('cagr_3y_pct') or 0):+.2f}% · TER {float(best_gsec.get('ter_pct') or 0):.2f}%</div></div>"
        f"<div class=ie-card><div class=k>Structure Split</div>"
        f"<div class=v>{growth_n} Growth · {total - growth_n} IDCW</div>"
        f"<div class=s>Growth NAV avoids daily dividend clutter</div></div>"
        "</div>"
    )

    cid = f"ie_debt_{e(panel_id)}"
    tier_counts = {t: sum(1 for x in etfs if x.get("tier") == t) for t in DEBT_TIERS}
    pills = (
        f"<div class=ie-pills data-ie-pills='{cid}' role=group aria-label='Filter INR Debt ETFs by tier'>"
        f"<button type=button class='ie-pill active' data-filter='ALL'>All ({total})</button>"
        + "".join(
            f"<button type=button class='ie-pill' data-filter='{e(t)}'>{e(t)} ({tier_counts.get(t, 0)})</button>"
            for t in DEBT_TIERS
            if tier_counts.get(t, 0) > 0
        )
        + f"<span class=ie-cnt data-ie-cnt='{cid}'>Showing {total} of {total}</span></div>"
    )

    rows_html = []
    for x in etfs:
        tk = str(x.get("ticker") or "")
        ytk = str(x.get("yahoo_ticker") or f"{tk}.NS")
        y_url = f"https://finance.yahoo.com/quote/{e(ytk)}"
        tier = str(x.get("tier") or "")
        struct = str(x.get("nav_structure") or "Growth NAV")
        struct_bdg = (
            "<span class='ie-bdg ie-v-top'>Growth NAV</span>"
            if struct == "Growth NAV"
            else "<span class='ie-bdg ie-v-avoid'>Daily IDCW</span>"
        )
        rows_html.append(
            f"<tr data-filter='{e(tier)}'>"
            f"<td class=ie-num><b>#{int(x.get('rank') or 0)}</b></td>"
            f"<td class=ie-tk-cell><a href='{y_url}' target=_blank rel=noopener><b>{e(tk)}</b></a></td>"
            f"<td class=ie-name>{e(str(x.get('name') or ''))}"
            f"<div class=ie-sub>{e(str(x.get('duration_note') or ''))} · {e(str(x.get('note') or ''))}</div></td>"
            f"<td><span class=ie-role>{e(tier)}</span></td>"
            f"<td>{struct_bdg}</td>"
            f"<td class=ie-num>₹{float(x.get('last_price_inr') or 0):,.2f}</td>"
            f"<td class=ie-num>{float(x.get('ter_pct') or 0):.2f}%</td>"
            f"<td class=ie-num>{_fmt_aum_cr(x.get('aum_inr_cr'))}</td>"
            f"<td class=ie-num>{_fmt_pct(x.get('cagr_1y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(x.get('cagr_3y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(x.get('cagr_5y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(x.get('spread_vs_tbill_pct'))}</td>"
            f"<td class=ie-num>{_fmt_dd(x.get('max_dd_3y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_score(x.get('score'), x.get('subscores'))}</td>"
            f"<td>{_fmt_verdict(x.get('verdict'), _DEBT_VERDICT_CLS)}</td>"
            "</tr>"
        )

    tax_note = str((debt or {}).get("tax_and_structure_note") or "")
    return (
        "<div class=ie-sec>"
        f"<h3>INR Idle Cash &amp; Debt Parking ETFs (vs RBI Repo {repo_pct:.2f}% &amp; 91d T-Bill {tbill91:.2f}%) {badge}</h3>"
        f"{bm_strip}"
        f"<div class=ie-warn><b>Growth NAV vs Legacy Daily-IDCW &amp; Tax Note:</b> {e(tax_note)}</div>"
        f"{cards}{pills}"
        f"<div class=ie-tbl-wrap><table data-ie-tbl='{cid}'>"
        "<thead><tr>"
        "<th>Rank</th><th>Ticker</th><th>ETF &amp; Duration / Note</th><th>Tier</th><th>Structure</th>"
        "<th>Price ₹</th><th>TER</th><th>AUM</th><th>1Y</th><th>3Y</th><th>5Y</th>"
        "<th>vs 91d T-Bill</th><th>3Y Max DD</th><th>Score</th><th>Verdict</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></div>"
        "<div class=ie-foot><b>Debt Scoring (0–100):</b> 35% Capital Preservation (3Y Max DD) · 30% Return vs 91-Day T-Bill/Repo · "
        "15% Credit Quality &amp; Duration Safety · 10% TER Cost · 10% Growth-NAV Structure &amp; NSE Liquidity. "
        f"Benchmark source: {e(str(bm.get('source') or ''))}.</div>"
        "</div>"
    )


def _render_nps_section(nps: dict[str, Any] | None, panel_id: str) -> str:
    funds = (nps or {}).get("funds") or []
    if not funds:
        return ""

    as_of = str((nps or {}).get("as_of") or "2026-12-24")
    live_n = int((nps or {}).get("live_count") or 0)
    total = len(funds)
    badge = (
        f"<span class='tag ok'>✓ Live NPS Trust ({live_n}/30 active · {e(as_of)})</span>"
        if live_n > 0
        else f"<span class='tag nt'>Verified NPS Trust ({e(as_of)})</span>"
    )

    # Top #1 PFM summary card for each of E, C, G, A
    top_cards = []
    for cat in NPS_CATEGORIES:
        top = next((f for f in funds if f.get("category") == cat), None)
        if not top:
            continue
        r5 = top.get("ret_5y_pct")
        r3 = top.get("ret_3y_pct")
        sub = f"5Y {r5:+.2f}%" if r5 is not None else (f"3Y {r3:+.2f}%" if r3 is not None else "")
        extra = " · Merged Jan 2026" if top.get("closed") else f" · 3Y {r3:+.2f}%" if r3 is not None else ""
        top_cards.append(
            f"<div class=ie-card><div class=k>#1 Scheme {e(cat)} ({e(NPS_CATEGORY_LABELS.get(cat, cat).split('·')[-1].strip())})</div>"
            f"<div class=v>{e(str(top.get('pfm') or ''))} · {float(top.get('score') or 0):.1f}</div>"
            f"<div class=s>{e(sub)}{e(extra)}</div></div>"
        )
    cards = f"<div class=ie-cards>{''.join(top_cards)}</div>"

    cid = f"ie_nps_{e(panel_id)}"
    cat_counts = {c: sum(1 for f in funds if f.get("category") == c) for c in NPS_CATEGORIES}
    pills = (
        f"<div class=ie-pills data-ie-pills='{cid}' role=group aria-label='Filter NPS Tier I schemes by category'>"
        f"<button type=button class='ie-pill active' data-filter='ALL'>All ({total})</button>"
        + "".join(
            f"<button type=button class='ie-pill' data-filter='{e(c)}'>{e(NPS_CATEGORY_LABELS.get(c, c))} ({cat_counts.get(c, 0)})</button>"
            for c in NPS_CATEGORIES
        )
        + f"<span class=ie-cnt data-ie-cnt='{cid}'>Showing {total} of {total}</span></div>"
    )

    rows_html = []
    for f in funds:
        cat = str(f.get("category") or "E")
        r_sl = f.get("ret_since_launch_pct")
        inc = str(f.get("inception_date") or "")
        rows_html.append(
            f"<tr data-filter='{e(cat)}'>"
            f"<td><span class='ie-cat ie-cat-{e(cat)}'>{e(cat)}</span></td>"
            f"<td class=ie-num><b>#{int(f.get('cat_rank') or 0)}</b></td>"
            f"<td class=ie-name><b>{e(str(f.get('pfm') or ''))}</b>"
            f"<div class=ie-sub>{e(str(f.get('scheme') or ''))}{(' · Inception ' + e(inc)) if inc else ''}</div></td>"
            f"<td class=ie-num>₹{float(f.get('nav_inr') or 0):.4f}</td>"
            f"<td class=ie-num>{_fmt_pct(f.get('ret_1y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(f.get('ret_3y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(f.get('ret_5y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(f.get('ret_10y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(r_sl)}</td>"
            f"<td class=ie-num>{float(f.get('fmc_pct') or 0.09):.2f}%</td>"
            f"<td class=ie-num>{_fmt_score(f.get('score'), f.get('subscores'))}</td>"
            f"<td>{_fmt_verdict(f.get('verdict'), _NPS_VERDICT_CLS)}</td>"
            "</tr>"
        )

    cat_note = str((nps or {}).get("category_note") or "")
    src_note = str((nps or {}).get("source") or "")
    return (
        "<div class=ie-sec>"
        f"<h3>Best Indian NPS Funds — PFRDA Tier I (Schemes E, C, G, A) {badge}</h3>"
        f"<div class=ie-banner><b>NPS Asset Classes Note:</b> {e(cat_note)}</div>"
        f"{cards}{pills}"
        f"<div class=ie-tbl-wrap><table data-ie-tbl='{cid}'>"
        "<thead><tr>"
        "<th>Cat</th><th>Rank</th><th>Pension Fund Manager (Tier I)</th><th>NAV ₹</th>"
        "<th>1Y</th><th>3Y</th><th>5Y</th><th>10Y</th><th>Since Launch</th>"
        "<th>FMC Cap</th><th>Score</th><th>Verdict</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></div>"
        "<div class=ie-foot><b>NPS Scoring (0–100 within each asset class):</b> 35% Long-Term Compounding (5Y/10Y/Since-Launch) · "
        "25% 3Y Return &amp; NPS Trust Benchmark Alpha · 15% 1Y Consistency · 15% Track Record Maturity · 10% PFRDA Cost Cap (~0.09% FMC). "
        f"Source: {e(src_note)}.</div>"
        "</div>"
    )


def _render_mf_section(mfs: dict[str, Any] | None, panel_id: str) -> str:
    funds = (mfs or {}).get("funds") or []
    if not funds:
        return ""

    live_n = int((mfs or {}).get("live_count") or 0)
    total = len(funds)
    as_of = str((mfs or {}).get("as_of") or (funds[0].get("nav_date") if funds else "2026-12-24") or "2026-12-24")
    src_note = str((mfs or {}).get("source_note") or "Live official AMFI daily NAVs (api.mfapi.in)")

    badge = (
        f"<span class='tag ok'>✓ Live AMFI ({live_n}/{total})</span>"
        if live_n > 0
        else f"<span class='tag nt'>Verified baseline ({e(as_of)})</span>"
    )

    # Top #1 Direct Growth fund in each SEBI category
    top_cards = []
    for cat in MF_CATEGORIES:
        cat_rows = [f for f in funds if f.get("category") == cat]
        if not cat_rows:
            continue
        top = cat_rows[0]
        r5 = top.get("ret_5y_pct")
        r5_str = f"5Y {r5:+.1f}%" if r5 is not None else f"3Y {float(top.get('ret_3y_pct') or 0):+.1f}%"
        top_cards.append(
            f"<div class=ie-card><div class=k>#1 {e(cat)}</div>"
            f"<div class=v>{e(str(top.get('short_name') or top.get('scheme_name') or ''))} · {float(top.get('score') or 0):.1f}</div>"
            f"<div class=s>{e(r5_str)} · TER {float(top.get('ter_pct') or 0):.2f}% · AMFI {e(str(top.get('scheme_code') or ''))}</div></div>"
        )
    cards = f"<div class=ie-cards>{''.join(top_cards)}</div>"

    cid = f"ie_mf_{e(panel_id)}"
    pills_btns = [f"<button type=button class='ie-pill active' data-filter='ALL'>All ({total})</button>"]
    for cat in MF_CATEGORIES:
        n_c = sum(1 for f in funds if f.get("category") == cat)
        if n_c:
            pills_btns.append(f"<button type=button class='ie-pill' data-filter='{e(cat)}'>{e(cat)} ({n_c})</button>")
    pills = (
        f"<div class=ie-pills data-ie-pills='{cid}'>"
        + "".join(pills_btns)
        + f"<input class=ie-search type=search placeholder='Filter MF name, AMC, AMFI code…' data-ie-search='{cid}'>"
        + f"<span class=ie-cnt data-ie-cnt='{cid}'>Showing {total} of {total}</span>"
        + "</div>"
    )

    rows_html = []
    for f in funds:
        code = str(f.get("scheme_code") or "")
        short_name = str(f.get("short_name") or f.get("scheme_name") or "")
        full_name = str(f.get("scheme_name") or "")
        amc = str(f.get("fund_house") or "")
        cat = str(f.get("category") or "")
        note = str(f.get("note") or "")
        nav = float(f.get("nav_inr") or 0.0)
        ter = float(f.get("ter_pct") or 0.0)
        aum = float(f.get("aum_inr_cr") or 0.0)
        r10 = f.get("ret_10y_pct")
        sl = f.get("since_launch_cagr_pct")
        lt_html = _fmt_pct(r10) if r10 is not None else (f"{_fmt_pct(sl)} <span class=ie-sub>SL</span>" if sl is not None else "<span style='color:#888'>–</span>")

        rows_html.append(
            f"<tr data-role='{e(cat)}'>"
            f"<td class=ie-num><b>#{int(f.get('rank') or 0)}</b></td>"
            f"<td class=ie-num>#{int(f.get('cat_rank') or 0)}</td>"
            f"<td class=ie-name><b>{e(short_name)}</b> <span class=ie-sub>AMFI {e(code)} · {e(amc)}</span>"
            f"<div class=ie-sub>{e(full_name)}</div>"
            f"<div class=ie-sub>{e(note)}</div></td>"
            f"<td><span class=ie-role>{e(cat)}</span></td>"
            f"<td class=ie-num>₹{nav:,.2f}</td>"
            f"<td class=ie-num>{ter:.2f}%</td>"
            f"<td class=ie-num>{_fmt_aum_cr(aum)}</td>"
            f"<td class=ie-num>{_fmt_pct(f.get('ret_1y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(f.get('ret_3y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(f.get('ret_5y_pct'))}</td>"
            f"<td class=ie-num>{lt_html}</td>"
            f"<td class=ie-num>{_fmt_dd(f.get('max_dd_5y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_score(f.get('score'), f.get('subscores'))}</td>"
            f"<td>{_fmt_verdict(f.get('verdict'), _MF_VERDICT_CLS)}</td>"
            "</tr>"
        )

    return (
        "<div class=ie-sec>"
        f"<h3>4. Best Indian Mutual Funds (Direct Plan – Growth) {badge}</h3>"
        f"<div class=ie-banner><b>Direct Plan – Growth only · Official AMFI daily NAVs (as of {e(as_of)})</b>. "
        "<b>Direct vs Regular:</b> Direct plans save ~0.50%–1.00%/yr in distributor commissions over Regular plans, compounding significantly over 10+ years. "
        "<b>Taxation note:</b> Equity &amp; Arbitrage funds (&ge;65% domestic equity) qualify for equity capital-gains rates (12.5% LTCG &gt;1Y above ₹1.25L exemption; 20% STCG), whereas pure Debt funds (Corporate Bond) are taxed at slab rates post-Apr 2023. Display-only educational ranking — no orders or advice.</div>"
        f"{cards}{pills}"
        f"<div class=ie-tbl-wrap><table data-ie-tbl='{cid}'>"
        "<thead><tr>"
        "<th>Rank</th><th>Cat #</th><th>Fund &amp; AMFI Code / Note</th><th>Category</th>"
        "<th>NAV ₹</th><th>Direct TER</th><th>AUM</th><th>1Y</th><th>3Y</th><th>5Y</th>"
        "<th>10Y / SL</th><th>5Y Max DD</th><th>Score</th><th>Verdict</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></div>"
        "<div class=ie-foot><b>Mutual Fund Scoring (0–100):</b> 35% Long-Term Compounding (5Y/10Y INR CAGR, category-band scaled) · "
        "20% Medium-Term &amp; Recent Execution (3Y &amp; 1Y CAGR) · 20% Downside Control (5Y Max Drawdown) · "
        "15% Cost Efficiency (Direct Plan TER) · 10% Scale &amp; Track Record (AUM + history). "
        f"Source: {e(src_note)}.</div>"
        "</div>"
    )


def render(data: dict[str, Any] | None, panel_id: str = "in") -> str:
    """Render the complete India ETFs & NPS tab HTML for the India view."""
    etfs = (data or {}).get("etfs") or []
    if not etfs:
        return (
            "<h2>India ETFs &amp; NPS</h2>"
            "<p class=note>No India ETFs &amp; NPS ranking data available yet.</p>"
        )

    meth = (data or {}).get("methodology") or {}
    live_n = int((data or {}).get("live_count") or 0)
    total = len(etfs)
    as_of = str(etfs[0].get("last_price_date") or meth.get("data_as_of") or "2026-12-24")

    fresh_badge = (
        f"<span class='tag ok'>✓ Live Yahoo Finance ({live_n}/{total})</span>"
        if live_n > 0
        else f"<span class='tag nt'>Verified baseline ({e(as_of)})</span>"
    )

    top_etf = etfs[0]
    core_etfs = [x for x in etfs if x.get("role") == "Core"]
    top_core = core_etfs[0] if core_etfs else top_etf
    lowest_ter = min(etfs, key=lambda x: float(x.get("ter_pct") or 99.0))
    top_pick_n = sum(1 for x in etfs if x.get("verdict") == "Top Pick")
    sat_n = sum(1 for x in etfs if x.get("verdict") == "Strong Satellite")

    cards = (
        "<div class=ie-cards>"
        f"<div class=ie-card><div class=k>#1 Overall India ETF</div>"
        f"<div class=v>{e(str(top_etf.get('ticker', '')))} · {float(top_etf.get('score') or 0):.1f}</div>"
        f"<div class=s>{e(str(top_etf.get('role', '')))} · TER {float(top_etf.get('ter_pct') or 0):.2f}%</div></div>"
        f"<div class=ie-card><div class=k>Top Core Index ETF</div>"
        f"<div class=v>{e(str(top_core.get('ticker', '')))} · {float(top_core.get('score') or 0):.1f}</div>"
        f"<div class=s>TER {float(top_core.get('ter_pct') or 0):.2f}% · {_fmt_aum_cr(top_core.get('aum_inr_cr'))}</div></div>"
        f"<div class=ie-card><div class=k>Lowest TER</div>"
        f"<div class=v>{float(lowest_ter.get('ter_pct') or 0):.2f}%</div>"
        f"<div class=s>{e(str(lowest_ter.get('ticker', '')))} · {_fmt_aum_cr(lowest_ter.get('aum_inr_cr'))}</div></div>"
        f"<div class=ie-card><div class=k>Equity Universe ({total} ETFs)</div>"
        f"<div class=v>{top_pick_n} Top · {sat_n} Satellite</div>"
        f"<div class=s>NSE (.NS) · INR total-return closes</div></div>"
        "</div>"
    )

    cid = f"ie_eq_{e(panel_id)}"
    role_counts = {r: sum(1 for x in etfs if x.get("role") == r) for r in EQUITY_ROLES}
    pills = (
        f"<div class=ie-pills data-ie-pills='{cid}' role=group aria-label='Filter India Equity ETFs by role'>"
        f"<button type=button class='ie-pill active' data-filter='ALL'>All ({total})</button>"
        + "".join(
            f"<button type=button class='ie-pill' data-filter='{e(r)}'>{e(r)} ({role_counts.get(r, 0)})</button>"
            for r in EQUITY_ROLES
            if role_counts.get(r, 0) > 0
        )
        + f"<input type=search class=ie-search data-ie-search='{cid}' placeholder='Search ticker / index…' aria-label='Search India ETFs'>"
        + f"<span class=ie-cnt data-ie-cnt='{cid}'>Showing {total} of {total}</span></div>"
    )

    rows_html = []
    for x in etfs:
        tk = str(x.get("ticker") or "")
        ytk = str(x.get("yahoo_ticker") or f"{tk}.NS")
        y_url = f"https://finance.yahoo.com/quote/{e(ytk)}"
        nse_url = f"https://www.nseindia.com/get-quotes/equity?symbol={e(tk)}"
        role = str(x.get("role") or "")
        caveat = (
            " <span class='ie-bdg ie-v-watch' title='SEBI overseas cap may cause premium/discount to iNAV'>SEBI Cap</span>"
            if x.get("sebi_overseas_cap_caveat")
            else ""
        )
        rows_html.append(
            f"<tr data-filter='{e(role)}'>"
            f"<td class=ie-num><b>#{int(x.get('rank') or 0)}</b></td>"
            f"<td class=ie-tk-cell><a href='{y_url}' target=_blank rel=noopener><b>{e(tk)}</b></a>"
            f"<a class=ie-ext href='{nse_url}' target=_blank rel=noopener title='Open on NSE India'>NSE</a></td>"
            f"<td class=ie-name>{e(str(x.get('name') or ''))}{caveat}"
            f"<div class=ie-sub>{e(str(x.get('index') or ''))} · {e(str(x.get('note') or ''))}</div></td>"
            f"<td><span class=ie-role>{e(role)}</span></td>"
            f"<td class=ie-num>₹{float(x.get('last_price_inr') or 0):,.2f}</td>"
            f"<td class=ie-num>{float(x.get('ter_pct') or 0):.2f}%</td>"
            f"<td class=ie-num>{_fmt_aum_cr(x.get('aum_inr_cr'))}</td>"
            f"<td class=ie-num>{_fmt_pct(x.get('cagr_1y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(x.get('cagr_3y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(x.get('cagr_5y_pct'))}</td>"
            f"<td class=ie-num>{_fmt_pct(x.get('cagr_since_launch_pct'))}</td>"
            f"<td class=ie-num>{_fmt_dd(x.get('max_dd_pct'))}</td>"
            f"<td class=ie-num>{_fmt_score(x.get('score'), x.get('subscores'))}</td>"
            f"<td>{_fmt_verdict(x.get('verdict'), _EQ_VERDICT_CLS)}</td>"
            "</tr>"
        )

    debt_html = _render_debt_section((data or {}).get("debt_parking"), panel_id)
    nps_html = _render_nps_section((data or {}).get("nps"), panel_id)
    mf_html = _render_mf_section((data or {}).get("mutual_funds"), panel_id)

    filter_js = (
        "<script>(function(){"
        "function wire(id){"
        "var pills=document.querySelector('[data-ie-pills="'+id+'"]');"
        "var tbl=document.querySelector('[data-ie-tbl="'+id+'"]');"
        "if(!pills||!tbl)return;"
        "var cnt=document.querySelector('[data-ie-cnt="'+id+'"]');"
        "var inp=document.querySelector('[data-ie-search="'+id+'"]');"
        "var rows=Array.prototype.slice.call(tbl.querySelectorAll('tbody tr'));"
        "var cur='ALL';"
        "function apply(){"
        "var q=inp?inp.value.trim().toLowerCase():'';"
        "var shown=0;"
        "rows.forEach(function(tr){"
        "var okRole=(cur==='ALL'||tr.getAttribute('data-filter')===cur);"
        "var okTxt=(!q||tr.textContent.toLowerCase().indexOf(q)!==-1);"
        "var show=okRole&&okTxt;"
        "tr.style.display=show?'':'none';"
        "if(show)shown++;"
        "});"
        "if(cnt)cnt.textContent='Showing '+shown+' of '+rows.length;"
        "}"
        "pills.addEventListener('click',function(ev){"
        "var b=ev.target.closest('button[data-filter]');if(!b)return;"
        "cur=b.getAttribute('data-filter');"
        "pills.querySelectorAll('button[data-filter]').forEach(function(x){x.classList.toggle('active',x===b);});"
        "apply();"
        "});"
        "if(inp)inp.addEventListener('input',apply);"
        "}"
        f"wire('{cid}');wire('ie_debt_{e(panel_id)}');wire('ie_nps_{e(panel_id)}');wire('ie_mf_{e(panel_id)}');"
        "})();</script>"
    )

    return (
        f"{CSS}<div class=ie-wrap>"
        f"<h2>India ETFs, Mutual Funds &amp; NPS (Tier I) {fresh_badge}</h2>"
        f"<div class=ie-banner><b>Display-only educational ranking</b> — NSE-listed (.NS) INR ETFs + PFRDA NPS Tier I schemes (E, C, G, A) + Direct Plan – Growth Indian Mutual Funds (AMFI). "
        f"Prices as of <b>{e(as_of)}</b>; refreshed automatically on every scheduled run and manual Refresh click. No orders or advice.</div>"
        f"{cards}{pills}"
        f"<div class=ie-tbl-wrap><table data-ie-tbl='{cid}'>"
        "<thead><tr>"
        "<th>Rank</th><th>Ticker</th><th>ETF &amp; Index / Note</th><th>Role</th>"
        "<th>Price ₹</th><th>TER</th><th>AUM</th><th>1Y</th><th>3Y</th><th>5Y</th>"
        "<th>Since Launch</th><th>5Y Max DD</th><th>Score</th><th>Verdict</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></div>"
        "<div class=ie-foot><b>Equity Scoring (0–100):</b> 35% Long-Term INR Compounding · 20% Medium-Term Momentum (3Y/5Y) · "
        "20% Risk Control (Max DD + Return/DD) · 15% Cost Efficiency (TER) · 10% NSE Liquidity &amp; Structure (+3 Core index bonus).</div>"
        f"{debt_html}{nps_html}{mf_html}{filter_js}</div>"
    )
