"""Market-moving dates box for the main page (owner and guest; no holdings). Data: data/macro_dates.json (macro_dates.py)."""
import datetime as dt, html
import macro_dates as MD
e=lambda s: html.escape(str(s))
def box(D,now=None):
    if not D or not D.get('rows'): return "<div class=note>Market-moving dates: no data yet.</div>"
    c=MD.CFG(); now=now or dt.datetime.now(MD.HEL); W=MD.window(D['rows'],c,now)
    src=D.get('sources') or {}
    down=sorted({c['kinds'][k]['name'] for n,s in src.items() if not s.get('ok') and not s.get('dates') for k in MD.SRC_KINDS[n]}
                -{c['kinds'][k]['name'] for n,s in src.items() if s.get('dates') for k in MD.SRC_KINDS[n]})
    stale=sorted(n for n,s in src.items() if not s.get('ok') and s.get('dates'))
    tr="".join(f"<tr><td style='white-space:nowrap'>{e(r['local'])}</td><td>{e(c['kinds'][r['k']]['name'])}{' (rule)' if r['how']=='rule' else ''}"
               f"{'' if r['chk']=='ok' else ' <span title=\"'+e(r['note'])+'\">⚠</span>'}</td><td class=note>{e(r['note'])}</td></tr>" for r in W) or "<tr><td colspan=3>none in the next 30 days</td></tr>"
    note=[f"Helsinki time. Updated {e(D.get('fetched','–')[:16].replace('T',' '))} (weekly); committed schedule checked against the official pages on {e(D.get('verified'))}."]
    if down: note.append("From the committed schedule (official page not readable from the runner): "+e(', '.join(down))+".")
    if stale: note.append("Last good copy kept for: "+e(', '.join(stale))+".")
    note.append("India CPI comes from the committed MoSPI calendar (a PDF). ⚠ = the date differs between sources or fails a sanity check. (rule) = publisher practice, not yet on an official calendar.")
    return (f"<details open class=macro><summary><b>Market-moving dates, next 30 days</b> ({len(W)})</summary>"
            f"<table><tr><th>when (Helsinki)</th><th>event</th><th>check</th></tr>{tr}</table><div class=note>{' '.join(note)}</div></details>")
