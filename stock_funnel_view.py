"""Stock Funnel and Paper Trade (2) tabs (US, display only, no orders; RULES.md 18). The list comes from stock_funnel_fetch.py, or from the committed snapshot results/stock_funnel.json if that is newer; the paper trades come from stock_funnel_paper.py.
hide: tickers that must not appear, for the guest page. They are taken out before places, pots and counts are worked out, so no gap or total gives one away."""
from __future__ import annotations
import datetime as dt, html, json, os, urllib.parse
import guest_view as GV, stock_funnel_paper as SP
e = html.escape; LEVEL = ('Lower', 'Medium', 'High', 'Very high')
CSS = ("<style>.sf-up{color:#137333}.sf-dn{color:#b3261e}.sf-w{white-space:normal;min-width:170px;max-width:300px}.sf-s{white-space:normal;min-width:120px}.sf-lv{display:inline-block;font-size:11px;font-weight:600;padding:1px 6px;border-radius:6px;border:1px solid #ccc;background:#f3f3f3}"
       ".sf-l0{background:#d7f5dd;color:#137333;border-color:#a8e6b4}.sf-l1{background:#fff4ce;color:#7a4f01;border-color:#e0c060}.sf-l2,.sf-l3{background:#fde2e1;color:#9b1c1c;border-color:#f5b7b1}td.sf-n{text-align:right;font-variant-numeric:tabular-nums}</style>")
STALE_DAYS = 5      # a long weekend is at most 4 days
def load(root):
    """The newer of the fetched list and the committed one."""
    D = []
    for f in ('data', 'results'):
        try: D.append(json.load(open(f'{root}/{f}/stock_funnel.json')))
        except (OSError, ValueError): pass
    return max(D, key=lambda d: d['day'], default=None)
def day(s): d = dt.date.fromisoformat(s) if s else None; return f"{d.day} {d.strftime('%b')}" if d else '–'
def pct(v, n=1):
    v = None if v is None else round(v, n) + 0.0      # no -0.0
    return '–' if v is None else f"<span class={'sf-up' if v > 0 else 'sf-dn' if v < 0 else ''!r}>{v:+.{n}f}%</span>"
def usd(v): return '–' if v is None else f'${v:,.2f}'
def table(head, rows, plain=False):
    """head: (name, class) pairs. Cells are ready-made HTML; the first column stays in view on a phone. plain: a short table without sorting, filter box or fixed column."""
    if not rows: return '<p class=note>None.</p>'
    h = ''.join(f"<th{' class=stk' if i == 0 and not plain else ''}>{e(n)}</th>" for i, (n, _) in enumerate(head))
    b = ''.join('<tr>' + ''.join(f"<td class='{'stk' if i == 0 and not plain else ''} {c}'>{v}</td>" for i, (v, (_, c)) in enumerate(zip(r, head))) + '</tr>' for r in rows)
    return f'<div class=tw><table{'' if plain else ' class=dt'}><tr>{h}</tr>{b}</table></div>'
def link(d, t):
    x = d.get('ex'); x = x.get(t) if isinstance(x, dict) else x; s = urllib.parse.quote((x + ':' if x else '') + t.replace('-', '.')); return f"<a class=tk target=_blank rel=noopener href='https://www.tradingview.com/chart/?symbol={s}'>{e(t)}</a>"
def level(l): return f"<span class='sf-lv sf-l{l}'>{LEVEL[l]}</span>"
def why(k):
    r = k['ran']; up = '' if r is None else ', no change since' if r == 0 else f", {'up' if r > 0 else 'down'} {abs(r)}% since"
    return f"{'at its one-year high' if (k['down1'] or 0) < 1 else str(k['down1']) + '% below its high'}, {'turned up ' + day(k['turned']) if k['turned'] else 'above its 20-day average since ' + day(k['since'])}{up}"
def stale(d, today=None):
    n = ((today or dt.date.today()) - dt.date.fromisoformat(d['day'])).days; return f"<div class=pend><b>Not up to date:</b> these figures are from {day(d['day'])}, {n} days ago.</div>" if n > STALE_DAYS else ''
