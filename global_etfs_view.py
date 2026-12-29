"""Global ETFs ranked tab renderer (display only, no orders).

Renders the 30 EUR-traded Xetra (.DE) UCITS Accumulating ETFs with role filter pills,
0-100 composite score & subscore tooltip, clickable Yahoo Finance + JustETF links,
and methodology footnote matching the Stock Desk UI.
"""
from __future__ import annotations

import html
from typing import Any

from global_etfs import DEBT_TIERS, ROLES

e = html.escape

CSS = (
    "<style>"
    ".ge-wrap{margin:6px 0;padding-bottom:calc(32px + env(safe-area-inset-bottom,0px))}"
    ".ge-banner{background:#eef5ff;border:1px solid #9cc0ef;border-radius:10px;padding:10px 12px;margin:8px 0;font-size:13px;line-height:1.45}"
    ".ge-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;margin:10px 0}"
    ".ge-card{background:#fff;border:1px solid #e0e0e0;border-radius:10px;padding:10px 12px}"
    ".ge-card .k{font-size:11px;text-transform:uppercase;letter-spacing:.03em;color:#666}"
    ".ge-card .v{font-size:18px;font-weight:700;margin-top:2px;font-variant-numeric:tabular-nums}"
    ".ge-card .s{font-size:12px;color:#666;margin-top:2px}"
    ".ge-pills{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:10px 0}"
    ".ge-pill{font:13px system-ui,sans-serif;font-weight:600;padding:6px 12px;border:1px solid #ccc;border-radius:999px;background:#fff;color:#333;cursor:pointer;min-height:34px}"
    ".ge-pill:hover{background:#f3f6fb;border-color:#9cc0ef}"
    ".ge-pill.active{background:#0b57d0;color:#fff;border-color:#0b57d0}"
    ".ge-cnt{font-size:12px;color:#555;margin-left:auto}"
    ".ge-num{text-align:right;font-variant-numeric:tabular-nums}"
    ".ge-up{color:#137333;font-weight:600}.ge-dn{color:#b3261e;font-weight:600}"
    ".ge-name{white-space:normal;min-width:190px;max-width:290px;line-height:1.3}"
    ".ge-sub{font-size:11px;color:#666;margin-top:1px}"
    ".ge-tk-cell{white-space:nowrap}"
    ".ge-je{display:inline-block;margin-left:5px;font-size:11px;font-weight:600;padding:1px 5px;border-radius:5px;border:1px solid #cfe0fc;background:#eef5ff;color:#0b57d0;text-decoration:none}"
    ".ge-je:hover{background:#dceaff;text-decoration:none}"
    ".ge-sc{display:inline-block;font-weight:700;padding:2px 7px;border-radius:6px;font-variant-numeric:tabular-nums;min-width:42px;text-align:center}"
    ".ge-sc-hi{background:#d7f5dd;color:#137333;border:1px solid #a8e6b4}"
    ".ge-sc-md{background:#eef5ff;color:#0b57d0;border:1px solid #cfe0fc}"
    ".ge-sc-lo{background:#fff4ce;color:#7a4f01;border:1px solid #e0c060}"
    ".ge-sc-bad{background:#fde2e1;color:#9b1c1c;border:1px solid #f5b7b1}"
    ".ge-bdg{display:inline-block;font-size:11px;font-weight:600;padding:2px 7px;border-radius:6px;white-space:nowrap;border:1px solid transparent}"
    ".ge-v-top{background:#d7f5dd;color:#137333;border-color:#a8e6b4}"
    ".ge-v-core{background:#eef5ff;color:#0b57d0;border-color:#cfe0fc}"
    ".ge-v-sat{background:#f3e8fd;color:#6a1b9a;border-color:#d7b4f3}"
    ".ge-v-watch{background:#fff4ce;color:#7a4f01;border-color:#e0c060}"
    ".ge-v-avoid{background:#fde2e1;color:#9b1c1c;border-color:#f5b7b1}"
    ".ge-role{display:inline-block;font-size:11px;padding:1px 6px;border-radius:6px;background:#f3f4f6;color:#333;border:1px solid #e0e0e0;white-space:nowrap}"
    ".ge-foot{margin-top:12px;font-size:12px;color:#555;line-height:1.5}"
    "@media (max-width:768px){.ge-cards{grid-template-columns:repeat(2,minmax(0,1fr))}.ge-pill{min-height:40px;font-size:14px}}"
    "</style>"
)

_VERDICT_CLASS = {
    "Top Pick": "ge-v-top",
    "Core Hold": "ge-v-core",
    "Strong Satellite": "ge-v-sat",
    "Watch / Cyclical": "ge-v-watch",
    "Avoid / High Fee": "ge-v-avoid",
}


def _fmt_pct(val: float | None, signed: bool = True) -> str:
    if val is None:
        return "–"
    v = round(float(val), 1) + 0.0  # avoid -0.0
    cls = "ge-up" if v > 0 else ("ge-dn" if v < 0 else "")
    txt = f"{v:+.1f}%" if signed else f"{v:.1f}%"
    return f"<span class='{cls}'>{txt}</span>" if cls else txt


def _fmt_dd(val: float | None) -> str:
    if val is None:
        return "–"
    v = round(float(val), 1) + 0.0
    return f"<span class='ge-dn'>{v:.1f}%</span>"


def _fmt_aum(aum_eur_m: float | int | None) -> str:
    if aum_eur_m is None:
        return "–"
    m = float(aum_eur_m)
    if m >= 1000.0:
        return f"€{m / 1000.0:.1f}B"
    return f"€{m:,.0f}M"


def _fmt_score(score: float | None, subscores: dict[str, Any] | None) -> str:
    if score is None:
        return "–"
    s = float(score)
    cls = (
        "ge-sc-hi"
        if s >= 70.0
        else "ge-sc-md"
        if s >= 58.0
        else "ge-sc-lo"
        if s >= 45.0
        else "ge-sc-bad"
    )
    sub = subscores or {}
    tip = (
        f"Compounding {sub.get('compounding', '–')}/35 · "
        f"Momentum {sub.get('momentum', '–')}/20 · "
        f"Risk {sub.get('risk', '–')}/20 · "
        f"Cost {sub.get('cost', '–')}/15 · "
        f"Structure {sub.get('structure', '–')}/10"
    )
    return f"<span class='ge-sc {cls}' title='{e(tip)}'>{s:.1f}</span>"


