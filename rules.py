"""The swing rules as code (RULES.md is the human-readable version). Pure functions, no I/O.
Shared by the live run (s2_analyze.py), the backtest (backtest/backtest.py) and the tests (tests/).
Swing only: long-term holdings (rule: long_term_200dma, e.g. NVDA) never enter these functions.
Nothing here places orders; outputs are suggestions and alerts."""
from dataclasses import dataclass, field
import numpy as np, pandas as pd

LIGHT_MAX_POS={'GREEN':5,'YELLOW':3,'RED':None}    # RED: no slot count, a funds cap instead (red_invested_pct)
LIGHT_MAX_POS_OLD_RED=2                             # the pre-Dec-2026 RED rule (red_mode='slots'), kept for the backtest comparison
LIGHT_SIZE={'GREEN':1.0,'YELLOW':0.5,'RED':0.5}
LIGHT_K={'GREEN':3.0,'YELLOW':2.5,'RED':2.0}
DIP_ENTRIES={'B','C','D','B_rsi2','B_rsi14','C_rsi2','C_rsi14','D_rsi2','D_rsi14'}
# the baseline exit style (live): fixed percentages, used by the exits, the REPEAT 'worked' test and the dashboard text
BASE_STOP_PCT=7.5; BASE_BE_PCT=7.0; BASE_BOOK_PCT=15.0; BASE_TRAIL_PCT=10.0

@dataclass
class Cfg:
    account_eur: float=10000.0
    risk_pct: float=1.0            # % of account risked per trade (entry - initial stop)
    max_position_pct: float=20.0   # EUR 2,000 of 10,000
    max_invested_pct: float=70.0   # EUR 7,000
    max_open_risk_pct: float=5.0   # EUR 500 across all open swing positions
    sector_cap: int=2
    entry: str='D'                 # which entry rule is live (A baseline, B, C, D, *_rsi2, *_rsi14)
    dip_entry: str='D'             # the dip-slot rule allowed under a RED light
    exit_style: str='trail'        # 'thirds' (1/3 at +1R, 1/3 at +2R, trail rest), 'half15' (1/2 at +15%), 'trail', 'baseline'
    breakeven_pct: float=10.0
    time_stop_days: int=30
    time_stop_min_gain_pct: float=5.0
    atr_stop_mult: float=2.0
    max_stop_pct: float=8.0        # initial stop never more than 8% below entry
    tight_k: float=1.5
    earnings_block_tdays: int=5
    min_price: float=10.0
    min_dollar_volume: float=20e6
    min_fill_frac: float=0.25      # a cap may shrink a position, but not below 25% of its normal size
    red_mode: str='strong'         # 'strong' (live): RED allows STRONG setups only, up to red_invested_pct of the fund;
                                   # 'funds': dip or STRONG setups within the same cap; 'slots': old rule, 2 dip trades
    red_invested_pct: float=50.0   # EUR 5,000 of 10,000 under a RED light (holdings count)
    share_decimals: int=3          # fractional shares (IBKR supports fractions of US stocks)
    repeat_filter: bool=False      # REPEAT filter (RULES.md 4.1): the entry rule must have fired and WORKED >= repeat_min_worked times
    repeat_min_worked: int=2       #   in the previous repeat_lookback trading days (today excluded), setups >= repeat_gap days apart
    repeat_lookback: int=126
    repeat_gap: int=10
    repeat_target_pct: float=5.0   #   worked = +5% (or back to the prior 20-day high) before the stop (tighter of 2x ATR and -7.5%)
    near_high_exclude: bool=False  # skip setups closing within near_high_pct of the 52-week closing high
    near_high_pct: float=3.0
    news_filter: bool=True         # news check on setup candidates (RULES.md 4.3): 'bad' news blocks, negative -news_penalty, positive +news_bonus
    news_lookback_tdays: int=3     #   headlines from the last 3 trading sessions (weekend news included)
    news_penalty: float=30.0
    news_bonus: float=10.0
    news_check_top: int=25         #   only the shown candidates are checked (keeps runs fast)
    news_proxy_filter: bool=False  # free price/volume stand-in for news-driven drops (backtested, RULES.md 4.3)
    news_proxy_gap_pct: float=5.0  #   skip if, in the news_proxy_days sessions before the signal, a day opened > 5% below the prior close
    news_proxy_vol_mult: float=3.0 #   or closed down on volume > 3x its 50-day average
    news_proxy_days: int=5
    trend_max_below_high_pct: float|None=35.0   # trend filter: close within this % of the 52-week closing high; None = condition off
    chase_max_pct: float=2.0       # DISPLAY ONLY (review fix 4): "don't chase above" = entry + 2% (orders go in at the next open)
    red_actionable_top: int=3      # DISPLAY ONLY (review fix 6): under RED only the top 3 OK setups are labelled actionable, the rest "watch"
    @staticmethod
    def from_yaml(P):
        a=P.get('account',{}); r=P.get('swing_rules',{})
        c=Cfg()
        c.account_eur=float(a.get('size_eur',c.account_eur)); c.risk_pct=float(a.get('risk_per_trade_pct',c.risk_pct))
        c.max_position_pct=float(a.get('max_position_eur',2000))/c.account_eur*100; c.max_invested_pct=float(a.get('max_invested_pct',c.max_invested_pct))
        c.max_open_risk_pct=float(a.get('max_open_risk_pct',c.max_open_risk_pct))
        if 'trend_max_below_high_pct' in r:
            v=r['trend_max_below_high_pct']; c.trend_max_below_high_pct=None if v is None or str(v).strip().lower() in ('null','none','off','') else float(v)
        for k in ('sector_cap','entry','dip_entry','exit_style','breakeven_pct','time_stop_days','time_stop_min_gain_pct','atr_stop_mult','max_stop_pct','tight_k','earnings_block_tdays','min_price','min_dollar_volume','red_mode','red_invested_pct','share_decimals',
                  'repeat_filter','repeat_min_worked','repeat_lookback','repeat_gap','repeat_target_pct','near_high_exclude','near_high_pct',
                  'news_filter','news_lookback_tdays','news_penalty','news_bonus','news_check_top','news_proxy_filter','news_proxy_gap_pct','news_proxy_vol_mult','news_proxy_days',
                  'chase_max_pct','red_actionable_top'):
            if k not in r: continue
            v=r[k]; t=type(getattr(c,k))
            if t is bool and isinstance(v,str): v=v.strip().lower() in ('1','true','yes','on')
            setattr(c,k,t(v))
        return c

