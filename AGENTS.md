# Stock Screener USA & ADR (>= $10B) — Cloud Automation Guide

This repository hosts both the **Cloudflare Workers Mobile PWA** (`index.html`, `report.html`, `data/mobile_bundle.json`) and the **self-contained Stock Screener Cloud Engine** (`engine/`).

## Domain Boundary (Strict)
- Keep this screener strictly focused on **Price Structure, Multi-Horizon Volume Profile POC (5Y/3Y/1Y/6M/3M/1M), Relative Volume (RVOL), Relative Strength vs SPY/Sector, Multi-Day Score Persistence (5–10 sessions), Objective Trade Levels (`Stop T`, `Stop S`, `T1`, `T2`, `R:R`), and stock/sector catalysts**.
- **NEVER** add macro/hydraulic liquidity overlays (no TGA, RRP, WRESBAL, SOFR, VIX3M, FOMC liquidity regimes).

## Daily Cloud Workflow (3 Steps)
1. **Prepare & Compute**:
   ```bash
   python3 engine/cloud_pipeline.py prepare
   ```
   - Downloads the rolling 5-year SQLite cache (`data-cache` release asset, if available), restores `daily_scores` persistence history, runs `engine/radar_engine.py` (delta-only OHLCV sync + automatic >5Y FIFO tail prune + 5Y POCs + Trade Levels + 10-session persistence), and writes `engine_data/processed/brief_inputs.json`.
   - Read `engine_data/processed/brief_inputs.json`. If `"status": "ALREADY_EXISTS"` (e.g., US market holiday / weekend), **stop immediately** without creating duplicate reports or pushing.

2. **Catalyst Verification & Italian Daily Brief**:
   - Inspect `top12`, `persistent_top15`, `sector_etfs`, and the previous brief (`prev_brief_path` if present).
   - Run targeted web searches for the top 8–10 selected tickers (including top `ROCCIA` / `CONFERMATO` persistent tickers) to verify concrete catalysts (earnings, guidance, sector news, M&A, buyback, risks, volume quality).
   - Write `reports/daily/<latest_bar_date>_screener_brief.md` in Italian.
   - **Mandatory format rules**:
     - Start **directly** with `## 1. Riepilogo Universo & Breadth Tecnica` (zero title/banner/preamble above Section 1).
     - Section 2: include **both** the Top 12 table (with persistence badge and POC 5Y/3Y/1Y) **and** the dedicated table **Limiti a Ribasso della Rottura (`Stop T` / `Stop S`), Target (`T1` / `T2`) & `R:R`**.
     - Section 2B: dedicated **Persistenza & Resilienza del Segnale (5–10 Sedute)** highlighting consistent `ROCCIA` / `CONFERMATO` tickers vs isolated single-day spikes (`NUOVO PICCO`).
     - Operational cards: explicitly comment on upside targets (`T1`/`T2`), downside break limits (`Stop T`/`Stop S`), 5Y structural context, persistence streak, and verified catalysts.

3. **Render, Bundle & Publish to Cloudflare**:
   ```bash
   python3 engine/cloud_pipeline.py publish --md reports/daily/<latest_bar_date>_screener_brief.md
   ```
   - Updates `reports/daily/LATEST_SCREENER_BRIEF.md`, renders `reports/daily/<date>_screener_brief.html`, `LATEST_SCREENER_BRIEF.html`, and root `report.html`, rebuilds `data/mobile_bundle.json`, commits and pushes to `origin/main` (Cloudflare Workers auto-deploys in ~20s), and refreshes the `data-cache` 5Y SQLite release asset when GitHub API auth is configured.
