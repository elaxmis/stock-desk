"""Paper Trade (2): the picked stocks of config/stock_funnel_picks.json bought with pretend money and sold in six ways side by side, each with its own $10,000. Display only, no orders (RULES.md 18).
Works like the Paper Trade tab: buys and sales are written to a saved record (data/paper_trade_funnel.json) and are never worked out again, so a price that is adjusted later cannot change them. Each run only adds the trading days that finished since the last one. The record is separate from the Paper Trade ledgers.
To add a stock, add a line with its ticker and the date of the last close before it is bought. The same stock may be picked again on a later date."""
import copy, datetime as dt, json, os
from zoneinfo import ZoneInfo
POT, EACH, LEAST = 10_000, 1_000, 100      # dollars: the pot, one buy, the smallest buy worth making
COST, DAYS = .003, 21      # a side: spread, fee and currency; sessions a trade may last
# name, stop, first target, share sold there, second target, short name for a column
EXITS = [['7% stop, sell at +15%', .07, .15, 1, None, '-7% / +15%'], ['10% stop, sell at +15%', .10, .15, 1, None, '-10% / +15%'], ['15% stop, sell at +15%', .15, .15, 1, None, '-15% / +15%'], ['10% stop, sell at +10%', .10, .10, 1, None, '-10% / +10%'], ['10% stop, half at +10%, rest at +15%', .10, .10, .5, .15, '-10% / +10%, +15%'], ['10% stop, no target, one month', .10, None, 1, None, '-10% / one month']]
KEEP = ('t', 'date', 'place', 'level', 'sector', 'name', 'ex')      # what a trade remembers of its pick
def key(h): return f"{h['t']} {h['date']}"
def new(): return dict(schema_version=1, market='FUNNEL', currency='USD', starting_budget=POT, run_count=0, last_updated=None, last_data_date=None, picks={}, ways={})
def valid(L):
    try: return L['market'] == 'FUNNEL' and isinstance(L['picks'], dict) and all(isinstance(t[k], (int, float)) for w in L['ways'].values() for t in w['trades'] for k in ('price', 'put', 'left', 'stop', 'close', 'f', 'n')) and all(isinstance(w['skipped'], dict) for w in L['ways'].values())
    except (KeyError, TypeError, AttributeError): return False
def unique(P):
    """(the picks, keys that are listed twice). The same stock on another date is another pick; the same stock and date counts once."""
    out = {}; twice = []
    for h in P: twice += [key(h)] if key(h) in out else []; out.setdefault(key(h), h)
    return list(out.values()), twice
def back(t, p): return p / t['price'] * (1 - COST) / (1 + COST)      # money back for each dollar put in, sold at price p
def step(t, d, o, h, l, c, t1, part, t2):
    """One trading day of one trade, in the prices of the day it was bought. If a day touches both the stop and a target, the stop counts first; a gap sells at the open."""
    def sell(q, p, why):
        t['sold'].append([d, p, t['put'] * q * back(t, p)]); t['left'] -= q
        if t['left'] <= 1e-9: t.update(left=0, why=why, closed=d)
    t.update(seen=d, close=c, n=t['n'] + 1); e = t['price']; half = t['left'] < 1
    if l <= t['stop']: return sell(t['left'], min(o, t['stop']), 'target' if half else 'stop')
    for k, g in enumerate((t1, t2)):
        if g is None or not t['left'] or (t['left'] < 1) != (k == 1) or h < e * (1 + g): continue
        sell(t['left'] if k or part == 1 else part, max(o, e * (1 + g)), 'target'); t['stop'] = max(t['stop'], e)
    if t['left'] and t['n'] >= DAYS: sell(t['left'], c, 'time' if t['left'] == 1 else 'target')
def advance(L, P, bars, upto='9999', day=None):
    """Adds the trading days up to upto to the record L. P: the picks; bars(ticker): (dates, open, high, low, close) with complete rows only, or None; day: the newest finished day of the S&P 500.
    A pick is bought at the first open after its date, or after the last recorded day when it was added later, so it can never be bought at a price from the past. Money from a sale can be used from the next day."""
    P, _ = unique(P); B = {}
    for h in P: L['picks'].setdefault(key(h), max(h['date'], L['last_data_date'] or ''))
    def get(t):
        if t not in B: b = bars(t); B[t] = b and ({d: i for i, d in enumerate(b[0]) if d <= upto}, *b[1:])
        return B[t]
    for name, stop, *x in ((e[0], *e[1:5]) for e in EXITS):
        w = L['ways'].setdefault(name, dict(trades=[], skipped={})); live = [t for t in w['trades'] if t['left']]; done = {key(t) for t in w['trades']} | set(w['skipped']); wait = {}; todo = set()
        for t in live:
            if not (b := get(t['t'])): continue
            if t['seen'] in b[0]: t['f'] = t['close'] / float(b[4][b[0][t['seen']]])      # a split or dividend since then: bring new prices back to those of the buying day
            todo |= {d for d in b[0] if d > t['seen']}
        for h in P:
            if key(h) in done or not (b := get(h['t'])): continue
            if D := [d for d in b[0] if d > L['picks'][key(h)]]: wait.setdefault(min(D), []).append(h); todo |= set(D)
        for d in sorted(todo):
            for h in sorted(wait.get(d, []), key=lambda h: (h['place'], h['t'])):
                put = min(EACH, POT - sum(t['put'] for t in w['trades']) + sum(s[2] for t in w['trades'] for s in t['sold'] if s[0] < d))
                if any(t['t'] == h['t'] for t in live) or put < LEAST: w['skipped'][key(h)] = d; continue
                e = float(get(h['t'])[1][get(h['t'])[0][d]]); t = dict({k: h.get(k) for k in KEEP}, bought=d, price=e, put=put, left=1, stop=e * (1 - stop), n=0, seen='', close=e, f=1., sold=[], why='open', closed=None); w['trades'].append(t); live.append(t)
            for t in live:
                b = get(t['t'])
                if b and d in b[0] and d > t['seen']: step(t, d, *(float(z[b[0][d]]) * t['f'] for z in b[1:]), *x)
            live = [t for t in live if t['left']]
    L['last_data_date'] = max(L['last_data_date'] or '', day or '') or None; return L