# ---------------------------------------------------------------- indicators (DataFrames: dates x tickers)
def sma(x,n): return x.rolling(n,min_periods=n).mean()
def wilder(x,n): return x.ewm(alpha=1/n,adjust=False,min_periods=n).mean()
def rsi(C,n):
    d=C.diff(); up=wilder(d.clip(lower=0),n); dn=wilder((-d).clip(lower=0),n)
    return 100-100/(1+up/dn.replace(0,np.nan))
def atr(H,L,C,n=14):
    pc=C.shift(1); tr=np.maximum(H-L,np.maximum((H-pc).abs(),(L-pc).abs()))
    return wilder(tr,n)
def market_light(qqq,spy):
    """GREEN: QQQ and SPY above their 50-day and QQQ 20-day above 50-day. RED: QQQ below its 50-day. Else YELLOW."""
    q50,q20,s50=sma(qqq,50),sma(qqq,20),sma(spy,50)
    out=pd.Series('YELLOW',index=qqq.index)
    out[(qqq>q50)&(spy>s50)&(q20>q50)]='GREEN'; out[qqq<q50]='RED'
    return out

def indicators(O,H,L,C,V,member=None,cfg=None):
    """All indicators the rules use. member: optional bool frame (point-in-time universe) for cross-sectional ranks.
    Liquidity thresholds come from cfg (min_price, min_dollar_volume)."""
    cfg=cfg or Cfg()
    I={'O':O,'H':H,'L':L,'C':C,'V':V}
    for n in (20,50,150,200): I[f's{n}']=sma(C,n)
    I['hi52']=C.rolling(252,min_periods=200).max(); I['lo52']=C.rolling(252,min_periods=200).min()
    I['atr']=atr(H,L,C,14); I['rsi2']=rsi(C,2); I['rsi14']=rsi(C,14)
    I['dvol']=(C*V).rolling(20,min_periods=15).mean()
    I['liquid']=(C>cfg.min_price)&(I['dvol']>cfg.min_dollar_volume)
    univ=I['liquid'] if member is None else (I['liquid']&member)
    I['univ']=univ
    m6=C/C.shift(126)-1
    I['m6rank']=m6.where(univ).rank(axis=1,pct=True)
    # factor score (ranking only): mean percentile of momentum, low volatility, RSI near 60, gaps to MAs, volume trend, drawdown
    feats=[C/C.shift(21)-1,C/C.shift(63)-1,m6,C/C.shift(252)-1,-(C.pct_change().rolling(63).std()),-(I['rsi14']-60).abs(),
           C/I['s50'],C/I['s200'],V.rolling(20).mean()/V.rolling(100).mean(),C/I['hi52']]
    I['factor']=sum(f.where(univ).rank(axis=1,pct=True) for f in feats)/len(feats)*100
    return I