def _fmt_verdict(verdict: str | None) -> str:
    v = str(verdict or "–")
    cls = _VERDICT_CLASS.get(v, "")
    return f"<span class='ge-bdg {cls}'>{e(v)}</span>"



_DEBT_VERDICT_CLASS = {
    "Safest Cash Park": "ge-dv-safe",
    "Best Euribor Beater": "ge-dv-beat",
    "Balanced Short Debt": "ge-dv-bal",
    "Higher Yield / Watch DD": "ge-dv-warn",
}


def _fmt_pct2(val: float | None, signed: bool = True) -> str:
    if val is None:
        return "–"
    v = round(float(val), 2) + 0.0
    cls = "ge-up" if v > 0 else ("ge-dn" if v < 0 else "")
    txt = f"{v:+.2f}%" if signed else f"{v:.2f}%"
    return f"<span class='{cls}'>{txt}</span>" if cls else txt


def _fmt_dd2(val: float | None) -> str:
    if val is None:
        return "–"
    v = round(float(val), 2) + 0.0
    cls = "ge-dn" if v <= -3.0 else ""
    txt = f"{v:.2f}%"
    return f"<span class='{cls}'>{txt}</span>" if cls else txt


def _fmt_debt_score(score: float | None, subscores: dict[str, Any] | None) -> str:
    if score is None:
        return "–"
    s = float(score)
    cls = (
        "ge-sc-hi"
        if s >= 80.0
        else "ge-sc-md"
        if s >= 70.0
        else "ge-sc-lo"
        if s >= 50.0
        else "ge-sc-bad"
    )
    sub = subscores or {}
    tip = (
        f"Capital Safety {sub.get('safety', '–')}/35 · "
        f"Yield vs Euribor {sub.get('yield_vs_euribor', '–')}/30 · "
        f"Credit/Rate {sub.get('credit_rate', '–')}/15 · "
        f"Cost {sub.get('cost', '–')}/10 · "
        f"Liquidity/FX {sub.get('liquidity', '–')}/10"
    )
    return f"<span class='ge-sc {cls}' title='{e(tip)}'>{s:.1f}</span>"


def _fmt_debt_verdict(verdict: str | None) -> str:
    v = str(verdict or "–")
    cls = _DEBT_VERDICT_CLASS.get(v, "")
    return f"<span class='ge-bdg {cls}'>{e(v)}</span>"


