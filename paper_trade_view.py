"""Dragon Portfolio Paper Trade tab renderer (display only, no real orders).

Renders the persisted EUR 100,000 multi-asset, sector-diversified Dragon Portfolio
paper-trading dashboard for the owner page, including locked entry dates/prices,
live mark-to-market Open P&L (EUR, USD, %), Realized P&L, Closed Trades history,
Sector Breakdown with <=25% cap bars, and a local client-side What-If preview that
never modifies the persisted ledger.
"""
from __future__ import annotations

import html
import json
from typing import Any

import paper_trade as PT

e = html.escape

CSS = (
    "<style>"
    ".pt-banner{background:#eef5ff;border:1px solid #9cc0ef;border-radius:10px;padding:10px 12px;margin:8px 0;font-size:13px}"
    ".pt-whatif{display:none;background:#fff4ce;border:1px solid #e0c060;border-radius:8px;padding:8px 10px;margin:8px 0;font-size:13px;color:#5c3d00}"
    ".pt-ctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0;padding:8px 10px;background:#fff;border:1px solid #ddd;border-radius:10px}"
    ".pt-ctl button{font:13px system-ui,sans-serif;font-weight:600;padding:6px 12px;border:1px solid #1a73e8;background:#1a73e8;color:#fff;border-radius:6px;cursor:pointer}"
    ".pt-ctl button:hover{background:#1558b0}"
    ".pt-ctl button.sec{background:#fff;color:#333;border-color:#ccc}"
    ".pt-ctl button.sec:hover{background:#f3f3f3}"
    ".pt-ctl label{font-size:13px;color:#444;display:inline-flex;align-items:center;gap:4px}"
    ".pt-ctl select{font:13px system-ui,sans-serif;padding:4px 6px;border:1px solid #ccc;border-radius:6px;background:#fff}"
    ".pt-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px;margin:10px 0}"
    ".pt-card{background:#fff;border:1px solid #e0e0e0;border-radius:10px;padding:10px 12px}"
    ".pt-card .k{font-size:11px;text-transform:uppercase;letter-spacing:.03em;color:#666}"
    ".pt-card .v{font-size:19px;font-weight:700;margin-top:2px;font-variant-numeric:tabular-nums}"
    ".pt-card .s{font-size:12px;color:#666;margin-top:2px}"
    ".pt-up{color:#137333}.pt-dn{color:#b3261e}.pt-nt{color:#444}"
    ".pt-macro{background:#fff;border:1px solid #e3e3e3;border-radius:10px;padding:10px 12px;margin:10px 0;font-size:13px;line-height:1.55}"
    ".pt-pills{display:flex;flex-wrap:wrap;gap:4px;margin:4px 0}"
    ".pt-pill{display:inline-block;font-size:11px;padding:1px 6px;border-radius:6px;background:#eef5ff;color:#0b57d0;border:1px solid #cfe0fc}"
    ".pt-pill.metals{background:#fff4ce;color:#7a4f01;border-color:#e0c060}"
    ".pt-pill.crypto{background:#f3e8fd;color:#6a1b9a;border-color:#d7b4f3}"
    ".pt-pill.regime-red{background:#fde2e1;color:#9b1c1c;border-color:#f5b7b1}"
    ".pt-pill.regime-green{background:#d7f5dd;color:#137333;border-color:#a8e6b4}"
    ".pt-pill.regime-yellow{background:#fff4ce;color:#7a4f01;border-color:#e0c060}"
    ".pt-bar-bg{width:110px;height:10px;background:#eee;border-radius:5px;overflow:hidden;display:inline-block;vertical-align:middle}"
    ".pt-bar-fg{height:100%;background:#1a73e8;border-radius:5px}"
    ".pt-bar-fg.over{background:#c62828}"
    ".pt-num{font-variant-numeric:tabular-nums;text-align:right}"
    ".pt-rat{white-space:normal;min-width:200px;max-width:320px;font-size:12px}"
    ".pt-rat details{margin-top:3px}.pt-rat summary{cursor:pointer;color:#0b57d0;font-weight:600}"
    ".pt-rat ul{margin:4px 0 2px 16px;padding:0}.pt-rat li{margin:1px 0}"
    ".pt-ts{font-size:12px;color:#555;margin-left:auto}"
    ".pt-wrap{margin:6px 0;padding-bottom:calc(40px + env(safe-area-inset-bottom,0px))}"
    ".pt-wrap .tw{overflow-x:auto;overflow-y:visible;max-height:none;-webkit-overflow-scrolling:touch;margin-bottom:14px}"
    ".pt-wrap th{position:static}"
    ".pt-wrap td.stk,.pt-wrap th.stk{position:sticky;left:0;z-index:2;background:#fff;box-shadow:2px 0 6px rgba(0,0,0,0.14)}"
    ".pt-wrap th.stk{z-index:4;background:#f0f0f0}"
    ".pt-tk{white-space:normal;min-width:105px;max-width:155px;line-height:1.3}"
    ".pt-sec-col{white-space:normal;min-width:95px;max-width:130px}"
    ".pt-tabs-col{white-space:normal;min-width:120px;max-width:185px;font-size:12px}"
    ".pt-why{white-space:normal;min-width:160px;max-width:250px;font-size:12px}"
    ".pt-foot{margin:14px 0 8px;padding-top:10px;border-top:1px solid #e3e3e3;line-height:1.45}"
    "@media (max-width:720px){"
    ".pt-wrap td.stk,.pt-wrap th.stk{position:sticky;left:0;z-index:3;background:#fff;min-width:74px;max-width:92px;overflow:hidden;text-overflow:ellipsis;box-shadow:2px 0 6px rgba(0,0,0,0.22)}"
    ".pt-wrap th.stk{z-index:4;background:#f0f0f0}"
    ".pt-wrap td.stk.pt-tk{white-space:normal}"
    ".pt-wrap td.stk.pt-tk a.tk,.pt-wrap td.stk.pt-tk .note{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
    ".pt-wrap td.stk.pt-tk .note{font-size:11px}"
    ".pt-ctl{gap:6px;padding:8px}"
    ".pt-ctl button{min-height:40px;padding:8px 12px;font-size:14px}"
    ".pt-ctl select{font-size:16px;min-height:40px;padding:8px 10px}"
    ".pt-ts{margin-left:0;width:100%}"
    ".pt-cards{grid-template-columns:repeat(2,minmax(0,1fr))}"
    "}"
    "@media (max-width:360px){.pt-cards{grid-template-columns:1fr}}"
    "</style>"
)