def entry_signals(I,cfg=None):
    """Bool frames per entry rule, evaluated on the close of each day. A = the original strict trend template + 20-day pullback."""
    C,H,L=I['C'],I['H'],I['L']; s20,s50,s150,s200=I['s20'],I['s50'],I['s150'],I['s200']; u=I['univ']
    strict=(C>s50)&(C>s150)&(C>s200)&(s50>s150)&(s150>s200)&(s200>s200.shift(21))&(C>=0.75*I['hi52'])&(C>=1.3*I['lo52'])&(I['m6rank']>=0.7)
    pull=((C/s20-1).abs()<=0.01)&(C>s20)&(C>C.shift(1))&(s20>s50)
    relaxed=(C>s200)&(s50>s200)&(I['m6rank']>=0.5)
    mb=(cfg or Cfg()).trend_max_below_high_pct
    if mb is not None: relaxed=relaxed&(C>=(1-mb/100)*I['hi52'])
    rng=(H-L); bounce=(C>C.shift(1))&(rng>0)&((C-L)>=0.5*rng)
    hi20=C.shift(1).rolling(20,min_periods=20).max(); low3=C.shift(1).rolling(3).min(); dip=1-low3/hi20
    lowL3=L.shift(1).rolling(3).min()
    near=(lowL3<=s20.shift(1)*1.02)|(lowL3<=s50.shift(1)*1.02)
    B=u&relaxed&bounce&(dip>=0.03)&(dip<=0.08)&near&(C>s50)
    Cm=u&relaxed&bounce&(dip>0.08)&(dip<=0.15)&(C>s200)
    os2=I['rsi2'].shift(1)<10; os14=I['rsi14'].shift(1)<40
    S={'A':u&strict&pull,'B':B,'C':Cm,'D':B|Cm,'B_rsi2':B&os2,'B_rsi14':B&os14,'C_rsi2':Cm&os2,'C_rsi14':Cm&os14,'D_rsi2':(B|Cm)&os2,'D_rsi14':(B|Cm)&os14}
    parts={'strict trend':strict,'pullback to 20-day':pull,'relaxed trend':relaxed,'bounce day':bounce,'mild dip 3-8%':(dip>=0.03)&(dip<=0.08)&near,
           'medium dip 8-15%':(dip>0.08)&(dip<=0.15),'RSI(2)<10 yesterday':os2,'RSI(14)<40 yesterday':os14}
    return S,parts

# ---------------------------------------------------------------- REPEAT filter and ranking (RULES.md 4.1 and 4.2)
def setup_outcomes(sig,O,H,L,hi20,atr_,cfg):
    """For one ticker (1-D arrays over days): did each setup WORK? Entry = next day's open. Worked = the High reaches
    min(entry x (1+repeat_target_pct), prior 20-day closing high) before the Low touches the stop = the TIGHTER of
    entry - 2x ATR and entry x (1-7.5%). A day touching both counts as the stop (conservative).
    Returns (res, worked): res[s] = day index the setup resolved (len(sig) if not yet), worked[s] bool. Only signal days are filled."""
    n=len(sig); res=np.full(n,n,dtype=np.int64); worked=np.zeros(n,dtype=bool)
    for s in np.flatnonzero(sig):
        if s+1>=n or not np.isfinite(O[s+1]): continue
        e=O[s+1]; a=atr_[s]
        stop=max(e*(1-BASE_STOP_PCT/100),e-cfg.atr_stop_mult*a) if np.isfinite(a) else e*(1-BASE_STOP_PCT/100)
        tgt=e*(1+cfg.repeat_target_pct/100)
        if np.isfinite(hi20[s]) and hi20[s]>e: tgt=min(tgt,hi20[s])
        for k in range(s+1,n):
            if np.isfinite(L[k]) and L[k]<=stop: res[s]=k; break
            if np.isfinite(H[k]) and H[k]>=tgt: res[s]=k; worked[s]=True; break
    return res,worked

def repeat_stats(sig,res,worked,t,cfg):
    """Earlier setups of the same rule in the repeat_lookback trading days before day t (t excluded). Greedy from the oldest:
    a setup counts only if it is >= repeat_gap days after the previous counted one (one long dip counts once).
    A counted setup WORKED only if it had resolved as worked by day t. Returns (total, n_worked, [(index, worked)])."""
    lo=max(0,t-cfg.repeat_lookback); last=-10**9; out=[]
    for s in np.flatnonzero(sig[lo:t])+lo:
        if s-last>=cfg.repeat_gap:
            out.append((int(s),bool(worked[s] and res[s]<=t))); last=s
    return len(out),sum(w for _,w in out),out