def _render_debt_parking(debt: dict[str, Any] | None, panel_id: str) -> str:
    """Render the EUR Idle Cash & Debt Parking (vs. Euribor) section."""
    etfs = (debt or {}).get("etfs") or []
    if not etfs:
        return ""

    bm = (debt or {}).get("benchmarks") or {}
    meth = (debt or {}).get("methodology") or {}
    euribor_3m = float(bm.get("euribor_3m_pct") or 2.971)
    euribor_12m = float(bm.get("euribor_12m_pct") or 3.369)
    estr = float(bm.get("estr_pct") or 2.697)
    bm_date = str(bm.get("benchmark_date") or "2026-12-24")
    estr_date = str(bm.get("estr_date") or "2026-12-23")

    live_count = int((debt or {}).get("live_count") or 0)
    total = len(etfs)
    as_of = str(etfs[0].get("last_price_date") or meth.get("data_as_of") or "2026-12-23")
    if live_count > 0:
        fresh_badge = f"<span class='tag ok'>✓ Live Yahoo Finance ({live_count}/{total})</span>"
    else:
        fresh_badge = f"<span class='tag nt'>Verified baseline ({e(as_of)})</span>"

    sec_id = f"ge_debt_{e(panel_id)}"

    # Summary KPI cards
    top_debt = etfs[0]
    cash_parks = [x for x in etfs if x.get("tier") == "Overnight Cash"]
    top_cash = cash_parks[0] if cash_parks else top_debt
    beaters_n = sum(1 for x in etfs if x.get("verdict") == "Best Euribor Beater")
    safe_n = sum(1 for x in etfs if x.get("verdict") == "Safest Cash Park")

    cards = (
        "<div class=ge-cards>"
        f"<div class=ge-card><div class=k>#1 Debt Score</div>"
        f"<div class=v>{e(str(top_debt.get('ticker', '')))} · {float(top_debt.get('score') or 0):.1f}</div>"
        f"<div class=s>{e(str(top_debt.get('verdict', '')))} · TER {float(top_debt.get('ter_pct') or 0):.2f}%</div></div>"
        f"<div class=ge-card><div class=k>Safest Cash Park</div>"
        f"<div class=v>{e(str(top_cash.get('ticker', '')))} · {float(top_cash.get('score') or 0):.1f}</div>"
        f"<div class=s>3Y DD {float(top_cash.get('max_dd_3y_pct') or 0):.2f}% · {_fmt_aum(top_cash.get('aum_eur_m'))}</div></div>"
        f"<div class=ge-card><div class=k>3m Euribor Benchmark</div>"
        f"<div class=v>{euribor_3m:.3f}%</div>"
        f"<div class=s>12m {euribor_12m:.3f}% · ECB €STR {estr:.3f}%</div></div>"
        f"<div class=ge-card><div class=k>Debt Universe ({total} ETFs)</div>"
        f"<div class=v>{safe_n} Cash · {beaters_n} Beaters</div>"
        f"<div class=s>EUR Xetra Acc · EUR + EUR-Hedged US</div></div>"
        "</div>"
    )

    banner = (
        "<div class=ge-bm-banner>"
        f"<div class=ge-bm-rates>{fresh_badge}"
        + ("<span class='tag ok'>✓ Live Euribor/€STR</span>" if bm.get("live_refreshed") else "")
        + f"<span class=ge-bm-chip><b>3m Euribor:</b> {euribor_3m:.3f}% ({e(bm_date)})</span>"
        f"<span class=ge-bm-chip><b>12m Euribor:</b> {euribor_12m:.3f}% ({e(bm_date)})</span>"
        f"<span class=ge-bm-chip><b>ECB €STR:</b> {estr:.3f}% (ref {e(estr_date)})</span>"
        "</div>"
        "<b>Key factual trade-off:</b> Overnight money-market ETFs (<code>XEON</code>, <code>LYOR</code>/CSH2, <code>XG01</code>) "
        "deliver near-zero drawdown (~−0.1% in positive-rate regimes) but track €STR slightly below 3m Euribor. "
        "Ultra-short IG &amp; floating-rate ETFs (<code>ERNX</code>, <code>FRNE</code>, <code>PJSR</code>) can match or modestly beat "
        "Euribor over a full cycle (~+0.1% to +0.5% spread) with small ~0.2%–0.7% recent dips and ~1%–6% credit-stress drawdowns. "
        "<b>No market-traded debt ETF can guarantee zero downside while beating Euribor.</b> Unhedged USD/EM bond ETFs are excluded "
        "because ±10%–15% EUR/USD swings violate capital preservation."
        "</div>"
    )

    tier_counts = {t: sum(1 for x in etfs if x.get("tier") == t) for t in DEBT_TIERS}
    pills_html = (
        f"<div class=ge-pills data-ge-dpills='{sec_id}' role=group aria-label='Filter EUR Debt Parking ETFs by tier'>"
        f"<button type=button class='ge-pill active' data-tier='ALL'>All ({total})</button>"
        + "".join(
            f"<button type=button class='ge-pill' data-tier='{e(t)}'>{e(t)} ({tier_counts.get(t, 0)})</button>"
            for t in DEBT_TIERS
            if tier_counts.get(t, 0) > 0
        )
        + f"<span class=ge-cnt data-ge-dcnt='{sec_id}'>Showing {total} of {total}</span>"
        "</div>"
    )

    headers = [
        ("Rank", "ge-num stk"),
        ("Score", "ge-num"),
        ("Ticker", "ge-tk-cell"),
        ("Name", "ge-name"),
        ("Bucket / Risk Tier", ""),
        ("TER %", "ge-num"),
        ("AUM", "ge-num"),
        ("2026 YTD", "ge-num"),
        ("1Y Return", "ge-num"),
        ("vs 3m Euribor", "ge-num"),
        ("3Y CAGR", "ge-num"),
        ("5Y CAGR", "ge-num"),
        ("Max DD (10Y/SL)", "ge-num"),
        ("Max DD (3Y)", "ge-num"),
        ("Downside Profile", "ge-dp"),
        ("Verdict", ""),
    ]
    thead = "".join(
        f"<th{' class=' + cls if cls else ''}>{lbl}</th>" for lbl, cls in headers
    )

    row_parts: list[str] = []
    for x in etfs:
        rank = int(x.get("rank") or 0)
        tier = str(x.get("tier") or "")
        tk = str(x.get("ticker") or "")
        y_url = str(x.get("yahoo_url") or f"https://finance.yahoo.com/quote/{tk}.DE")
        je_url = str(x.get("justetf_url") or f"https://www.justetf.com/en/etf-profile.html?isin={x.get('isin', '')}")
        ticker_html = (
            f"<a href='{e(y_url)}' target=_blank rel=noopener><b>{e(tk)}</b></a>"
            f"<a class=ge-je href='{e(je_url)}' target=_blank rel=noopener title='Open JustETF factsheet'>JustETF</a>"
        )
        sub_meta = " · ".join(
            p for p in (
                str(x.get("isin") or ""),
                str(x.get("fx_profile") or ""),
                str(x.get("duration_bucket") or ""),
            ) if p
        )
        name_html = (
            f"<div>{e(str(x.get('name') or ''))}</div>"
            f"<div class=ge-sub>{e(sub_meta)}</div>"
        )
        ter_txt = f"{float(x.get('ter_pct')):.2f}%" if x.get("ter_pct") is not None else "–"
        spread_val = x.get("spread_vs_euribor_3m_pct")
        if spread_val is None and x.get("cagr_1y_pct") is not None:
            spread_val = round(float(x["cagr_1y_pct"]) - euribor_3m, 2)

        cells = [
            (f"#{rank}", "ge-num stk"),
            (_fmt_debt_score(x.get("score"), x.get("subscores")), "ge-num"),
            (ticker_html, "ge-tk-cell"),
            (name_html, "ge-name"),
            (f"<span class=ge-role>{e(tier)}</span>", ""),
            (ter_txt, "ge-num"),
            (_fmt_aum(x.get("aum_eur_m")), "ge-num"),
            (_fmt_pct2(x.get("ytd_2026_pct")), "ge-num"),
            (_fmt_pct2(x.get("cagr_1y_pct")), "ge-num"),
            (_fmt_pct2(spread_val), "ge-num"),
            (_fmt_pct2(x.get("cagr_3y_pct")), "ge-num"),
            (_fmt_pct2(x.get("cagr_5y_pct")), "ge-num"),
            (_fmt_dd2(x.get("max_dd_pct")), "ge-num"),
            (_fmt_dd2(x.get("max_dd_3y_pct")), "ge-num"),
            (e(str(x.get("downside_profile") or "–")), "ge-dp"),
            (_fmt_debt_verdict(x.get("verdict")), ""),
        ]
        tds = "".join(
            f"<td{' class=' + cls if cls else ''}>{val}</td>" for val, cls in cells
        )
        row_parts.append(f"<tr data-tier='{e(tier)}'>{tds}</tr>")

    table_html = (
        f"<div class=tw><table class='dt ge-tbl' id='{sec_id}_tbl'>"
        f"<tr>{thead}</tr>{''.join(row_parts)}</table></div>"
    )

    filter_js = (
        "<script>(function(){"
        f'var bar=document.querySelector(\'[data-ge-dpills="{sec_id}"]\');'
        f"var tbl=document.getElementById('{sec_id}_tbl');"
        f'var cnt=document.querySelector(\'[data-ge-dcnt="{sec_id}"]\');'
        "if(!bar||!tbl)return;"
        "var btns=bar.querySelectorAll('.ge-pill');"
        "function apply(tier){"
        "var rows=tbl.querySelectorAll('tr[data-tier]');var shown=0;"
        "for(var i=0;i<rows.length;i++){"
        "var ok=(tier==='ALL'||rows[i].getAttribute('data-tier')===tier);"
        "rows[i].style.display=ok?'':'none';if(ok)shown++;}"
        "if(cnt)cnt.textContent='Showing '+shown+' of '+rows.length;"
        "if(window.StockDeskTables&&window.StockDeskTables.syncScrollbars)window.StockDeskTables.syncScrollbars();}"
        "for(var j=0;j<btns.length;j++){(function(b){b.onclick=function(){"
        "for(var k=0;k<btns.length;k++)btns[k].classList.remove('active');"
        "b.classList.add('active');apply(b.getAttribute('data-tier'));};})(btns[j]);}"
        "})();</script>"
    )

    fx_note = meth.get("unhedged_fx_exclusion_note") or (
        "Global screen includes EUR-hedged US short-duration bond ETFs (PR1H, CEBU). "
        "Unhedged USD/EM bond ETFs are excluded because ±10–15% EUR/USD FX swings violate capital preservation."
    )
    methodology_html = (
        "<details class=why><summary>Debt Parking selection framework &amp; 0–100 composite score methodology</summary>"
        "<ul>"
        "<li><b>Capital Preservation / Downside Safety (35%):</b> 20 pts from 10Y/Since-Launch Max Drawdown (≤0.5% → 20, 3.5% → 14, 10% → 4, ≥20% → 0; post-Jul-2022 launches scaled ×0.85 cap 17.0) + 15 pts from 3Y positive-rate Max Drawdown (≤0.25% → 15, 1.5% → 9, 4% → 2, ≥6% → 0). Funds that crash cannot rank #1.</li>"
        "<li><b>Yield / Return vs. 3m Euribor (30%):</b> 15 pts from 1Y EUR return spread vs. 3m Euribor + 15 pts from 3Y CAGR spread vs. 3m Euribor (since-launch ×0.85 cap 12.75 if 3Y n/a). Piecewise linear: −3.0% → 0, −1.0% → 8.5, 0.0% (matches Euribor) → 12.5, ≥+1.0% → 15.0.</li>"
        "<li><b>Credit Quality &amp; Rate-Risk Control (15%):</b> Up to 8 pts Credit Quality (Sovereign AAA/€STR 8.0, Sovereign AA+ 7.5, Sovereign IG 7.0, Corporate IG 6.0, High Yield 1.5) + up to 7 pts Duration Control (Overnight/Floating ≤0.3Y 7.0, Ultra-Short 0.3–0.7Y 6.0, Short 1–3Y 3.5).</li>"
        "<li><b>Cost Efficiency / TER (10%):</b> Linear from TER 0.07% (10.0 pts) to 0.45% (0.0 pts), since fees eat a large slice of bond yields.</li>"
        "<li><b>Liquidity, Structure &amp; Portability (10%):</b> EUR-native physical 4.0 pts (EUR-native swap or EUR-hedged physical 3.5) + AUM tier (≥€5B: 6.0, €1B–5B: 5.0, €250M–1B: 4.0, €100M–250M: 3.0, &lt;€100M: 2.0). All funds are Xetra (.DE) UCITS Accumulating &amp; IBKR-portable.</li>"
        "<li><b>Verdict tiers:</b> <i>Safest Cash Park</i> (Overnight Cash, Score ≥ 75) · <i>Best Euribor Beater</i> (Score ≥ 75 &amp; 1Y or 3Y ≥ 3m Euribor) · <i>Balanced Short Debt</i> (Score 50–74.9 or below Euribor, MaxDD &lt; 10%) · <i>Higher Yield / Watch DD</i> (HY, MaxDD ≥ 10%, or Score &lt; 50).</li>"
        "</ul>"
        f"<p class=ge-foot>{e(str(fx_note))} Hover any Score badge for its 5-pillar breakdown. Display only — factual comparison, not investment advice.</p>"
        "</details>"
    )

    return (
        f"<section class=ge-debt-sec id='{sec_id}'>"
        "<h3>EUR Idle Cash &amp; Debt Parking (vs. Euribor)</h3>"
        f"{banner}{cards}{pills_html}{table_html}{methodology_html}{filter_js}"
        "</section>"
    )