def _fmt_eur(v: float, signed: bool = False) -> str:
    if signed:
        return f"€{v:+,.2f}"
    return f"€{v:,.2f}"


def _fmt_usd(v: float | None, signed: bool = False) -> str:
    if v is None:
        return "–"
    if signed:
        sign = "+" if v >= 0 else "-"
        av = abs(v)
        return f"{sign}${av:,.4f}" if av < 5.0 else f"{sign}${av:,.2f}"
    if abs(v) < 5.0:
        return "$" + f"{v:,.4f}"
    return "$" + f"{v:,.2f}"


def _pnl_cls(v: float) -> str:
    if v > 0.005:
        return "pt-up"
    if v < -0.005:
        return "pt-dn"
    return "pt-nt"


def _asset_pill(asset_class: str) -> str:
    if asset_class == "Metals":
        return "<span class='pt-pill metals'>Metals</span>"
    if asset_class == "Crypto":
        return "<span class='pt-pill crypto'>Crypto</span>"
    return "<span class=pt-pill>Equity</span>"


def _render_cards(summary: dict[str, Any]) -> str:
    pnl_c = _pnl_cls(summary["open_pnl_eur"])
    day_eur = float(summary.get("day_pnl_eur", 0.0))
    day_usd = float(summary.get("day_pnl_usd", 0.0))
    day_pct = float(summary.get("day_pnl_pct", 0.0))
    day_cov = int(summary.get("day_pnl_covered", 0))
    day_c = _pnl_cls(day_eur) if day_cov > 0 else "pt-nt"
    day_val_html = _fmt_eur(day_eur, True) if (day_cov > 0 or summary["open_positions"] == 0) else "–"
    day_sub_html = (
        f"{_fmt_usd(day_usd, True)} ({day_pct:+.2f}% vs prev close)"
        if (day_cov > 0 or summary["open_positions"] == 0)
        else "Prev close unavailable"
    )
    real_eur = float(summary.get("realized_pnl_eur", 0.0))
    real_usd = float(summary.get("realized_pnl_usd", 0.0))
    real_c = _pnl_cls(real_eur)
    ret_c = _pnl_cls(summary["total_return_pct"])
    open_usd = float(summary.get("open_pnl_usd", 0.0))
    closed_cnt = int(summary.get("closed_trades_count", 0))
    fx_val = "$" + f"{summary['eur_usd']:.4f}"
    inc = summary.get("inception_date") or summary.get("as_of_date") or ""
    runs = int(summary.get("run_count", 1))
    inc_note = f"Since {e(inc)} · {runs} run{'s' if runs != 1 else ''}" if inc else f"Caps: ≤{summary['max_position_pct']:g}%/pos"
    return (
        "<div class=pt-cards id=pt-cards>"
        f"<div class=pt-card><div class=k>Total Equity</div><div class=v>{_fmt_eur(summary['total_equity_eur'])}</div>"
        f"<div class='s {ret_c}'>Return {summary['total_return_pct']:+.2f}% · {inc_note}</div></div>"
        f"<div class=pt-card><div class=k>Today's P&amp;L</div><div class='v {day_c}'>{day_val_html}</div>"
        f"<div class='s {day_c}'>{day_sub_html}</div></div>"
        f"<div class=pt-card><div class=k>Open P&amp;L</div><div class='v {pnl_c}'>{_fmt_eur(summary['open_pnl_eur'], True)}</div>"
        f"<div class='s {pnl_c}'>{_fmt_usd(open_usd, True)} ({summary['open_pnl_pct']:+.2f}% on cost)</div></div>"
        f"<div class=pt-card><div class=k>Realized P&amp;L</div><div class='v {real_c}'>{_fmt_eur(real_eur, True)}</div>"
        f"<div class='s {real_c}'>{_fmt_usd(real_usd, True)} · {closed_cnt} closed trade{'s' if closed_cnt != 1 else ''}</div></div>"
        f"<div class=pt-card><div class=k>Invested (Cost)</div><div class=v>{_fmt_eur(summary['invested_eur'])}</div>"
        f"<div class=s>MV {_fmt_eur(summary.get('market_value_eur', summary['invested_eur']))} · {summary['invested_pct']:.1f}% of €100k</div></div>"
        f"<div class=pt-card><div class=k>Cash Balance</div><div class=v>{_fmt_eur(summary['cash_eur'])}</div>"
        f"<div class=s>Start {_fmt_eur(summary['starting_budget_eur'])} · ≤{summary['max_position_pct']:g}%/pos</div></div>"
        f"<div class=pt-card><div class=k>Dragon Diversification</div><div class=v>{summary['open_positions']} / {summary['max_positions']}</div>"
        f"<div class=s>{summary['distinct_sectors']} sectors · {summary['metals_positions']} Metals · {summary['crypto_positions']} Crypto · €1={fx_val}</div></div>"
        "</div>"
    )