def range_52w(close,hi52,lo52):
    """52-week closing high/low and where the close sits: % below the high, % above the low (None if unknown)."""
    ok=lambda x: x is not None and np.isfinite(x) and x>0
    return {'hi52':round(float(hi52),2) if ok(hi52) else None,'lo52':round(float(lo52),2) if ok(lo52) else None,
            'below_hi_pct':round((1-close/hi52)*100,1) if ok(hi52) else None,'above_lo_pct':round((close/lo52-1)*100,1) if ok(lo52) else None}

def passes_repeat(n_worked,cfg): return n_worked>=cfg.repeat_min_worked
def near_high(close,hi52,cfg): return bool(hi52 is not None and np.isfinite(hi52) and hi52>0 and close>=hi52*(1-cfg.near_high_pct/100))

RANK_FORMULA=("score = 100 if STRONG, else 0; plus 40 x min(repeats worked, 3)/3 + 20 x repeat success rate (worked/counted) "
              "+ 30 x factor score/100 + 10 x min(room below the 52-week high, 15%)/15%. Highest score = #1.")
def repeat_text(cfg):
    """How REPEAT history is counted (RULES.md 4.1), for the dashboard and the backtest report."""
    return (f"Repeats: earlier rule-{cfg.entry} setups in the last {cfg.repeat_lookback} trading days, at least {cfg.repeat_gap} days apart; "
            f"'worked' = +{cfg.repeat_target_pct:g}% or back to the prior 20-day high before the stop.")
def rank_score(strong,n_worked,total,factor,close,hi52):
    """Simple ranking score (RULES.md 4.2). STRONG always ranks above non-STRONG (+100); within each group 0-100 points:
    repeats worked (40), repeat success rate (20), factor score (30), room below the 52-week high, capped at 15% (10).
    Works on scalars (live) and on numpy arrays (the backtest); a missing factor or 52-week high counts as 0."""
    strong,n_worked,total=np.asarray(strong),np.asarray(n_worked),np.asarray(total)
    factor=np.asarray(np.nan if factor is None else factor,dtype=float); close=np.asarray(close,dtype=float)
    hi52=np.asarray(np.nan if hi52 is None else hi52,dtype=float)
    rate=np.where(total>0,n_worked/np.maximum(total,1),0.0)
    f=np.nan_to_num(factor,nan=0.0)
    with np.errstate(divide='ignore',invalid='ignore'):
        room=np.nan_to_num(np.where(np.isfinite(hi52)&(hi52>0),1-close/hi52,0.0),nan=0.0)
    out=np.where(strong,100.0,0.0)+40*np.minimum(n_worked,3)/3+20*rate+30*f/100+10*np.clip(room,0.0,0.15)/0.15
    return float(out) if out.ndim==0 else out

def news_proxy(O,C,V,cfg):
    """Free stand-in for a news-driven drop (RULES.md 4.3), bool frame: True on day t if any of the cfg.news_proxy_days sessions
    before t opened more than news_proxy_gap_pct% below the prior close, or closed down on volume over news_proxy_vol_mult x
    the prior 50-day average volume. Uses only data known at t's close (same in the live run and the backtest)."""
    pc=C.shift(1); gap=(O/pc-1)<=-cfg.news_proxy_gap_pct/100
    va=V.shift(1).rolling(50,min_periods=20).mean(); spike=(C<pc)&(V>=cfg.news_proxy_vol_mult*va)
    ev=(gap|spike).astype(float)
    return ev.shift(1).rolling(cfg.news_proxy_days,min_periods=1).max().fillna(0)>0

def apply_news(c,news,cfg):
    """Fold a news summary (news.summarize) into one ranked candidate dict: 'bad' -> filter_block (allocation skips it and the
    capital moves to the next rank), negative/positive -> score -/+ (RULES.md 4.3). An earlier filter block is kept."""
    c=dict(c); tag=(news or {}).get('tag','unchecked'); c['news_tag']=tag
    if not cfg.news_filter or tag=='unchecked': return c
    if tag=='bad':
        if not c.get('filter_block'): c['filter_block']='bad news: '+str(news.get('reason'))
    else: c['score']=round(c.get('score',0.0)+{'negative':-cfg.news_penalty,'positive':cfg.news_bonus}.get(tag,0.0),1)
    return c

def rank_order(cands):
    """Sort setups best-first by 'score' (filter-blocked ones last; an exact tie goes to the STRONG one) and number them: c['rank'] = 1, 2, ..."""
    out=sorted(cands,key=lambda c:(bool(c.get('filter_block')),-c.get('score',0.0),not c.get('strong')))
    for i,c in enumerate(out): c['rank']=i+1
    return out

# ---------------------------------------------------------------- sizing and portfolio caps
def initial_stop(entry,atr_,cfg):
    s=entry-cfg.atr_stop_mult*atr_ if atr_ is not None and np.isfinite(atr_) else -np.inf
    return float(max(s,entry*(1-cfg.max_stop_pct/100)))

