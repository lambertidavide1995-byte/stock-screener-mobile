# Stock Screener USA & ADR — Cloud Automation & Mobile PWA

- **iPhone / Mobile PWA:** https://stock-screener-mobile.lamberti-davide1995.workers.dev
- **Full Desktop HTML Report:** https://stock-screener-mobile.lamberti-davide1995.workers.dev/report.html

## Structure
- `index.html`, `report.html`, `manifest.webmanifest`, `sw.js`, `assets/`, `data/mobile_bundle.json` — Public static assets deployed automatically by Cloudflare Workers.
- `.assetsignore` — Excludes backend code, configs, reports, and agent metadata from public Cloudflare serving.
- `engine/` — Self-contained Python 5-year rolling FIFO screener (`radar_engine.py`, `screener_engine.py`, `render_daily_report.py`, `cloud_pipeline.py`).
- `.agents/environment.json` & `AGENTS.md` — Automatic setup and workflow instructions for Antigravity Remote Agents / Cloud Automations.
- `persistence/daily_scores_history.json.gz` — Compact multi-day score persistence ledger (`ROCCIA` / `CONFERMATO` / streaks).
- `reports/daily/` — Daily Markdown and HTML briefs.