def _render_macro(macro: dict[str, Any]) -> str:
    light = macro.get("market_light") or "UNKNOWN"
    rc = "regime-green" if light == "GREEN" else ("regime-red" if light == "RED" else "regime-yellow")
    parts = [
        f"<span class='pt-pill {rc}'>Market: {e(light)} ({e(macro.get('regime', ''))})</span>",
    ]
    if macro.get("vix") is not None:
        parts.append(f"<span class=pt-pill>VIX {macro['vix']:.2f}</span>")
    if macro.get("spy") is not None and macro.get("spy_sma50") is not None:
        rel = "above" if macro["spy"] >= macro["spy_sma50"] else "below"
        parts.append(f"<span class=pt-pill>SPY {rel} 50d ({_fmt_usd(macro['spy'])} vs {_fmt_usd(macro['spy_sma50'])})</span>")
    if macro.get("gold_price") is not None:
        g1m = f" ({macro['gold_1m_pct']:+.1f}% 1m)" if macro.get("gold_1m_pct") is not None else ""
        gpx = "$" + f"{macro['gold_price']:,.0f}"
        parts.append(f"<span class='pt-pill metals'>Metals sleeve: {macro.get('metals_count', 0)} tracked · Gold {gpx}{g1m}</span>")
    if macro.get("btc_price") is not None:
        b1m = f" ({macro['btc_1m_pct']:+.1f}% 1m)" if macro.get("btc_1m_pct") is not None else ""
        bpx = "$" + f"{macro['btc_price']:,.0f}"
        parts.append(f"<span class='pt-pill crypto'>Crypto sleeve: {macro.get('crypto_count', 0)} tracked · BTC {bpx}{b1m}</span>")
    if macro.get("world_total"):
        parts.append(
            f"<span class=pt-pill>World markets: {macro['world_positive_1m']}/{macro['world_total']} positive 1m</span>"
        )
    parts.append(
        f"<span class=pt-pill>IPO 2027: {macro.get('ipo_listed_count', 0)} listed / {macro.get('ipo_pipeline_count', 0)} pre-IPO (unlisted never traded)</span>"
    )
    parts.append(
        f"<span class=pt-pill>Catalyst radar: {macro.get('catalyst_us_count', 0)} US events</span>"
    )
    if macro.get("backtest_cagr") is not None:
        parts.append(
            f"<span class=pt-pill>Backtest (live rules): CAGR {macro['backtest_cagr']:.1f}%, Max DD {macro.get('backtest_max_dd', 0):.1f}%</span>"
        )
    tabs_str = " · ".join(macro.get("tabs_loaded") or PT.ALL_13_TABS)
    return (
        "<div class=pt-macro>"
        "<b>Cross-Tab Regime &amp; Multi-Asset Coverage (All 13 Tabs):</b>"
        f"<div class=pt-pills>{''.join(parts)}</div>"
        f"<div class=note>Sources read: {e(tabs_str)} · Data snapshot: {e(macro.get('data_date') or 'latest')}</div>"
        "</div>"
    )


def _render_sector_breakdown(breakdown: list[dict[str, Any]]) -> str:
    if not breakdown:
        return "<p class=note>No sector allocations yet.</p>"
    rows_html = []
    for s in breakdown:
        pct = s["pct_of_budget"]
        cap = s["cap_pct"]
        bar_w = min(100.0, round((pct / cap) * 100.0, 1)) if cap > 0 else 0.0
        ok_badge = "<span class='tag ok'>✓ ≤25%</span>" if s["within_cap"] else "<span class='tag no'>✗ &gt;25%</span>"
        over_cls = "" if s["within_cap"] else " over"
        rows_html.append(
            "<tr>"
            f"<td class=stk><b>{e(s['sector'])}</b></td>"
            f"<td class=pt-num>{s['positions']}</td>"
            f"<td class=pt-num>{_fmt_eur(s['invested_eur'])}</td>"
            f"<td class=pt-num>{pct:.2f}%</td>"
            f"<td><span class=pt-bar-bg><span class='pt-bar-fg{over_cls}' style='width:{bar_w}%'></span></span> {ok_badge}</td>"
            f"<td>{e(', '.join(s.get('tickers') or []))}</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt id=pt-sec-table>"
        "<tr><th class=stk>Sector / Sleeve</th><th>Positions</th><th>Invested €</th>"
        "<th>% of €100k Budget</th><th>25% Cap Utilization</th><th>Tickers</th></tr>"
        + "".join(rows_html)
        + "</table></div>"
    )