def entry_stop(entry,atr_,cfg):
    """Initial stop for a new position under the configured exit style."""
    return float(entry*(1-BASE_STOP_PCT/100)) if cfg.exit_style=='baseline' else initial_stop(entry,atr_,cfg)

def trail_level(p,atr_,k,cfg):
    """Where the trailing stop sits now (None if not active yet)."""
    if cfg.exit_style=='baseline': return round(p.high*(1-BASE_TRAIL_PCT/100),2) if p.booked else None
    return round(p.high-k*atr_,2) if atr_ is not None and np.isfinite(atr_) else None

def describe_exits(cfg):
    if cfg.exit_style=='baseline':
        return (f"Initial stop {BASE_STOP_PCT:g}% below entry; stop to break-even once a close is +{BASE_BE_PCT:g}%; at +{BASE_BOOK_PCT:g}% sell half and trail the rest {BASE_TRAIL_PCT:g}% below the highest close; "
                f"time stop: exit if up less than {cfg.time_stop_min_gain_pct:g}% after {cfg.time_stop_days} trading days. All on daily closes.")
    style={'thirds':'sell 1/3 at +1R and 1/3 at +2R, trail the rest','half15':'sell half at +15%, trail the rest','trail':'no fixed target, trail only'}[cfg.exit_style]
    return (f"Initial stop 2x ATR(14) below entry, never more than {cfg.max_stop_pct:g}% away; trail = highest close - k x ATR (k 3 GREEN / 2.5 YELLOW / 2 RED, 1.5 when RSI>75, "
            f">10% above the 20-day, earnings within {cfg.earnings_block_tdays} trading days or VIX>30), never moves down; break-even after +{cfg.breakeven_pct:g}%; {style}; exit on a close below the 50-day "
            f"(once it has closed above it); time stop {cfg.time_stop_days} days if up less than {cfg.time_stop_min_gain_pct:g}%.")

def base_size_eur(equity,entry,stop,light,cfg):
    """Normal size before portfolio caps: 1% risk, max position, half size in YELLOW/RED."""
    risk_frac=(entry-stop)/entry
    amt=min(cfg.risk_pct/100*equity/max(risk_frac,1e-6), cfg.max_position_pct/100*equity)
    return amt*LIGHT_SIZE[light]

def shares_for(eur,usd_per_eur_inv,price,cfg):
    """Fractional share count for a EUR amount (usd_per_eur_inv = EUR per USD). Rounded DOWN to cfg.share_decimals."""
    if not price or price<=0 or eur<=0: return 0.0
    q=10**cfg.share_decimals
    return float(np.floor(eur/usd_per_eur_inv/price*q+1e-9)/q)

STRONG_FACTOR_PCT=0.8                                     # 'factor top 20%': percentile of the day's universe
STRONG_CONFIRM='factor top 20%'
STRONG_EXTRA=('A','RSI(2) oversold','RSI(14) oversold')   # independent of the dip rule and the trend filter
def is_strong(entry_signal,agree,earn_block,cfg=None):
    """STRONG opportunity (RULES.md 5.1): the live entry rule fires (so it would qualify under GREEN), the factor score is
    in the top 20% of the universe, at least one independent extra confirmation (strict rule A, or RSI(2) / RSI(14)
    oversold), so at least 3 agreeing signals, and no earnings block. 'cycle up' is shown but does not count: the trend
    filter already requires the 50-day above the 200-day, so it adds almost nothing."""
    return bool(entry_signal) and not earn_block and STRONG_CONFIRM in agree and any(x in agree for x in STRONG_EXTRA)

def strong_extra(I,S):
    """Backtest form of STRONG_EXTRA (same definitions as agree() in s2_analyze.py): rule A, RSI(2) < 10 today or yesterday, RSI(14) < 40 yesterday."""
    return S['A'].fillna(False)|(I['rsi2']<10)|(I['rsi2'].shift(1)<10)|(I['rsi14'].shift(1)<40)

RED_MODES=('strong','funds','slots')

def max_positions(light,cfg):
    """Position limit for a light (holdings count): 5 GREEN, 3 YELLOW; RED none in 'strong'/'funds' (a funds cap instead), 2 in 'slots'."""
    return LIGHT_MAX_POS_OLD_RED if (light=='RED' and cfg.red_mode=='slots') else LIGHT_MAX_POS[light]

def invest_cap_pct(light,cfg):
    return min(cfg.max_invested_pct,cfg.red_invested_pct) if (light=='RED' and cfg.red_mode in ('funds','strong')) else cfg.max_invested_pct

