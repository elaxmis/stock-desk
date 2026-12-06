# Low-cost US stock screen: plan for review

Status: running. **The rules in force are in RULES.md** (picked on 6 Dec 2026 by the walk-forward test in results/backtest.md); the sections below are the original plan and history. No orders will ever be placed. This is general guidance, not personalised advice. You place every trade yourself in IBKR.

Based on the 3 Dec 2026 discussion (GitHub tools, a master reviewer, free screen first) and the trading-desk rules v3, with the fixes we agreed.

## 1. Cost principle
- Free tools do all the heavy lifting: data, screening, factors and backtests.
- The AI step runs only on a short list of about 8 to 10 stocks.
- No paid APIs or API keys. The GitHub projects' logic gets copied into the code; their paid LLM calls are never made.
- Hard cap: at most 25 stocks go to the AI step, and the run stops if that's reached.

## 2. Universe
- The S&P 500, Nasdaq-100 and S&P 400 midcaps, about 1,000 to 1,500 tickers, from public lists.
- Two years of daily price data from yfinance, which is free and downloaded in throttled batches.
- The report states how many tickers were actually screened.

## 3. Stage A: free screen (all stocks)
| Signal | Source project | What it checks |
|---|---|---|
| Traffic light | Trading-desk rules v3 | RED if QQQ closes below its 50-day average. GREEN if QQQ and SPY are both above their 50-day averages and QQQ's 20-day average is above its 50-day. Otherwise YELLOW. |
| Trend template | Trading-desk rules v3 | Price above the 50, 150 and 200-day averages. 50 > 150 > 200. The 200-day average rising for the past month. Within 25% of the 52-week high and at least 30% above the 52-week low. 6-month return in the top 30% of the universe. |
| Pullback entry | Trading-desk rules v3 | Price within 1% of its 20-day average, a close back above it and above the prior close, and the 20-day above the 50-day. |
| Factor score | Qlib (Alpha158 style) and ML4T | Momentum over 1, 3, 6 and 12 months, volatility, volume trend, RSI, gaps to the moving averages and drawdown, combined into one rank. |
| Backtest | vectorbt (backtrader, Lean and NautilusTrader for reference only) | The v3 rule plus 2 or 3 variants over 2 to 5 years, against holding QQQ or SPY. Reports return, worst drop and win rate. |

Output: a shortlist of 15 to 25 stocks where at least 2 or 3 signals agree.

## 4. Stage B: fundamentals (shortlist only, free)
- From yfinance: P/E, forward P/E, revenue and earnings growth, margins, debt and free cash flow.
- Next earnings date. No new entry within 5 trading days of earnings.
- Analyst price targets.
- Rule-based investor checks copied from ai-hedge-fund:
  - Buffett and Munger: quality and moat.
  - Graham: value.
  - Lynch: growth at a fair price.
  - Burry: deep value and contrarian.
  - Wood: disruptive growth.
  - Valuation and sentiment.

## 5. Stage C: AI step (top 8 to 10 only)
- A debate in the TradingAgents style: a bull case, a bear case and a risk manager's verdict.
- Uses fresh news from web search, with real, checked article links.
- Market context:
  - Fed decision on 9 Dec
  - US CPI on 10 Dec
  - ANT lock-up expiry on 15 Dec
  - The Bitcoin selloff

## 6. Master reviewer and verdict
- Recommends a stock only when several tools agree, and flags any disagreement.
- Each tool's score is based on its past calls, not on how confident it sounds.
- The report contains:
  - The market regime, i.e. the traffic light.
  - A buy list of 0 to 5 stocks with entry, stop, target, size in EUR, bull and bear case, and which tools agreed. "No trade" is a valid answer.
  - A watchlist and an avoid list.
  - A view on your holdings: ANT, AMD, ARM and NVDA.
  - A comparison with simply buying VWCE monthly. Paying down the mortgage is the floor at a guaranteed 3.19%.

## 7. Risk rules (v3 with the fixes)
- Position and exposure limits:
  - GREEN: up to 5 positions.
  - YELLOW: up to 3 positions at half size.
  - RED: only STRONG setups, half size, up to 50% of the fund invested.
  - At most 2 positions per sector, and at most 70% of the account invested.
  - Risk about 1% of the account per trade, roughly €70 on a €7,000 account. The account size is an assumption, so please confirm it.