def _render_positions_table(positions: list[dict[str, Any]]) -> str:
    if not positions:
        return "<p class=note>No candidates met all Dragon Portfolio confluence and risk filters.</p>"
    rows_html = []
    for p in positions:
        pnl_c = _pnl_cls(p["pnl_eur"])
        pills = "".join(f"<span class=pt-pill>{e(t)}</span>" for t in p["tabs"])
        sig_items = "".join(f"<li>{e(s)}</li>" for s in p.get("signals") or [])
        warn_items = "".join(f"<li class=pt-dn>{e(w)}</li>" for w in p.get("warnings") or [])
        details = (
            f"<details><summary>Signal breakdown ({len(p.get('signals') or [])})</summary>"
            f"<ul>{sig_items}{warn_items}</ul></details>"
        )
        pen = p.get("sector_penalty", 0.0)
        pen_str = f"{pen:+.0f}" if pen else "0"
        pen_cls = "pt-dn" if pen < 0 else "note"
        raw_rk = p.get("raw_rank")
        rk_note = f"<br><span class=note>raw #{raw_rk}</span>" if raw_rk else ""
        edate = p.get("entry_date") or "–"
        dheld = int(p.get("days_held", 0))
        pnl_usd = float(p.get("pnl_usd", 0.0))
        val_eur = float(p.get("value_eur", p["invested_eur"]))
        d_chg = p.get("day_chg_per_share")
        d_pct = p.get("day_chg_pct")
        d_eur = p.get("day_pnl_eur")
        d_usd = p.get("day_pnl_usd")
        if d_chg is not None and d_pct is not None:
            dc_c = _pnl_cls(d_chg)
            day_chg_cell = f"<td class='pt-num {dc_c}'><b>{_fmt_usd(d_chg, True)}</b><br>({d_pct:+.2f}%)</td>"
        else:
            day_chg_cell = "<td class='pt-num pt-nt'>–</td>"
        if d_eur is not None and d_usd is not None:
            dp_c = _pnl_cls(d_eur)
            day_pnl_cell = f"<td class='pt-num {dp_c}'><b>{_fmt_eur(d_eur, True)}</b><br>{_fmt_usd(d_usd, True)}</td>"
        else:
            day_pnl_cell = "<td class='pt-num pt-nt'>–</td>"
        rows_html.append(
            "<tr>"
            f"<td class='stk pt-tk'><a class=tk href=\"{e(p['tv_url'])}\" target=_blank rel=noopener>{e(p['ticker'])}</a>"
            f"<br><span class=note>{e(p['name'])}</span></td>"
            f"<td class=pt-num><b>{p['rank']}</b>{rk_note}</td>"
            f"<td><b>{e(p['sector'])}</b><br>{_asset_pill(p.get('asset_class', 'Equity'))}</td>"
            f"<td class=pt-num>{e(edate)}<br><span class=note>{dheld}d held</span></td>"
            f"<td class=pt-num>{p['base_score']:.1f}<br><span class=note>{p['confluence_count']} tabs</span></td>"
            f"<td class='pt-num {pen_cls}'>{pen_str}</td>"
            f"<td class=pt-num><b>{p['effective_score']:.1f}</b></td>"
            f"<td class=pt-num>{_fmt_usd(p['entry'])}</td>"
            f"<td class=pt-num>{_fmt_usd(p['current_price'])}</td>"
            + day_chg_cell
            + day_pnl_cell
            + f"<td class=pt-num>{p['qty']:.3f}</td>"
            f"<td class=pt-num>{_fmt_eur(p['invested_eur'])}<br><span class=note>MV {_fmt_eur(val_eur)}</span></td>"
            f"<td class='pt-num {pnl_c}'><b>{_fmt_eur(p['pnl_eur'], True)}</b><br>{_fmt_usd(pnl_usd, True)} ({p['pnl_pct']:+.2f}%)</td>"
            f"<td class=pt-num>{_fmt_usd(p['stop'])}<br><span class=note>{p['to_stop_pct']:+.1f}% · {e(p.get('stop_source') or '')}</span></td>"
            f"<td class=pt-num>{_fmt_usd(p['target'])}<br><span class=note>{p['to_target_pct']:+.1f}% · {e(p.get('target_source') or '')}</span></td>"
            f"<td class=pt-rat><div class=pt-pills>{pills}</div>{details}</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt id=pt-pos-table>"
        "<tr><th class=stk>Ticker</th><th>#</th><th>Sector / Asset</th><th>Entry Date</th><th>Base Score</th><th>Div Penalty</th>"
        "<th>Eff Score</th><th>Locked Entry $</th><th>Current $</th><th>Day Chg / sh</th><th>Today's P&amp;L</th><th>Qty</th><th>Cost / MV €</th>"
        "<th>Open P&amp;L</th><th>Stop $</th><th>Target $</th><th>Confirming Tabs &amp; Rationale</th></tr>"
        + "".join(rows_html)
        + "</table></div>"
    )


def _render_closed_trades_table(closed_trades: list[dict[str, Any]]) -> str:
    if not closed_trades:
        return (
            "<p class=note>No closed trades yet — open positions lock their entry date and price, "
            "track mark-to-market Open P&amp;L on every run, and exit automatically on stop-loss, "
            "target hit, or Avoid / Bad-news rules.</p>"
        )
    rows_html = []
    for t in closed_trades:
        pnl_c = _pnl_cls(t["realized_pnl_eur"])
        rows_html.append(
            "<tr>"
            f"<td class='stk pt-tk'><a class=tk href=\"{e(t.get('tv_url') or PT.tv_url(t['ticker']))}\" target=_blank rel=noopener>{e(t['ticker'])}</a>"
            f"<br><span class=note>{e(t.get('name') or t['ticker'])}</span></td>"
            f"<td><b>{e(t.get('sector') or '–')}</b><br>{_asset_pill(t.get('asset_class', 'Equity'))}</td>"
            f"<td class=pt-num>{e(t['entry_date'])} → {e(t['exit_date'])}<br><span class=note>{int(t.get('days_held', 0))}d held</span></td>"
            f"<td class=pt-num>{_fmt_usd(t['entry_price'])} → {_fmt_usd(t['exit_price'])}</td>"
            f"<td class=pt-num>{float(t['shares']):.3f}</td>"
            f"<td class=pt-num>{_fmt_eur(t['cost_eur'])} → {_fmt_eur(t['proceeds_eur'])}</td>"
            f"<td class='pt-num {pnl_c}'><b>{_fmt_eur(t['realized_pnl_eur'], True)}</b><br>{_fmt_usd(t.get('realized_pnl_usd', 0.0), True)} ({t['realized_pnl_pct']:+.2f}%)</td>"
            f"<td class=pt-why>{e(t.get('exit_reason') or '')}</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt id=pt-hist-table>"
        "<tr><th class=stk>Ticker</th><th>Sector / Asset</th><th>Entry → Exit</th>"
        "<th>Entry → Exit $</th><th>Qty</th><th>Cost → Proceeds €</th>"
        "<th>Realized P&amp;L</th><th>Exit Reason</th></tr>"
        + "".join(rows_html)
        + "</table></div>"
    )


def _render_skipped_table(skipped: list[dict[str, Any]]) -> str:
    if not skipped:
        return "<p class=note>None.</p>"
    rows_html = []
    for s in skipped:
        pills = "".join(f"<span class=pt-pill>{e(t)}</span>" for t in s.get("tabs") or [])
        rows_html.append(
            "<tr>"
            f"<td class='stk pt-tk'><a class=tk href=\"{e(s['tv_url'])}\" target=_blank rel=noopener>{e(s['ticker'])}</a>"
            f"<br><span class=note>{e(s['name'])}</span></td>"
            f"<td class=pt-sec-col>{e(s.get('sector') or '–')}</td>"
            f"<td class=pt-num>{s['score']:.1f}</td>"
            f"<td class=pt-num>{s['confluence_count']}</td>"
            f"<td class=pt-num>{_fmt_usd(s['current_price'])}</td>"
            f"<td class=pt-num>{_fmt_usd(s['dont_chase_above'])}</td>"
            f"<td class=pt-tabs-col><div class=pt-pills>{pills}</div></td>"
            f"<td class=pt-why>{e(s['reason'])}</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt id=pt-skip-table>"
        "<tr><th class=stk>Ticker</th><th>Sector</th><th>Base Score</th><th>Tabs</th><th>Current $</th>"
        "<th>Don't chase $</th><th>Triggering Tabs</th><th>Why Skipped / Watchlist</th></tr>"
        + "".join(rows_html)
        + "</table></div>"
    )