def red_rule_text(cfg):
    """One-line description of what a RED light allows, for the dashboard, guest view, why cards and alerts."""
    p=f"{cfg.red_invested_pct:g}%"
    return {'strong':f"RED: only STRONG setups, half size, up to {p} of the fund invested",
            'funds':f"RED: dip or STRONG setups (STRONG first), half size, up to {p} of the fund invested",
            'slots':f"RED: dip setups only, up to {LIGHT_MAX_POS_OLD_RED} at half size"}[cfg.red_mode]

def allocate(cands,holdings,light,equity,cfg):
    """Decide which new setups fit. Counts CURRENT swing holdings against every cap.
    cands: dicts sorted best first: ticker, sector, entry, stop, dip (bool), strong (bool), earn_block (bool), pending (bool)
    holdings: swing holdings only: ticker, sector, value_eur, risk_eur (max(0, entry-stop) x shares, in EUR)
    RED ('strong' mode, live): no position count; invested (holdings + new) up to red_invested_pct of the fund, half size,
    STRONG setups only. 'funds' mode: the same cap, dip entries or STRONG setups, STRONG first. 'slots': 2 dip trades. GREEN/YELLOW: position limit 5/3. Always: max position, sector cap,
    the overall invested cap and the 5% open-risk cap.
    Returns a list of dicts: ticker, status, size_eur, risk_eur, strong."""
    if cfg.red_mode not in RED_MODES: raise ValueError(f'red_mode must be one of {RED_MODES}')
    red_funds=light=='RED' and cfg.red_mode in ('funds','strong')
    red_strong=light=='RED' and cfg.red_mode=='strong'
    nmax=max_positions(light,cfg)
    if red_funds: cands=sorted(cands,key=lambda c:not c.get('strong'))   # stable: STRONG first, then the given order
    npos=len(holdings); secs={}
    for h in holdings: secs[h['sector']]=secs.get(h['sector'],0)+1
    inv=sum(h['value_eur'] for h in holdings); risk=sum(h['risk_eur'] for h in holdings)
    cap_pct=invest_cap_pct(light,cfg); inv_cap=cap_pct/100*equity; risk_cap=cfg.max_open_risk_pct/100*equity
    cap_name=f"{cap_pct:g}% invested cap"+(' (RED)' if red_funds else '')
    out=[]; held={h['ticker'] for h in holdings}
    for c in cands:
        st='OK'; size=0.0; rk=0.0
        if c['ticker'] in held: st='already held'
        elif c.get('filter_block'): st='BLOCKED: '+c['filter_block']
        elif c.get('earn_block'): st='BLOCKED: earnings within %d trading days'%cfg.earnings_block_tdays
        elif red_strong and not c.get('strong'): st='BLOCKED: RED light, STRONG setups only'
        elif light=='RED' and not c.get('dip') and not (red_funds and c.get('strong')):
            st='BLOCKED: RED light, dip or STRONG setups only' if red_funds else 'BLOCKED: RED light, dip slot only'
        elif nmax is not None and npos>=nmax: st=f'BLOCKED: position limit {nmax} ({light}) incl. {len(holdings)} held'
        elif secs.get(c['sector'],0)>=cfg.sector_cap: st=f"BLOCKED: sector cap {cfg.sector_cap} ({c['sector']})"
        else:
            normal=base_size_eur(equity,c['entry'],c['stop'],light,cfg); rf=(c['entry']-c['stop'])/c['entry']
            size=min(normal,inv_cap-inv,(risk_cap-risk)/max(rf,1e-6))
            if size<cfg.min_fill_frac*normal or size<=0:
                st=f'BLOCKED: {cap_name}' if inv_cap-inv<cfg.min_fill_frac*normal else f'BLOCKED: {cfg.max_open_risk_pct:g}% open-risk cap'; size=0.0
            else:
                rk=size*rf
                if c.get('pending'): st='PENDING close'
        if size>0:
            npos+=1; secs[c['sector']]=secs.get(c['sector'],0)+1; inv+=size; risk+=rk
        out.append({'ticker':c['ticker'],'status':st,'size_eur':round(size,2),'risk_eur':round(rk,2),'strong':bool(c.get('strong')),'rank':c.get('rank')})
    return out

# ---------------------------------------------------------------- exits (one position, one close at a time)
@dataclass
class Position:
    entry: float
    init_stop: float
    stop: float
    high: float                 # highest close since entry
    days: int=0                 # trading days held
    left: float=1.0             # fraction of the original position still held
    booked: list=field(default_factory=list)   # scale-out levels already sold
    armed50: bool=False         # the 50-day exit arms after the first close above the 50-day

def trail_k(light,rsi14,close,s20,earn_soon,vix,cfg):
    k=LIGHT_K[light]
    tight=(rsi14 is not None and rsi14>75) or (s20 and close>1.10*s20) or bool(earn_soon) or (vix is not None and vix>30)
    return min(k,cfg.tight_k) if tight else k

