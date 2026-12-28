# The rules

These are the swing rules the code follows (`rules.py`, settings in `portfolio.yml` under `swing_rules`).
They were picked by the 10-year walk-forward test in [results/backtest.md](results/backtest.md). General guidance only:
the desk sends alerts and never places an order. You decide and trade in IBKR yourself.

**Honest status:** no tested combination passed every check in both test periods. Under fixed sizing (5) the live
rules (with the REPEAT filter since the 6 Dec 2026 combination test) pass every check in the first 7 years, but in the
last 3 years their return per unit of drawdown is below simply holding SPY, and they make far less than SPY overall. Treat it as a disciplined way to trade
dips, not as a proven edge.

**Live rules today, same 10-year test** (entry D, the exits in 6, ranking order, REPEAT filter on, RED = STRONG only
within the 50% cap, sized on a fixed EUR 10,000, 5): first 7 years 4.70% a year (max drawdown -11.34%), last 3 years
4.71% (-13.57%), full 10 years 3.88% (-15.33%). Before the combination test (no REPEAT filter): 3.21% (-12.78%), 3.30%
(-17.52%), 3.00% (-14.70%). Holding SPY in EUR made 14.4% a year over the same 10 years (QQQ 19.5%, VWCE 11.7%). The Backtest
tab shows these next to the grid pick, and its equity chart shows the live rules.

**RED rule (6 Dec 2026, adopted):** RED allows **only STRONG setups (5.1), half size, up to 50% of the fund invested**
(EUR 5,000, holdings count); the open-risk, sector and max-position caps still apply and non-STRONG setups are blocked.
In the same 10-year test (fixed sizing, old factor order): last 3 years 11.91% a year, max drawdown -13.00%; full 10
years 3.41% a year (old 2-dip-trade rule: 15.39% / -9.48% and 4.04%; the dip-or-STRONG funds rule: 5.06% / -13.85% and
2.51%). Under fixed sizing the old 2-dip-trade rule did better in the last 3 years and the full 10 years; the mode stays
`strong` until the owner decides. See the RED rule section of
results/backtest.md. `swing_rules.red_mode` in `portfolio.yml` selects the mode: `strong` (live), `funds` (dip or STRONG,
same cap) or `slots` (the old 2 dip trades).