JS = (
    "<script>(function(){"
    "if(window.__ptInit)return;window.__ptInit=1;"
    "var el=document.getElementById('pt-data');if(!el)return;"
    "var DATA;try{DATA=JSON.parse(el.textContent)}catch(x){return;}"
    "var DUAL={'GOOG':'ALPHABET','GOOGL':'ALPHABET','BRK-A':'BERKSHIRE','BRK-B':'BERKSHIRE','BRK.A':'BERKSHIRE','BRK.B':'BERKSHIRE','FOX':'FOXCORP','FOXA':'FOXCORP','NWS':'NEWSCORP','NWSA':'NEWSCORP','BF-A':'BROWNFORMAN','BF-B':'BROWNFORMAN','HEI':'HEICO','HEI-A':'HEICO'};"
    "var snap={};['pt-cards','pt-sec-wrap','pt-pos-wrap','pt-skip-wrap','pt-ts'].forEach(function(id){var n=document.getElementById(id);if(n)snap[id]=n.innerHTML;});"
    "function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\"/g,'&quot;');}"
    "function eur(v,sgn){var n=Number(v||0);return '€'+(sgn&&n>=0?'+':'')+n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});}"
    "function usd(v){if(v==null)return '–';var n=Number(v);var d=Math.abs(n)<5?4:2;return '$'+n.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});}"
    "function pcls(v){return v>0.005?'pt-up':(v<-0.005?'pt-dn':'pt-nt');}"
    "function apill(a){return a==='Metals'?'<span class=\"pt-pill metals\">Metals</span>':(a==='Crypto'?'<span class=\"pt-pill crypto\">Crypto</span>':'<span class=pt-pill>Equity</span>');}"
    "function nowHel(){try{return new Date().toLocaleString('en-GB',{timeZone:'Europe/Helsinki',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'})+' Helsinki';}catch(x){return new Date().toISOString();}}"
    "function restorePersisted(){"
    "Object.keys(snap).forEach(function(id){var n=document.getElementById(id);if(n)n.innerHTML=snap[id];});"
    "var wi=document.getElementById('pt-whatif');if(wi)wi.style.display='none';if(window.StockDeskTables&&window.StockDeskTables.enhance)window.StockDeskTables.enhance(document.getElementById('p_pt')||document);"
    "}"
    "function runWhatIf(minConf,maxPos,penStep){"
    "var cfg=DATA.config,eurUsd=cfg.eur_usd,budget=cfg.starting_budget_eur;"
    "var maxPosEur=Math.round(budget*(cfg.max_position_pct/100)*100)/100;"
    "var maxSecEur=Math.round(budget*(cfg.max_sector_pct/100)*100)/100;"
    "var rem=[],skip=[];"
    "for(var i=0;i<DATA.candidates.length;i++){"
    "var c=DATA.candidates[i],rs=(c.reject_reasons||[]).slice();"
    "if(c.confluence_count<minConf&&!rs.length)rs.push('Below min confluence ('+c.confluence_count+' < '+minConf+' tabs)');"
    "if(rs.length){skip.push({ticker:c.ticker,name:c.name,sector:c.sector,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:rs.join('; ')});}else{rem.push(c);}"
    "}"
    "var pos=[],seen={},secCnt={},secInv={},invTot=0,valTot=0,mPick=0,cPick=0;"
    "while(pos.length<maxPos&&rem.length){"
    "var nextRem=[];"
    "for(var i=0;i<rem.length;i++){"
    "var c=rem[i],grp=DUAL[c.ticker]||c.ticker,sec=c.sector||'Other';"
    "if(seen[grp]){skip.push({ticker:c.ticker,name:c.name,sector:sec,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:'Duplicate share class already held ('+grp+')'});continue;}"
    "if(Math.round(((secInv[sec]||0)+maxPosEur)*100)/100>maxSecEur){skip.push({ticker:c.ticker,name:c.name,sector:sec,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:'Sector cap ('+cfg.max_sector_pct+'% / EUR '+Math.round(maxSecEur).toLocaleString()+') reached for '+sec});continue;}"
    "nextRem.push(c);"
    "}"
    "rem=nextRem;if(!rem.length)break;"
    "var slotsLeft=maxPos-pos.length;"
    "var hasM=rem.some(function(x){return x.asset_class==='Metals';}),hasC=rem.some(function(x){return x.asset_class==='Crypto';});"
    "var needM=(mPick===0)&&hasM,needC=(cPick===0)&&hasC,resSlots=(needM?1:0)+(needC?1:0);"
    "var mustSleeve=slotsLeft<=resSlots&&resSlots>0;"
    "var bIdx=-1,bEff=-1e9,bConf=-1,bBase=-1e9,bTk='~',bPen=0;"
    "for(var i=0;i<rem.length;i++){"
    "var c=rem[i];if(mustSleeve&&!((needM&&c.asset_class==='Metals')||(needC&&c.asset_class==='Crypto')))continue;"
    "var sec=c.sector||'Other',pen=-penStep*(secCnt[sec]||0),eff=Math.round((c.score+pen)*100)/100;"
    "if(eff>bEff||(eff===bEff&&(c.confluence_count>bConf||(c.confluence_count===bConf&&(c.score>bBase||(c.score===bBase&&c.ticker<bTk)))))){bIdx=i;bEff=eff;bConf=c.confluence_count;bBase=c.score;bTk=c.ticker;bPen=pen;}"
    "}"
    "if(bIdx<0)break;"
    "var ch=rem.splice(bIdx,1)[0];"
    "var qty=Math.floor(((maxPosEur*eurUsd)/ch.entry)*1000)/1000;if(qty<=0)continue;"
    "var inv=Math.round(((qty*ch.entry)/eurUsd)*100)/100,val=Math.round(((qty*ch.current_price)/eurUsd)*100)/100;"
    "var pnl=Math.round((val-inv)*100)/100,pnlPct=ch.entry?Math.round(((ch.current_price-ch.entry)/ch.entry)*10000)/100:0;"
    "var toStop=Math.round(((ch.stop-ch.current_price)/ch.current_price)*1000)/10,toTgt=Math.round(((ch.target-ch.current_price)/ch.current_price)*1000)/10;"
    "var grp=DUAL[ch.ticker]||ch.ticker,sec=ch.sector||'Other';"
    "seen[grp]=1;secCnt[sec]=(secCnt[sec]||0)+1;secInv[sec]=Math.round(((secInv[sec]||0)+inv)*100)/100;"
    "invTot=Math.round((invTot+inv)*100)/100;valTot=Math.round((valTot+val)*100)/100;"
    "if(ch.asset_class==='Metals')mPick++;else if(ch.asset_class==='Crypto')cPick++;"
    "pos.push({rank:pos.length+1,raw_rank:ch.raw_rank,ticker:ch.ticker,name:ch.name,sector:sec,asset_class:ch.asset_class,tv_url:ch.tv_url,base_score:ch.score,sector_penalty:bPen,effective_score:bEff,confluence_count:ch.confluence_count,tabs:ch.tabs,signals:ch.signals||[],warnings:ch.warnings||[],entry:ch.entry,current_price:ch.current_price,qty:qty,invested_eur:inv,value_eur:val,pnl_eur:pnl,pnl_pct:pnlPct,stop:ch.stop,stop_source:ch.stop_source||'',to_stop_pct:toStop,target:ch.target,target_source:ch.target_source||'',to_target_pct:toTgt});"
    "}"
    "for(var i=0;i<rem.length;i++){var c=rem[i];skip.push({ticker:c.ticker,name:c.name,sector:c.sector,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:'Target position count ('+maxPos+') reached'});}"
    "skip.sort(function(a,b){return b.score-a.score||(a.ticker<b.ticker?-1:1);});"
    "var cash=Math.round((budget-invTot)*100)/100,openPnl=Math.round((valTot-invTot)*100)/100,eq=Math.round((cash+valTot)*100)/100;"
    "var openPnlPct=invTot>0?Math.round((openPnl/invTot)*10000)/100:0,totRetPct=budget>0?Math.round(((eq-budget)/budget)*10000)/100:0,invPct=budget>0?Math.round((invTot/budget)*1000)/10:0;"
    "var distSec=Object.keys(secCnt).length;"
    "var wi=document.getElementById('pt-whatif');if(wi)wi.style.display='block';"
    "var cards=document.getElementById('pt-cards');"
    "if(cards){var pc=pcls(openPnl);cards.innerHTML="
    "'<div class=pt-card><div class=k>What-If Equity</div><div class=v>'+eur(eq)+'</div><div class=s>Fresh preview · not saved</div></div>'+"
    "'<div class=pt-card><div class=k>Open P&amp;L</div><div class=\"v '+pc+'\">'+eur(openPnl,true)+'</div><div class=\"s '+pc+'\">'+(openPnlPct>=0?'+':'')+openPnlPct.toFixed(2)+'% on invested</div></div>'+"
    "'<div class=pt-card><div class=k>Invested</div><div class=v>'+eur(invTot)+'</div><div class=s>'+invPct.toFixed(1)+'% of budget</div></div>'+"
    "'<div class=pt-card><div class=k>Cash Balance</div><div class=v>'+eur(cash)+'</div><div class=s>'+(100-invPct).toFixed(1)+'% cash buffer</div></div>'+"
    "'<div class=pt-card><div class=k>Dragon Diversification</div><div class=v>'+pos.length+' / '+maxPos+'</div><div class=s>'+distSec+' sectors · '+mPick+' Metals · '+cPick+' Crypto · €1=$'+eurUsd.toFixed(4)+'</div></div>';}"
    "var secWrap=document.getElementById('pt-sec-wrap');"
    "if(secWrap){var sKeys=Object.keys(secCnt).sort(function(a,b){return (secInv[b]||0)-(secInv[a]||0)||(a<b?-1:1);});"
    "var srh='';for(var j=0;j<sKeys.length;j++){var sk=sKeys[j],invS=secInv[sk]||0,pctS=budget>0?Math.round((invS/budget)*10000)/100:0,bw=Math.min(100,Math.round((pctS/cfg.max_sector_pct)*1000)/10),okS=pctS<=cfg.max_sector_pct+1e-6;"
    "var tks=[];for(var k=0;k<pos.length;k++)if(pos[k].sector===sk)tks.push(pos[k].ticker);"
    "srh+='<tr><td class=stk><b>'+esc(sk)+'</b></td><td class=pt-num>'+secCnt[sk]+'</td><td class=pt-num>'+eur(invS)+'</td><td class=pt-num>'+pctS.toFixed(2)+'%</td><td><span class=pt-bar-bg><span class=\"pt-bar-fg'+(okS?'':' over')+'\" style=\"width:'+bw+'%\"></span></span> '+(okS?'<span class=\"tag ok\">✓ ≤25%</span>':'<span class=\"tag no\">✗ &gt;25%</span>')+'</td><td>'+esc(tks.join(', '))+'</td></tr>';}"
    "secWrap.innerHTML=srh?'<div class=tw><table class=dt id=pt-sec-table><tr><th class=stk>Sector / Sleeve</th><th>Positions</th><th>Invested €</th><th>% of €100k Budget</th><th>25% Cap Utilization</th><th>Tickers</th></tr>'+srh+'</table></div>':'<p class=note>No sector allocations yet.</p>';}"
    "var pt=document.getElementById('pt-pos-wrap');"
    "if(pt){if(!pos.length){pt.innerHTML='<p class=note>No candidates met all Dragon Portfolio confluence and risk filters.</p>';}else{"
    "var rh='';for(var j=0;j<pos.length;j++){var p=pos[j],pcc=pcls(p.pnl_eur),pl='',sg='',wr='';"
    "for(var k=0;k<p.tabs.length;k++)pl+='<span class=pt-pill>'+esc(p.tabs[k])+'</span>';"
    "for(var k=0;k<p.signals.length;k++)sg+='<li>'+esc(p.signals[k])+'</li>';"
    "for(var k=0;k<p.warnings.length;k++)wr+='<li class=pt-dn>'+esc(p.warnings[k])+'</li>';"
    "var penS=p.sector_penalty?(p.sector_penalty>0?'+':'')+Math.round(p.sector_penalty):'0',penC=p.sector_penalty<0?'pt-dn':'note';"
    "rh+='<tr><td class=\"stk pt-tk\"><a class=tk href=\"'+esc(p.tv_url)+'\" target=_blank rel=noopener>'+esc(p.ticker)+'</a><br><span class=note>'+esc(p.name)+'</span></td>'+"
    "'<td class=pt-num><b>'+p.rank+'</b>'+(p.raw_rank?'<br><span class=note>raw #'+p.raw_rank+'</span>':'')+'</td>'+"
    "'<td><b>'+esc(p.sector)+'</b><br>'+apill(p.asset_class)+'</td>'+"
    "'<td class=pt-num>What-If<br><span class=note>preview</span></td>'+"
    "'<td class=pt-num>'+p.base_score.toFixed(1)+'<br><span class=note>'+p.confluence_count+' tabs</span></td>'+"
    "'<td class=\"pt-num '+penC+'\">'+penS+'</td>'+"
    "'<td class=pt-num><b>'+p.effective_score.toFixed(1)+'</b></td>'+"
    "'<td class=pt-num>'+usd(p.entry)+'</td><td class=pt-num>'+usd(p.current_price)+'</td><td class=pt-num>'+p.qty.toFixed(3)+'</td><td class=pt-num>'+eur(p.invested_eur)+'</td>'+"
    "'<td class=\"pt-num '+pcc+'\"><b>'+eur(p.pnl_eur,true)+'</b><br>'+(p.pnl_pct>=0?'+':'')+p.pnl_pct.toFixed(2)+'%</td>'+"
    "'<td class=pt-num>'+usd(p.stop)+'<br><span class=note>'+(p.to_stop_pct>=0?'+':'')+p.to_stop_pct.toFixed(1)+'% · '+esc(p.stop_source)+'</span></td>'+"
    "'<td class=pt-num>'+usd(p.target)+'<br><span class=note>'+(p.to_target_pct>=0?'+':'')+p.to_target_pct.toFixed(1)+'% · '+esc(p.target_source)+'</span></td>'+"
    "'<td class=pt-rat><div class=pt-pills>'+pl+'</div><details><summary>Signal breakdown ('+p.signals.length+')</summary><ul>'+sg+wr+'</ul></details></td></tr>';}"
    "pt.innerHTML='<div class=tw><table class=dt id=pt-pos-table><tr><th class=stk>Ticker</th><th>#</th><th>Sector / Asset</th><th>Entry Date</th><th>Base Score</th><th>Div Penalty</th><th>Eff Score</th><th>Entry $</th><th>Current $</th><th>Qty</th><th>Invested €</th><th>Open P&amp;L</th><th>Stop $</th><th>Target $</th><th>Confirming Tabs &amp; Rationale</th></tr>'+rh+'</table></div>';}}"
    "var sk=document.getElementById('pt-skip-wrap');"
    "if(sk){var sh='';for(var j=0;j<Math.min(25,skip.length);j++){var s=skip[j],pl='';for(var k=0;k<s.tabs.length;k++)pl+='<span class=pt-pill>'+esc(s.tabs[k])+'</span>';"
    "sh+='<tr><td class=\"stk pt-tk\"><a class=tk href=\"'+esc(s.tv_url)+'\" target=_blank rel=noopener>'+esc(s.ticker)+'</a><br><span class=note>'+esc(s.name)+'</span></td><td class=pt-sec-col>'+esc(s.sector||'–')+'</td><td class=pt-num>'+s.score.toFixed(1)+'</td><td class=pt-num>'+s.confluence_count+'</td><td class=pt-num>'+usd(s.current_price)+'</td><td class=pt-num>'+usd(s.dont_chase_above)+'</td><td class=pt-tabs-col><div class=pt-pills>'+pl+'</div></td><td class=pt-why>'+esc(s.reason)+'</td></tr>';}"
    "sk.innerHTML=sh?'<div class=tw><table class=dt id=pt-skip-table><tr><th class=stk>Ticker</th><th>Sector</th><th>Base Score</th><th>Tabs</th><th>Current $</th><th>Don\\'t chase $</th><th>Triggering Tabs</th><th>Why Skipped / Watchlist</th></tr>'+sh+'</table></div>':'<p class=note>None.</p>';}"
    "var ts=document.getElementById('pt-ts');if(ts)ts.textContent='What-If preview: '+nowHel()+' (local only · persisted ledger unchanged)';if(window.StockDeskTables&&window.StockDeskTables.enhance)window.StockDeskTables.enhance(document.getElementById('p_pt')||document);"
    "}"
    "var mcEl=document.getElementById('pt-min-conf'),mpEl=document.getElementById('pt-max-pos'),spEl=document.getElementById('pt-sec-pen'),rfEl=document.getElementById('pt-refresh'),rsEl=document.getElementById('pt-reset');"
    "function go(){runWhatIf(parseInt(mcEl?mcEl.value:'2',10)||2,parseInt(mpEl?mpEl.value:'14',10)||14,parseFloat(spEl?spEl.value:'10')||10);}"
    "if(rfEl)rfEl.addEventListener('click',go);"
    "if(rsEl)rsEl.addEventListener('click',function(){if(mcEl)mcEl.value='2';if(mpEl)mpEl.value='14';if(spEl)spEl.value='10';restorePersisted();});"
    "if(mcEl)mcEl.addEventListener('change',go);"
    "if(mpEl)mpEl.addEventListener('change',go);"
    "if(spEl)spEl.addEventListener('change',go);"
    "var lv=document.getElementById('pt-live-rf');if(lv){if(!document.getElementById('rf'))lv.style.display='none';else lv.addEventListener('click',function(){var b=document.getElementById('rf');if(b)b.click();});}"
    "})();</" + "script>"
)

