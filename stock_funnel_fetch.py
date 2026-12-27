"""Fetches the newest Stock Funnel list for its tab (display only, RULES.md 18) and keeps it in data/stock_funnel.json.
A list that is missing, broken or older than the one already here is not used, so a failure leaves the tab as it was."""
import json, os, re, sys, datetime as dt
import stock_funnel_view as V
URL = 'https://raw.githubusercontent.com/mnsbehra/ln-stock-desk/stock-funnel-data/stock_funnel.json'
KEYS = {'day', 'built', 'light', 'size', 'names', 'history', 'ex'}; MOST = 2_000_000      # bytes
def check(text, today=None):
    """The list, or a ValueError that says what is wrong with it."""
    if len(text) > MOST: raise ValueError('too large')
    d = json.loads(text)
    if not isinstance(d, dict) or set(d) != KEYS: raise ValueError('unexpected fields')
    if dt.date.fromisoformat(d['day']) > (today or dt.date.today()): raise ValueError('dated in the future')
    T = [k['t'] for k in d['names']]
    if len(T) < d['size'] or len(set(T)) != len(T): raise ValueError('too few stocks, or one listed twice')
    if not all(re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}', t) for t in [*T, *(h['t'] for h in d['history'])]): raise ValueError('a ticker is not a ticker')
    if not all(k['price'] > 0 and k['level'] in (0, 1, 2, 3) for k in d['names']): raise ValueError('a price or risk level is wrong')
    V.funnel(d); return d      # it must also draw
def main(root, get=None):
    import requests
    get = get or (lambda u: requests.get(u, timeout=20, headers={'User-Agent': 'Mozilla/5.0 (compatible; stock-desk)'})); f = f'{root}/data/stock_funnel.json'
    try:
        r = get(URL); r.raise_for_status(); d = check(r.text); old = V.load(root)
        if old and d['day'] < old['day']: return f"stock funnel: kept {old['day']}, the fetched list is older ({d['day']})"
        os.makedirs(f'{root}/data', exist_ok=True); json.dump(d, open(f + '.tmp', 'w'), separators=(',', ':')); os.replace(f + '.tmp', f); return f"stock funnel: list of {d['day']}, {len(d['names'])} stocks"
    except Exception as x: return f'stock funnel: not updated, {type(x).__name__}: {str(x)[:150]}'
if __name__ == '__main__': print(main(os.path.dirname(os.path.abspath(__file__))))