def profit_levels(p,cfg):
    """[(price, fraction of original, name)] for the configured scale-out style."""
    R=p.entry-p.init_stop
    if cfg.exit_style=='thirds': return [(p.entry+R,1/3,'+1R'),(p.entry+2*R,1/3,'+2R')]
    if cfg.exit_style in ('half15','baseline'): return [(p.entry*(1+BASE_BOOK_PCT/100),0.5,f'+{BASE_BOOK_PCT:g}%')]
    return []

def first_profit(entry,stop,cfg):
    """Price of the first scale-out level for a new setup (None for the trail-only style)."""
    lv=profit_levels(Position(entry=entry,init_stop=stop,stop=stop,high=entry),cfg)
    return lv[0][0] if lv else None

def update(p,close,atr_,rsi14,s20,s50,light,vix,earn_soon,cfg):
    """Apply one daily close. Mutates p. Returns a list of (fraction_of_original, reason) to sell at the next open.
    The stop only ever moves up."""
    p.days+=1; p.high=max(p.high,close)
    if s50 is not None and np.isfinite(s50) and close>s50: p.armed50=True
    if cfg.exit_style=='baseline':      # live: -7.5% stop, break-even at +7%, half at +15%, then trail 10% below the high
        if close>=p.entry*(1+BASE_BE_PCT/100): p.stop=max(p.stop,p.entry)
        if p.booked: p.stop=max(p.stop,p.high*(1-BASE_TRAIL_PCT/100))
    else:
        if atr_ is not None and np.isfinite(atr_):
            k=trail_k(light,rsi14,close,s20,earn_soon,vix,cfg); p.stop=max(p.stop,p.high-k*atr_)
        if close>=p.entry*(1+cfg.breakeven_pct/100): p.stop=max(p.stop,p.entry)
    r=close/p.entry-1
    if close<=p.stop: return [(p.left,'stop' if p.stop<p.entry else ('break-even stop' if p.stop==p.entry else 'trailing stop'))]
    if cfg.exit_style!='baseline' and p.armed50 and s50 is not None and np.isfinite(s50) and close<s50: return [(p.left,'close below 50-day')]
    if time_stop_due(p.days,r,cfg): return [(p.left,f'time stop ({cfg.time_stop_days} days, < +{cfg.time_stop_min_gain_pct:g}%)')]
    out=[]
    for lvl,frac,name in profit_levels(p,cfg):
        if name not in p.booked and close>=lvl and p.left-frac>1e-9:
            p.booked.append(name); p.left-=frac; out.append((frac,f'book profit {name}'))
    return out

def next_profit_level(p,cfg):
    for lvl,frac,name in profit_levels(p,cfg):
        if name not in p.booked: return {'price':round(lvl,2),'sell_fraction':round(frac,3),'name':name}
    return None

# ---------------------------------------------------------------- display helpers (review fixes 1, 2, 4, 6): text only, never change a trade
def be_pct(cfg):
    """The break-even trigger the exit engine really uses (baseline: fixed +7%)."""
    return BASE_BE_PCT if cfg.exit_style=='baseline' else cfg.breakeven_pct

def chase_limit(entry,cfg):
    """Review fix 4: highest next-day open worth buying at (signal-day close + chase_max_pct)."""
    return round(entry*(1+cfg.chase_max_pct/100),2)

def exit_plan(entry,stop,cfg,p=None,trail=None,exit_due=None):
    """Review fix 1: stop, break-even trigger, half-sell level, current trail and the next action for a new setup (p None)
    or a held position (p = its replayed Position, trail = trail_level now). exit_due: the reason when an exit fired."""
    bp=be_pct(cfg); be=entry*(1+bp/100)
    pos=p or Position(entry=entry,init_stop=stop,stop=stop,high=entry)
    lv=profit_levels(pos,cfg); half=lv[0] if lv else None
    be_done=bool(p is not None and p.stop>=p.entry); booked=bool(p is not None and half and half[2] in p.booked)
    cur=float(p.stop) if p is not None else float(stop)
    if trail: trail_txt=f"{trail:.2f}"+(f" ({BASE_TRAIL_PCT:g}% below the highest close {p.high:.2f})" if cfg.exit_style=='baseline' and p is not None else '')
    elif cfg.exit_style=='baseline': trail_txt=f"not active until the half sale, then {BASE_TRAIL_PCT:g}% below the highest close"
    else: trail_txt='n/a'
    if exit_due: nxt=f"Sell at the next open: {exit_due}"
    elif p is None: nxt=f"Buy at the next open only between the stop {stop:.2f} and {chase_limit(entry,cfg):.2f}; then exit on a close at or below {stop:.2f}"
    elif not be_done: nxt=f"Hold; stop to break-even {entry:.2f} after a close at or above {be:.2f}"
    elif half and not booked: nxt=f"Hold; sell {half[1]*100:.0f}% on a close at or above {half[0]:.2f}"
    elif trail: nxt=f"Hold the rest; exit on a close at or below the trail {trail:.2f}"
    else: nxt=f"Hold; exit on a close at or below {cur:.2f}"
    return {'stop':round(cur,2),'breakeven_pct':bp,'breakeven_trigger':round(be,2),'breakeven_done':be_done,
            'half_name':half[2] if half else None,'half_fraction':round(half[1],3) if half else None,'half_sell':round(half[0],2) if half else None,'half_done':booked,
            'trail':round(trail,2) if trail else None,'trail_text':trail_txt,'next_action':nxt}

