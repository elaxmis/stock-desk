# stock-desk (private)

Free daily US stock screen from PLAN.md: traffic light, trend template, v3 pullback entries, factor score,
cycles, 5-year backtest, holdings stop/target checks, a mobile dashboard and push alerts.
General guidance only. It never places orders.

- `portfolio.yml`: holdings, watchlist, account and exit rules. Edit when positions change.
- `run_all.sh`: s1 prices (Parquet cache), s2 analysis + alerts.json, s_edgar SEC filings (best-effort), s3 dashboard.
- `functions/_middleware.js`: HTTP Basic Auth on every Pages deployment: laxmi (DASHBOARD_PASSWORD) full site, guest (GUEST_PASSWORD) only /guest/ without holdings.
- `gate.py`: decides if a scheduled trigger runs (NYSE trading day, slot window, DST).
- `.github/workflows/stock-desk.yml`: pre-market 15:30 and intraday ~19:30 Helsinki on US trading days, backups, manual run.

Secrets: `NTFY_TOPIC` (alerts, optional), later `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` for Pages.
Local run: `pip install -r requirements.txt && ./run_all.sh`, then open `dashboard/index.html`.