- Exit rules:
  - Target +15%. If the light is GREEN, an alternative is to sell half and trail the rest 10% below its high.
  - Stop at about -7% to -8%, or below the 20-day average.
  - Move the stop to break-even at +7% to +8%, earlier than the original +15%.
  - Time stop: exit if a position is up less than 5% after 30 trading days.
- Tax: set aside 30% of net realised gains for the year (34% above €30k). Losses carry forward for 5 years. Gains are worked out in EUR on each trade date.

## 8. Deliverable
- A report page with:
  - The verdict first.
  - Tables and a backtest chart against QQQ.
  - Inline news links.
  - Which GitHub project contributed what.
  - Caveats.
- The code goes in /workspace/stock-desk/ so it can be rerun.

## 9. Expected cost
- One run: €0 for data and tools, plus my usage for the AI step on about 10 stocks.
- A daily routine: free screening plus about 20 AI-reviewed stocks a day. I estimated $30 to $130 a month at Grok API prices if it ran through the API. A weekly run would cost much less.

## 10. Known gaps and caveats
- There's no IBKR connection, so your positions come from you.
- GitLab isn't signed in, so only public projects are read.
- Free Yahoo data can be throttled or patchy.
- Backtests flatter strategies: in the earlier backtest, v3 made +1.7% against +6.3% for holding QQQ. Its main benefit is smaller drops.
- Combining signals built on the same price data does not create a real edge.

## 11. Daily run, mobile dashboard and alerts (added 4 Dec)

### Daily run, with almost no tokens
- A Python script runs the free part every day:
  - Traffic light, trend template, pullback entries and factor score.
  - Earnings blocks, plus stop and target checks on your positions.
- Where it runs (pick one):
  - **GitHub Actions on a schedule (recommended).** Free and runs in the cloud. Weekdays at 23:30 Helsinki time, after the US close.
  - My computer through a daily routine. That uses usage allowance, so it's not preferred.
- **The free daily run uses zero AI tokens.** Code does the screening and the rule checks; no model is called.
- **The AI review runs only when it's triggered:**
  - The traffic light changes colour.
  - A new buy setup appears that passes every rule.
  - A holding hits its stop or target, or has earnings within 5 days.
  - A weekly Sunday summary.
- Each review is capped at 5 stocks and a monthly token budget. If nothing triggers, no AI runs.

### Dashboard (works on your phone)
- A static web page that the daily job rebuilds, hosted free on **GitHub Pages** or **Cloudflare Pages**. Ideally it's a private link, or password-protected through Cloudflare Access.
- What it shows:
  - Today's traffic light with QQQ and SPY charts.
  - Buy setups with entry, stop, target and size.
  - The watchlist and the avoid list.
  - Your holdings (ANT, AMD, ARM and NVDA) with their distance to stop and target.
  - Upcoming earnings, and the Fed and CPI calendar.
  - The backtest against QQQ, and the latest AI review notes with news links.
- It's built to fit a phone screen, and you can add it to your iPhone home screen like an app.

### Alerts for important signals
| Option | Cost | Notes |
|---|---|---|
| **ntfy.sh push to your iPhone** | Free | Recommended. A one-line call from the script, and the ntfy app gives you a loud alert. |
| Telegram bot message | Free | Reliable, also works on desktop. |
| Email (Gmail) | Free | Good for the daily summary, weaker as an alarm. |
| SMS (Twilio or similar) | Roughly a few cents per SMS to Finland, plus a monthly number fee (check current prices) | Keep it for critical alerts only. |
| Calendar or phone alarm | Free | Optional, for set times like 9 Dec Fed and 10 Dec CPI. |

- **Alert only on these events** (no daily noise):
  1. The traffic light changes to RED or GREEN.
  2. A holding closes below its stop, or hits its +15% target.
  3. A new A-grade buy setup appears where at least 3 tools agree.
  4. Earnings for a holding are within 5 trading days.
  5. A big market move: QQQ down 3% or more in a day, or VIX above 30.