def show(L, P, spy=None, hide=lambda h: False):
    """What the tables show, worked out only from the picks that are not hidden, so no total, count or date gives a hidden one away.
    ways: [value, cash, bought, open, reached target, stopped, not bought] for each exit; rows: one for each pick, newest first, res = [profit, why], 'skipped' or None for each exit; spy: S&P 500 in % from the close before the first buy."""
    P, twice = unique(P); R = {}; ways = []; W = [L['ways'].get(e[0], dict(trades=[], skipped={})) for e in EXITS]
    for h in [*P, *(t for w in W for t in w['trades'])]:
        if not hide(h): R.setdefault(key(h), dict({k: h.get(k) for k in KEEP}, bought=None, price=None, res=[None] * len(EXITS)))
    for m, w in enumerate(W):
        T = [t for t in w['trades'] if key(t) in R]; got = [sum(s[2] for s in t['sold']) for t in T]; cash = POT - sum(t['put'] for t in T) + sum(got); rest = [t['put'] * t['left'] * back(t, t['close']) for t in T]; n = lambda y: sum(t['why'] == y for t in T); S = [k for k in w['skipped'] if k in R]
        ways.append([round(cash + sum(rest), 2), round(cash, 2), len(T), n('open'), n('target'), n('stop'), len(S)])
        for t, a, b in zip(T, got, rest): r = R[key(t)]; r.update(bought=r['bought'] or t['bought'], price=r['price'] or round(t['price'], 2)); r['res'][m] = [round(a + b - t['put'], 2), t['why']]
        for k in S: R[k]['res'][m] = 'skipped'
    rows = sorted(R.values(), key=lambda r: r['place']); rows.sort(key=lambda r: r['date'], reverse=True); start = min((r['bought'] for r in rows if r['bought']), default=None); pct = None
    if start and spy and (k := sum(d < start for d in spy[0])): pct = round(100 * (float(spy[4][-1]) / float(spy[4][k-1]) - 1), 2)
    return dict(n=sum(bool(r['bought']) for r in rows), ways=ways, rows=rows, start=start, spy=pct, twice=[k for k in twice if k in R])
def finished(now=None):
    """The newest date whose US trading day is over. A day that is still trading is shown but not recorded, because its high and low can still change."""
    n = now or dt.datetime.now(ZoneInfo('America/New_York')); return str((n if (n.hour, n.minute) >= (16, 20) else n - dt.timedelta(1)).date())
def prices(root, t):
    """(dates, open, high, low, close). A day with any of the four missing is left out."""
    import numpy as np, pandas as pd
    f = f"{root}/data/{t.replace('^', '_')}.parquet"
    if not os.path.exists(f): return None
    x = pd.read_parquet(f)[['Open', 'High', 'Low', 'Close']].astype(float); x = x[((x > 0) & (x < np.inf)).all(axis=1)]; return ([str(z)[:10] for z in x.index], *(x[k].to_numpy(float) for k in x)) if len(x) else None
def load(root, now=None):
    """Brings the saved record up to the last finished day, saves it, and returns {picks, day, spy, state}, or None without a picks file. A stock with no prices yet stays waiting."""
    f = f'{root}/config/stock_funnel_picks.json'; g = f'{root}/data/paper_trade_funnel.json'
    if not os.path.exists(f): return None
    import paper_ledger as PL
    P = json.load(open(f)); L = None
    if os.path.exists(g):
        try: L = json.load(open(g))
        except ValueError: pass
        if not valid(L): os.replace(g, g + '.bad'); L = None; print('Paper Trade (2): the saved record could not be read, so it was started again from the picks')
    for k in unique(P)[1]: print(f'Paper Trade (2): {k} is listed twice in the picks and counts once')
    C = {}; bars = lambda t: C[t] if t in C else C.setdefault(t, prices(root, t)); spy = bars('SPY'); end = finished(now)
    L = advance(L or new(), P, bars, end, max((d for d in spy[0] if d <= end), default=None) if spy else None)
    L.update(run_count=L['run_count'] + 1, last_updated=dt.datetime.now(PL.HEL).strftime('%Y-%m-%d %H:%M %Z')); PL.save_ledger(L, g)
    return dict(picks=P, day=spy[0][-1] if spy else None, spy=spy, state=advance(copy.deepcopy(L), P, bars))