_UST_TENORS = ("1M", "3M", "6M", "1Y", "2Y", "5Y", "10Y", "20Y", "30Y")


def _fmt_yield(val: Any) -> str:
    try:
        return f"{float(val):.2f}%"
    except (TypeError, ValueError):
        return "n/a"


def _debt_row(debt: dict[str, Any] | None, ticker: str) -> dict[str, Any]:
    for x in (debt or {}).get("etfs") or []:
        if str(x.get("ticker")) == ticker:
            return x
    return {}


def _render_us_treasuries(
    ust: dict[str, Any] | None, debt: dict[str, Any] | None, panel_id: str
) -> str:
    """Render the US Treasuries (unhedged USD) comparison section (educational, display only)."""
    ust = ust or {}
    etfs = ust.get("etfs") or []
    curve = ust.get("curve") or {}
    yields = curve.get("yields") or {}
    if not etfs and not yields:
        return ""

    sec_id = f"ge_ust_{e(panel_id)}"
    curve_date = str(curve.get("as_of") or "n/a")
    curve_url = str(curve.get("source_url") or "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve")
    curve_badge = (
        f"<span class='tag ok'>✓ Live US Treasury curve ({e(curve_date)})</span>"
        if curve.get("live_refreshed")
        else f"<span class='tag nt'>Baseline US Treasury curve ({e(curve_date)})</span>"
    )
    live_n = int(ust.get("live_count") or 0)
    etf_badge = (
        f"<span class='tag ok'>✓ Live Yahoo 1Y returns ({live_n}/{len(etfs)})</span>"
        if live_n
        else "<span class='tag nt'>Baseline 1Y returns</span>"
    )

    # 1. Yield curve strip
    curve_cells = "".join(
        f"<th class=ge-num>{t}</th>" for t in _UST_TENORS
    )
    curve_vals = "".join(
        f"<td class=ge-num>{_fmt_yield(yields.get(t))}</td>" for t in _UST_TENORS
    )
    curve_html = (
        "<h4>US Treasury par yield curve</h4>"
        f"<div class=tw><table class='dt ge-tbl' id='{sec_id}_curve'>"
        f"<tr><th>As of</th>{curve_cells}</tr>"
        f"<tr><td>{e(curve_date)}</td>{curve_vals}</tr></table></div>"
        f"<p class=ge-foot>Source: <a href='{e(curve_url)}' target=_blank rel=noopener>US Treasury daily par yield curve</a> "
        "(bills 1M–1Y, notes 2Y–10Y, bonds 20Y–30Y). Yields in USD, annualised.</p>"
    )

    # 2. Comparison block: unhedged USD vs EUR-hedged PR1H vs EUR cash parks
    bm = (debt or {}).get("benchmarks") or {}
    eur3m = bm.get("euribor_3m_pct")
    estr = bm.get("estr_pct")
    us3m = yields.get("3M")
    gap_txt = "n/a"
    if us3m is not None and eur3m is not None:
        gap_txt = f"{float(us3m) - float(eur3m):+.2f} pp"
    fx = ust.get("fx") or {}
    fx_chg = fx.get("eurusd_1y_change_pct")
    fx_txt = "n/a"
    if fx_chg is not None:
        direction = "USD stronger vs EUR" if float(fx_chg) < 0 else "USD weaker vs EUR"
        fx_txt = f"EUR/USD {float(fx_chg):+.2f}% over 1Y ({direction}), {fx.get('eurusd', 'n/a')} on {e(str(fx.get('as_of') or 'n/a'))}"

    ib01 = next((x for x in etfs if x.get("ticker") == "IB01"), etfs[0] if etfs else {})
    pr1h = _debt_row(debt, "PR1H")
    ernx = _debt_row(debt, "ERNX")
    xeon = _debt_row(debt, "XEON")

    rates_html = (
        "<div class=ge-bm-banner><div class=ge-bm-rates>"
        f"<span class=ge-bm-chip><b>US 3M T-bill:</b> {_fmt_yield(us3m)} ({e(curve_date)})</span>"
        f"<span class=ge-bm-chip><b>3m Euribor:</b> {_fmt_yield(eur3m)} ({e(str(bm.get('benchmark_date') or 'n/a'))})</span>"
        f"<span class=ge-bm-chip><b>ECB €STR:</b> {_fmt_yield(estr)} (ref {e(str(bm.get('estr_date') or 'n/a'))})</span>"
        f"<span class=ge-bm-chip><b>US–euro 3M gap:</b> {gap_txt}</span>"
        "</div>"
        f"<b>Currency:</b> {fx_txt}. "
        "<b>How the three routes compare:</b> an <i>unhedged</i> USD Treasury fund earns roughly the US yield, "
        "but its value in euros also moves one-for-one with EUR/USD (often ±5–15% a year), so its EUR return can be far above or below the yield. "
        "A <i>EUR-hedged</i> fund such as PR1H removes most of that currency swing, but the hedge costs roughly the gap between US and euro short-term rates, "
        "so its return ends up close to euro short rates (minus fees). EUR cash parks (ERNX, XEON) earn roughly €STR / 3m Euribor with no currency risk. "
        "In other words, the extra US yield is not free money for a euro investor: you either accept EUR/USD risk or pay it away in hedging cost."
        "</div>"
    )

    def _y(x: dict[str, Any]) -> str:
        if x.get("ytm_pct") is None:
            return "n/a"
        return f"{float(x['ytm_pct']):.2f}% {e(str(x.get('ytm_label') or ''))}"

    cmp_rows = [
        (
            "Unhedged USD Treasury ETF",
            f"{e(str(ib01.get('ticker', 'IB01')))} (0-1Y)",
            f"≈ US T-bill yield ({_y(ib01)}) minus TER, then ± EUR/USD move",
            "Full EUR/USD risk",
            _fmt_pct2(ib01.get("return_1y_eur_pct")),
        ),
        (
            "EUR-hedged US Treasury ETF",
            "PR1H (0-1Y, EUR-hedged)",
            "≈ US T-bill yield minus hedge cost ≈ euro short rate minus TER",
            "Mostly hedged",
            _fmt_pct2(pr1h.get("cagr_1y_pct")),
        ),
        (
            "EUR cash park (ultra-short)",
            "ERNX",
            f"≈ 3m Euribor ({_fmt_yield(eur3m)}) ± small credit spread, minus TER",
            "No FX risk (EUR)",
            _fmt_pct2(ernx.get("cagr_1y_pct")),
        ),
        (
            "EUR cash park (overnight)",
            "XEON",
            f"≈ €STR ({_fmt_yield(estr)}) minus TER",
            "No FX risk (EUR)",
            _fmt_pct2(xeon.get("cagr_1y_pct")),
        ),
    ]
    cmp_html = (
        "<h4>Unhedged vs hedged vs EUR cash (for a EUR-based investor)</h4>"
        f"<div class=tw><table class='dt ge-tbl' id='{sec_id}_cmp'>"
        "<tr><th>Route</th><th>Example</th><th>What it roughly earns</th><th>Currency risk</th><th class=ge-num>1Y return in EUR</th></tr>"
        + "".join(
            f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td><td class=ge-num>{r}</td></tr>"
            for a, b, c, d, r in cmp_rows
        )
        + "</table></div>"
        "<p class=ge-foot>Past 1Y returns mostly reflect what EUR/USD did over the period, not a forecast. "
        "<b>Finnish tax:</b> interest and fund gains are capital income, taxed at 30% up to €30,000 a year and 34% above that "
        "(<a href='https://www.vero.fi/en/individuals/tax-cards-and-tax-returns/income/capital-income/' target=_blank rel=noopener>Vero</a>). "
        "For an accumulating ETF the gain is taxed when sold, and it is measured in euros, so currency gains and losses count too.</p>"
    )

    # 3. ETF shortlist table
    headers = [
        ("Ticker", "ge-tk-cell"),
        ("Name", "ge-name"),
        ("Maturity bucket", ""),
        ("Listings (trading ccy)", ""),
        ("TER %", "ge-num"),
        ("AUM", "ge-num"),
        ("Acc/Dist", ""),
        ("Yield (as of)", "ge-num"),
        ("1Y USD", "ge-num"),
        ("1Y EUR", "ge-num"),
    ]
    thead = "".join(f"<th{' class=' + c if c else ''}>{h}</th>" for h, c in headers)
    rows_html: list[str] = []
    for x in etfs:
        tk = str(x.get("ticker") or "")
        isin = str(x.get("isin") or "")
        y_url = str(x.get("yahoo_url") or f"https://finance.yahoo.com/quote/{x.get('yahoo_ticker', tk)}")
        je_url = str(x.get("justetf_url") or f"https://www.justetf.com/en/etf-profile.html?isin={isin}")
        ticker_html = (
            f"<a href='{e(y_url)}' target=_blank rel=noopener><b>{e(tk)}</b></a>"
            f"<a class=ge-je href='{e(je_url)}' target=_blank rel=noopener title='Open JustETF factsheet'>JustETF</a>"
        )
        iss_url = str(x.get("issuer_url") or "")
        issuer = e(str(x.get("issuer") or ""))
        issuer_html = f"<a href='{e(iss_url)}' target=_blank rel=noopener>{issuer}</a>" if iss_url else issuer
        name_html = (
            f"<div>{e(str(x.get('name') or ''))}</div>"
            f"<div class=ge-sub>{e(isin)} · {issuer_html} · USD unhedged</div>"
        )
        ytm = "n/a"
        if x.get("ytm_pct") is not None:
            ytm = (
                f"{float(x['ytm_pct']):.2f}%<div class=ge-sub>{e(str(x.get('ytm_label') or 'YTM'))}"
                f" · {e(str(x.get('ytm_as_of') or ''))}</div>"
            )
        ter = f"{float(x['ter_pct']):.2f}%" if x.get("ter_pct") is not None else "n/a"
        aum = _fmt_aum(x.get("aum_eur_m")) if x.get("aum_eur_m") is not None else "n/a"
        cells = [
            (ticker_html, "ge-tk-cell"),
            (name_html, "ge-name"),
            (f"<span class=ge-role>{e(str(x.get('bucket') or ''))}</span>", ""),
            (e(str(x.get("listing") or "")), ""),
            (ter, "ge-num"),
            (aum, "ge-num"),
            (e(str(x.get("distribution") or "")), ""),
            (ytm, "ge-num"),
            (_fmt_pct2(x.get("return_1y_usd_pct")), "ge-num"),
            (_fmt_pct2(x.get("return_1y_eur_pct")), "ge-num"),
        ]
        rows_html.append(
            "<tr>" + "".join(f"<td{' class=' + c if c else ''}>{v}</td>" for v, c in cells) + "</tr>"
        )
    etf_html = (
        "<h4>Unhedged USD Treasury UCITS ETFs (EU-retail-eligible, have a PRIIPs KID)</h4>"
        f"<div class=tw><table class='dt ge-tbl' id='{sec_id}_tbl'><tr>{thead}</tr>{''.join(rows_html)}</table></div>"
        "<p class=ge-foot>Not scored or ranked: this list is a side-by-side reference, ordered short to long maturity. "
        "TER, AUM (justETF, EUR) and listings checked 29 Dec 2026; yields are the issuer-published average yield to maturity "
        "(Xtrackers publishes yield to worst) as of the date shown; n/a means not verified. 1Y USD is the fund's return in dollars; "
        "1Y EUR converts it with EUR/USD. Longer maturities carry more price risk when yields move.</p>"
    )

    # 4. How to buy from Finland
    how_html = (
        "<details class=why open><summary>How a Finland-based investor can hold US Treasuries (IBKR)</summary><ul>"
        "<li><b>Direct Treasury bills/notes/bonds:</b> IBKR does not offer Treasury auctions, but you can buy existing Treasuries in the "
        "secondary market through its Bond Search (TWS / Client Portal). Plain fixed-rate and zero-coupon government bonds (bills, notes, bonds) "
        "are generally outside the PRIIPs KID requirement, so EU retail clients can usually trade them; inflation-linked TIPS may be treated differently. You pay in USD (convert EUR first), a bill held to maturity returns its face value "
        "in USD, and minimum order sizes show in the trade ticket.</li>"
        "<li><b>US-listed ETFs (e.g. SGOV, BIL, SHV):</b> US issuers generally do not publish a PRIIPs KID, so IBKR must reject opening orders "
        "from EEA/UK retail clients. IBKR lists the alternatives as European-issued (UCITS) equivalents, CFDs, or reclassification as a professional client.</li>"
        "<li><b>UCITS ETFs (table above):</b> Irish-domiciled, have a KID, and trade on LSE, Xetra or SIX, mostly in USD. "
        "Accumulating share classes reinvest the coupons, so there is no yearly distribution to declare.</li>"
        "</ul></details>"
    )

    src_items = "".join(
        f"<li><a href='{e(str(s.get('url') or ''))}' target=_blank rel=noopener>{e(str(s.get('label') or ''))}</a></li>"
        for s in (ust.get("sources") or [])
        if s.get("url")
    )
    sources_html = (
        f"<details class=why><summary>Sources</summary><ul>{src_items}</ul></details>" if src_items else ""
    )

    return (
        f"<section class=ge-debt-sec id='{sec_id}'>"
        f"<h3>{e(str(ust.get('title') or 'US Treasuries (unhedged USD)'))}</h3>"
        f"<div class=ge-banner>{curve_badge} {etf_badge} · Compare US Treasury yields with euro cash rates. "
        "Educational comparison only, not investment advice or a recommendation to buy or sell.</div>"
        f"{curve_html}{rates_html}{cmp_html}{etf_html}{how_html}{sources_html}"
        "</section>"
    )