- **Rules for the alerts:**
  - At most 3 alerts a day, merged into one message.
  - Quiet hours 23:00–07:00, except a stop being hit.
- Each alert gives one line of what happened, the suggested action and a dashboard link. The alert never places a trade. You decide in IBKR.

### Setup needed from you
- A GitHub account where I create a private repo, which you approve. Or I host it from my computer instead.
- The ntfy app on your iPhone, or a Telegram account. For SMS, a Twilio account.
- Your current positions, which you paste in or update in a small file, since there's no IBKR connection.

### Cost estimate
- Hosting, scheduling, data and push alerts: €0.
- AI reviews only when triggered: a few short reviews a week. I haven't measured this; I'll measure it over 2 weeks and report back.
- SMS: optional, and only costs anything for critical alerts.


## 12. Decisions from your answers (4 Dec)

### Account
- Size: **$20,000 (USD base)**. The dashboard also shows EUR and INR at the day's ECB rate.
- Risk per trade: about 1% of the account, roughly $200.
- Position size: about $2,800 to $4,000 per position.
- Exposure: at most 70% invested, about $14,000.
- Sizing follows the traffic light:
  - GREEN: up to 5 positions.
  - YELLOW: 3 positions at half size.
  - RED: only STRONG setups, half size, up to 50% of the fund invested.

### Universe
- The **S&P 500 plus the Nasdaq-100**, about 520 unique stocks after overlaps.
- Plus a **news-driven extra list** of up to 30 stocks a day. These are big movers or stocks in verified news, such as earnings surprises, upgrades and FDA or contract news. The free screen tests them on the same rules.
- Ideas taken from the GitHub projects: TradingAgents and ai-hedge-fund for news and sentiment scanning, and the Finnhub and FinGPT patterns for news-to-ticker matching. Only the free versions are used.

### Cycles over the full history
- yfinance `period="max"` downloads every stock's full daily history back to its listing date, free. QQQ goes back to 1999 and SPY to 1993. The 2 years in the earlier plan were the default, not a limit.
- Cycle analysis per stock and for the market, all free code:
  - **Market regimes since inception.** Bull and bear phases on SPY and QQQ: drawdowns of 20% or more, how long recoveries took, and the average length of each phase.
  - **Per-stock cycles.** The dominant cycle length found with spectral analysis (FFT, or a Hilbert transform as in the Ehlers indicators), plus the typical swing from peak to trough and trough to peak.
  - **Seasonality.** Average return by month and by weekday over the full history, plus the pre-earnings and post-earnings drift.
  - **Presidential and macro cycles.** The 4-year election cycle, and Fed hiking or cutting phases, using free FRED data.
  - **Where we are now.** For each stock, its current phase (early up, late up, topping, down, bottoming) and how many days into the phase it is, against its historical average.
- The full history is cached in a free file (Parquet) and only new days are added each run, so nothing is downloaded twice.
- **Caveat:** cycles are statistical tendencies, not guarantees. They feed the master reviewer only as one more vote.

### Two runs a day, so none get missed
| Run | Helsinki time | What it does |
|---|---|---|
| **Pre-market** | 15:30, an hour before the US open at 16:30 (a few weeks a year when the US and EU change clocks on different dates, the open is 15:30 and the job shifts automatically) | Futures and overnight news, gap check on holdings and the watchlist, today's earnings and economic data, setups to watch at the open. |
| **Intraday** | about 19:30, 3 hours into the session | Live prices with a 15-minute delay, breakouts or pullbacks hitting entry, stops and targets hit, unusual volume, the traffic light updated. |

- Optional: a short end-of-day summary after the US close.
- **How missed runs are prevented:**
  - The **GitHub Actions** schedule is the main runner, with a second copy of the job 15 minutes later that runs only if the first one failed.
  - A **heartbeat**: if no run has been logged by 30 minutes after the planned time, a push alert says "run missed" and a manual run button appears on the dashboard.
  - **Market calendar aware.** The job skips US holidays and handles half days and the daylight-saving shift, using the free `pandas_market_calendars` package.
  - Each run logs a timestamp, and the dashboard shows the last successful run time.
- **Tokens:** both daily runs use no AI tokens. AI runs only on the triggers in section 11, capped at 5 stocks per run.