**Ranking, REPEAT filter and 52-week-high exclusion (6 Dec 2026):** setups are **ranked best first (#1, #2, ...)**
on the owner dashboard, the guest view and in alerts, and capital is allocated in rank order (4.2). The **REPEAT filter
(4.1) is on**; the 52-week-high exclusion is built and shown on every setup but is **off**.

**Combination test (6 Dec 2026, owner's choice: switch to the best):** under fixed sizing, repeat filter {off, on} x
order {ranking, factor} x RED {STRONG only, old 2 dip trades}, plus the 52-week-high exclusion and the news proxy on the
best 2 base combos (14 combos; table in results/backtest.md, "Combination test"). Pick rule: beat the old live rules on
CAGR/DD in both periods, worst drop at most 15% in each, highest CAGR/DD in the weaker period, simpler if within 0.03.
Two combos beat the old live rules in both periods; the winner, now live, is **ranking + REPEAT filter + RED = STRONG
only** (CAGR/DD 0.41 and 0.35 vs 0.25 and 0.19). The other, REPEAT filter with the old factor order (0.25 and 0.49),
beat the old live rules in the first 7 years by only 0.002, so it was not picked. With 14 combos tried on one history,
part of the gain is likely luck.

**News check (6 Dec 2026):** the top 25 setup candidates are checked against headlines from the last 3 trading days
(4.3). Material bad news blocks a setup and the capital moves to the next rank; mildly negative news costs 30 ranking
points, clearly positive news adds 10; a market-wide warning banner shows on big macro bad news. It cannot be
backtested (no free historical headlines); a price/volume proxy for news-driven drops was tested and is **off** because
no variant raised return/drawdown in both periods on top of the live rules (results/backtest.md, "News check and the news proxy").

**India market (8 Dec 2026): WATCH ONLY.** A US | India switch at the top of the dashboard shows the same rules on
the Nifty 500 set (Nifty 50 + Next 50 + Midcap 150 + Smallcap 250, 500 NSE stocks), with a Nifty 50 market light, sizes in
INR and whole shares (10). In the same 10-year test India made 6.77% a year (max drawdown -11.73%, CAGR/DD 0.58) in the
first 7 years and 4.75% (-16.23%, 0.29) in the last 3: ahead of the US live rules (0.41) in the first period, behind them
(0.35) in the last 3 years, with a drop over 15% there, on a universe that flatters it (today's members only). India setups
are shown and sized for reference but never alerted; the owner keeps India watch only whatever the backtest says.

**Recovery watch table (6 Dec 2026):** a separate Recovery tab lists stocks at least 50% below their 52-week high that
are turning up with clean news, a healthy P/E, no results collapse, a cash cushion and growth ahead (9). Watch only: it
never sizes, orders or changes the swing rules, and it is not backtested (no free historical fundamentals).

## 1. Scope

- **Swing trades only.** Long-term holdings (`rule: long_term_200dma`, today NVDA) are never sized, capped or stopped by
  these rules. They live on the dashboard's Long-term tab with one rule: alert once when a *finished* daily close crosses
  below the 200-day average (an info alert when it is back above).
- Swing account: **EUR 10,000**. US prices are converted at the day's ECB reference rate.
- **India (10)** runs the same rules on NSE stocks in its own dashboard view; it is **watch only**.

## 2. Universe

- S&P 500 + Nasdaq-100 + S&P 400 midcaps (Wikipedia lists, refreshed at most weekly; prices every run). Sectors come from the same tables; the Nasdaq-100 table has none, so names without a sector are filled from `sector_overrides.csv` (Yahoo profile sector mapped to the GICS name, with the source per row).
- Liquid only: price above $10 and 20-day average dollar volume above $20M.

## 3. Market light (traffic light)

- **RED:** QQQ closes below its 50-day average.
- **GREEN:** QQQ and SPY above their 50-day averages and QQQ's 20-day above its 50-day.
- **YELLOW:** anything else.

## 4. Entry (rule D = B or C)

Trend filter (both B and C): price above the 200-day, 50-day above the 200-day, within 35% of the 52-week high, and the
6-month return in the top half of the universe.

The 52-week-high condition is `swing_rules.trend_max_below_high_pct` in `portfolio.yml` (**35**, live; `null` = off).
Tested 6 Dec 2026 at 25%, 50% and removed (section "Trend filter: the 'within 35% of the 52-week high' condition" in
results/backtest.md): none beat 35% on CAGR/DD in both periods with the live rules (25% lowered both; 50% and removed
lowered the first 7 years and the full 10 years and tied the last 3), and removing it adds only ~1-2 stocks a day to the trend filter, so 35% stays. Setups,
watchlist and holdings tables show the 52-week closing high and low, % below the high and % above the low (shown only,
no effect on the rules).

- **B, mild dip:** the lowest of the last 3 closes is 3-8% below the 20-day closing high, a recent low touched within 2%
  of the 20-day or 50-day average, and today closes above the 50-day.
- **C, medium dip:** the lowest of the last 3 closes is 8-15% below the 20-day closing high, still above the 200-day.
- **Bounce day (both):** today closes higher than yesterday and in the upper half of today's range.
- **No entry** within 5 trading days of earnings.
- When several stocks qualify, they are ranked by the score in 4.2. The factor score (momentum, low volatility, RSI near
  60, distance to the averages, volume trend, drawdown) and the cycle phase only rank; they never create a trade.
- Signals are judged on the **finished close**. The ~19:30 Helsinki run sees an unfinished bar, so anything it finds is
  marked **PENDING close** and is confirmed (or dropped) by the next run after the US close. Act at the next open.
- **Daily breakout rule: tested 13 Dec 2026, not adopted.** Manas's 60-session closing-high breakout (1.5x volume, close > 50-day > 200-day, <= 5% above the level, 2 confirming closes) with his +10% / failure / 30-day exits, A-grade only, the 1-3 month ATR exits, the S&P 400 universe and market-light sizing: every variant fails the gate (CAGR/DD below SPY and the live rules in both periods; expectancy below zero and max drawdown over 15% in at least one period each). Code `backtest/breakout.py`; results/backtest.md, "Daily breakout rule". Live rules unchanged.

### 4.1 REPEAT history (shown on every setup; filter off)

- **Counted setups:** the days rule D fired in the previous **126 trading days** (about 6 months, today excluded). Counted
  from the oldest, a setup counts only if it is **at least 10 trading days** after the previous counted one, so one long
  dip counts once.
- **Worked:** after entry at the next open, the price (daily high) reached **+5%** or got back to its **prior 20-day
  closing high**, whichever is lower, before the daily low touched the stop (the tighter of 2x ATR and -7.5%). A day that
  touches both counts as stopped; a setup still open today has not worked yet.
- Each setup shows "repeats worked/counted" and the dates with worked or failed.
- **REPEAT filter** (`swing_rules.repeat_filter`, **on** since 6 Dec 2026): a setup needs at least `repeat_min_worked` (2)
  counted setups that worked; others show "BLOCKED: repeat filter". Under fixed sizing it raised CAGR/DD from 0.25 to 0.41
  (first 7 years) and from 0.19 to 0.35 (last 3 years); CAGR 4.70% / 4.71% / 3.88% (first 7 / last 3 / full). Standalone, setups whose earlier dips had worked twice or more still averaged less per trade
  than first-time dips; the gain comes from which setups get the capital.
- **52-week-high exclusion** (`swing_rules.near_high_exclude`, **off**, `near_high_pct` 3): when on, setups closing within
  3% of the 52-week closing high are blocked. Off: under fixed sizing it lowered CAGR/DD in the first 7 years (0.11 vs
  0.25) and raised it in the last 3 (0.39 vs 0.19), so it does not qualify. The room below the
  52-week high still counts in the ranking.

### 4.2 Ranking (live)

**score = 100 if STRONG (5.1), else 0; plus 40 x min(repeats worked, 3)/3 + 20 x repeat success rate (worked/counted)
+ 30 x factor score/100 + 10 x min(room below the 52-week high, 15%)/15%.** Highest score = **#1**.

- STRONG setups always rank above the rest; within each group the 0-100 points reward a repeat track record, the
  factor score and room below the 52-week high (capped at 15%, so a deep fall does not score extra).
- Every signal today is ranked; the dashboard shows the best 25. Capital is allocated in rank order (#1 first), then
  every cap applies as before. The guest view numbers its holdings-free list from #1 without gaps.
- Tested (fixed sizing): without the REPEAT filter, versus the old factor order, CAGR/DD was 0.25 vs 0.17 in the first
  7 years, 0.19 vs 0.92 in the last 3 years and 0.20 vs 0.20 over 10 years. With the REPEAT filter (live): 0.41 vs 0.25,
  0.35 vs 0.49 and 0.25 vs 0.33. Ranking stays live because it was the only order that clearly beat the old live rules in
  both periods (combination test). Rank buckets are not cleanly monotonic, so
  treat the order as a tie-breaker, not a proven edge.

### 4.3 News check (live; `swing_rules.news_filter`)

- **Who:** only the best `news_check_top` (25) ranked candidates, so runs stay fast. Headlines are cached in
  `data/news_cache.json` for 3 hours, so each scheduled run (premarket, intraday) fetches fresh ones.
- **Sources (free, no keys):** Yahoo Finance and Nasdaq ticker RSS, kept only when the article link is on an allow-listed
  publisher domain (Yahoo Finance, Nasdaq, Reuters, AP, CNBC, MarketWatch, WSJ, Barron's, Bloomberg, FT, Investor's
  Business Daily, Business Wire, PR Newswire, GlobeNewswire, SEC); Zacks, Motley Fool, InvestorPlace, MarketBeat, Benzinga
  and similar bylines are dropped. SEC EDGAR 8-K item codes are read too. Opinion, listicle and promo headlines ("should
  you buy", "fair value", law-firm class-action ads, market-size reports) are ignored.
- **Window:** headlines published since the start (New York time) of the 3rd most recent trading session
  (`news_lookback_tdays`), weekend news included.
- **About the company:** a headline counts only if it names the company (its name, a distinctive first word of the name,
  or the ticker as $TICK, (TICK), NYSE:TICK or a capitalised word). Only the clause that names the company is scored, so
  "Wells Fargo lifts Amgen, cuts Gilead" is negative for Gilead and not for Amgen.
- **Bad news = hard block** ("BLOCKED: bad news: <reason>"): guidance cut or profit warning, analyst downgrade (or a fresh
  Sell call), SEC/DOJ/FTC probe or major lawsuit, accounting issue or restatement, CEO/CFO sudden exit, dilutive share
  offering, FDA rejection or failed trial, recall, bankruptcy or credit downgrade, big customer loss, hack or outage,
  delisting; 8-K items 1.03, 1.05, 3.01, 4.02. The block flows through allocation, so the capital goes to the next rank.
- **Negative = -30 points** (`news_penalty`): price target cut, analyst cut, shares fall, earnings miss, weakness,
  concern, layoffs, lawsuits or probes not named above, insider selling; 8-K items 1.02, 2.06, 4.01.
- **Positive = +10 points** (`news_bonus`): upgrade, guidance raise, buyback, price target raise, beat, FDA approval or
  contract win. A price jump alone earns nothing. **Neutral = 0.** Worst headline wins; a failed feed is "unchecked" (no
  change, never a block).
- **Market warning:** a banner (owner and guest) and an ntfy alert when an allowed headline in the window reports macro
  bad news (emergency Fed move, circuit breaker, stocks plunge/tumble/rout/sell-off, worst day, bank failure) or the data
  show QQQ down 2.5% or more, SPY down 2% or more, or VIX above 30. Warning only: it never blocks a trade.
- **Shown:** the news tag (bad/negative/neutral/positive), one headline with its source link and the reason for any block,
  on the owner dashboard, the guest view (a headline naming a holding is hidden there) and in ntfy setup alerts.
- **Not backtested:** free historical headlines are not available, so there is no honest test of this rule; it is a
  judgement rule written down in advance. Keyword rules can misread a headline: read it yourself before buying.
- **News proxy** (`news_proxy_filter`, **off**): skip a setup if, in the 5 sessions before the signal, a day opened more
  than 5% below the prior close or closed down on more than 3x its 50-day average volume. Tested on top of the live rules
  (fixed sizing, REPEAT filter on) the full proxy lowered CAGR in both periods (2.76% vs 4.70%, 2.02% vs 4.71%); the
  gap-only variant lowered the first 7 years; none helps in both periods, so it stays off; each setup
  still records whether it had such a drop.

## 5. Size and limits

| Light | Limit (holdings count) | Which setups | Size |
|---|---|---|---|
| GREEN | 5 positions, 70% invested | the live entry rule (D) | full |
| YELLOW | 3 positions, 70% invested | the live entry rule (D) | half |
| RED | no position count: **up to 50% of the fund invested** (EUR 5,000) | **STRONG setups only** (5.1); everything else blocked | half |

- **Fixed sizing base: EUR 10,000** (`account.size_eur` in `portfolio.yml`), live and in the backtest. Profits are not compounded: they stay
  as cash. Losses reduce the cash available (in the backtest a buy never exceeds the cash on hand). All caps below use the EUR 10,000
  base.
- Full size: risk 1% of the account (about EUR 100) between entry and initial stop, capped at EUR 2,000 per position.
  With the 7.5% stop that is about EUR 1,333 full and EUR 667 half.
- **Fractional shares:** IBKR trades fractions of US stocks, so the size in EUR is turned into shares rounded *down* to
  3 decimals (e.g. EUR 667 of a $1,424 stock = 0.505 shares). Shown on the dashboard, in alerts and in the backtest.
- At most 2 positions per sector, counting what you already hold.
- At most 70% of the account invested (EUR 7,000; 50% under RED) and at most 5% at risk across all open swing positions
  (EUR 500; risk = entry minus stop, zero once the stop is at or above entry). A cap may shrink a new position, but never
  below a quarter of its normal size; below that it is blocked.

### 5.1 STRONG opportunity

A setup is **STRONG** when all of these hold on the finished close:

1. The live entry rule (D) fires, i.e. it passes everything it would need under a GREEN light (trend filter, dip, bounce).
2. Its factor score is in the **top 20%** of the whole universe that day.
3. At least one **independent extra confirmation**: the strict rule A also fires, or RSI(2) is below 10 (today or
   yesterday), or RSI(14) was below 40 yesterday. So at least 3 signals agree.
4. **No earnings** within 5 trading days.

"Cycle up" is shown in the agreeing list but does not count: the trend filter already requires the 50-day above the
200-day, so it adds almost nothing. A looser "entry rule + factor top 20%" test was tried on 4 Dec 2026 data and flagged
all 25 candidates, because dip setups that pass the trend filter nearly always rank in the top 20%; it would not single
anything out.

STRONG setups (which always rank first, 4.2) get a highlighted box at the top of the Swing tab (the guest view shows a holdings-free form: ticker, rule,
entry, stop and agreeing signals only), are listed first, and get a high-priority ntfy alert starting with "STRONG".
Under RED they are the **only** setups allowed (half size, within the 50% cap; open-risk, sector and max-position caps
still apply). Non-STRONG setups, dip entries included, show as "BLOCKED: RED light, STRONG setups only". (In the
selectable `funds` mode, dip entries are also allowed, ranked after STRONG.)
An intraday STRONG stays **PENDING close** like any other signal.

## 6. Exits (the baseline exit style, which beat the ATR-trail variants in the test)

- Initial stop **7.5% below entry**.
- Stop moves to **break-even** once a close is 7% above entry.
- At **+15%**, sell half; trail the other half **10% below the highest close** since entry.
- **Time stop:** exit if the position is up less than 5% after 30 trading days (20 days tested worse).
- All exit checks use daily closes, starting with the close of the day you bought (day 1 of the time stop, as in the
  backtest); the alert says to review the exit at the next open.

The adaptive ATR trail (k = 3/2.5/2 by light, 1.5 when stretched, near earnings or VIX > 30, initial stop 2x ATR capped
at -8%, 1/3 + 1/3 scale-outs, close below the 50-day) is fully coded and tested. It lost to these exits in the test, so it
is off. Switch with `swing_rules.exit_style` (`thirds`, `half15`, `trail`) in `portfolio.yml` if a later test favours it.
- **Exit fixes 9-11 (review doc): tested 13 Dec 2026, not adopted.** On the live rules, as the review doc words them: an intraday (GTC) stop, a 45- or 60-day time stop, an exit on a close below the 50-day with no time stop, and the light-based ATR trail (2x under RED or with VIX over 25, else 3x; after booking or from entry), each alone and the best combination. None passes the gate: each lowers CAGR/DD in the first 7 years and none beats SPY in both periods (the 45-day time stop is the closest: 0.24 / 0.66 vs live 0.41 / 0.35). Code: backtest/exit_fixes.py; results/backtest.md, "Exit and stop fixes on the live rules". Live exits unchanged.

### 6.1 Order plan on every setup and holding (display only, review fixes 1-6, 13 Dec 2026)
Every setup card and holding shows the stop, the break-even trigger (+7%), the half-sell level (+15%), the current trail level (baseline: not active until the half sale, then 10% below the highest close) and the next action; the ntfy alerts carry the same line. Setups also show "don't chase above" = entry + `swing_rules.chase_max_pct` (2%) and "skip if it opens below the stop", the actual RSI(2)/RSI(14) today and yesterday, and a flag when the mean analyst target is below the first profit. Under RED only the top 3 (`swing_rules.red_actionable_top`) OK setups (at most sector_cap per sector) are labelled actionable; other OK setups and setups blocked only by a fund cap are labelled watch. Recovery and Analyst upside carry an "untested, display only" banner. None of this changes which trades the rules take, sizing or when alerts fire. No "place a GTC stop" line: the intraday stop (fix 9) failed its backtest.

## 7. Records

- `trades.yml`: closed trades in EUR, the mistakes log, and loss carry-forward. The owner dashboard shows this year's
  realised result and the **tax set-aside: 30% of net realised gains, 34% on the part above EUR 30,000**.
- Each setup on the dashboard shows entry, stop, size in EUR, the bull and bear case, and which rules agree.

## 8. Runs and alerts

- Two runs per US trading day: about 15:30 and about 19:30 Helsinki, plus late catch-up triggers (see README).
- Alerts go to ntfy; quiet hours 23:00-07:00 Helsinki except critical ones. Nothing ever trades.

## 9. Recovery watch table (watch only; `recovery` in `portfolio.yml`)

A separate **watch list**, on its own Recovery tab (owner and guest; the guest table drops held names and hides headlines
that name a holding). **No allocation, no sizing, no orders, no trading alerts, and it never changes the swing rules.**
**Not backtested: no free historical fundamentals.** Code: `recovery.py` (runs after `s2_analyze.py`; a failure never
stops the run).

- **Who:** index members (not portfolio-only names) that pass the universe liquidity rule (close over $10, 20-day average
  dollar volume over $20M) and are **at least 50% below their 52-week closing high**. Only these are listed.
- **The 7 criteria** (each one shown with its numbers; a missing value is "n/a" and **fails** that criterion):
  1. **Down at least 50%** from the 52-week closing high. A one-day drop of 40% or more inside the year is treated as a
     possible unadjusted split: n/a.
  2. **Trending up:** close above the 20-day and 50-day averages, the 50-day higher than 10 sessions ago, at least +15%
     above the 52-week low, and a **higher low** (lowest close of the last 20 sessions above the lowest close of the 20
     sessions before).
  3. **News positive or neutral** over the last 10 trading days, using the 4.3 classifier and sources. Bad, negative or
     unchecked (no feed) fails.
  4. **Healthy P/E:** positive trailing EPS, P/E (price / trailing EPS) under 30 and at most 1.5x the sector median
     (median Yahoo trailing P/E of the universe's sector, profitable names only, refreshed weekly; at least 5 names).
  5. **Not a results collapse:** latest quarter revenue and TTM revenue (or last fiscal year if the TTM history is
     unavailable) not down more than 5% y/y; TTM (or FY) EPS not down more than 25% y/y (from a loss: must not get worse);
     no guidance cut, profit warning, restatement or accounting issue, probe or earnings miss in the news window.
  6. **Cash cushion:** net cash (cash and short-term investments above total debt), or current ratio above 1.5 with
     debt/equity below 1; and positive free cash flow (TTM).
  7. **Growth ahead:** revenue up y/y, and either analyst forward EPS above trailing EPS (Yahoo, free) or revenue up y/y
     in each of the last 4 quarters (SEC history).
- **Order:** stocks passing all 7 first; then up to 10 **near misses** that pass 5 or 6 (with what failed), most criteria
  first, then the deepest fall.
- **Reason for the fall** (a hint, not proof): from the 52-week-high date to the lowest close since, if the median sector
  peer fell at least half as much it says "sector selloff", else if SPY did, "market drop", else if criterion 5 failed
  "weak results", else "unclear: stock-specific".
- **Data (free, no keys):** prices from the run's cache; Yahoo Finance quote summary and statements (P/E inputs, forward
  EPS, cash, debt, current ratio, debt/equity, FCF, quarterly and annual revenue and EPS); SEC EDGAR companyfacts XBRL
  for 8 quarters of revenue and EPS (TTM growth, 4-quarter test) when reachable. Growth values say TTM or FY.
  Fundamentals are cached weekly in `data/recovery_fund.json` and `data/recovery_pe.json`; the table is
  `data/recovery.json`. Thresholds are in `portfolio.yml` under `recovery`.

## 10. India market (watch only; `india` in `portfolio.yml`)

The US rules (1-9) stay exactly as they are. India runs the **same rules** on NSE stocks and has its own view behind
the **US | India switch** at the top of the dashboard (US is the default): Swing, Holdings (owner only), Recovery,
Backtest and Market tabs, prices in ₹. Code: `india.py` (settings, universe), `in_universe.py` (prices),
`in_analyze.py` (signals), `recovery.py --market IN`, `india_view.py` (dashboard), `backtest/india_bt.py` (test).

- **Status: WATCH ONLY** (`india.watch_only: true`), the owner's decision (8 Dec 2026) whatever the backtest says.
  Nifty 500 set: first 7 years 6.77% a year, max drawdown -11.73%, CAGR/DD 0.58; last 3 years 4.75%, -16.23%, 0.29; full
  10 years 5.41%, -12.21%, 0.44. It beats the US live rules (0.41) in the first 7 years but not in the last 3 (0.35), and
  the last-3-year drop is over 15%. The first 250-stock version (no smallcaps) made 0.33 / 0.28. Survivorship bias
  (today's members only) flatters India, the smallcaps most.
  India setups are ranked and sized for reference only: no ntfy alerts, nothing counted against the US book. Going live
  needs the owner's decision and a follow-up change (alerts). Check that your broker offers NSE stocks before acting.
- **Universe:** today's official lists of **Nifty 50 + Nifty Next 50 + Nifty Midcap 150 + Nifty Smallcap 250 = 500
  stocks** (the Nifty 500 set; `india.indices`), from the niftyindices.com constituent CSVs (NSE archive as fallback),
  refreshed weekly into `data/in/`; the copies in `india/` are used if both downloads fail. Yahoo `.NS` prices, free, no
  keys, fetched in batches of 50 with a pause and backoff retries (20s, 60s) if Yahoo rate-limits.
- **Liquidity:** close above ₹50 and 20-day average traded value above ₹25 crore (the US $10 / $20M would drop most
  Indian midcaps).
- **Market light:** the US light with the **Nifty 50 index (^NSEI)** in both roles: RED when it closes below its
  50-day; GREEN when it is above its 50-day and its 20-day is above its 50-day; YELLOW otherwise. India VIX is shown.
- **Entry, REPEAT filter, ranking, STRONG, caps, exits:** exactly 4-6 (trend filter incl. within 35% of the 52-week
  high, rule D dip and bounce, REPEAT filter on, ranking, -7.5% stop, break-even at +7%, half at +15%, trail 10%,
  30-day time stop). Earnings dates from Yahoo.
- **Size:** the fixed **EUR 10,000** converted to INR at the day's ECB reference rate (about ₹10 lakh); **whole shares**
  rounded down (NSE has no fractions), so a very high-priced stock can get 0 shares at half size. The India book
  (`india.holdings`, cost in ₹) is capped on its own; it does not share the US caps.
- **News check (4.3 classifier):** headlines from the free Google News RSS search for the company name, kept only when
  the publisher is Economic Times, Mint, Business Standard, Moneycontrol, BusinessLine, Financial Express, CNBC-TV18,
  NDTV Profit, Business Today, The Hindu, Reuters, Bloomberg, FT, WSJ or CNBC (Yahoo's ticker feed is empty for NSE and
  NSE's announcement API refuses scripts). Window: the last 3 NSE sessions (India time).
- **Recovery tab:** the same 7 criteria (9) with INR liquidity and Yahoo fundamentals only (SEC has no NSE companies).
  Yahoo gives NSE revenue as "Operating Revenue" and no EPS rows, so EPS y/y is net income to shareholders y/y
  (today's share count).
- **Runs:** India-only runs about 10:15, 13:15 and after the 15:30 close (IST) on NSE trading days, and every US run
  and every manual or Refresh-button run refreshes India too (see README for the cron times).
- **Backtest:** `python backtest/bt_data_in.py && python backtest/india_bt.py` (section "India market" in
  results/backtest.md): same simulator, costs and calendar periods as the US test.


## 11. Market screens (display only; `screens.py`, `screens_view.py`)

11.0 **Ticker links (every tab, US and India, owner and guest page).** Each ticker opens its TradingView chart in a new tab: `https://www.tradingview.com/chart/?symbol=EXCHANGE%3ATICKER` (e.g. `NYSE%3ASN`, `NASDAQ%3ANVDA`, `NYSE%3ABRK.B`, `NSE%3ARELIANCE`), one helper `common.tv_url`. US exchanges come from the free Nasdaq Trader symbol directory (`exchanges.py`, cached in `data/us_exchanges.json`, refreshed at most weekly; NYSE American and NYSE Arca show as AMEX, Cboe BZX as CBOE). Yahoo share-class dashes become dots (BRK-B to BRK.B); India uses NSE: without `.NS`. If the exchange is unknown or the file is missing, the link uses the bare symbol (`?symbol=SN`) and the run goes on. Link only: no TradingView data is fetched, and nothing here touches the rules, ranking, sizing or alerts.

Three extra tabs for US (S&P 500 + Nasdaq-100, deduplicated) and India (Nifty 500), on the owner and the public guest page, plus a top-5 summary of each near the bottom of the Swing tab. They are market data and watchlists only: never used by the rules, the ranking, the sizing or the alerts, and nothing is ordered. The guest page removes held names and renumbers the ranks. Free data only (Yahoo prices in the run's cache, Yahoo analyst consensus via `analysts.py`).

11.1 **Most traded.** All names, ranked by average daily share volume over the last 20 sessions. Also shown: latest-day volume, average traded value per day (close × volume, 20 sessions; $ or ₹ crore), price and sector.

11.2 **Analyst upside.** Ranked by % upside from the last close to the Yahoo mean analyst price target, best first. Only names with at least 5 analysts. Analyst text as elsewhere (rating, mean, count, target). `analysts.py` fetches the whole screen universe in chunks of 100 with a 2-second pause, 4 at a time, backoff 20 s then 60 s, and reuses good results for 20 hours (about one full pass a day). A failed refresh keeps the last good value for up to 7 days, else '–'.

11.3 **Breakout watch** (watchlist, not a signal). From month-end closes (the current month left out):
- Base: the longest stretch of month-end closes ending last month whose highest close is at most 2× its lowest close (range width ≤ 100%). It must be at least 5 years (60 months).
- Qualifies when today's close is between 15% below and 5% above the base's highest close (range high), and above its 50-day average.
- Score 0-100 = 40 × (1 − % below range high / 15; full 40 at or above the high) + 25 × (1 − range width / 100%) + 15 × min(1, (years in base − 5) / 5) + 20 × min(1, max(0, (50-day avg volume / 1-year avg volume − 1) / 0.5)).
- The top 50 by score are shown per market, with years in range, range low and high, width, % vs range high, base trend (%/year, log fit) and the volume ratio. A range top often acts as resistance; only a monthly close above it on rising volume confirms a breakout.
- Both lists carry a TradingView chart link per ticker (11.0; link only; no TradingView data is fetched).

11.3.1 **Daily breakouts (60-day base)** (watchlist only, under the monthly list in the same tab, US and India). The detection is the one tested in `backtest/breakout.py` (section 4, 'Daily breakout rule': tested 13 Dec 2026, **not adopted**; over 10 years about 1 in 7 confirmed breakouts reached +10% and the average trade lost about 0.2% after costs). Rows: breakouts in the last 10 sessions that have not failed since (a close more than 3% below the level, or 2 closes in a row below it), with breakout date, level, close, % above the level, volume multiple, A-grade (2x or more), confirmed (2 closes held above level x 0.97) or pending, don't buy above (level x 1.05) and fail level (level x 0.97); GAP/big-candle breakouts are marked 'wait for retest'. Both first breakouts and re-breakouts count (any new 60-session closing high on volume); each row is tagged 're-breakout after pullback' when the level was itself a fresh high more than 3% above the year of closes before it, else 'first breakout from base'. Confirmed first, then A-grade, then volume multiple; up to 30 shown. India uses the same thresholds (close over 10 and 1M shares a day). Never used by alerts, sizing, ranking or the live rules. Check news and fundamentals first.

## 12. Metals & FX tab (display only; `markets.py`, `markets_view.py`)

A global tab (the same view under US and India, owner and guest), refreshed every run, never used by the rules or alerts. Free sources, no keys.
- **Metals:** Yahoo front-month futures GC=F, SI=F, PL=F, PA=F, HG=F (USD per troy oz, copper per lb) and ALI=F (aluminium, USD per metric ton). ₹ = USD × USD/INR; gold ₹ per 10 g and silver ₹ per kg from the troy ounce (31.1035 g). ₹ prices exclude Indian import duty and GST.
- **Currencies vs INR:** USD, EUR, GBP, JPY (per 100), CNY (USD/INR ÷ USD/CNY), AED, SGD, CHF, AUD, CAD from Yahoo pairs; plus EUR/USD and EUR/INR.
- **Crypto:** CoinGecko public markets API (vs USD): Bitcoin plus the next 10 by market cap, without stablecoins (known ids, or any token priced $0.90-1.10 that moved under 5% in a year). € and ₹ from Yahoo EUR/USD and USD/INR. Fallback: Yahoo COIN-USD history (no market cap or volume).
- Changes: 1 day vs the previous close; 1 week / 1 month / 1 year vs the last close on or before 7 / 30 / 365 days ago. 52-week high/low from daily highs/lows.
- Cache: data/markets.json. An item that fails keeps its last good row, marked * with its own timestamp; never fetched = '–'. Each table shows its update time in Helsinki time.
- **12.1 Data checks (nothing wrong is published).** A new value is published only if: price present and above zero; metals inside a plausible USD range for their unit (catches per-kg vs per-ton); 1-day move within 15% (metals, FX) or 40% (crypto); quote at most 3 trading days old; and within 1.5% (crypto 3%) of a second free source: ECB daily reference rates for the FX rows and EUR/USD, EUR/INR (INR crosses derived; AED via the USD peg 3.6725), gold-api.com spot for gold, silver, platinum and palladium, Yahoo COIN-USD for CoinGecko coins. Copper and aluminium (COMEX vs spot differ by design) must stay within 15% of the last good value. A failed value is not published: the last good value is shown marked * with its time and the reason, or '–' if there is none, and the table badge says "warning" instead of "checked".
- **12.2 Euribor (display only; `euribor.py`).** 1-week, 1-month, 3-month (marked "your mortgage"), 6-month and 12-month Euribor with the fixing date and the 1-day, 1-month and 1-year change in percentage points (vs the last fixing on or before 1 / 30 / 365 days ago). Display only: never used by the rules, the ranking or the alerts. Source: Bank of Finland (Suomen Pankki) daily Euribor XML, free, no key, published with a 24-hour delay. Checks: rate 0-10%, 1-day move under 0.3 pp, fixing at most 5 business days old, and the same-date value from euriborday.com's free CSV within 0.02 pp. A failed value is held back: last good value with * and ⚠, or '–'. Euribor® is EMMI's; shown for personal, non-commercial information.

## 13. Dividends tab (display only; `dividends.py`, `dividends_view.py`)

Per market (US = the whole swing universe: S&P 500 + Nasdaq-100 + S&P 400, since review fix 7 on 13 Dec 2026, India = Nifty 500), owner and guest (held names removed). Free sources: Yahoo via yfinance (info, dividend history, quarterly cash flow, share counts); NSE corporate actions for India buyback offers.
- **Cadence:** weekly. Each name is refetched when its data is 7 days old, at most 200 names per run (stalest first; retries with backoff, and a mostly rate-limited pass stops early), so most runs skip it. India buyback offers: daily.
- **Dividends:** every payer, ranked by forward yield (annual dividend rate ÷ price). Payout ratio, growth years (consecutive calendar years with a higher median payment, so timing shifts and specials do not count), 5-year growth %/yr, last and next ex-dividend date, next earnings, trailing P/E, net cash (cash − total debt).
- **Possible yield trap:** yield over 10%, payout over 100%, or a cut in the last 2 years (`dividends.cut_in`). Dividend years run back from the latest ex-date (365 days, 60 days' slack), never calendar years, so interim + final timing and a partial current year do not count. Same-day payments are added; one-offs are left out (a payment over 4x the median of the others within 2 years, or over 1.25x both same-season neighbours a year before and after, cut back to the larger). Cut = the year's total under 85% of the year before AND the same-season payments paired one-to-one (300-430 days apart) under 85% of their pairs; latest year vs the one before, and that one vs the year before it if it ended in the last 2 years. Unpaired payments (extras, gaps in Yahoo's history) are ignored. Also a cut: no payment for 15 months after paying in the 2 years before. Yahoo's dividend history is split- and bonus-adjusted.
- **Buybacks (US):** last 4 quarters of repurchases, buyback yield (÷ market cap), 1-year share count change, shareholder yield (dividend + buyback yield). **India:** recent buyback offers from NSE (record date; price, type and premium only when the feed gives them); "limited data" when the fetch fails or fields are missing.
- **Checks:** missing price, yield over 25%, negative payout, or yield more than 10% apart from annual dividend ÷ price: the dividend values are hidden and the name is listed under a warning.
- **13.3 Next ex-dividend (`exdiv.py`, daily, own stamp):** US from the Nasdaq dividend calendar (free JSON, one call per weekday for the next 30 days), India from NSE corporate actions (subject = dividend; NSE refuses some networks, then "limited data" and Yahoo's date). The amount per share is shown only if it fits Yahoo's annual dividend rate (US: Nasdaq's indicated annual dividend within 20%, or the payment × 1, 2, 4 or 12 within 20%; India: between 5% and 150% of the annual rate); otherwise –⚠ with the reason under the table. An ex-date more than 3 days from Yahoo's is flagged ⚠. Names not in the calendar show Yahoo's date.

## 14. World markets tab (display only; `world.py`, `world_view.py`)

Global tab (same view under US and India, owner and guest), tables only. Daily cache (refetched when over 20 h old), IMF forecasts monthly.
- **Indexes (Yahoo):** SPY, QQQ, ^STOXX, ^GDAXI, ^OMXH25, ^NSEI, ^N225, ^HSI, ASHR (CSI 300 ETF; Yahoo's 000300.SS has no history), ^KS11, ^TWII, ^BVSP, VNM (Vietnam ETF), ^JKSE, EEM. Price returns over 1 and 3 months, 1 and 3 years (3 years total), local and in EUR via Yahoo EURxxx pairs; currency effect = EUR − local. P/E only for the ETFs (Yahoo trailing P/E). GDP: IMF DataMapper NGDP_RPCH, this year and next, refreshed monthly (STOXX 600 → euro area, EEM → emerging and developing economies). IMF refuses GitHub runners, so the fallback is the World Bank Global Economic Prospects forecast (refreshed daily until the IMF answers; India = fiscal year). Gaps are filled per country and the source is named on the page: Germany, Finland and Korea from the OECD Economic Outlook (GEP has no high-income countries), EEM from the World Bank emerging market and developing economies aggregate. Fill-ins pass the same checks: −15% to 20%, and within 2pp of the last IMF value when there is one. Taiwan from the DGBAS outlook press release (this year and next) and Hong Kong from the Government Economist's forecast page (this year; next year's is published only with the February budget, so '–' until then); official forecasts may be up to 4pp from the last IMF value (they are revised more often).
- **Bonds:** Bundesbank (Germany 2/10-yr daily), ECB IRS (Finland, France, Italy, Spain 10-yr monthly), US Treasury daily par yield CSV (US 2/10-yr), Bank of England IADB CSV (UK 10-yr nominal par yield IUDMNPY, daily), OECD SDMX (India 10-yr, monthly: FBIL's daily G-sec data has no public API, its site is a reCAPTCHA web app, and RBI's home page shows no yield; a host that times out is skipped for the rest of the run, 12 s limit; no FRED calls), Japan MoF (2/10-yr daily), Bank of England nominal spot curve (UK 2-yr, daily, from the 'latest yield curve data' zip; no second UK 2-yr source, so it must be within 1.5pp of the BoE 5-yr par yield IUDSNPY), ChinaBond MOF treasury curve page (China 2/10-yr daily; no second free source, so the 10y−2y slope must be between −1.5 and +3pp or both are held back). Finland, France, Italy, Spain and India 2-year: no free no-key source found (ECB data has only euro-area 2-year curves, no per-country series; Banque de France's API needs a key; Banco de España's free CSVs carry money-market rates only; FBIL/CCIL and RBI have no public API): '–'. Spread vs the Bund in bp (monthly rows vs the monthly Bund). Rough EUR return = 10-yr yield + 1-year currency move vs EUR.
- **Checks:** FX within 1.5% of the ECB reference rate (else EUR columns hidden); index 1-day move within 15%; yields between −1% and 30%; daily data at most 5 days old, monthly at most 75 days (after the month); 10-yr cross-checks within 0.15 pp (US Treasury vs Yahoo ^TNX; euro countries ECB vs OECD, same month; UK daily BoE vs the latest OECD monthly within 0.6 pp). Held-back values and missing GDP forecasts are retried after 2 hours instead of the 20-hour cache. A failed value is not published: the last good value is shown with * and a ⚠ warning, or '–'.

## 15. Global trending tab (display only; `trending.py`, `trending_view.py`)

Global tab (same view under US and India, owner and guest), daily cache (refetched when over 20 h old; universe lists weekly).
- **Universe:** European large caps as a STOXX 600 proxy (Wikipedia lists of DAX, CAC 40, FTSE 100, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, OMXC25, OBX, BEL 20, Euro Stoxx 50; no free STOXX 600 constituent list), OMX Helsinki 25 and Hang Seng (Wikipedia), Nikkei 225 (indexes.nikkei.co.jp). Yahoo prices, 1 year daily.
- **Score 0-100:** 40 × percentile rank of the 1-month return + 30 × rank of the volume surge (5-day vs 50-day average volume) + 30 × rank of closeness to the 52-week high. Top 50 shown, prices in local currency (London in pence) and €.
- **Checks:** at least 200 days of history, price above zero, 1-day move within 30%, 1-month move within 150%, last price at most 5 days old, volume present, Yahoo FX within 1.5% of the ECB reference rate. A failing name is not scored or published; its last good row is listed under "Held back" with * and ⚠ (or it is left out).
- **Guest page:** names whose ticker or company name matches an owner holding are removed and ranks renumbered; the guest leak check covers the tab.

## 16. Fundamentals tab and score (display only; `fundamentals.py`, `fundamentals_view.py`, `edgar_facts.py`)

Per market (US = S&P 500 + Nasdaq-100, India = Nifty 500), owner and guest (held names removed): its own Fundamentals tab (sortable, sector filter, minimum-score box) and a collapsed "Show / hide fundamentals" block under the US and India setups tables. Not used by the rules, the ranking or alerts.
- **Measures:** forward P/E, PEG, revenue and earnings growth (latest fiscal year vs the one before, and 3-year CAGR; earnings = net income, as Yahoo no longer gives annual EPS), operating margin, ROE, D/E, FCF yield, net cash (cash − total debt) and net cash ÷ market cap, market cap, beta; India also promoter/insider holding % (Yahoo's insider holding).
- **Sources:** Yahoo via yfinance (info + annual income statement). US cross-check against SEC EDGAR companyfacts (free; a User-Agent is required; `SEC_UA` env overrides it; the ticker → CIK map falls back to the last saved copy, then the committed `sec_cik_seed.json`, when www.sec.gov answers with a block page), like for like: the latest fiscal year (end within 10 days) of revenue (passes if Yahoo is within 3% of any revenue figure the company filed for that year) and net income (total or after preferred dividends, 3%); cash and debt rebuilt from the latest balance sheet in the filing under each definition (cash with or without short-term investments; long-term debt including the current portion, with or without short-term borrowings, operating and finance leases), within 10% or 1% of market cap. When Yahoo's revenue or net income matches no filed figure, growth is rebuilt from the filed annual series instead (shown with °). Cash and debt are never replaced (filers tag securities and debt under many concepts, per segment or finance arm, so a total rebuilt from tags can be partial): a Yahoo value matching no definition is held back, as is anything the filing cannot rebuild: last good value with *, or –⚠. Financials (banks, insurers, asset managers): net cash and D/E are n/m (deposits and float are not debt/cash in this sense) and a revenue mismatch is held back, not replaced, because revenue definitions differ. India: no free second source is reachable (NSE/BSE give no annual fundamentals as data), so only sanity bounds (out-of-range values are dropped).
- **Cadence:** each name weekly, or 2 days after its earnings date, in batches (at most 260 Yahoo names and 300 SEC downloads a run, never-fetched and post-earnings names first). A failed fetch keeps the last good data for up to 21 days. Own "updated" stamp.
- **Score 0-100, ranked within the market:** growth 35 (revenue and earnings YoY and 3y CAGR), valuation 25 (lower forward P/E and PEG; a loss ranks as most expensive), balance sheet 20 (net cash ÷ market cap, lower D/E), quality 10 (operating margin, ROE), sentiment 10 (analyst mean-target upside; estimate revisions have no free source). Each measure is a percentile within the market, a missing one counts as 0.5, groups are averaged, then weighted.
- **Scorecard 0-100 (absolute; display only, not used by the rules, the ranking, alerts or the backtest filter):** `scorecard.py` + `config/fundamentals_score.yaml` (bands, weights, flags, bounds; edit the YAML, not code). Each measure gets 0-5 from fixed bands (the owner's spec thresholds where given, marked `spec`; desk defaults marked `desk`); area score = mean band score ÷ 5 × weight; areas with no data are left out and the total rescaled to 100; red-flag penalties are then subtracted (floor 0). Weights: profitability 25, valuation 20, growth 15, financial health 10, business quality 10, management & governance 10, shareholder returns 5, sentiment 5. Verdicts: 80-100 Strong, 65-79 Good, 50-64 Watchlist, under 50 Avoid; two high-severity flags = Avoid whatever the score; over 25% of measures N/A = Incomplete, shown as 'Incomplete (grade)'; over half N/A = plain 'Incomplete' with no grade (two high-severity flags still show Avoid) (N/A is never scored as 0). Every measure shows value, band and score in a one-line reason ('why'). The percentile score above stays alongside.
  - **US measures (SEC companyfacts, ~10 years, tag fallback lists in `edgar_facts.CONCEPTS`):** 5y revenue CAGR; 5y EPS CAGR = net income per diluted share, the share ratio chained from year-on-year ratios within each 10-K (split-free; a loss five years ago = N/A, a loss now = 0/5); share of the last 5 years with revenue growth; ROIC 3y avg = EBIT × (1 − tax rate, clipped 0-35%, 21% if pre-tax income ≤ 0) ÷ (debt + equity − cash) at each fiscal year end (debt 0 only when no debt concept was filed in the year before); ROE 3y avg on average equity (equity ≤ 0 = N/A); operating margin minus the sector median (market median under 5 peers); FCF-positive years (capex must be filed); D/E (negative equity = 0/5); interest coverage (no meaningful debt = 5/5); net debt ÷ EBITDA (Yahoo debt and cash, used only when the SEC cash/debt check passed); current ratio; forward P/E and EV/EBITDA vs the sector median (a forward loss = 0/5); PEG; owner FCF yield = 3y avg (cash from operations − capex − stock comp) ÷ market cap; gross margin level and 5y st. dev.; share of the last 5 years with ROIC ≥ 12%; share of years with falling revenue (10y); restatements, auditor changes and late filings in 3y (data.sec.gov submissions: 8-K items 4.02 / 4.01, NT 10-K / NT 10-Q; 10-K/A counted as a low flag); 5y share dilution; ROIC trend (last 3y avg minus the 3y before); shareholder yield = (dividends + buybacks − stock issued) ÷ market cap; analyst target upside. Measures that depend on debt are held (N/A, 'held') when the SEC debt cross-check differs.
  - **India measures (Yahoo statements, ~4 years, sanity-bounded):** the same where Yahoo has the rows (growth over the years available, shown as e.g. '3y'); promoter holding and pledge (% of promoter shares pledged) from NSE's pledge filing (one request per name, weekly, at most 200 a run; held when the record disagrees with itself), Yahoo insider % when NSE has none.
  - **ROIC n/m (US and India):** a year whose invested capital (debt + equity − cash) is ≤ 0 or ≤ 5% of that year's revenue (`IC_FLOOR` in `scorecard.py`) has no meaningful ROIC: the year is n/m. ROIC 3y avg, ROIC persistence and ROIC trend are n/m when any year in their window is n/m. An n/m measure is not scored, is not counted as N/A for Incomplete, and its area is rescaled over the rest; the 'why' line says 'n/m'.
  - **US spec bands (02_US.md) override the shared ones for US names:** revenue CAGR, ROIC, net debt/EBITDA, shareholder yield, stock comp/revenue (scored in shareholder returns); Information Technology uses the spec's growth profile for revenue CAGR; D/E is N/A when equity ≤ 0.
  - **Red flags (penalty, severity):** US spec: restatement 15 high, stock comp > 15% of revenue 10 medium, negative equity with net debt/EBITDA > 3 10 medium; going concern 30 high, material weakness 20 high, SEC investigation 20 high, non-GAAP gap 10 medium, short interest 10 medium and insider selling 5 low are in the config but off (no reliable free source: full-text search also matches risk-factor text; no free adjusted-EPS, investigation, short-interest or Form 4 feed in the run budget). Core spec: cash conversion < 0.5 (US 0.7) 15 high, pledge > 25% 15 high, debt growing 10pp a year faster than profit 10 medium (not for financials, utilities or real estate, which fund assets with debt by design), receivables growing 10pp a year faster than revenue 10 medium. Desk: auditor change 10 medium, late filing 10 medium, 10-K/A 5 low, 5y dilution > 25% 10 medium. Net debt/EBITDA > 3 alone is a note without penalty (financial health already scores it).
  - **Financials:** debt, EV, gross-margin, FCF and ROIC measures n/m (not scored); ROA and equity ÷ assets instead (CAR, NPA and CASA have no free feed).
  - **Checks, not scored:** going-concern or material-weakness wording in the latest 10-K found by SEC full-text search (efts, a few requests a day) — it also matches risk-factor text, so it is shown for reading the filing, not penalised. **Left out:** insider buying/selling (one Form 4 request per filing, beyond the run budget); P/E vs own history and DCF margin of safety (no free price-history P/E series; DCF inputs are judgement calls).

### 16.4 Score as a swing filter (backtest, US only)

`backtest/fund_filter.py`: live rules + skip rule-D setups with score < X (X = 30, 40, 50, 60). Point in time from SEC filings (a figure is used only after its filing date, first-filed value per fiscal year), score rebuilt monthly within the point-in-time members; trailing P/E stands in for forward P/E and sentiment is neutral (no free point-in-time history). No free point-in-time fundamentals for India, so India is not tested. Adoption only if CAGR/DD does not drop in both the first 7 years and the last 3 years. **Result (10 Dec 2026): no threshold qualifies** (each lowers CAGR/DD in the first 7 years; 40 and 50 help only in the last 3), so the score stays display-only (results/backtest.md).

`backtest/fund_veto.py` (review doc fix 8, 13 Dec 2026): live rules + skip rule-D setups that the point-in-time scorecard rates Avoid or that carry a high-severity red flag (extras: TTM operating income < 0, TTM revenue down YoY). No verdict = no veto. Every variant fails the adoption gate (results/backtest.md); the live rules are unchanged.

## 17. Market-moving dates box (display only; `macro_dates.py`, `macro_view.py`, `config/macro_dates.yaml`)
- **What:** a short box on the main page (owner and guest; it holds no holdings) with the next 30 days of high-impact dates only: FOMC decisions and minutes, US CPI, US PCE (BEA personal income and outlays), US jobs report (BLS Employment Situation), ECB monetary policy decisions, euro area flash HICP, RBI MPC decisions, India CPI. Not used by the rules, the ranking, alerts or the backtest; no backtest.
- **Times:** shown in Helsinki time, converted from the publisher's official local time: FOMC statement 14:00 ET (day 2 of the meeting); BLS and BEA 08:30 ET (BEA times from its calendar file); ECB decision 14:15 CET (day 2); Eurostat flash HICP 11:00 CET; RBI decision 10:00 IST (last day of the MPC meeting); MoSPI CPI 16:00 IST. An event whose time has passed today drops off.
- **Sources (free, official, no keys):** federalreserve.gov FOMC calendar; BLS CPI and Employment Situation schedules; BEA calendar file and BEA release-dates file (two official BEA files, compared with each other); ECB Governing Council meeting calendar; ECB HICP release calendar for the flash dates (the same day as Eurostat's flash; Eurostat's own calendar is a script page); RBI MPC schedule press release. India CPI comes from the committed MoSPI advance release calendar (a PDF), using the date in the latest CPI press release when the calendar day is a holiday.
- **Cadence and cache:** the pages are re-read when `data/macro_dates.json` is 7 days old or more (the box shows "updated"). A page that fails keeps its last good copy. With no copy at all, the committed 2026-2027 schedule in `config/macro_dates.yaml` (copied from the official pages, date checked recorded there) is used and the box names those events.
- **Checks (do not publish wrong data):** each live date is compared with the committed schedule. A live date within 12 days of a different committed date, or a committed date missing from the live page's range, is shown with ⚠ and the reason. Every date is also sanity-checked: weekday, no duplicates, a gap to the neighbouring date of the same kind of at least 60% of the normal minimum (FOMC 35, monthly releases 20, ECB 35, RBI 50 days), and nothing in the past. A PCE date on which the two BEA files differ is shown with ⚠.
- **Rules, not calendars:** FOMC minutes are dated 3 weeks after each decision at 14:00 ET (Fed practice), and India CPI dates after March 2027 follow MoSPI's stated practice (12th, or the next working day). Both are labelled "(rule)".
- **Runner reach:** `probe_sources.py` (probe workflow) prints which pages answer from a GitHub runner.

## 18. Stock Funnel and Paper Trade (2) tabs (display only; `stock_funnel_view.py`, `stock_funnel_paper.py`, `results/stock_funnel.json`)

US only, owner and guest. Not used by the rules, the ranking or alerts. No orders.
- **List:** US stocks with $20M+ traded a day, a typical daily move of 2%+, above their 20-day average and not held still by a takeover offer. First places go to stocks 10%+ below their one-year high that turned up in about the last two weeks, ordered by how past winners looked before they rose. Weak accounts and falling sales are shown as risk and remove nothing.
- **Paper Trade (2)** (`stock_funnel_paper.py`): $10,000 of pretend money, $1,000 for each stock in `config/stock_funnel_picks.json` (NXPI, PWR and VST from 28 Dec 2026), the rest in cash. Bought at the next open and sold in six ways side by side, at most 21 trading days, 0.3% cost a side. If a day touches both the stop and the target, the stop counts.
- **Saved record:** buys and sales are written to `data/paper_trade_funnel.json`, kept on the `paper-trade-state` branch next to the two Paper Trade ledgers and separate from them, and never worked out again. Each run adds the trading days that finished since the last one; a day that is still trading is shown but not recorded. After a split or dividend, new prices are brought back to those of the buying day. A pick is known by ticker and date, so the same stock may be picked again later; a line listed twice counts once with a note, a stock still in a pot is not bought twice, and a pick added late is never bought at an old price. Days with a missing open, high, low or close are left out.
- **List data** (`stock_funnel_fetch.py`): a finished list made outside this repository after each US close, fetched on every run and kept in `data/`. A list that is missing, broken or older is not used; the last good one stays, then the committed `results/stock_funnel.json`. A note appears on the tab when the list is more than 5 days old.
- **Test (July 2025 to December 2026, the same months the rules were chosen on):** 21% of the first 30 reached +15% before falling 7%, 47% fell 7% first.
- **Guest page:** each line that names a holding is left out by itself, and places, pots, cash and counts are then worked out without it. The lines are tested with the site's own guest guard. A note replaces a tab only if its fixed text would trip that guard.
