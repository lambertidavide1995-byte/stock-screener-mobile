#!/usr/bin/env python3
"""
Stock Screener — Dynamic U.S. Market + ADR (>= $10B Market Cap) Multi-POC & Volume Radar Engine.

Pure Price / Volume Profile / Relative Strength / Trend Structure engine:
  1. Refreshes SPY daily benchmark LIVE first so target_latest is ALWAYS the actual latest market day.
  2. Queries TradingView America Scanner (NYSE + NASDAQ + AMEX, stocks + ADRs, market_cap >= $10B).
  3. Incrementally updates local SQLite daily OHLCV cache (delta-only for already-cached tickers).
  4. Computes Multi-Horizon Volume Profile POCs (1Y -> 6M -> 3M -> 1M), POC Migration,
     Structural Trend, RVOL (3d median & 1d), Relative Strength vs SPY (1M & 3M),
     Score Breakdown (Location / Trend / Volume / RS / Bonus), and detailed diagnostic fields
     for the slide-over "Perché Guardarla Oggi" card.
  5. Zero macro/hydraulic liquidity overlays.
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import screener_engine as se  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PROC_DIR = ROOT / "engine_data" / "processed"
RADAR_DB = PROC_DIR / "us_universe_ohlcv.sqlite"
RADAR_JSON = PROC_DIR / "screener_radar.json"
MIN_MKTCAP_USD = 10_000_000_000.0

BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

TV_SECTOR_TO_GICS_ETF = {
    "Electronic Technology": ("Information Technology", "XLK"),
    "Technology Services": ("Information Technology", "XLK"),
    "Communications": ("Communication Services", "XLC"),
    "Finance": ("Financials", "XLF"),
    "Retail Trade": ("Consumer Discretionary", "XLY"),
    "Consumer Durables": ("Consumer Discretionary", "XLY"),
    "Consumer Services": ("Consumer Discretionary", "XLY"),
    "Producer Manufacturing": ("Industrials", "XLI"),
    "Industrial Services": ("Industrials", "XLI"),
    "Transportation": ("Industrials", "XLI"),
    "Commercial Services": ("Industrials", "XLI"),
    "Health Technology": ("Health Care", "XLV"),
    "Health Services": ("Health Care", "XLV"),
    "Consumer Non-Durables": ("Consumer Staples", "XLP"),
    "Distribution Services": ("Industrials", "XLI"),
    "Energy Minerals": ("Energy", "XLE"),
    "Utilities": ("Utilities", "XLU"),
    "Non-Energy Minerals": ("Materials", "XLB"),
    "Process Industries": ("Materials", "XLB"),
    "Miscellaneous": ("Real Estate / Altro", "XLRE"),
}

DUAL_CLASS_DROP = {
    "GOOG", "FOX", "NWS", "NWSA", "UA", "LBTYK", "LILAK", "DISCK",
    "BRK-A", "HEI-A", "BF-A", "MOG-B", "LEN-B", "CWEN-A", "Z",
}


def _init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    # Enable incremental auto-vacuum so 5Y tail deletions actually reclaim disk pages
    av = conn.execute("PRAGMA auto_vacuum;").fetchone()
    if av and av[0] != 2:
        try:
            conn.execute("PRAGMA auto_vacuum=INCREMENTAL;")
            conn.execute("VACUUM;")
        except Exception:
            pass
    conn.execute("""
        CREATE TABLE IF NOT EXISTS universe_meta (
            symbol TEXT PRIMARY KEY,
            name TEXT,
            exchange TEXT,
            asset_type TEXT,
            tv_sector TEXT,
            gics_sector TEXT,
            sector_etf TEXT,
            market_cap_b REAL,
            cap_tier TEXT,
            tv_close REAL,
            tv_change_pct REAL,
            tv_volume REAL,
            tv_avg_vol_30d REAL,
            tv_rvol REAL,
            first_seen TEXT,
            last_seen TEXT,
            is_active INTEGER DEFAULT 1,
            hist_5y_synced INTEGER DEFAULT 0
        )
    """)
    # Safe migration for existing DBs
    cols = {r[1] for r in conn.execute("PRAGMA table_info(universe_meta)").fetchall()}
    if "hist_5y_synced" not in cols:
        conn.execute("ALTER TABLE universe_meta ADD COLUMN hist_5y_synced INTEGER DEFAULT 0")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS daily_ohlcv (
            symbol TEXT NOT NULL,
            obs_date TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            volume REAL,
            PRIMARY KEY (symbol, obs_date)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ohlcv_sym ON daily_ohlcv(symbol);")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ohlcv_date ON daily_ohlcv(obs_date);")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS radar_runs (
            run_id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_at TEXT,
            universe_count INTEGER,
            entrants_json TEXT,
            exits_json TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS daily_scores (
            symbol TEXT NOT NULL,
            obs_date TEXT NOT NULL,
            score INTEGER,
            is_interesting INTEGER,
            mig TEXT,
            trend TEXT,
            zone TEXT,
            close REAL,
            rs1m REAL,
            rvol_eff REAL,
            PRIMARY KEY (symbol, obs_date)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_scores_date ON daily_scores(obs_date);")
    conn.commit()


def _cap_tier(mc_b: float) -> Tuple[str, str]:
    if mc_b >= 150.0:
        return "core", "Core ≥ $150B"
    if mc_b >= 50.0:
        return "large", "Large $50–150B"
    return "mid_bet", "Scommessa $10–50B"


def _normalize_symbol(raw: str) -> str:
    return raw.strip().upper().replace(".", "-")


def fetch_dynamic_us_universe_10b() -> Tuple[List[Dict[str, Any]], Optional[str]]:
    s = requests.Session()
    s.headers["User-Agent"] = BROWSER_UA
    payload = {
        "filter": [
            {"left": "market_cap_basic", "operation": "egreater", "right": MIN_MKTCAP_USD},
            {"left": "type", "operation": "in_range", "right": ["stock", "dr"]},
            {"left": "exchange", "operation": "in_range", "right": ["NYSE", "NASDAQ", "AMEX"]},
        ],
        "options": {"lang": "en"},
        "markets": ["america"],
        "symbols": {"query": {"types": []}, "tickers": []},
        "columns": [
            "name", "description", "type", "exchange", "sector", "market_cap_basic",
            "close", "change", "volume", "average_volume_30d_calc", "relative_volume_10d_calc",
            "subtype",
        ],
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "range": [0, 2500],
    }
    try:
        r = s.post("https://scanner.tradingview.com/america/scan", json=payload, timeout=18)
        if r.status_code != 200:
            return [], f"HTTP {r.status_code}"
        raw_rows = r.json().get("data") or []
    except Exception as e:
        return [], f"{type(e).__name__}: {e}"

    sp_map: Dict[str, Tuple[str, str]] = {}
    sp_path = ROOT / "config" / "sp500_universe.json"
    if sp_path.exists():
        try:
            spu = json.loads(sp_path.read_text(encoding="utf-8"))
            for c in spu.get("companies", []):
                sp_map[c["symbol"]] = (c["gics_sector"], c["sector_etf"])
        except Exception:
            pass

    parsed: List[Dict[str, Any]] = []
    seen = set()
    for row in raw_rows:
        d = row.get("d") or []
        if len(d) < 11:
            continue
        sym = _normalize_symbol(str(d[0] or ""))
        if not sym or sym in seen or sym in DUAL_CLASS_DROP:
            continue
        subtype = str(d[11] or "").strip().lower() if len(d) > 11 else ""
        if "/" in sym or len(sym) > 5 or (("-" in sym) and not sym.endswith(("-A", "-B"))) or "preferred" in subtype:
            continue
        desc = str(d[1] or sym).strip()
        if "preferred" in desc.lower() or "depositary shares" in desc.lower() or "series " in desc.lower():
            continue
        mc = float(d[5] or 0.0)
        if mc < MIN_MKTCAP_USD:
            continue
        seen.add(sym)

        atype = str(d[2] or "stock").strip().lower()
        exch = str(d[3] or "").strip().upper()
        tv_sec = str(d[4] or "").strip()

        if sym in sp_map:
            gics_sec, sec_etf = sp_map[sym]
        elif "reit" in subtype or "real estate" in desc.lower():
            gics_sec, sec_etf = "Real Estate", "XLRE"
        else:
            gics_sec, sec_etf = TV_SECTOR_TO_GICS_ETF.get(tv_sec, ("Azionario USA", "SPY"))

        mc_b = round(mc / 1e9, 2)
        tier_id, _ = _cap_tier(mc_b)

        parsed.append({
            "symbol": sym,
            "name": desc,
            "exchange": exch,
            "asset_type": "ADR" if atype == "dr" else "USA",
            "tv_sector": tv_sec,
            "gics_sector": gics_sec,
            "sector_etf": sec_etf,
            "market_cap_b": mc_b,
            "cap_tier": tier_id,
            "tv_close": float(d[6]) if d[6] is not None else None,
            "tv_change_pct": round(float(d[7]), 2) if d[7] is not None else 0.0,
            "tv_volume": float(d[8] or 0.0),
            "tv_avg_vol_30d": float(d[9] or 0.0),
            "tv_rvol": round(float(d[10]), 2) if d[10] is not None else None,
        })

    return parsed, None


def sync_universe_and_fetch_ohlcv(
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    max_workers: int = 6,
) -> Dict[str, Any]:
    """
    Step 1: Fetch fresh SPY & Core ETFs + dynamic >=$10B universe metadata in SQLite.
    Step 2: Incrementally download ONLY missing trading days (delta) from Yahoo Finance.
    Step 3: Compute Multi-POC (1Y -> 6M -> 3M -> 1M), Trend Structure, RVOL & RS vs SPY.
    Step 4: Save screener_radar.json & screener_core.json.
    """
    t0 = time.time()
    PROC_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(RADAR_DB)
    _init_db(conn)

    def _prog(step: int, total: int, msg: str) -> None:
        if progress_cb:
            try:
                progress_cb(step, total, msg)
            except Exception:
                pass

    _prog(1, 4, "Aggiornamento benchmark SPY e lista dinamica USA + ADR ≥ $10B...")
    # Always refresh SPY live first so target_latest reflects the real latest market close!
    spy_s = se.refresh_spy_daily_live()
    items, err = fetch_dynamic_us_universe_10b()
    if err or not items:
        conn.close()
        return {"ok": False, "error": f"Impossibile aggiornare lista dinamica ≥$10B: {err}"}

    today_iso = dt.date.today().isoformat()
    prev_active = {
        r[0] for r in conn.execute("SELECT symbol FROM universe_meta WHERE is_active = 1").fetchall()
    }
    new_active = {x["symbol"] for x in items}
    entrants = sorted(new_active - prev_active) if prev_active else []
    exits = sorted(prev_active - new_active) if prev_active else []

    conn.execute("UPDATE universe_meta SET is_active = 0")
    for it in items:
        conn.execute(
            """
            INSERT INTO universe_meta (
                symbol, name, exchange, asset_type, tv_sector, gics_sector, sector_etf,
                market_cap_b, cap_tier, tv_close, tv_change_pct, tv_volume, tv_avg_vol_30d, tv_rvol,
                first_seen, last_seen, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT(symbol) DO UPDATE SET
                name=excluded.name, exchange=excluded.exchange, asset_type=excluded.asset_type,
                tv_sector=excluded.tv_sector, gics_sector=excluded.gics_sector, sector_etf=excluded.sector_etf,
                market_cap_b=excluded.market_cap_b, cap_tier=excluded.cap_tier,
                tv_close=excluded.tv_close, tv_change_pct=excluded.tv_change_pct,
                tv_volume=excluded.tv_volume, tv_avg_vol_30d=excluded.tv_avg_vol_30d,
                tv_rvol=excluded.tv_rvol, last_seen=excluded.last_seen, is_active=1
            """,
            (
                it["symbol"], it["name"], it["exchange"], it["asset_type"],
                it["tv_sector"], it["gics_sector"], it["sector_etf"],
                it["market_cap_b"], it["cap_tier"], it["tv_close"], it["tv_change_pct"],
                it["tv_volume"], it["tv_avg_vol_30d"], it["tv_rvol"],
                today_iso, today_iso,
            ),
        )
    conn.execute(
        "INSERT INTO radar_runs (run_at, universe_count, entrants_json, exits_json) VALUES (?, ?, ?, ?)",
        (dt.datetime.now().strftime("%Y-%m-%d %H:%M"), len(items), json.dumps(entrants[:40]), json.dumps(exits[:40])),
    )
    conn.commit()

    target_latest = spy_s.index.max().strftime("%Y-%m-%d") if not spy_s.empty else today_iso

    cached_stats: Dict[str, Tuple[int, str]] = {}
    for sym, cnt, max_d in conn.execute(
        "SELECT symbol, COUNT(*), MAX(obs_date) FROM daily_ohlcv GROUP BY symbol"
    ).fetchall():
        cached_stats[sym] = (int(cnt), str(max_d or ""))

    synced_5y_map: Dict[str, int] = {
        sym: int(flag or 0)
        for sym, flag in conn.execute("SELECT symbol, hist_5y_synced FROM universe_meta").fetchall()
    }

    fetch_jobs: List[Tuple[str, str]] = []
    skipped_fresh = 0
    for it in items:
        sym = it["symbol"]
        cnt, max_d = cached_stats.get(sym, (0, ""))
        has_5y = synced_5y_map.get(sym, 0) == 1 or cnt >= 900
        if has_5y and cnt >= 40 and max_d >= target_latest:
            skipped_fresh += 1
        elif has_5y and cnt >= 40 and max_d:
            try:
                gap_days = (dt.date.fromisoformat(target_latest) - dt.date.fromisoformat(max_d)).days
            except ValueError:
                gap_days = 10
            rng = "5d" if gap_days <= 4 else ("1mo" if gap_days <= 25 else "3mo")
            fetch_jobs.append((sym, rng))
        else:
            fetch_jobs.append((sym, "5y"))

    total_jobs = len(fetch_jobs)
    n_5y_jobs = sum(1 for _, r in fetch_jobs if r == "5y")
    mode_lbl = f"inizializzazione 5Y ({n_5y_jobs} titoli)" if n_5y_jobs > 50 else "aggiornamento delta 5Y rolling"
    _prog(2, 4, f"Universo: {len(items)} titoli ≥$10B ({skipped_fresh} aggiornati al {target_latest}, {total_jobs} da scaricare · {mode_lbl})...")

    tl = threading.local()

    def _sess() -> requests.Session:
        if not hasattr(tl, "s"):
            s = requests.Session()
            s.headers["User-Agent"] = BROWSER_UA
            tl.s = s
        return tl.s

    def _fetch_worker(job: Tuple[str, str]) -> Tuple[str, List[Tuple[str, str, float, float, float, float, float]], bool]:
        sym, rng = job
        if cancel_event and cancel_event.is_set():
            return sym, [], False
        node = se.fetch_yahoo_ohlcv(sym, rng, "1d", _sess())
        df_bars = se.yahoo_node_to_df(node, is_intraday=False)
        if df_bars.empty:
            return sym, [], False
        out_rows = [
            (sym, str(r.date), float(r.open), float(r.high), float(r.low), float(r.close), float(r.volume))
            for r in df_bars.itertuples()
            if r.close > 0
        ]
        return sym, out_rows, len(out_rows) > 0

    fetched_ok = 0
    failed_syms: List[str] = []
    synced_5y_syms: List[str] = []
    batch_rows: List[Tuple[str, str, float, float, float, float, float]] = []

    if total_jobs > 0:
        job_rng_map = {s: r for s, r in fetch_jobs}
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = [pool.submit(_fetch_worker, j) for j in fetch_jobs]
            done_n = 0
            for fut in as_completed(futs):
                if cancel_event and cancel_event.is_set():
                    break
                sym, rws, ok = fut.result()
                done_n += 1
                if ok:
                    fetched_ok += 1
                    batch_rows.extend(rws)
                    if job_rng_map.get(sym) == "5y":
                        synced_5y_syms.append(sym)
                else:
                    failed_syms.append(sym)
                if len(batch_rows) >= 12000:
                    conn.executemany(
                        "INSERT OR REPLACE INTO daily_ohlcv (symbol, obs_date, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        batch_rows,
                    )
                    conn.commit()
                    batch_rows.clear()
                if done_n % 40 == 0 or done_n == total_jobs:
                    _prog(
                        2,
                        4,
                        f"Scarico OHLCV ({done_n}/{total_jobs} titoli · {fetched_ok} OK · {round(time.time() - t0, 1)}s)...",
                    )
        if batch_rows:
            conn.executemany(
                "INSERT OR REPLACE INTO daily_ohlcv (symbol, obs_date, open, high, low, close, volume) VALUES (?, ?, ?, ?, ?, ?, ?)",
                batch_rows,
            )
            conn.commit()
            batch_rows.clear()
        if synced_5y_syms:
            conn.executemany(
                "UPDATE universe_meta SET hist_5y_synced = 1 WHERE symbol = ?",
                [(s,) for s in synced_5y_syms],
            )
            conn.commit()

    # Exact rolling 5-year FIFO window: every new day drops the oldest day past 5Y
    try:
        ref_date = dt.date.fromisoformat(target_latest) if target_latest else dt.date.today()
    except ValueError:
        ref_date = dt.date.today()
    cutoff_5y = (ref_date - dt.timedelta(days=5 * 365 + 7)).isoformat()
    conn.execute("DELETE FROM daily_ohlcv WHERE obs_date < ?", (cutoff_5y,))
    cutoff_scores = (ref_date - dt.timedelta(days=120)).isoformat()
    conn.execute("DELETE FROM daily_scores WHERE obs_date < ?", (cutoff_scores,))
    conn.commit()
    try:
        conn.execute("PRAGMA incremental_vacuum(2500);")
    except Exception:
        pass
    conn.close()

    if cancel_event and cancel_event.is_set():
        return {"ok": False, "cancelled": True, "elapsed_s": round(time.time() - t0, 1)}

    _prog(3, 4, f"Calcolo Multi-POC (5Y → 3Y → 1Y → 6M → 3M → 1M), Persistenza, Trend, Volumi & RS su {len(items)} titoli + ETF Core...")
    se.refresh_core_etfs()
    model_res = build_radar_snapshot(entrants=entrants, exits=exits)
    se.build_core_snapshot()
    _prog(4, 4, f"Screener aggiornato: {model_res['summary']['interesting_count']} titoli interessanti su {model_res['summary']['analyzed_count']} analizzati.")
    return {
        "ok": True,
        "elapsed_s": round(time.time() - t0, 1),
        "universe_count": len(items),
        "skipped_fresh": skipped_fresh,
        "fetched_ok": fetched_ok,
        "failed_count": len(failed_syms),
        "entrants": entrants,
        "entrants_count": len(entrants),
        "exits": exits,
        "exits_count": len(exits),
        "summary": model_res["summary"],
    }


# =============================================================================
# VECTORIZED FAST VOLUME PROFILE + MULTI-HORIZON POC MIGRATION ENGINE
# =============================================================================
def _fast_vp(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, vols: np.ndarray, num_bins: int = 36) -> Tuple[float, float, float]:
    n = len(closes)
    if n < 3:
        c = float(closes[-1]) if n else 0.0
        return c, c, c
    p_min = float(lows.min())
    p_max = float(highs.max())
    if p_max <= p_min or p_min <= 0:
        c = float(closes[-1])
        return c, c, c

    step = (p_max - p_min) / num_bins
    edges = np.linspace(p_min, p_max, num_bins + 1)
    mids = 0.5 * (edges[:-1] + edges[1:])
    bins = np.zeros(num_bins, dtype=np.float64)

    for i in range(n):
        v = vols[i]
        if v <= 0.0:
            continue
        l_i = lows[i]
        h_i = highs[i]
        b0 = max(0, min(num_bins - 1, int((l_i - p_min) / step)))
        b1 = max(0, min(num_bins - 1, int((h_i - p_min) / step)))
        if b0 == b1:
            bins[b0] += v
        else:
            tp = (h_i + l_i + 2.0 * closes[i]) * 0.25
            span = max(h_i - l_i, step)
            sub_m = mids[b0 : b1 + 1]
            w = np.maximum(0.15, 1.0 - np.abs(sub_m - tp) / span)
            bins[b0 : b1 + 1] += v * (w / w.sum())

    tot = float(bins.sum())
    if tot <= 0.0:
        c = float(closes[-1])
        return c, c, c

    poc_i = int(np.argmax(bins))
    target = 0.70 * tot
    cum = float(bins[poc_i])
    lo_i = poc_i
    hi_i = poc_i
    while cum < target and (lo_i > 0 or hi_i < num_bins - 1):
        up_v = bins[hi_i + 1] if hi_i + 1 < num_bins else -1.0
        dn_v = bins[lo_i - 1] if lo_i - 1 >= 0 else -1.0
        if up_v >= dn_v and hi_i + 1 < num_bins:
            hi_i += 1
            cum += float(bins[hi_i])
        elif lo_i - 1 >= 0:
            lo_i -= 1
            cum += float(bins[lo_i])
        else:
            break
    return round(float(mids[poc_i]), 2), round(float(edges[hi_i + 1]), 2), round(float(edges[lo_i]), 2)


def compute_trade_levels(
    spot: float,
    atr: float,
    highs: np.ndarray,
    lows: np.ndarray,
    ema9: float,
    ema21: float,
    ema50: float,
    ema200: float,
    poc_1m: float,
    vah_1m: float,
    val_1m: float,
    poc_3m: float,
    vah_3m: float,
    val_3m: float,
    poc_6m: float,
    poc_1y: float,
    vah_1y: float,
    val_1y: float,
    avwap_q: float,
    virgin_3m_poc: Optional[float],
    zone_code: str,
    poc_3y: Optional[float] = None,
    vah_3y: Optional[float] = None,
    val_3y: Optional[float] = None,
    poc_5y: Optional[float] = None,
    vah_5y: Optional[float] = None,
    val_5y: Optional[float] = None,
) -> Dict[str, Any]:
    """Objective structural downside break limits (tactical & structural) and upside targets (T1/T2 + R:R) using up to 5Y structure."""
    atr_s = max(float(atr), spot * 0.006, 0.01)
    h52 = round(float(np.max(highs[-252:])), 2) if len(highs) else spot
    l52 = round(float(np.min(lows[-252:])), 2) if len(lows) else spot
    h5y = round(float(np.max(highs[-1260:])), 2) if len(highs) else h52
    l5y = round(float(np.min(lows[-1260:])), 2) if len(lows) else l52

    # 1) Tactical downside break limit (immediate thesis break)
    if zone_code == "VAH_BREAK":
        tact_cands = [
            ("VAH 1M", vah_1m),
            ("EMA9", ema9),
            ("POC 1M", poc_1m),
            ("EMA21", ema21),
            ("AVWAP Q", avwap_q),
            ("VAL 1M", val_1m),
        ]
    else:
        tact_cands = [
            ("VAL 1M", val_1m),
            ("EMA21", ema21),
            ("POC 1M", poc_1m),
            ("AVWAP Q", avwap_q),
            ("POC 3M", poc_3m),
            ("EMA50", ema50),
        ]

    valid_tact = [
        (lbl, float(px))
        for lbl, px in tact_cands
        if px and px > 0 and (spot - 2.35 * atr_s) <= px <= (spot - 0.30 * atr_s)
    ]
    if valid_tact:
        t_lbl, t_ref = max(valid_tact, key=lambda x: x[1])
        stop_t = round(max(0.01, min(t_ref - 0.25 * atr_s, spot - 0.65 * atr_s)), 2)
        stop_t_lbl = f"Sotto {t_lbl}"
    else:
        below = [(lbl, float(px)) for lbl, px in tact_cands if px and 0 < px < spot - 0.35 * atr_s]
        if below:
            t_lbl, t_ref = max(below, key=lambda x: x[1])
            raw_st = t_ref - 0.25 * atr_s
            if spot - raw_st <= 2.75 * atr_s:
                stop_t = round(max(0.01, raw_st), 2)
                stop_t_lbl = f"Sotto {t_lbl}"
            else:
                stop_t = round(max(0.01, spot - 1.6 * atr_s), 2)
                stop_t_lbl = "Buffer −1.6 ATR"
        else:
            stop_t = round(max(0.01, spot - 1.6 * atr_s), 2)
            stop_t_lbl = "Buffer −1.6 ATR"

    # 2) Structural downside break limit (broader trend invalidation, incl. 3Y/5Y anchors)
    struct_cands = [
        ("VAL 1M", val_1m),
        ("POC 3M", poc_3m),
        ("VAL 3M", val_3m),
        ("EMA50", ema50),
        ("EMA200", ema200),
        ("POC 1Y", poc_1y),
        ("VAL 1Y", val_1y),
        ("POC 3Y", poc_3y),
        ("VAL 3Y", val_3y),
        ("POC 5Y", poc_5y),
        ("VAL 5Y", val_5y),
    ]
    valid_struct = [
        (lbl, float(px))
        for lbl, px in struct_cands
        if px and float(px) > 0 and (spot - 6.5 * atr_s) <= float(px) <= (stop_t - 0.35 * atr_s)
    ]
    if valid_struct:
        s_lbl, s_ref = max(valid_struct, key=lambda x: x[1])
        stop_s = round(max(0.01, s_ref - 0.25 * atr_s), 2)
        stop_s_lbl = f"Sotto {s_lbl}"
    else:
        stop_s = round(max(0.01, min(stop_t - 1.4 * atr_s, max(l52 * 0.99, stop_t - 2.2 * atr_s))), 2)
        stop_s_lbl = "Breakdown −1.8 ATR"
    if stop_s >= stop_t:
        stop_s = round(max(0.01, stop_t - 1.2 * atr_s), 2)

    # 3) Upside targets (T1 structural/near, T2 extension/multi-year resistance)
    res_raw = [
        ("Virgin POC 3M", virgin_3m_poc),
        ("VAH 1M", vah_1m),
        ("VAH 3M", vah_3m),
        ("POC 6M", poc_6m),
        ("POC 1Y", poc_1y),
        ("EMA200", ema200),
        ("VAH 1Y", vah_1y),
        ("POC 3Y", poc_3y),
        ("VAH 3Y", vah_3y),
        ("POC 5Y", poc_5y),
        ("VAH 5Y", vah_5y),
        ("Max 52w", h52),
        ("Max 5Y", h5y),
    ]
    res_cands = sorted(
        [(lbl, round(float(px), 2)) for lbl, px in res_raw if px and float(px) >= spot + 0.85 * atr_s],
        key=lambda x: x[1],
    )
    dedup_res: List[Tuple[str, float]] = []
    for lbl, px in res_cands:
        if not dedup_res or (px - dedup_res[-1][1]) >= 0.45 * atr_s:
            dedup_res.append((lbl, px))

    t1_cands = [c for c in dedup_res if c[1] <= spot + 3.4 * atr_s]
    if t1_cands:
        t1_lbl, t1 = t1_cands[0]
    else:
        t1 = round(spot + 2.0 * atr_s, 2)
        t1_lbl = "Est. +2.0 ATR (Blue Sky 5Y)" if spot >= h5y * 0.985 else "Est. +2.0 ATR"

    t2_cands = [c for c in dedup_res if (t1 + 1.0 * atr_s) <= c[1] <= (spot + 7.2 * atr_s)]
    if t2_cands:
        t2_lbl, t2 = t2_cands[0]
    else:
        va_ext = vah_1m + max(vah_1m - val_1m, 2.0 * atr_s)
        t2 = round(max(t1 + 1.5 * atr_s, min(va_ext, spot + 4.5 * atr_s), spot + 3.6 * atr_s), 2)
        t2_lbl = "Est. VA / +3.8 ATR"

    risk = max(spot - stop_t, 0.01)
    return {
        "h52": h52,
        "l52": l52,
        "h5y": h5y,
        "l5y": l5y,
        "vah3m": round(float(vah_3m), 2),
        "val3m": round(float(val_3m), 2),
        "vah1y": round(float(vah_1y), 2),
        "val1y": round(float(val_1y), 2),
        "p3y": round(float(poc_3y), 2) if poc_3y else None,
        "vah3y": round(float(vah_3y), 2) if vah_3y else None,
        "val3y": round(float(val_3y), 2) if val_3y else None,
        "p5y": round(float(poc_5y), 2) if poc_5y else None,
        "vah5y": round(float(vah_5y), 2) if vah_5y else None,
        "val5y": round(float(val_5y), 2) if val_5y else None,
        "st": stop_t,
        "st_pct": round(((stop_t / spot) - 1.0) * 100.0, 1),
        "st_lbl": stop_t_lbl,
        "ss": stop_s,
        "ss_pct": round(((stop_s / spot) - 1.0) * 100.0, 1),
        "ss_lbl": stop_s_lbl,
        "t1": t1,
        "t1_pct": round(((t1 / spot) - 1.0) * 100.0, 1),
        "t1_lbl": t1_lbl,
        "t2": t2,
        "t2_pct": round(((t2 / spot) - 1.0) * 100.0, 1),
        "t2_lbl": t2_lbl,
        "rr1": round((t1 - spot) / risk, 2),
        "rr2": round((t2 - spot) / risk, 2),
    }


def classify_poc_migration(
    p1y: float, p6m: float, p3m: float, p1m: float, spot: float, atr: float
) -> Dict[str, Any]:
    atr_safe = max(atr, spot * 0.006, 0.01)
    pocs = [p for p in (p1y, p6m, p3m, p1m) if p and p > 0]
    p_lo, p_hi = min(pocs), max(pocs)
    spread_atr = round((p_hi - p_lo) / atr_safe, 2)
    spread_pct = round(((p_hi - p_lo) / spot) * 100.0, 2) if spot > 0 else 0.0

    shift_1y_to_1m_atr = round((p1m - p1y) / atr_safe, 2)
    shift_3m_to_1m_atr = round((p1m - p3m) / atr_safe, 2)
    shift_1y_to_3m_atr = round((p3m - p1y) / atr_safe, 2)

    if spread_atr <= 1.65 or spread_pct <= 4.5:
        mig_id = "COMPRESSION"
        mig_label = "Compressione Multi-POC ≈"
        mig_short = "≈ Base"
        mig_note = f"POC 1Y/6M/3M/1M compressi in {spread_pct:.1f}% ({spread_atr:.1f} ATR): equilibrio stretto pronto a sbloccarsi."
    elif p1m >= p3m - 0.15 * atr_safe and p3m >= p1y - 0.35 * atr_safe and shift_1y_to_1m_atr >= 0.8:
        mig_id = "UP_MIGRATION"
        mig_label = "Migrazione Rialzista ↑"
        mig_short = "↑ Valore"
        mig_note = f"Baricentro volumi in salita progressiva (1Y ${p1y:.1f} → 3M ${p3m:.1f} → 1M ${p1m:.1f}, +{shift_1y_to_1m_atr:.1f} ATR)."
    elif shift_1y_to_3m_atr <= -0.6 and shift_3m_to_1m_atr >= 0.35 and spot >= p1m - 0.4 * atr_safe:
        mig_id = "REVERSAL_UP"
        mig_label = "Inversione POC ↺"
        mig_short = "↺ Risalita"
        mig_note = f"Dopo calo su 1Y→3M (${p1y:.1f} → ${p3m:.1f}), il POC 1M risale a ${p1m:.1f} (+{shift_3m_to_1m_atr:.1f} ATR)."
    elif p1m <= p3m + 0.15 * atr_safe and p3m <= p1y + 0.25 * atr_safe and shift_1y_to_1m_atr <= -0.8:
        mig_id = "DOWN_MIGRATION"
        mig_label = "Distribuzione ↓"
        mig_short = "↓ Calo"
        mig_note = f"POC in discesa graduale (1Y ${p1y:.1f} → 3M ${p3m:.1f} → 1M ${p1m:.1f}): vecchi nodi diventano resistenze."
    else:
        mig_id = "MIXED"
        mig_label = "Rotazione Mista ↔"
        mig_short = "↔ Mista"
        mig_note = f"POC oscillanti tra ${p_lo:.1f} e ${p_hi:.1f} (1Y ${p1y:.1f} · 3M ${p3m:.1f} · 1M ${p1m:.1f})."

    return {
        "id": mig_id,
        "label_it": mig_label,
        "short_it": mig_short,
        "note_it": mig_note,
        "spread_atr": spread_atr,
        "spread_pct": spread_pct,
        "shift_1y_1m_atr": shift_1y_to_1m_atr,
        "shift_3m_1m_atr": shift_3m_to_1m_atr,
    }


def build_radar_snapshot(
    entrants: Optional[List[str]] = None,
    exits: Optional[List[str]] = None,
) -> Dict[str, Any]:
    t0 = time.time()
    conn = sqlite3.connect(RADAR_DB)
    _init_db(conn)

    meta_rows = conn.execute("""
        SELECT symbol, name, exchange, asset_type, gics_sector, sector_etf, market_cap_b, cap_tier, tv_rvol
        FROM universe_meta
        WHERE is_active = 1
        ORDER BY market_cap_b DESC
    """).fetchall()

    if entrants is None or exits is None:
        last_run = conn.execute(
            "SELECT entrants_json, exits_json FROM radar_runs ORDER BY run_id DESC LIMIT 1"
        ).fetchone()
        if last_run:
            entrants = json.loads(last_run[0] or "[]")
            exits = json.loads(last_run[1] or "[]")
        else:
            entrants, exits = [], []

    active_syms = {r[0] for r in meta_rows}
    ohlcv_by_sym: Dict[str, List[Tuple[str, float, float, float, float, float]]] = {}
    for sym, obs_d, o, h, l, c, v in conn.execute(
        "SELECT symbol, obs_date, open, high, low, close, volume FROM daily_ohlcv ORDER BY symbol, obs_date"
    ):
        if sym in active_syms:
            ohlcv_by_sym.setdefault(sym, []).append((obs_d, o, h, l, c, v))
    conn.close()

    spy_s = se.load_benchmark_daily_close("SPY")
    spy_ret_10 = round(float(((spy_s.iloc[-1] / spy_s.iloc[-11]) - 1.0) * 100.0), 2) if len(spy_s) > 11 else 0.0
    spy_ret_21 = round(float(((spy_s.iloc[-1] / spy_s.iloc[-22]) - 1.0) * 100.0), 2) if len(spy_s) > 22 else 0.0
    spy_ret_63 = round(float(((spy_s.iloc[-1] / spy_s.iloc[-64]) - 1.0) * 100.0), 2) if len(spy_s) > 64 else 0.0

    # Pre-load GICS Sector ETF returns so every stock carries live Sector RS & context!
    sec_ret_map: Dict[str, Dict[str, float]] = {}
    for etf_sym in se.GICS_1D + ["SPY"]:
        ss = se.load_benchmark_daily_close(etf_sym)
        if not ss.empty:
            r10 = round(float(((ss.iloc[-1] / ss.iloc[-11]) - 1.0) * 100.0), 2) if len(ss) > 11 else 0.0
            r21 = round(float(((ss.iloc[-1] / ss.iloc[-22]) - 1.0) * 100.0), 2) if len(ss) > 22 else 0.0
            r63 = round(float(((ss.iloc[-1] / ss.iloc[-64]) - 1.0) * 100.0), 2) if len(ss) > 64 else 0.0
            sec_ret_map[etf_sym] = {
                "r2w": r10,
                "r1m": r21,
                "r3m": r63,
                "rs1m": round(r21 - spy_ret_21, 1),
                "rs3m": round(r63 - spy_ret_63, 1),
            }

    today_d = dt.date.today()
    q_start, _, _ = se.get_quarter_bounds(today_d)

    all_rows: List[Dict[str, Any]] = []
    latest_bar_date = ""

    for sym, name, exch, atype, gics_sec, sec_etf, mc_b, cap_tier, tv_rvol in meta_rows:
        bars = ohlcv_by_sym.get(sym)
        if not bars or len(bars) < 40:
            continue
        n = len(bars)
        dates = [b[0] for b in bars]
        if dates[-1] > latest_bar_date:
            latest_bar_date = dates[-1]

        highs = np.array([b[2] for b in bars], dtype=np.float64)
        lows = np.array([b[3] for b in bars], dtype=np.float64)
        closes = np.array([b[4] for b in bars], dtype=np.float64)
        vols = np.array([b[5] for b in bars], dtype=np.float64)

        spot = round(float(closes[-1]), 2)
        prev_c = float(closes[-2]) if n >= 2 else spot
        chg_1d = round(((spot / prev_c) - 1.0) * 100.0, 2)
        ret_5d = round(((spot / float(closes[-6])) - 1.0) * 100.0, 2) if n > 6 else 0.0
        ret_10d = round(((spot / float(closes[-11])) - 1.0) * 100.0, 2) if n > 11 else 0.0
        ret_21d = round(((spot / float(closes[-22])) - 1.0) * 100.0, 2) if n > 22 else 0.0
        ret_63d = round(((spot / float(closes[-64])) - 1.0) * 100.0, 2) if n > 64 else 0.0
        rs_2w = round(ret_10d - spy_ret_10, 1)
        rs_1m = round(ret_21d - spy_ret_21, 1)
        rs_3m = round(ret_63d - spy_ret_63, 1)
        sec_bm = sec_ret_map.get(sec_etf, sec_ret_map.get("SPY", {"r2w": 0.0, "r1m": 0.0}))
        rs_sec_1m = round(ret_21d - sec_bm["r1m"], 1)

        tr = np.maximum(
            highs[1:] - lows[1:],
            np.maximum(np.abs(highs[1:] - closes[:-1]), np.abs(lows[1:] - closes[:-1])),
        )
        atr = float(np.mean(tr[-14:])) if len(tr) >= 14 else max(spot * 0.02, 0.05)
        atr = max(atr, spot * 0.004, 0.01)
        atr_pct = round((atr / spot) * 100.0, 2)

        cs = pd.Series(closes)
        ema9_s = cs.ewm(span=9, adjust=False).mean()
        ema21_s = cs.ewm(span=21, adjust=False).mean()
        ema50_s = cs.ewm(span=50, adjust=False).mean()
        ema200_s = cs.ewm(span=min(200, n), adjust=False).mean()
        ema9 = round(float(ema9_s.iloc[-1]), 2)
        ema21 = round(float(ema21_s.iloc[-1]), 2)
        ema50 = round(float(ema50_s.iloc[-1]), 2)
        ema200 = round(float(ema200_s.iloc[-1]), 2)
        ema200_prev = float(ema200_s.iloc[-21]) if n > 22 else float(ema200_s.iloc[0])
        ema200_rising = bool(ema200 >= ema200_prev * 0.996)

        swing_sig = se.classify_swing_ema_signal(spot, ema9_s, ema21_s, atr)

        rsi_1d = se.compute_rsi(cs, 14)

        dollar_vol_m = round((spot * float(np.mean(vols[-10:]))) / 1e6, 1)
        if dollar_vol_m < 15.0 or "preferred" in name.lower() or "depositary shares" in name.lower() or "series " in name.lower():
            continue

        base_vol = float(np.median(vols[-25:-3])) if n >= 26 else float(np.mean(vols[:-1]))
        if base_vol <= 0:
            base_vol = float(np.mean(vols)) or 1.0
        vol_3d_med = float(np.median(vols[-3:]))
        rvol_1d = round(float(vols[-1] / base_vol), 2)
        rvol_3d = round(float(vol_3d_med / base_vol), 2)
        dvm_3d = round((spot * vol_3d_med) / 1e6, 1)
        dvm_20d = round((spot * base_vol) / 1e6, 1)
        if tv_rvol and tv_rvol > 0 and tv_rvol < 25:
            rvol_1d = round(float(tv_rvol), 2)

        poc_1y, vah_1y, val_1y = _fast_vp(highs[-252:], lows[-252:], closes[-252:], vols[-252:], 40)
        poc_6m, _, _ = _fast_vp(highs[-126:], lows[-126:], closes[-126:], vols[-126:], 36)
        poc_3m, vah_3m, val_3m = _fast_vp(highs[-63:], lows[-63:], closes[-63:], vols[-63:], 36)
        poc_1m, vah_1m, val_1m = _fast_vp(highs[-21:], lows[-21:], closes[-21:], vols[-21:], 28)

        poc_3y = vah_3y = val_3y = None
        if n >= 300:
            poc_3y, vah_3y, val_3y = _fast_vp(highs[-756:], lows[-756:], closes[-756:], vols[-756:], 48)
        poc_5y = vah_5y = val_5y = None
        if n >= 450:
            poc_5y, vah_5y, val_5y = _fast_vp(highs[-1260:], lows[-1260:], closes[-1260:], vols[-1260:], 56)
        hist_years = round(n / 252.0, 1)

        virgin_3m_poc = None
        if n >= 126:
            p_prev3m, _, _ = _fast_vp(highs[-126:-63], lows[-126:-63], closes[-126:-63], vols[-126:-63], 32)
            touched = bool(np.any((lows[-63:] <= p_prev3m) & (highs[-63:] >= p_prev3m)))
            if not touched:
                virgin_3m_poc = p_prev3m

        q_idx = 0
        for i_d, ds in enumerate(dates):
            if ds >= q_start:
                q_idx = i_d
                break
        if n - q_idx < 8:
            q_idx = max(0, n - 45)
        tp_q = (highs[q_idx:] + lows[q_idx:] + closes[q_idx:]) / 3.0
        vq = np.where(vols[q_idx:] > 0, vols[q_idx:], 1.0)
        avwap_q = round(float(np.sum(tp_q * vq) / np.sum(vq)), 2)

        mig = classify_poc_migration(poc_1y, poc_6m, poc_3m, poc_1m, spot, atr)

        dist_p1m_atr = round((spot - poc_1m) / atr, 2)
        dist_p3m_atr = round((spot - poc_3m) / atr, 2)
        dist_val_1m_atr = round((spot - val_1m) / atr, 2)
        dist_vah_1m_atr = round((spot - vah_1m) / atr, 2)

        near_lvls = [
            lbl for lbl, px in [
                ("POC 1Y", poc_1y), ("POC 6M", poc_6m), ("POC 3M", poc_3m), ("POC 1M", poc_1m), ("AVWAP Q", avwap_q)
            ]
            if abs(px - spot) <= 0.65 * atr
        ]
        near_poc_zone = (abs(dist_p1m_atr) <= 0.55) or (abs(dist_p3m_atr) <= 0.55)
        near_val_zone = (abs(dist_val_1m_atr) <= 0.55) or (abs((spot - val_3m) / atr) <= 0.55)
        breakout_vah_zone = (spot > vah_1m) and (0.0 < dist_vah_1m_atr <= 1.45) and (spot >= vah_3m * 0.992)
        near_virgin = bool(virgin_3m_poc and abs((virgin_3m_poc - spot) / atr) <= 2.0)

        va3m_width_pct = round(((vah_3m - val_3m) / spot) * 100.0, 1) if spot > 0 else 20.0
        rvol_eff = max(rvol_1d, rvol_3d)
        vol_awakening = (rvol_eff >= 1.55) and (chg_1d > 0.2 or ret_5d > 2.0)

        if (mig["id"] == "COMPRESSION" or va3m_width_pct <= 11.0) and vol_awakening and spot >= poc_3m and rs_1m > 0:
            trend_id = "BASE_AWAKENING"
            trend_lbl = "Risveglio Base"
        elif spot > ema200 and ema200_rising and spot >= ema50 * 0.965:
            trend_id = "UPTREND"
            trend_lbl = "Uptrend Sano"
        elif (mig["id"] == "REVERSAL_UP" or (spot > ema50 and spot >= poc_3m and spot >= avwap_q)) and (ret_21d > 2.0 or vol_awakening):
            trend_id = "RECLAIM"
            trend_lbl = "Reclaim Valore"
        elif (spot < ema200 and not ema200_rising and mig["id"] == "DOWN_MIGRATION") or (spot < ema200 * 0.94 and spot < ema50 and rs_3m < -6.0):
            trend_id = "SLOW_DOWNTREND"
            trend_lbl = "Downtrend Lento"
        else:
            trend_id = "RANGE_LATERAL"
            trend_lbl = "Lateralità"

        if len(near_lvls) >= 2:
            zone_tag = f"Cluster ({len(near_lvls)} livelli)"
            zone_code = "CLUSTER"
        elif breakout_vah_zone:
            zone_tag = "Breakout VAH"
            zone_code = "VAH_BREAK"
        elif near_poc_zone:
            zone_tag = "Area POC 1M/3M" if (abs(dist_p1m_atr) <= 0.55 and abs(dist_p3m_atr) <= 0.75) else ("POC 1M" if abs(dist_p1m_atr) <= abs(dist_p3m_atr) else "POC 3M")
            zone_code = "POC_AREA"
        elif near_val_zone:
            zone_tag = "Test Supporto VAL"
            zone_code = "VAL_TEST"
        elif spot > vah_1m + 1.45 * atr:
            zone_tag = "Esteso Sopra VAH"
            zone_code = "EXTENDED"
        elif spot < val_1m - 0.55 * atr:
            zone_tag = "Sotto VAL (LVN)"
            zone_code = "BELOW_VAL"
        else:
            zone_tag = "Interno VA"
            zone_code = "INSIDE_VA"

        # --- QUALITY SCORE ENGINE WITH TRANSPARENT BREAKDOWN ---
        reasons: List[str] = []
        tags: List[str] = []
        pts_loc = 0
        pts_trend = 0
        pts_vol = 0
        pts_rs = 0
        pts_bonus = 0

        if trend_id != "SLOW_DOWNTREND":
            # 1) Location / POC & Volume Profile trigger (max 36 pts)
            if len(near_lvls) >= 3:
                pts_loc = 36
                tags.append(f"Cluster {len(near_lvls)} liv.")
                reasons.append(f"Cluster forte ({', '.join(near_lvls[:3])}) · {mig['short_it']}")
            elif len(near_lvls) == 2 and (near_poc_zone or near_val_zone):
                pts_loc = 30
                tags.append("Cluster 2 liv.")
                reasons.append(f"Cluster ({', '.join(near_lvls)}) · {mig['short_it']}")
            elif breakout_vah_zone:
                pts_loc = 30
                tags.append("Breakout VAH")
                reasons.append(f"Breakout VAH ({mig['short_it']} · RS 1M {rs_1m:+.1f}pp)")
            elif near_poc_zone:
                pts_loc = 26
                tags.append(zone_tag)
                reasons.append(f"In area {zone_tag} ({dist_p1m_atr:+.1f} ATR) · {mig['short_it']}")
            elif near_val_zone and trend_id in ("UPTREND", "RECLAIM"):
                pts_loc = 26
                tags.append("Test VAL")
                reasons.append(f"Test supporto VAL in {trend_lbl}")

            # 2) Multi-POC Migration & Structural Trend quality (max 30 pts)
            if trend_id == "BASE_AWAKENING":
                pts_trend = 30
                tags.insert(0, "Risveglio Base")
                reasons.insert(0, f"Risveglio da base ({mig['spread_pct']:.1f}%) con RVOL {rvol_eff:.1f}×")
            elif mig["id"] == "UP_MIGRATION" and trend_id == "UPTREND":
                pts_trend = 24
            elif mig["id"] == "REVERSAL_UP" and spot >= avwap_q:
                pts_trend = 24
                tags.append("Inversione POC")
                if not reasons:
                    reasons.append("Inversione POC 1M > 3M sopra AVWAP Trim.")
            elif mig["id"] == "COMPRESSION" and spot >= poc_3m:
                pts_trend = 20
                tags.append("Base Stretta")
            elif trend_id == "UPTREND":
                pts_trend = 12

            # 3) Institutional Volume & Relative Strength confirmation
            if rvol_eff >= 1.8 and chg_1d > -0.3:
                pts_vol = 20
                tags.append(f"RVOL {rvol_eff:.1f}×")
                if not reasons:
                    reasons.append(f"Forte anomalia volumi RVOL {rvol_eff:.1f}×")
            elif rvol_eff >= 1.45 and chg_1d > -0.3:
                pts_vol = 12
                tags.append(f"Vol {rvol_eff:.1f}×")

            if rs_1m >= 5.0:
                pts_rs = 14
                tags.append("Leader RS")
            elif rs_1m >= 2.0:
                pts_rs = 9
            elif rs_1m <= -3.5:
                pts_rs = -14

            if near_virgin and spot < virgin_3m_poc:
                pts_bonus += 6
                tags.append("Virgin POC ↑")
            if cap_tier == "core":
                pts_bonus += 4

        score = max(0, min(100, pts_loc + pts_trend + pts_vol + pts_rs + pts_bonus))

        if cap_tier == "mid_bet":
            is_interesting = (
                trend_id != "SLOW_DOWNTREND"
                and score >= 68
                and (rvol_eff >= 1.45 or (rs_1m >= 3.0 and mig["id"] in ("UP_MIGRATION", "REVERSAL_UP", "COMPRESSION")))
            )
        else:
            is_interesting = (
                trend_id != "SLOW_DOWNTREND"
                and score >= 62
                and (rs_1m >= -1.5 or rvol_eff >= 1.5)
            )

        lvls = compute_trade_levels(
            spot=spot, atr=atr, highs=highs, lows=lows,
            ema9=ema9, ema21=ema21, ema50=ema50, ema200=ema200,
            poc_1m=poc_1m, vah_1m=vah_1m, val_1m=val_1m,
            poc_3m=poc_3m, vah_3m=vah_3m, val_3m=val_3m,
            poc_6m=poc_6m, poc_1y=poc_1y, vah_1y=vah_1y, val_1y=val_1y,
            avwap_q=avwap_q, virgin_3m_poc=virgin_3m_poc, zone_code=zone_code,
            poc_3y=poc_3y, vah_3y=vah_3y, val_3y=val_3y,
            poc_5y=poc_5y, vah_5y=vah_5y, val_5y=val_5y,
        )

        spark_pts = [poc_1y, poc_3m, poc_1m, spot]
        sp_lo, sp_hi = min(spark_pts), max(spark_pts)
        sp_span = max(sp_hi - sp_lo, atr * 0.5, 0.01)

        def _norm_pos(v: float) -> int:
            return int(round(max(4.0, min(96.0, ((v - sp_lo) / sp_span) * 88.0 + 6.0))))

        all_rows.append({
            "s": sym,
            "n": name[:44],
            "ex": exch,
            "tp": atype,
            "sec": gics_sec,
            "etf": sec_etf,
            "mc": mc_b,
            "ct": cap_tier,
            "hy": hist_years,
            "px": spot,
            "c1d": chg_1d,
            "r5d": ret_5d,
            "r2w": ret_10d,
            "r1m": ret_21d,
            "r3m": ret_63d,
            "rs2w": rs_2w,
            "rs1m": rs_1m,
            "rs3m": rs_3m,
            "rssec": rs_sec_1m,
            "e9": ema9,
            "e21": ema21,
            "e50": ema50,
            "e200": ema200,
            "e200u": 1 if ema200_rising else 0,
            "sw": swing_sig["id"],
            "swl": swing_sig["short_it"],
            "swt": swing_sig["tone"],
            "atr": round(atr, 2),
            "atrp": atr_pct,
            "rsi": rsi_1d,
            "rv1": rvol_1d,
            "rv3": rvol_3d,
            "dvm": dollar_vol_m,
            "dvm3": dvm_3d,
            "dvm20": dvm_20d,
            "p1y": poc_1y,
            "p6m": poc_6m,
            "p3m": poc_3m,
            "p1m": poc_1m,
            "vah": vah_1m,
            "val": val_1m,
            "va3w": va3m_width_pct,
            "avq": avwap_q,
            "vp3": virgin_3m_poc,
            "dp1m": dist_p1m_atr,
            "dp3m": dist_p3m_atr,
            "near": near_lvls,
            "mig": mig["id"],
            "migl": mig["short_it"],
            "mign": mig["note_it"],
            "migs": mig["spread_pct"],
            "miga": mig["spread_atr"],
            "tr": trend_id,
            "trl": trend_lbl,
            "zc": zone_code,
            "zt": zone_tag,
            "cln": len(near_lvls),
            "int": 1 if is_interesting else 0,
            "sc": score,
            "scb": [pts_loc, pts_trend, pts_vol, pts_rs, pts_bonus],
            "tags": tags[:3],
            "why": reasons[0] if reasons else mig["note_it"],
            "sp": [_norm_pos(poc_1y), _norm_pos(poc_3m), _norm_pos(poc_1m), _norm_pos(spot)],
            **lvls,
        })

    # --- MULTI-DAY SCORE PERSISTENCE & RESILIENCE ENGINE (10-SESSION BACKFILL + ROLLING LEDGER) ---
    persistence_dates = _update_and_attach_persistence(
        all_rows=all_rows,
        ohlcv_by_sym=ohlcv_by_sym,
        meta_rows=meta_rows,
        spy_s=spy_s,
        latest_bar_date=latest_bar_date,
    )

    all_rows.sort(key=lambda r: (-r["int"], -r["sc"], -r["mc"]))

    persistent_top = sorted(
        [
            r for r in all_rows
            if r.get("d10", 0) >= 4 or r.get("d5", 0) >= 3
        ],
        key=lambda r: (-r.get("pscore", 0.0), -r.get("d10", 0), -r.get("savg5", 0.0), -r.get("mc", 0.0)),
    )[:20]

    persistent_summary = [
        {
            "s": r["s"],
            "n": r["n"],
            "sec": r["sec"],
            "mc": r["mc"],
            "px": r["px"],
            "sc": r["sc"],
            "int": r["int"],
            "d5": r.get("d5", 0),
            "d10": r.get("d10", 0),
            "stk": r.get("stk", 0),
            "savg5": r.get("savg5", r["sc"]),
            "savg10": r.get("savg10", r["sc"]),
            "smin5": r.get("smin5", r["sc"]),
            "smax5": r.get("smax5", r["sc"]),
            "sd1": r.get("sd1", 0),
            "sd5": r.get("sd5", 0),
            "shist": r.get("shist", []),
            "pbadge": r.get("pbadge", "NEUTRO"),
            "pscore": r.get("pscore", 0.0),
            "mig": r["mig"],
            "tr": r["tr"],
            "rs1m": r["rs1m"],
            "st": r.get("st"),
            "st_pct": r.get("st_pct"),
            "t1": r.get("t1"),
            "t1_pct": r.get("t1_pct"),
            "rr1": r.get("rr1"),
        }
        for r in persistent_top
    ]

    n_tot = len(all_rows)
    n_sane = sum(1 for r in all_rows if r["tr"] != "SLOW_DOWNTREND")
    n_int = sum(1 for r in all_rows if r["int"] == 1)
    by_tier = {
        "core": {"total": sum(1 for r in all_rows if r["ct"] == "core"), "interesting": sum(1 for r in all_rows if r["ct"] == "core" and r["int"] == 1)},
        "large": {"total": sum(1 for r in all_rows if r["ct"] == "large"), "interesting": sum(1 for r in all_rows if r["ct"] == "large" and r["int"] == 1)},
        "mid_bet": {"total": sum(1 for r in all_rows if r["ct"] == "mid_bet"), "interesting": sum(1 for r in all_rows if r["ct"] == "mid_bet" and r["int"] == 1)},
    }
    by_mig = {
        m: sum(1 for r in all_rows if r["mig"] == m)
        for m in ("UP_MIGRATION", "COMPRESSION", "REVERSAL_UP", "DOWN_MIGRATION", "MIXED")
    }
    n_adr = sum(1 for r in all_rows if r["tp"] == "ADR")
    n_adr_int = sum(1 for r in all_rows if r["tp"] == "ADR" and r["int"] == 1)
    sectors_list = sorted({r["sec"] for r in all_rows})

    payload = {
        "metadata": {
            "built_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "latest_bar_date": latest_bar_date,
            "history_window_years": 5,
            "persistence_sessions": len(persistence_dates),
            "persistence_dates": persistence_dates,
            "min_mktcap_b": 10.0,
            "spy_ret_2w": spy_ret_10,
            "spy_ret_1m": spy_ret_21,
            "spy_ret_3m": spy_ret_63,
            "sector_etfs": sec_ret_map,
            "compute_s": round(time.time() - t0, 2),
        },
        "summary": {
            "analyzed_count": n_tot,
            "healthy_count": n_sane,
            "slow_downtrend_count": n_tot - n_sane,
            "interesting_count": n_int,
            "adr_count": n_adr,
            "adr_interesting_count": n_adr_int,
            "by_tier": by_tier,
            "by_migration": by_mig,
            "entrants": entrants or [],
            "exits": exits or [],
            "sectors": sectors_list,
            "persistent_top": persistent_summary,
        },
        "rows": all_rows,
    }

    PROC_DIR.mkdir(parents=True, exist_ok=True)
    RADAR_JSON.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(
        f"[stock-screener] Built {RADAR_JSON.name} ({RADAR_JSON.stat().st_size / 1024:.0f} KB in {payload['metadata']['compute_s']}s) | "
        f"Analyzed={n_tot} (ADRs={n_adr}) | Healthy={n_sane} | Interesting={n_int} "
        f"(Core={by_tier['core']['interesting']}, Large={by_tier['large']['interesting']}, Mid={by_tier['mid_bet']['interesting']})"
    )
    return payload


def _score_historical_slice(
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    vols: np.ndarray,
    dates: List[str],
    ema50_arr: np.ndarray,
    ema200_arr: np.ndarray,
    end_idx: int,
    spy_r21: float,
    spy_r63: float,
    cap_tier: str,
    q_start: str,
) -> Optional[Tuple[int, int, str, str, str, float, float, float]]:
    """Fast exact scoring helper for a historical trading day slice `[:end_idx]` (used for 10-day backfill)."""
    if end_idx < 40:
        return None
    h = highs[:end_idx]
    l = lows[:end_idx]
    c = closes[:end_idx]
    v = vols[:end_idx]
    d = dates[:end_idx]
    n = end_idx

    spot = round(float(c[-1]), 2)
    prev_c = float(c[-2])
    chg_1d = round(((spot / prev_c) - 1.0) * 100.0, 2)
    ret_5d = round(((spot / float(c[-6])) - 1.0) * 100.0, 2) if n > 6 else 0.0
    ret_21d = round(((spot / float(c[-22])) - 1.0) * 100.0, 2) if n > 22 else 0.0
    ret_63d = round(((spot / float(c[-64])) - 1.0) * 100.0, 2) if n > 64 else 0.0
    rs_1m = round(ret_21d - spy_r21, 1)
    rs_3m = round(ret_63d - spy_r63, 1)

    tr = np.maximum(
        h[1:] - l[1:],
        np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])),
    )
    atr = float(np.mean(tr[-14:])) if len(tr) >= 14 else max(spot * 0.02, 0.05)
    atr = max(atr, spot * 0.004, 0.01)

    ema50 = float(ema50_arr[end_idx - 1])
    ema200 = float(ema200_arr[end_idx - 1])
    ema200_prev = float(ema200_arr[max(0, end_idx - 22)])
    ema200_rising = bool(ema200 >= ema200_prev * 0.996)

    base_vol = float(np.median(v[-25:-3])) if n >= 26 else float(np.mean(v[:-1]))
    if base_vol <= 0:
        base_vol = float(np.mean(v)) or 1.0
    rvol_1d = round(float(v[-1] / base_vol), 2)
    rvol_3d = round(float(np.median(v[-3:]) / base_vol), 2)
    rvol_eff = max(rvol_1d, rvol_3d)

    poc_1y, _, _ = _fast_vp(h[-252:], l[-252:], c[-252:], v[-252:], 36)
    poc_6m, _, _ = _fast_vp(h[-126:], l[-126:], c[-126:], v[-126:], 32)
    poc_3m, vah_3m, val_3m = _fast_vp(h[-63:], l[-63:], c[-63:], v[-63:], 32)
    poc_1m, vah_1m, val_1m = _fast_vp(h[-21:], l[-21:], c[-21:], v[-21:], 24)

    virgin_3m_poc = None
    if n >= 126:
        p_prev3m, _, _ = _fast_vp(h[-126:-63], l[-126:-63], c[-126:-63], v[-126:-63], 28)
        if not bool(np.any((l[-63:] <= p_prev3m) & (h[-63:] >= p_prev3m))):
            virgin_3m_poc = p_prev3m

    q_idx = 0
    for i_d, ds in enumerate(d):
        if ds >= q_start:
            q_idx = i_d
            break
    if n - q_idx < 8:
        q_idx = max(0, n - 45)
    tp_q = (h[q_idx:] + l[q_idx:] + c[q_idx:]) / 3.0
    vq = np.where(v[q_idx:] > 0, v[q_idx:], 1.0)
    avwap_q = round(float(np.sum(tp_q * vq) / np.sum(vq)), 2)

    mig = classify_poc_migration(poc_1y, poc_6m, poc_3m, poc_1m, spot, atr)
    dist_p1m_atr = (spot - poc_1m) / atr
    dist_p3m_atr = (spot - poc_3m) / atr
    dist_val_1m_atr = (spot - val_1m) / atr
    dist_vah_1m_atr = (spot - vah_1m) / atr

    near_cnt = sum(
        1 for px in (poc_1y, poc_6m, poc_3m, poc_1m, avwap_q) if abs(px - spot) <= 0.65 * atr
    )
    near_poc_zone = (abs(dist_p1m_atr) <= 0.55) or (abs(dist_p3m_atr) <= 0.55)
    near_val_zone = (abs(dist_val_1m_atr) <= 0.55) or (abs((spot - val_3m) / atr) <= 0.55)
    breakout_vah_zone = (spot > vah_1m) and (0.0 < dist_vah_1m_atr <= 1.45) and (spot >= vah_3m * 0.992)
    near_virgin = bool(virgin_3m_poc and abs((virgin_3m_poc - spot) / atr) <= 2.0)

    va3m_width_pct = ((vah_3m - val_3m) / spot) * 100.0 if spot > 0 else 20.0
    vol_awakening = (rvol_eff >= 1.55) and (chg_1d > 0.2 or ret_5d > 2.0)

    if (mig["id"] == "COMPRESSION" or va3m_width_pct <= 11.0) and vol_awakening and spot >= poc_3m and rs_1m > 0:
        trend_id = "BASE_AWAKENING"
    elif spot > ema200 and ema200_rising and spot >= ema50 * 0.965:
        trend_id = "UPTREND"
    elif (mig["id"] == "REVERSAL_UP" or (spot > ema50 and spot >= poc_3m and spot >= avwap_q)) and (ret_21d > 2.0 or vol_awakening):
        trend_id = "RECLAIM"
    elif (spot < ema200 and not ema200_rising and mig["id"] == "DOWN_MIGRATION") or (spot < ema200 * 0.94 and spot < ema50 and rs_3m < -6.0):
        trend_id = "SLOW_DOWNTREND"
    else:
        trend_id = "RANGE_LATERAL"

    if near_cnt >= 2:
        zone_code = "CLUSTER"
    elif breakout_vah_zone:
        zone_code = "VAH_BREAK"
    elif near_poc_zone:
        zone_code = "POC_AREA"
    elif near_val_zone:
        zone_code = "VAL_TEST"
    elif spot > vah_1m + 1.45 * atr:
        zone_code = "EXTENDED"
    elif spot < val_1m - 0.55 * atr:
        zone_code = "BELOW_VAL"
    else:
        zone_code = "INSIDE_VA"

    pts_loc = pts_trend = pts_vol = pts_rs = pts_bonus = 0
    if trend_id != "SLOW_DOWNTREND":
        if near_cnt >= 3:
            pts_loc = 36
        elif near_cnt == 2 and (near_poc_zone or near_val_zone):
            pts_loc = 30
        elif breakout_vah_zone:
            pts_loc = 30
        elif near_poc_zone:
            pts_loc = 26
        elif near_val_zone and trend_id in ("UPTREND", "RECLAIM"):
            pts_loc = 26

        if trend_id == "BASE_AWAKENING":
            pts_trend = 30
        elif mig["id"] == "UP_MIGRATION" and trend_id == "UPTREND":
            pts_trend = 24
        elif mig["id"] == "REVERSAL_UP" and spot >= avwap_q:
            pts_trend = 24
        elif mig["id"] == "COMPRESSION" and spot >= poc_3m:
            pts_trend = 20
        elif trend_id == "UPTREND":
            pts_trend = 12

        if rvol_eff >= 1.8 and chg_1d > -0.3:
            pts_vol = 20
        elif rvol_eff >= 1.45 and chg_1d > -0.3:
            pts_vol = 12

        if rs_1m >= 5.0:
            pts_rs = 14
        elif rs_1m >= 2.0:
            pts_rs = 9
        elif rs_1m <= -3.5:
            pts_rs = -14

        if near_virgin and spot < virgin_3m_poc:
            pts_bonus += 6
        if cap_tier == "core":
            pts_bonus += 4

    score = max(0, min(100, pts_loc + pts_trend + pts_vol + pts_rs + pts_bonus))
    if cap_tier == "mid_bet":
        is_int = int(
            trend_id != "SLOW_DOWNTREND"
            and score >= 68
            and (rvol_eff >= 1.45 or (rs_1m >= 3.0 and mig["id"] in ("UP_MIGRATION", "REVERSAL_UP", "COMPRESSION")))
        )
    else:
        is_int = int(
            trend_id != "SLOW_DOWNTREND"
            and score >= 62
            and (rs_1m >= -1.5 or rvol_eff >= 1.5)
        )
    return score, is_int, mig["id"], trend_id, zone_code, spot, rs_1m, round(rvol_eff, 2)


def _update_and_attach_persistence(
    all_rows: List[Dict[str, Any]],
    ohlcv_by_sym: Dict[str, List[Tuple[str, float, float, float, float, float]]],
    meta_rows: List[Tuple[Any, ...]],
    spy_s: pd.Series,
    latest_bar_date: str,
    window_days: int = 10,
) -> List[str]:
    """Saves today's scores, backfills missing recent sessions (up to 10 days) once, and attaches persistence metrics."""
    if not latest_bar_date or not all_rows:
        return []

    conn = sqlite3.connect(str(RADAR_DB))
    _init_db(conn)

    # 1) Upsert today's exact scores from all_rows
    today_records = [
        (
            r["s"],
            latest_bar_date,
            int(r["sc"]),
            int(r["int"]),
            str(r["mig"]),
            str(r["tr"]),
            str(r["zc"]),
            float(r["px"]),
            float(r["rs1m"]),
            round(max(float(r.get("rv1") or 0.0), float(r.get("rv3") or 0.0)), 2),
        )
        for r in all_rows
    ]
    conn.executemany(
        """
        INSERT OR REPLACE INTO daily_scores
        (symbol, obs_date, score, is_interesting, mig, trend, zone, close, rs1m, rvol_eff)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        today_records,
    )
    conn.commit()

    # 2) Identify recent trading dates from SPY benchmark for 10-session backfill
    spy_dates = [d.strftime("%Y-%m-%d") for d in spy_s.index] if not spy_s.empty else []
    recent_dates = [d for d in spy_dates if d <= latest_bar_date][-window_days:]
    missing_dates: List[str] = []
    for d_iso in recent_dates:
        if d_iso == latest_bar_date:
            continue
        cnt = conn.execute("SELECT COUNT(*) FROM daily_scores WHERE obs_date = ?", (d_iso,)).fetchone()[0]
        if cnt < 200:
            missing_dates.append(d_iso)

    if missing_dates and len(spy_s) >= 70:
        spy_idx_map = {d.strftime("%Y-%m-%d"): idx for idx, d in enumerate(spy_s.index)}
        spy_vals = spy_s.values.astype(np.float64)
        spy_ret_by_date: Dict[str, Tuple[float, float, str]] = {}
        for d_iso in missing_dates:
            s_idx = spy_idx_map.get(d_iso)
            if s_idx is None or s_idx < 64:
                continue
            sr21 = round(float(((spy_vals[s_idx] / spy_vals[s_idx - 21]) - 1.0) * 100.0), 2)
            sr63 = round(float(((spy_vals[s_idx] / spy_vals[s_idx - 63]) - 1.0) * 100.0), 2)
            qs, _, _ = se.get_quarter_bounds(dt.date.fromisoformat(d_iso))
            spy_ret_by_date[d_iso] = (sr21, sr63, qs)

        analyzed_set = {r["s"] for r in all_rows}
        tier_map = {r["s"]: r["ct"] for r in all_rows}
        bf_records: List[Tuple[Any, ...]] = []

        for sym in analyzed_set:
            bars = ohlcv_by_sym.get(sym)
            if not bars or len(bars) < 60:
                continue
            dates = [b[0] for b in bars]
            date_to_end = {d: i + 1 for i, d in enumerate(dates)}
            highs = np.array([b[2] for b in bars], dtype=np.float64)
            lows = np.array([b[3] for b in bars], dtype=np.float64)
            closes = np.array([b[4] for b in bars], dtype=np.float64)
            vols = np.array([b[5] for b in bars], dtype=np.float64)
            cs = pd.Series(closes)
            ema50_arr = cs.ewm(span=50, adjust=False).mean().values
            ema200_arr = cs.ewm(span=min(200, len(closes)), adjust=False).mean().values
            ctier = tier_map[sym]

            for d_iso, (sr21, sr63, qs) in spy_ret_by_date.items():
                end_idx = date_to_end.get(d_iso)
                if not end_idx or end_idx < 45:
                    continue
                res = _score_historical_slice(
                    highs, lows, closes, vols, dates,
                    ema50_arr, ema200_arr, end_idx, sr21, sr63, ctier, qs,
                )
                if res:
                    bf_records.append((sym, d_iso, *res))

        if bf_records:
            conn.executemany(
                """
                INSERT OR REPLACE INTO daily_scores
                (symbol, obs_date, score, is_interesting, mig, trend, zone, close, rs1m, rvol_eff)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                bf_records,
            )
            conn.commit()
            print(f"[stock-screener] Backfilled {len(bf_records)} historical daily_scores across {len(spy_ret_by_date)} sessions.")

    # 3) Query last `window_days` sessions and compute persistence/resilience per symbol
    avail_dates = [
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT obs_date FROM daily_scores ORDER BY obs_date DESC LIMIT ?",
            (window_days,),
        ).fetchall()
    ]
    avail_dates.sort()
    hist_by_sym: Dict[str, Dict[str, Tuple[int, int]]] = {}
    if avail_dates:
        placeholders = ",".join("?" for _ in avail_dates)
        for sym, obs_d, sc, is_i in conn.execute(
            f"SELECT symbol, obs_date, score, is_interesting FROM daily_scores WHERE obs_date IN ({placeholders})",
            avail_dates,
        ):
            hist_by_sym.setdefault(sym, {})[obs_d] = (int(sc), int(is_i))
    conn.close()

    last5_dates = avail_dates[-5:]
    for r in all_rows:
        sym = r["s"]
        smap = hist_by_sym.get(sym, {})
        seq10 = [smap[d] for d in avail_dates if d in smap]
        seq5 = [smap[d] for d in last5_dates if d in smap]
        if not seq10:
            seq10 = [(int(r["sc"]), int(r["int"]))]
        if not seq5:
            seq5 = [(int(r["sc"]), int(r["int"]))]

        sc10 = [x[0] for x in seq10]
        sc5 = [x[0] for x in seq5]
        d10 = sum(x[1] for x in seq10)
        d5 = sum(x[1] for x in seq5)

        streak = 0
        for _, is_i in reversed(seq10):
            if is_i == 1:
                streak += 1
            else:
                break

        savg5 = round(sum(sc5) / len(sc5), 1)
        savg10 = round(sum(sc10) / len(sc10), 1)
        smin5, smax5 = min(sc5), max(sc5)
        smin10, smax10 = min(sc10), max(sc10)
        spread5 = smax5 - smin5
        sd1 = int(sc10[-1] - sc10[-2]) if len(sc10) >= 2 else 0
        sd5 = int(sc5[-1] - sc5[0]) if len(sc5) >= 2 else 0

        if (d5 >= 4 and savg5 >= 70 and spread5 <= 16) or (d10 >= 7 and savg10 >= 68):
            pbadge = "ROCCIA"
        elif d5 >= 3 or (d10 >= 5 and savg10 >= 64):
            pbadge = "CONFERMATO"
        elif d5 == 2 and sd5 >= 6:
            pbadge = "IN RAFFORZAMENTO"
        elif r["int"] == 1:
            pbadge = "NUOVO PICCO"
        else:
            pbadge = "NEUTRO"

        # Composite 0-100 persistence score rewarding consistency, streak, high mean & low score jitter
        raw_p = (d10 / max(1, len(seq10))) * 45.0 + min(streak, 10) * 2.5 + (savg5 * 0.35) - (spread5 * 0.35)
        pscore = round(max(0.0, min(100.0, raw_p)), 1)

        r.update({
            "d5": d5,
            "d10": d10,
            "stk": streak,
            "savg5": savg5,
            "savg10": savg10,
            "smin5": smin5,
            "smax5": smax5,
            "smin10": smin10,
            "smax10": smax10,
            "sd1": sd1,
            "sd5": sd5,
            "shist": sc10,
            "pbadge": pbadge,
            "pscore": pscore,
        })

    return avail_dates


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description="Stock Screener — Dynamic >=$10B U.S. + ADR Multi-POC Radar Engine")
    ap.add_argument("--recompute-only", action="store_true", help="Skip fetching and recompute JSON from local SQLite")
    args = ap.parse_args()
    if args.recompute_only:
        build_radar_snapshot()
        se.build_core_snapshot()
    else:
        res = sync_universe_and_fetch_ohlcv(progress_cb=lambda s, t, m: print(f"[{s}/{t}] {m}"))
        print("[stock-screener] Result:", {k: v for k, v in res.items() if k != "summary"})


if __name__ == "__main__":
    main()
