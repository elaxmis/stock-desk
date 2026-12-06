# stock-desk

Free US swing-trading desk for one person: two runs per trading day, a phone dashboard, ntfy alerts and why cards.
General guidance only. It never places orders; nothing here trades.

- **The rules:** [RULES.md](RULES.md) (code: `rules.py`, settings: `portfolio.yml` > `swing_rules`).
- **Why these rules:** [results/backtest.md](results/backtest.md), a 10-year walk-forward test (re-run with
  `python backtest/bt_data.py && python backtest/backtest.py && python backtest/report.py`, then the live-rule variants
  `backtest/rank_repeat.py`, `news_proxy.py` and `trend_high.py`, each rewriting only its own section; downloads go to `bt_cache/`, not committed).
- `portfolio.yml`: EUR 10,000 swing account, holdings (swing or `long_term_200dma`), watchlist. Edit when positions change.
  The repo is public, so this file is public.
- `trades.yml`: closed trades, mistakes log, loss carry-forward (owner dashboard shows the 30%/34% tax set-aside).
- `run_all.sh`: `s1_universe.py` prices for S&P 500 + Nasdaq-100 + S&P 400 (Parquet cache), `s2_analyze.py` signals,
  sizing, holdings, alerts.json, `s_edgar.py` SEC filings (best-effort), `s3_dashboard.py` dashboard.
- Dashboard tabs: Swing (setups, sector heat map, top names per sector, holdings with stop/trail/next profit level),
  Long-term (NVDA's 200-day rule, owner only), Backtest, Market. Shows the last run and warns when a run is missed.
- `functions/_middleware.js`: HTTP Basic Auth on every Pages deployment: laxmi (DASHBOARD_PASSWORD) full site, guest
  (GUEST_PASSWORD) only /guest/, which never shows holdings, share counts, cost basis, P&L or sizes (`s3_dashboard.py` leak check).
- `gate.py` + `.github/workflows/stock-desk.yml`: pre-market ~15:30 and intraday ~19:30 Helsinki on NYSE trading days.
  Crons use odd minutes with backups and late catch-ups, because GitHub often starts scheduled runs late; the gate runs
  the slot still due today (New York date) and a cache marker stops duplicates. The 19:30 run marks signals PENDING
  until the real close.
- `tests/`: `python -m pytest -q tests` (also runs in the `tests` workflow on pull requests).

Secrets (never in the repo): `NTFY_TOPIC`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` (GitHub), `DASHBOARD_PASSWORD`, `GUEST_PASSWORD` (Pages).
Local run: `pip install -r requirements.txt && ./run_all.sh`, then open `dashboard/index.html`.