def plan_text(pl):
    """One line for the card and the ntfy alerts."""
    be=f"break-even at +{pl['breakeven_pct']:g}% {pl['breakeven_trigger']:.2f}"+(' (done)' if pl['breakeven_done'] else '')
    hs=(f"sell {pl['half_fraction']*100:.0f}% at {pl['half_name']} {pl['half_sell']:.2f}"+(' (done)' if pl['half_done'] else '')) if pl.get('half_sell') else 'no fixed profit level'
    return f"stop {pl['stop']:.2f} · {be} · {hs} · trail {pl['trail_text']} · next: {pl['next_action']}"

def last_two(s,nd=1):
    """Review fix 2: 'today x, yesterday y' from an indicator series (n/a where missing)."""
    v=[None if x is None or not np.isfinite(x) else round(float(x),nd) for x in list(s.iloc[-2:])] if s is not None and len(s)>=2 else [None,None]
    f=lambda x:'n/a' if x is None else f"{x:g}"
    return f"today {f(v[-1])}, yesterday {f(v[0])}"

CAP_BLOCKS=('invested cap','open-risk cap','position limit','sector cap')
def red_actionable(rows,light,cfg,eligible=('OK','PENDING close')):
    """Review fix 6, DISPLAY ONLY: under RED, label the first red_actionable_top eligible setups (best first, at most
    sector_cap per sector among them) 'actionable'; every other eligible setup, and every setup blocked only by a fund cap
    (invested, open-risk, position or sector cap), 'watch'. Statuses, sizes and alerts are untouched."""
    if light!='RED': return {}
    out={}; n=0; secs={}
    for r in rows:
        st=r.get('status') or ''
        if st in eligible:
            sc=r.get('sector')
            if n<cfg.red_actionable_top and secs.get(sc,0)<cfg.sector_cap: out[r['ticker']]='actionable'; n+=1; secs[sc]=secs.get(sc,0)+1
            else: out[r['ticker']]='watch'
        elif st.startswith('BLOCKED:') and any(k in st for k in CAP_BLOCKS): out[r['ticker']]='watch'
    return out

def replay(closes,atrs,rsis,s20s,s50s,lights,vixs,earns,entry,cfg,init_atr=None,keep_after_exit=False):
    """Replay a live holding from its purchase day (index 0, bought during that session) through every close since.
    The purchase day's own close is the first one checked and counts as trading day 1, as in the backtest (buy at the
    open, manage from that day's close). Returns (Position, events) where events lists (index, fraction, reason).
    Fully exited -> p.left==0, unless keep_after_exit (live holdings: you may not have sold, so keep managing the stop
    and report every exit day)."""
    a0=init_atr if init_atr is not None else (atrs[0] if len(atrs) else None)
    st=entry_stop(entry,a0,cfg)
    p=Position(entry=entry,init_stop=st,stop=st,high=entry); ev=[]
    for i in range(len(closes)):
        if p.left<=1e-9: break
        acts=update(p,closes[i],atrs[i],rsis[i],s20s[i],s50s[i],lights[i],vixs[i],earns[i],cfg)
        for f,why in acts:
            ev.append((i,f,why))
            if not why.startswith('book') and not keep_after_exit: p.left=0.0
    return p,ev

def bar_is_final(data_date,now_utc,session_close_utc):
    """True if the last daily bar is a finished session. A bar for today's session is final only
    15 minutes after the close (Yahoo settles the official close). The 19:30 Helsinki run is never final."""
    if session_close_utc is None: return True
    return not (pd.Timestamp(data_date).date()==session_close_utc.tz_convert('America/New_York').date() and now_utc<session_close_utc+pd.Timedelta(minutes=15))

def time_stop_due(days_held,gain,cfg):
    return days_held>=cfg.time_stop_days and gain<cfg.time_stop_min_gain_pct/100