def funnel(d, hide=frozenset()):
    if not d: return '<h2>Stock Funnel</h2><p class=note>No funnel run yet.</p>'
    K = [k for k in d['names'] if k['t'] not in hide]; H = [h for h in d['history'] if h['t'] not in hide]; n = d['size']; N, T = (lambda x: (x, 'sf-n')), (lambda x: (x, ''))
    row = lambda i, k: [f"{i}. {link(d, k['t'])}<div class=note>{e(k['name'])}</div>", e(k['sector']), usd(k['price']), e(why(k)), level(k['level']), e(', '.join(k['risk']) or 'no weak point found'), '–' if k['score'] is None else f"{k['score']:.0f}", f"{k['typ']:.1f}%", usd(k['support']), usd(k['res']), day(k['report'])]
    head = [T('stock'), T('sector'), N('close'), ('why it is here', 'sf-w'), T('risk'), ('risk reasons', 'sf-w'), N('score'), N('daily move'), N('support'), N('resistance'), T('next report (estimate)')]
    rest = [[f"{i}. {link(d, k['t'])}<div class=note>{e(k['name'])}</div>", e(k['sector']), usd(k['price']), e(why(k)), level(k['level']), e('; '.join(k['miss']) or '–'), '–' if k['score'] is None else f"{k['score']:.0f}"] for i, k in enumerate(K[n:], n + 1)]
    c = lambda w: sum(h['first'] == w for h in H)
    return (CSS + f"<h2>Stock Funnel</h2><div class=note>US stocks that are turning up, best match with past winners first. Prices to the {day(d['day'])} close, updated {e(d['built'])} Helsinki time. A research list, not advice.</div>{stale(d)}"
            f"<h2>First {min(n, len(K))}</h2>" + table(head, [row(i, k) for i, k in enumerate(K[:n], 1)]) +
            f"<details class=why><summary>The rest of the list: {len(rest)} stocks</summary>" + table([T('stock'), T('sector'), N('close'), ('where it stands', 'sf-w'), T('risk'), ('what it misses', 'sf-w'), N('score')], rest) + '</details>'
            f"<details class=why><summary>Past picks: {len(H)} stocks, {c('+15%')} reached +15% first, {c('-7%')} fell 7% first, {c('open')} open</summary><div class=note>Picks before 24 Dec 2026 were calculated afterwards, so they are not proof.</div>"
            + table([T('stock'), T('joined'), T('risk'), N('price then'), N('now'), N('best in a month'), N('worst'), T('first'), N('S&P 500')], [[link(d, h['t']), day(h['date']) + (' (calculated)' if h['calc'] else ''), level(h['level']), usd(h['price']), pct(h['now']), pct(h['best']), pct(h['worst']), e(h['first']), pct(h['spy'])] for h in H[::-1]]) + '</details>'
            '<details class=why><summary>How a stock gets on the list</summary><ul><li>$20M or more traded a day, and a typical daily move of 2% or more.</li><li>Above its 20-day average. Stocks held still by a takeover offer are left out.</li><li>First places go to stocks 10% or more below their high that turned up in about the last two weeks.</li><li>Within that, the order follows how past winners looked before they rose. Weak accounts are shown as risk and do not remove a stock.</li></ul>'
            '<p class=note>In tests from July 2025 to December 2026, 21% of the first 30 reached +15% before falling 7%, and 47% fell 7% first. The rules were chosen on those same months, so expect less.</p></details>')
