# The rules

These are the swing rules the code follows (`rules.py`, settings in `portfolio.yml` under `swing_rules`).
They were picked by the 10-year walk-forward test in [results/backtest.md](results/backtest.md). General guidance only:
the desk sends alerts and never places an order. You decide and trade in IBKR yourself.

**Honest status:** no tested combination passed every check in both test periods. The chosen one has positive expectancy
after costs in both periods and passes every check out-of-sample, but in-sample (Dec 2016 to Dec 2023) its worst drop was
about 20% and its return per unit of drawdown was below simply holding SPY. Treat it as a disciplined way to trade
dips, not as a proven edge.

## 1. Scope

- **Swing trades only.** Long-term holdings (`rule: long_term_200dma`, today NVDA) are never sized, capped or stopped by
  these rules. They live on the dashboard's Long-term tab with one rule: alert once when a *finished* daily close crosses
  below the 200-day average (an info alert when it is back above).
- Swing account: **EUR 10,000**. US prices are converted at the day's ECB reference rate.

## 2. Universe

- S&P 500 + Nasdaq-100 + S&P 400 midcaps (Wikipedia lists, refreshed each run).
- Liquid only: price above $10 and 20-day average dollar volume above $20M.

## 3. Market light (traffic light)

- **RED:** QQQ closes below its 50-day average.
- **GREEN:** QQQ and SPY above their 50-day averages and QQQ's 20-day above its 50-day.
- **YELLOW:** anything else.

## 4. Entry (rule D = B or C)

Trend filter (both B and C): price above the 200-day, 50-day above the 200-day, within 35% of the 52-week high, and the
6-month return in the top half of the universe.

- **B, mild dip:** the lowest of the last 3 closes is 3-8% below the 20-day closing high, a recent low touched within 2%
  of the 20-day or 50-day average, and today closes above the 50-day.
- **C, medium dip:** the lowest of the last 3 closes is 8-15% below the 20-day closing high, still above the 200-day.
- **Bounce day (both):** today closes higher than yesterday and in the upper half of today's range.
- **No entry** within 5 trading days of earnings.
- When several stocks qualify, the highest factor score goes first (momentum, low volatility, RSI near 60, distance to
  the averages, volume trend, drawdown). The factor score and the cycle phase only rank; they never create a trade.
- Signals are judged on the **finished close**. The ~19:30 Helsinki run sees an unfinished bar, so anything it finds is
  marked **PENDING close** and is confirmed (or dropped) by the next run after the US close. Act at the next open.

## 5. Size and limits

| Light | Max swing positions (holdings count) | Size |
|---|---|---|
| GREEN | 5 | full |
| YELLOW | 3 | half |
| RED | 2, dip-slot trades only (B or C entries) | half |

- Full size: risk 1% of the account (about EUR 100) between entry and initial stop, capped at EUR 2,000 per position.
- At most 2 positions per sector, counting what you already hold.
- At most 70% of the account invested (EUR 7,000) and at most 5% at risk across all open swing positions (EUR 500;
  risk = entry minus stop, zero once the stop is at or above entry). A cap may shrink a new position, but never below a
  quarter of its normal size; below that it is blocked.

## 6. Exits (the baseline exit style, which beat the ATR-trail variants in the test)

- Initial stop **7.5% below entry**.
- Stop moves to **break-even** once a close is 7% above entry.
- At **+15%**, sell half; trail the other half **10% below the highest close** since entry.
- **Time stop:** exit if the position is up less than 5% after 30 trading days (20 days tested worse).
- All exit checks use daily closes; the alert says to review the exit at the next open.

The adaptive ATR trail (k = 3/2.5/2 by light, 1.5 when stretched, near earnings or VIX > 30, initial stop 2x ATR capped
at -8%, 1/3 + 1/3 scale-outs, close below the 50-day) is fully coded and tested. It lost to these exits in the test, so it
is off. Switch with `swing_rules.exit_style` (`thirds`, `half15`, `trail`) in `portfolio.yml` if a later test favours it.

## 7. Records

- `trades.yml`: closed trades in EUR, the mistakes log, and loss carry-forward. The owner dashboard shows this year's
  realised result and the **tax set-aside: 30% of net realised gains, 34% on the part above EUR 30,000**.
- Each setup on the dashboard shows entry, stop, size in EUR, the bull and bear case, and which rules agree.

## 8. Runs and alerts

- Two runs per US trading day: about 15:30 and about 19:30 Helsinki, plus late catch-up triggers (see README).
- Alerts go to ntfy; quiet hours 23:00-07:00 Helsinki except critical ones. Nothing ever trades.