def render(data: dict[str, Any] | None, panel_id: str = "us") -> str:
    """Render the Global ETFs ranked tab HTML."""
    etfs = (data or {}).get("etfs") or []
    if not etfs:
        return (
            "<h2>Global ETFs</h2>"
            "<p class=note>No Global ETFs ranking data available yet.</p>"
        )

    meth = (data or {}).get("methodology") or {}
    live_count = int((data or {}).get("live_count") or 0)
    total = len(etfs)
    as_of = str(etfs[0].get("last_price_date") or meth.get("data_as_of") or "2026-12-23")

    if live_count > 0:
        fresh_badge = f"<span class='tag ok'>✓ Live Yahoo Finance ({live_count}/{total})</span>"
    else:
        fresh_badge = f"<span class='tag nt'>Verified baseline ({e(as_of)})</span>"

    # Summary KPI cards
    top_etf = etfs[0]
    core_etfs = [x for x in etfs if x.get("role") == "Core"]
    top_core = core_etfs[0] if core_etfs else top_etf
    lowest_ter = min(etfs, key=lambda x: float(x.get("ter_pct") or 99.0))
    top_pick_n = sum(1 for x in etfs if x.get("verdict") == "Top Pick")
    core_hold_n = sum(1 for x in etfs if x.get("verdict") == "Core Hold")
    sat_n = sum(1 for x in etfs if x.get("verdict") == "Strong Satellite")

    cards = (
        "<div class=ge-cards>"
        f"<div class=ge-card><div class=k>#1 Overall</div>"
        f"<div class=v>{e(str(top_etf.get('ticker', '')))} · {float(top_etf.get('score') or 0):.1f}</div>"
        f"<div class=s>{e(str(top_etf.get('region_country', '')))} · TER {float(top_etf.get('ter_pct') or 0):.2f}%</div></div>"
        f"<div class=ge-card><div class=k>Top Core ETF</div>"
        f"<div class=v>{e(str(top_core.get('ticker', '')))} · {float(top_core.get('score') or 0):.1f}</div>"
        f"<div class=s>TER {float(top_core.get('ter_pct') or 0):.2f}% · {_fmt_aum(top_core.get('aum_eur_m'))}</div></div>"
        f"<div class=ge-card><div class=k>Lowest TER</div>"
        f"<div class=v>{float(lowest_ter.get('ter_pct') or 0):.2f}%</div>"
        f"<div class=s>{e(', '.join(str(x['ticker']) for x in etfs if float(x.get('ter_pct') or 99) == float(lowest_ter.get('ter_pct') or 0)))}</div></div>"
        f"<div class=ge-card><div class=k>Universe ({total} ETFs)</div>"
        f"<div class=v>{top_pick_n} Top · {core_hold_n} Core</div>"
        f"<div class=s>{sat_n} Strong Satellite · EUR Xetra Acc</div></div>"
        "</div>"
    )

    # Role filter pills
    cid = f"ge_root_{e(panel_id)}"
    role_counts = {r: sum(1 for x in etfs if x.get("role") == r) for r in ROLES}
    pills_html = (
        f"<div class=ge-pills data-ge-pills='{cid}' role=group aria-label='Filter Global ETFs by role'>"
        f"<button type=button class='ge-pill active' data-role='ALL'>All ({total})</button>"
        + "".join(
            f"<button type=button class='ge-pill' data-role='{e(r)}'>{e(r)} ({role_counts.get(r, 0)})</button>"
            for r in ROLES
        )
        + f"<span class=ge-cnt data-ge-cnt='{cid}'>Showing {total} of {total}</span>"
        "</div>"
    )

    headers = [
        ("Rank", "ge-num stk"),
        ("Score", "ge-num"),
        ("Ticker", "ge-tk-cell"),
        ("Name", "ge-name"),
        ("Region / Country", ""),
        ("Role", ""),
        ("TER %", "ge-num"),
        ("AUM", "ge-num"),
        ("Replication", ""),
        ("2026 YTD", "ge-num"),
        ("1Y", "ge-num"),
        ("3Y CAGR", "ge-num"),
        ("5Y CAGR", "ge-num"),
        ("10Y CAGR", "ge-num"),
        ("Since-Launch CAGR", "ge-num"),
        ("10Y MaxDD", "ge-num"),
        ("Verdict", ""),
    ]
    thead = "".join(
        f"<th{' class=' + cls if cls else ''}>{e(label)}</th>"
        for label, cls in headers
    )

    row_parts: list[str] = []
    for x in etfs:
        rank = int(x.get("rank") or 0)
        ticker = str(x.get("ticker") or "")
        yahoo_url = str(x.get("yahoo_url") or f"https://finance.yahoo.com/quote/{x.get('yahoo_ticker', ticker)}/")
        justetf_url = str(x.get("justetf_url") or f"https://www.justetf.com/en/etf-profile.html?isin={x.get('isin', '')}")
        isin = str(x.get("isin") or "")
        role = str(x.get("role") or "")
        ter = x.get("ter_pct")
        ter_txt = f"{float(ter):.2f}%" if ter is not None else "–"

        ticker_html = (
            f"<a class=tk target=_blank rel=noopener href='{e(yahoo_url)}'>{e(ticker)}</a>"
            f"<a class=ge-je target=_blank rel=noopener href='{e(justetf_url)}' title='Open JustETF profile ({e(isin)})'>JustETF</a>"
        )
        name_html = (
            f"{e(str(x.get('name') or ''))}"
            + (f"<div class=ge-sub>{e(isin)} · {e(str(x.get('yahoo_ticker') or ''))}</div>" if isin else "")
        )

        cells = [
            (f"#{rank}", "ge-num stk"),
            (_fmt_score(x.get("score"), x.get("subscores")), "ge-num"),
            (ticker_html, "ge-tk-cell"),
            (name_html, "ge-name"),
            (e(str(x.get("region_country") or "–")), ""),
            (f"<span class=ge-role>{e(role)}</span>", ""),
            (ter_txt, "ge-num"),
            (_fmt_aum(x.get("aum_eur_m")), "ge-num"),
            (e(str(x.get("replication") or "–")), ""),
            (_fmt_pct(x.get("ytd_2026_pct")), "ge-num"),
            (_fmt_pct(x.get("cagr_1y_pct")), "ge-num"),
            (_fmt_pct(x.get("cagr_3y_pct")), "ge-num"),
            (_fmt_pct(x.get("cagr_5y_pct")), "ge-num"),
            (_fmt_pct(x.get("cagr_10y_pct")), "ge-num"),
            (_fmt_pct(x.get("cagr_since_launch_pct")), "ge-num"),
            (_fmt_dd(x.get("max_dd_pct")), "ge-num"),
            (_fmt_verdict(x.get("verdict")), ""),
        ]
        tds = "".join(
            f"<td{' class=' + cls if cls else ''}>{val}</td>" for val, cls in cells
        )
        row_parts.append(f"<tr data-role='{e(role)}'>{tds}</tr>")

    table_html = (
        f"<div class=tw><table class='dt ge-tbl' id='{cid}_tbl'>"
        f"<tr>{thead}</tr>{''.join(row_parts)}</table></div>"
    )

    # Scoped role-pill filter JS (compatible with lazy tab runScripts & StockDeskTables)
    filter_js = (
        "<script>(function(){"
        f"var bar=document.querySelector('[data-ge-pills=\"{cid}\"]');"
        f"var tbl=document.getElementById('{cid}_tbl');"
        f"var cnt=document.querySelector('[data-ge-cnt=\"{cid}\"]');"
        "if(!bar||!tbl)return;"
        "var btns=bar.querySelectorAll('.ge-pill');"
        "function apply(role){"
        "var rows=tbl.querySelectorAll('tr[data-role]');var shown=0;"
        "for(var i=0;i<rows.length;i++){"
        "var ok=(role==='ALL'||rows[i].getAttribute('data-role')===role);"
        "rows[i].style.display=ok?'':'none';if(ok)shown++;}"
        "if(cnt)cnt.textContent='Showing '+shown+' of '+rows.length;"
        "if(window.StockDeskTables&&window.StockDeskTables.syncScrollbars)window.StockDeskTables.syncScrollbars();}"
        "for(var j=0;j<btns.length;j++){(function(b){b.onclick=function(){"
        "for(var k=0;k<btns.length;k++)btns[k].classList.remove('active');"
        "b.classList.add('active');apply(b.getAttribute('data-role'));};})(btns[j]);}"
        "})();</script>"
    )

    exclusions = meth.get("exclusions_note") or (
        "Greece (Amundi MSCI Greece UCITS ETF) is Distributing-only with no Accumulating UCITS equivalent, so it is excluded."
    )
    methodology_html = (
        "<details class=why><summary>Scoring methodology &amp; verdict tiers (0–100 composite)</summary>"
        "<ul>"
        "<li><b>Long-term compounding (35%):</b> Linear 0%–20% EUR CAGR → 0–35 pts. Uses 10Y CAGR when available; younger funds are scaled &amp; capped (7–9.9Y ×0.95 cap 33.5; 5Y ×0.92 cap 32.0; 3–4.9Y ×0.80 cap 23.0; &lt;3Y ×0.75 cap 20.0) so bull-market-only launches cannot leapfrog full-cycle funds.</li>"
        "<li><b>Medium-term momentum (20%):</b> Linear 0%–22% → 0–20 pts from 60% 3Y CAGR + 40% 5Y CAGR (scaled &amp; capped when 5Y/3Y is unavailable).</li>"
        "<li><b>Risk control (20%):</b> 12 pts from 10Y Max Drawdown (−15% → 12 pts, −55% → 0 pts) + 8 pts from Effective CAGR / |MaxDD| ratio (0.0 → 0 pts, 0.60 → 8 pts). Funds with Yahoo history starting after 2022-01-15 are capped at 7.5 + 5.0 = 12.5 pts.</li>"
        "<li><b>Cost efficiency (15%):</b> Linear from TER 0.07% (15 pts) to 0.75% (0 pts).</li>"
        "<li><b>Structure, liquidity &amp; portability (10%):</b> Physical 3.5 pts (Synthetic 1.5) + AUM tier (≥€5B: 3.5, €1B–5B: 3.0, €500M–1B: 2.2, €250M–500M: 1.5, &lt;€250M: 0.8) + Xetra EUR UCITS Accumulating portability 3.0 pts.</li>"
        "<li><b>Verdict tiers:</b> <i>Avoid / High Fee</i> (TER ≥ 0.45% or Score &lt; 35) · <i>Top Pick</i> (Score ≥ 71.5, or Core ≥ 67.0) · <i>Core Hold</i> (Core ≥ 55.0) · <i>Strong Satellite</i> (Score ≥ 55.0) · <i>Watch / Cyclical</i> (Score 35.0–54.9).</li>"
        "</ul>"
        f"<p class=ge-foot>{e(str(exclusions))} Hover any Score badge for its 5-pillar breakdown. Display only — factual comparison, not investment advice.</p>"
        "</details>"
    )

    debt_data = (data or {}).get("debt_parking") or {}
    debt_html = _render_debt_parking(debt_data, panel_id=panel_id)
    jump_html = (
        f"<a class=ge-jump href='#ge_debt_{e(panel_id)}'>"
        f"↓ Jump to EUR Idle Cash &amp; Debt Parking ({len(debt_data.get('etfs') or [])} ETFs vs. Euribor)</a>"
        if debt_html
        else ""
    )
    ust_data = (data or {}).get("us_treasuries") or {}
    ust_html = _render_us_treasuries(ust_data, debt_data, panel_id=panel_id)
    if ust_html:
        jump_html += (
            f" <a class=ge-jump href='#ge_ust_{e(panel_id)}'>"
            f"↓ Jump to US Treasuries (unhedged USD, {len(ust_data.get('etfs') or [])} ETFs)</a>"
        )

    return (
        f"{CSS}<div class=ge-wrap id='{cid}'>"
        "<h2>Global ETFs</h2>"
        f"{jump_html}"
        f"<div class=ge-banner>{fresh_badge} · <b>{total} EUR-traded Xetra (.DE) UCITS Accumulating ETFs</b> "
        f"(IBKR-portable, no Finnish annual dividend tax drag). Prices &amp; EUR total returns as of <b>{e(as_of)}</b>; "
        "click any Ticker for Yahoo Finance or <b>JustETF</b> for factsheet/ISIN. Display only, not investment advice.</div>"
        f"{cards}{pills_html}{table_html}{methodology_html}{filter_js}"
        f"{debt_html}"
        f"{ust_html}"
        "</div>"
    )