def money(v): v = round(v); return f"<span class={'sf-up' if v > 0 else 'sf-dn' if v < 0 else ''!r}>{'+' if v > 0 else '-' if v < 0 else ''}${abs(v):,}</span>"
OLDER = 25      # trades shown before the rest is folded away
def paper(p, hide=lambda h: False):
    """p: stock_funnel_paper.load(). hide(pick): True for one that must not show; the pots are then worked out without it."""
    if not p: return '<h2>Paper Trade (2)</h2><p class=note>No picked stocks yet.</p>'
    z = SP.show(p['state'], p['picks'], p['spy'], hide); W = {'open': 'open', 'stop': 'stopped', 'target': 'reached target', 'time': 'one month over'}; n = 'sf-n'; R = z['rows']
    cell = lambda r: '–' if r is None else 'not bought' if r == 'skipped' else f'{money(r[0])}<div class=note>{W[r[1]]}</div>'
    now = '' if not z['n'] else ('<h2>Now</h2>' + table([('how it is sold', 'sf-s'), ('pot now', n), ('profit', n), ('bought', n), ('open', n), ('reached target', n), ('stopped', n), ('cash', n)], [[e(x[0]), f'<b>${r[0]:,.0f}</b>', money(r[0] - SP.POT), r[2], r[3], r[4], r[5], f'${r[1]:,.0f}'] for x, r in zip(SP.EXITS, z['ways'])], True)
        + (f"<div class=note>$10,000 in the S&amp;P 500 since {day(z['start'])}: ${SP.POT * (1 + z['spy'] / 100):,.0f} ({z['spy']:+.1f}%).</div>" if z['spy'] is not None else ''))
    head = [('stock', ''), ('sector', ''), ('risk', ''), ('picked', ''), ('bought', ''), ('price then', n), *((x[5], n) for x in SP.EXITS)]
    rows = [[f"<b>{link(h, h['t'])}</b><div class=note>{e(h['name'])}</div>", e(h['sector']), level(h['level']), day(h['date']), day(h['bought']) if h['bought'] else 'next market open' if None in h['res'] else 'not bought', usd(h['price']), *map(cell, h['res'])] for h in R]
    twice = f"<div class=pend><b>Listed twice, counted once:</b> {e(', '.join(z['twice']))}.</div>" if z['twice'] else ''
    return (CSS + f"<h2>Paper Trade (2): $10,000 on Stock Funnel picks</h2><div class=note>Simulated, no orders. Each picked stock gets ${SP.EACH:,} at the next market open, and the rest stays in cash for later picks. {len(SP.EXITS)} ways of selling run side by side on the same stocks, each with its own ${SP.POT:,}.</div>"
            f"<div class=note><b>Buys and sales are saved</b> and stay as first recorded, also when the page is reloaded. Each run adds the trading days that finished since the last one. Today's prices count towards the value, and a sale is recorded after the close.</div>"
            f"<p><b>A few stocks cannot show whether the funnel or a way of selling works.</b> They only let you follow how it plays out.</p>{twice}{now}<h2>The stocks</h2><div class=note>One line for each pick. The last columns show the profit for each way of selling (stop / target).</div>" + table(head, rows[:OLDER], True)
            + (f'<details class=why><summary>Older picks: {len(rows) - OLDER}</summary>' + table(head, rows[OLDER:], True) + '</details>' if len(rows) > OLDER else '')
            + ('' if z['n'] else f"<p>Cash kept for later picks: <b>${max(0, SP.POT - SP.EACH * len(R)):,}</b>.</p>") + f"<div class=note>Prices to {day(p['day'])}. A trade lasts at most {SP.DAYS} trading days, with {100 * SP.COST:.1f}% cost a side. Parts of a share are allowed. If a day touches both the stop and the target, the stop counts. \"Not bought\" means that the pot still had the stock from an earlier pick, or had no cash.</div>")
def tabs(d, p, guest, held, names):
    """[(id, name, html)] for s3_dashboard. held, names: every owner holding. On the guest page every line that names one is left out by itself. The lines are tested with the site's own guard (guest_view.leak_check), which stops the whole page build on a hit, so this filter must never let through more than that. A note replaces a tab only if its fixed text would still trip the guard."""
    trips = lambda s: bool(GV.leak_check(s, {t: 0 for t in held}, {}, lambda t: None) or [x for x in names if x and x.lower() in s.lower()]); out = []
    bad = (lambda h: trips(' | '.join(str(z) for z in (h['t'], h['t'].replace('-', '.'), h.get('name') or '', h.get('sector') or '', *h.get('risk', []), *h.get('miss', []))))) if guest else (lambda h: False)
    hide = {k['t'] for k in [*(d or {}).get('names', []), *(p or {}).get('picks', [])] if bad(k)} | (set(held) if guest else set())
    for k, n, c in (('sf', 'Stock Funnel', funnel(d, hide)), ('p2', 'Paper Trade (2)', paper(p, lambda h: h['t'] in hide or bad(h)))):
        if guest and trips(c): c = f'<h2>{n}</h2><p class=note>Not available on the guest page today.</p>'
        out.append((k, n, c))
    return out