def render(result: dict[str, Any] | None) -> str:
    """Render the complete Dragon Portfolio Paper Trade tab HTML (display only, owner dashboard)."""
    if not result:
        return "<p class=note>No paper-trading data available yet.</p>"
    summary = result["summary"]
    macro = result["macro"]
    sector_breakdown = result.get("sector_breakdown") or []
    positions = result["positions"]
    closed_trades = result.get("closed_trades") or []
    skipped = result["skipped"]
    candidates = result.get("candidates") or []

    payload = {
        "config": {
            "starting_budget_eur": summary["starting_budget_eur"],
            "max_position_pct": summary["max_position_pct"],
            "max_sector_pct": summary["max_sector_pct"],
            "max_positions": summary["max_positions"],
            "sector_penalty_step": summary["sector_penalty_step"],
            "min_confluence": summary["min_confluence"],
            "eur_usd": summary["eur_usd"],
            "fx_source": summary["fx_source"],
        },
        "candidates": [
            {
                "raw_rank": c.get("raw_rank"),
                "ticker": c["ticker"],
                "name": c["name"],
                "sector": c["sector"],
                "asset_class": c["asset_class"],
                "tv_url": c["tv_url"],
                "score": c["score"],
                "confluence_count": c["confluence_count"],
                "tabs": c["tabs"],
                "signals": c["signals"],
                "warnings": c["warnings"],
                "entry": c["entry"],
                "current_price": c["current_price"],
                "stop": c["stop"],
                "stop_source": c["stop_source"],
                "target": c["target"],
                "target_source": c["target_source"],
                "dont_chase_above": c["dont_chase_above"],
                "reject_reasons": c["reject_reasons"],
            }
            for c in candidates
        ],
    }
    json_blob = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")

    return (
        CSS
        + "<div class=pt-wrap>"
        + "<h2>Paper Trade — Dragon Portfolio (Multi-Asset, Sector-Diversified)</h2>"
        + "<div class=pt-banner><b>Simulated paper trading (persisted ledger) · display only · no real orders.</b> "
        + "Entries lock their entry date, price, FX, and share count across runs; Open P&amp;L marks to live market prices &amp; FX on every Stock Desk run, "
        + "and positions exit automatically on stop-loss, target hit, or Fundamentals Avoid / Bad-news rules, recording Realized P&amp;L and redeploying cash. "
        + "Multi-asset Dragon Portfolio across <b>US Equities</b>, <b>Metals</b>, and <b>Crypto</b> with hard <b>≤5% (€5,000) position</b> and <b>≤25% (€25,000) sector</b> caps. "
        + "Does not alter live trading rules, portfolio.yml, or trades.yml.</div>"
        + "<div class=pt-whatif id=pt-whatif><b>Local What-If Preview:</b> Showing a fresh browser-side parameter simulation. Your persisted paper ledger and P&amp;L are unchanged — click <b>Reset to Persisted</b> to return to the live persisted portfolio.</div>"
        + "<div class=pt-ctl>"
        + "<button type=button id=pt-refresh>Preview What-If</button>"
        + "<label>Positions: <select id=pt-max-pos>"
        + "<option value=12>12</option>"
        + "<option value=14 selected>14</option>"
        + "<option value=15>15</option>"
        + "</select></label>"
        + "<label>Min confluence: <select id=pt-min-conf>"
        + "<option value=1>1+ tab</option>"
        + "<option value=2 selected>2+ tabs</option>"
        + "<option value=3>3+ tabs</option>"
        + "</select></label>"
        + "<label>Sector penalty: <select id=pt-sec-pen>"
        + "<option value=8>-8 / pos</option>"
        + "<option value=10 selected>-10 / pos</option>"
        + "<option value=12>-12 / pos</option>"
        + "</select></label>"
        + "<button type=button class=sec id=pt-reset>Reset to Persisted</button>"
        + "<button type=button class=sec id=pt-live-rf title='Trigger live Stock Desk workflow refresh'>Refresh live desk data</button>"
        + f"<span class=pt-ts id=pt-ts>Persisted ledger updated: {e(summary['evaluated_at'])}</span>"
        + "</div>"
        + _render_cards(summary)
        + _render_macro(macro)
        + "<h3>Sector Breakdown (Hard ≤25% Cap per Sector)</h3>"
        + f"<div id=pt-sec-wrap>{_render_sector_breakdown(sector_breakdown)}</div>"
        + "<h3>Persisted Open Positions (Mark-to-Market)</h3>"
        + f"<div id=pt-pos-wrap>{_render_positions_table(positions)}</div>"
        + "<h3>Closed Trades / Trade History</h3>"
        + f"<div id=pt-hist-wrap>{_render_closed_trades_table(closed_trades)}</div>"
        + "<h3>Top Skipped / Watchlist Candidates</h3>"
        + "<div class=note>Candidates excluded by the don't-chase-above cap, 25% sector cap, Fundamentals Avoid, Bad news, duplicate share class, or target position count.</div>"
        + f"<div id=pt-skip-wrap>{_render_skipped_table(skipped)}</div>"
        + "<div class='note pt-foot'>Simulated paper-trading portfolio (display only — no real orders placed; live trading rules, portfolio.yml, and trades.yml are unchanged). General guidance only, not personalised investment advice.</div>"
        + f"<script type=application/json id=pt-data>{json_blob}</" + "script>"
        + JS
        + "</div>"
    )