### Verified news only
- **Allowed sources** (an allow-list):
  - Wire services: Reuters, AP, Bloomberg, Dow Jones/MarketWatch/WSJ, CNBC and the Financial Times.
  - Official sources: company press releases and investor-relations pages, and SEC EDGAR filings (8-K, 10-Q, 10-K, Form 4 insider trades).
  - Regulators and data: the Fed, BLS (CPI), BEA and the US Treasury.
  - Exchange notices from Nasdaq and the NYSE.
- **Verification rules:**
  1. A headline counts only if it comes from an allow-listed domain, or is confirmed by **2 independent** allowed sources.
  2. Price-moving claims, such as earnings, guidance and M&A, must match an **SEC filing or company press release** when one exists.
  3. Every news item shows its source link, publish time (Helsinki time) and a verified or unverified tag.
  4. **Blocked:** social media posts, Telegram or WhatsApp tips, anonymous blogs, paid promotion and "sponsored" articles. They're never used for signals.
  5. Links are checked to load before they're shown, and dead or paywalled-only links are noted.
- Free feeds: SEC EDGAR RSS, company investor-relations RSS, Yahoo Finance news (kept only when the original publisher is on the allow-list), and Nasdaq RSS.

### Updated cost
- Data, cycle analysis, both daily runs, hosting and push alerts: **€0**.
- AI reviews: only when triggered, at most 5 stocks per run. Measured over the first 2 weeks.

## Still needed from you
1. Hosting: your GitHub account with a private repo and GitHub Pages, or my computer.
2. Alert channel: ntfy push (free), Telegram (free) or SMS (paid).
3. Your current positions in IBKR, since there's no connection. Paste them once, then update when they change.

## 13. Calendar and free alarms (added 4 Dec)
- **Calendar (Google Calendar, free).** Fixed market events go in as all-day or timed events, each with a 30-minute pop-up reminder:
  - Fed decision on 9 Dec at 21:00 Helsinki time
  - US CPI on 10 Dec at 15:30
  - ANT lock-up expiry on 15 Dec
  - Earnings dates for holdings
- The daily job adds new earnings dates for holdings and watchlist stocks to a separate "Stock desk" calendar, so they don't clutter the main one.
- **Free alarms:**
  - ntfy alerts at max priority (5) ring loudly on the iPhone.
  - Calendar pop-ups act as backup alarms for scheduled events.
- Nothing in the calendar or the alarms places a trade.

## 14. Swing rules update (6 Dec)
- **Scope:** swing only, EUR 10,000 account (ECB FX). NVDA keeps its long-term 200-day rule on its own Long-term tab, outside every swing limit.
- **Bugs fixed (each with a test in tests/):** position limit and sector cap now count current holdings; 70% invested and 5% open-risk caps enforced;
  the 19:30 run marks new signals and exits PENDING until the real close and never updates the light or the 200-day state from an unfinished bar;
  the time stop, break-even and trail are checked on live holdings by replaying each holding from its purchase day; RED (since 6 Dec 2026) allows only STRONG
  setups at half size up to 50% of the fund invested; scheduled runs no longer get dropped when GitHub starts them late.
- **Universe:** S&P 500 + Nasdaq-100 + S&P 400, price > $10 and > $20M a day. Watchlist view: top 3 per sector, all 11 sectors. The dashboard
  counts candidates per rule per week.
- **Tested:** entries A (baseline strict), B (mild dip), C (medium dip), D (B or C), each dip with RSI(2)/RSI(14) filters; exits baseline, 1/3+1/3
  scale-out with ATR trail, half at +15% with ATR trail, ATR trail only; break-even +5/7/10/15%; time stop 30 and 20 days. 10 years, in-sample
  7 years, out-of-sample 3 years, 0.2% per order plus 0.1% FX, point-in-time S&P 500/400 members.
- **Result:** nothing passed every check in both periods. Entry D with the baseline exits was the most robust and is now the rule set; the ATR
  trail variants lost and stay switchable in portfolio.yml. Full table and caveats: results/backtest.md.
- **Still open:** ARM's purchase date (portfolio.yml) so its time stop and trail can be checked; the trading-desk skill should point to RULES.md.
