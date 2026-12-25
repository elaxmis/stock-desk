"""Paper Trade (2): the picked stocks of config/stock_funnel_picks.json bought with pretend money and sold in six ways side by side, each with its own $10,000. Display only, no orders (RULES.md 18).
Worked out again on every run from the daily prices in data/*.parquet, so there is no ledger to keep. To add a stock, add a line with its ticker and the date of the last close before it is bought."""
import json, os
import pandas as pd
POT, EACH, LEAST = 10_000, 1_000, 100      # dollars: the pot, one buy, the smallest buy worth making
COST, DAYS = .003, 21      # a side: spread, fee and currency; sessions a trade may last
# name, stop, first target, share sold there, second target
EXITS = [['7% stop, sell at +15%', .07, .15, 1, None], ['10% stop, sell at +15%', .10, .15, 1, None], ['15% stop, sell at +15%', .15, .15, 1, None], ['10% stop, sell at +10%', .10, .10, 1, None], ['10% stop, half at +10%, rest at +15%', .10, .10, .5, .15], ['10% stop, no target, one month', .10, None, 1, None]]
def trade(o, h, l, c, stop, t1, part, t2):
    """One trade from the arrays that start on the buying day. Returns (result, why, sessions, sales), sales being [session, part of the money that came back]. If a day touches both the stop and a target, the stop counts first; a gap sells at the open."""
    e = o[0]
    if not e > 0: return None
    g = lambda p: p / e * (1 - COST) / (1 + COST); sl = e * (1 - stop); left, sold, n = 1., [], min(len(c), DAYS); last = e; got = lambda: sum(b for _, b in sold)
    for u in range(n):
        if not c[u] > 0: break
        last = c[u]
        if l[u] <= sl: sold.append([u, left * g(min(o[u], sl) if u else sl)]); return got() - 1, 'stop' if left == 1 else 'target', u + 1, sold
        for k, t in enumerate((t1, t2)):
            if t is None or (left < 1) != (k == 1) or h[u] < e * (1 + t): continue
            q = left if k or part == 1 else part; sold.append([u, q * g(max(o[u], e * (1 + t)))]); left -= q; sl = max(sl, e)
            if left <= 1e-9: return got() - 1, 'target', u + 1, sold
    if n < DAYS: return got() + left * g(last) - 1, 'open', n, sold
    sold.append([n - 1, left * g(last)]); return got() - 1, 'time' if left == 1 else 'target', n, sold
def pots(T, m):
    """One pot that sells by exit number m. T: trades as dicts with t, place, bought (date) and res, one [result %, why, [[date, part of the money that came back]]] per exit.
    Buys run in date order, best place first, each for $1,000 or the cash that is left. Money from a sale can be used from the next day. A stock already held is not bought again."""
    cash, wait, held, buys, missed = float(POT), [], {}, [], 0
    for t in sorted(T, key=lambda t: (t['bought'], t['place'], t['t'])):
        cash += sum(a for d, a in wait if d < t['bought']); wait = [w for w in wait if w[0] >= t['bought']]
        if held.get(t['t'], '') >= t['bought']: continue
        a = min(EACH, cash)
        if a < LEAST: missed += 1; continue
        r, why, back = t['res'][m]; cash -= a; wait += [(d, a * b) for d, b in back]; held[t['t']] = '9999' if why == 'open' else back[-1][0]; buys.append((t, a, a * r / 100, why))
    n = lambda w: sum(b[3] == w for b in buys)
    return dict(value=POT + sum(b[2] for b in buys), cash=cash + sum(a for _, a in wait), n=len(buys), open=n('open'), target=n('target'), stop=n('stop'), missed=missed, buys=buys)
def summary(T, exits):
    """What the tables show. ways: [value, cash, bought, open, reached target, stopped, not bought] per exit; buys: per exit {stock and buying day: [money put in, profit, why]}"""
    P = [pots(T, m) for m in range(len(exits))]
    return dict(n=len(T), ways=[[round(p['value'], 2), round(p['cash'], 2), *(p[k] for k in ('n', 'open', 'target', 'stop', 'missed'))] for p in P], buys=[{f"{b[0]['t']} {b[0]['bought']}": [round(b[1], 2), round(b[2], 2), b[3]] for b in p['buys']} for p in P])
def prices(root, t):
    f = f"{root}/data/{t.replace('^', '_')}.parquet"
    if not os.path.exists(f): return None
    x = pd.read_parquet(f); x = x[x['Close'].notna()]; return [str(z)[:10] for z in x.index], *(x[k].to_numpy(float) for k in ('Open', 'High', 'Low', 'Close'))
def load(root):
    """{picks, day, n, ways, buys, trades, start, spy}, or None without a picks file. A stock with no prices yet stays waiting."""
    f = f'{root}/config/stock_funnel_picks.json'
    if not os.path.exists(f): return None
    P = json.load(open(f)); T = []; spy = prices(root, 'SPY')
    for h in P:
        x = prices(root, h['t']); i = next((i for i, d in enumerate(x[0]) if d > h['date']), None) if x else None
        if i is None or not x[1][i] > 0: continue
        q = [trade(*(z[i:i+DAYS] for z in x[1:]), *e[1:]) for e in EXITS]
        T.append(dict(t=h['t'], place=h['place'], bought=x[0][i], price=round(float(x[1][i]), 2), res=[[100 * float(a), w, [[x[0][i+u], float(b)] for u, b in s]] for a, w, _, s in q]))
    start = min((t['bought'] for t in T), default=None); k = spy[0].index(start) if spy and start in spy[0] else 0
    return dict(summary(T, EXITS), picks=P, day=spy[0][-1] if spy else None, trades=[{k: t[k] for k in ('t', 'bought', 'price')} for t in T], start=start, spy=round(100 * float(spy[4][-1] / spy[4][k-1] - 1), 2) if k else None)
