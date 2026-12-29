#!/usr/bin/env python3
"""
Stock Screener — Pure Technical Multi-Timeframe Analysis Engine.

Focuses strictly on Price Structure, Volume Profile (Multi-TF POC, VAH/VAL,
Virgin POC), Structural Anchored VWAP (YTD & QTD), Relative Volume (RVOL),
Relative Strength vs SPY & Sector ETF, EMA 20/50/200, ATR(14) and RSI(14).

Zero macro/hydraulic liquidity overlays (no TGA, RRP, WRESBAL, SOFR, VIX3M,
FOMC/Blackout/Quad Witching calendars) so every chart and decision stays clean.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
PROC_DIR = ROOT / "engine_data" / "processed"
CORE_RAW_DIR = ROOT / "engine_data" / "raw" / "core_etfs"
LIVE_CACHE_DIR = ROOT / "engine_data" / "raw" / "live_cache"
UNIVERSE_PATH = ROOT / "config" / "sp500_universe.json"
MKT_TAX_PATH = ROOT / "config" / "markets_taxonomy.json"

BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
LIVE_CACHE_TTL_SECONDS = 900  # 15-minute cache for live on-demand stock lookups

CORE_MULTI_TF = ["SPY", "QQQ", "IWM", "RSP", "TLT"]
GICS_1D = ["XLK", "XLC", "XLF", "XLY", "XLI", "XLV", "XLP", "XLE", "XLU", "XLRE", "XLB"]
CORE_SCAN_LIST = CORE_MULTI_TF + GICS_1D


# =============================================================================
# 1. YAHOO FINANCE LIVE OHLCV FETCHER WITH RETRY & 15m TTL CACHE
# =============================================================================
def fetch_yahoo_ohlcv(
    symbol: str,
    rng: str,
    interval: str,
    sess: Optional[requests.Session] = None,
) -> Optional[Dict[str, Any]]:
    s = sess or requests.Session()
    s.headers["User-Agent"] = BROWSER_UA
    qsym = requests.utils.quote(symbol, safe="")
    for host in ("query2.finance.yahoo.com", "query1.finance.yahoo.com"):
        ev_qs = "&events=split" if interval == "1d" else ""
        url = f"https://{host}/v8/finance/chart/{qsym}?range={rng}&interval={interval}{ev_qs}"
        for attempt in range(2):
            try:
                r = s.get(url, timeout=12)
                if r.status_code == 200:
                    res = r.json().get("chart", {}).get("result")
                    if res and res[0].get("timestamp"):
                        return res[0]
                elif r.status_code == 429:
                    time.sleep(0.8 * (attempt + 1))
                    continue
                else:
                    break
            except Exception:
                break
    return None


def yahoo_node_to_df(node: Optional[Dict[str, Any]], is_intraday: bool = False) -> pd.DataFrame:
    if not node or not node.get("timestamp"):
        return pd.DataFrame()
    ts = node["timestamp"]
    q = (node.get("indicators", {}).get("quote") or [{}])[0]
    opens = q.get("open") or []
    highs = q.get("high") or []
    lows = q.get("low") or []
    closes = q.get("close") or []
    vols = q.get("volume") or []

    rows = []
    for i, t_i in enumerate(ts):
        if t_i is None:
            continue
        o = opens[i] if i < len(opens) else None
        h = highs[i] if i < len(highs) else None
        l = lows[i] if i < len(lows) else None
        c = closes[i] if i < len(closes) else None
        v = vols[i] if i < len(vols) else 0
        if c is None or h is None or l is None:
            continue
        o = c if o is None else o
        v = 0.0 if v is None else float(v)
        dt_utc = dt.datetime.fromtimestamp(t_i, tz=dt.timezone.utc)
        if is_intraday:
            dt_et = dt_utc - dt.timedelta(hours=5)
            lbl = dt_et.strftime("%Y-%m-%d %H:%M")
        else:
            lbl = dt_utc.strftime("%Y-%m-%d")
        rows.append({
            "ts": int(t_i),
            "label": lbl,
            "date": dt_utc.strftime("%Y-%m-%d"),
            "open": float(o),
            "high": float(h),
            "low": float(l),
            "close": float(c),
            "volume": v,
        })
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).drop_duplicates("label", keep="last").reset_index(drop=True)

    # Self-healing guard for unadjusted stock splits (e.g. ADR splits where Yahoo leaves pre-split OHLC unscaled)
    splits = (node.get("events") or {}).get("splits") or {}
    if not is_intraday and splits and len(df) >= 5:
        for sp_ev in sorted(splits.values(), key=lambda x: int(x.get("date") or 0)):
            sp_ts = int(sp_ev.get("date") or 0)
            num = float(sp_ev.get("numerator") or 1.0)
            den = float(sp_ev.get("denominator") or 1.0)
            ratio = num / den if den > 0 else 1.0
            if sp_ts <= 0 or ratio <= 0 or abs(ratio - 1.0) < 0.05:
                continue
            sp_date = dt.datetime.fromtimestamp(sp_ts, tz=dt.timezone.utc).strftime("%Y-%m-%d")
            pre_mask = df["date"] < sp_date
            post_mask = df["date"] >= sp_date
            if pre_mask.any() and post_mask.any():
                pre_c = float(df.loc[pre_mask, "close"].iloc[-1])
                post_c = float(df.loc[post_mask, "close"].iloc[0])
                if post_c > 0 and pre_c > 0:
                    obs_ratio = pre_c / post_c
                    if 0.70 * ratio <= obs_ratio <= 1.30 * ratio:
                        for col in ("open", "high", "low", "close"):
                            df.loc[pre_mask, col] = df.loc[pre_mask, col] / ratio
                        df.loc[pre_mask, "volume"] = df.loc[pre_mask, "volume"] * ratio

    return df


def _save_atomic(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def refresh_core_etfs(sess: Optional[requests.Session] = None) -> Dict[str, Any]:
    """Refresh 5 core U.S. ETFs (1d/1h/15m) + 11 GICS Sector ETFs (1d) from Yahoo Finance."""
    CORE_RAW_DIR.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    s = sess or requests.Session()
    s.headers["User-Agent"] = BROWSER_UA

    jobs: List[Tuple[str, str, str, str]] = []
    for sym in CORE_MULTI_TF:
        jobs.append((sym, "2y", "1d", f"{sym}_1d.json"))
        jobs.append((sym, "3mo", "1h", f"{sym}_1h.json"))
        jobs.append((sym, "60d", "15m", f"{sym}_15m.json"))
    for sym in GICS_1D:
        jobs.append((sym, "2y", "1d", f"{sym}_1d.json"))

    ok_cnt = 0
    errors: List[str] = []
    consec_err = 0
    for sym, rng, iv, fname in jobs:
        node = fetch_yahoo_ohlcv(sym, rng, iv, s)
        if node:
            consec_err = 0
            _save_atomic(CORE_RAW_DIR / fname, node)
            ok_cnt += 1
        else:
            errors.append(f"{sym}:{iv}")
            consec_err += 1
            if consec_err >= 4:
                errors.append("CIRCUIT_BREAKER")
                break
        time.sleep(0.08)

    return {
        "ok": ok_cnt >= 14,
        "fetched": ok_cnt,
        "total": len(jobs),
        "errors": errors[:6],
        "elapsed_s": round(time.time() - t0, 2),
    }


def refresh_spy_daily_live(sess: Optional[requests.Session] = None) -> pd.Series:
    """Fetch fresh SPY daily bars from Yahoo Finance so benchmarks & target_latest are always current."""
    CORE_RAW_DIR.mkdir(parents=True, exist_ok=True)
    node = fetch_yahoo_ohlcv("SPY", "2y", "1d", sess)
    if node:
        _save_atomic(CORE_RAW_DIR / "SPY_1d.json", node)
    return load_benchmark_daily_close("SPY")


# =============================================================================
# 2. VOLUME PROFILE (POC, VAH, VAL, HVN, LVN) & TECHNICAL INDICATORS
# =============================================================================
def compute_volume_profile(df: pd.DataFrame, num_bins: int = 50) -> Dict[str, Any]:
    """
    Exact volume-conserving Market/Volume Profile over OHLCV bars.
    Distributes each bar's volume across overlapped price bins with a triangular
    kernel peaking at typical price TP = (H + L + 2*C) / 4, conserving 100% volume.
    Computes CME-standard 70% Value Area (VAL <= POC <= VAH), HVNs and LVNs.
    """
    if df.empty or len(df) < 2:
        return {"valid": False}

    p_min = float(df["low"].min())
    p_max = float(df["high"].max())
    if p_max <= p_min or p_min <= 0:
        return {"valid": False}

    edges = np.linspace(p_min, p_max, num_bins + 1)
    mids = 0.5 * (edges[:-1] + edges[1:])
    step = (p_max - p_min) / num_bins
    bin_vols = np.zeros(num_bins, dtype=np.float64)
    total_bar_vol = 0.0

    highs = df["high"].values
    lows = df["low"].values
    closes = df["close"].values
    vols = df["volume"].values

    for h, l, c, v in zip(highs, lows, closes, vols):
        if v <= 0 or math.isnan(v):
            continue
        total_bar_vol += v
        b0 = max(0, min(num_bins - 1, int((l - p_min) / step)))
        b1 = max(0, min(num_bins - 1, int((h - p_min) / step)))
        if b0 == b1:
            bin_vols[b0] += v
        else:
            tp = (h + l + 2.0 * c) / 4.0
            span = max(h - l, step)
            sub_mids = mids[b0 : b1 + 1]
            w = np.maximum(0.15, 1.0 - np.abs(sub_mids - tp) / span)
            w_sum = float(w.sum())
            bin_vols[b0 : b1 + 1] += v * (w / w_sum)

    tot_prof = float(bin_vols.sum())
    if tot_prof <= 0:
        return {"valid": False}

    poc_idx = int(np.argmax(bin_vols))
    poc_price = float(mids[poc_idx])
    poc_vol = float(bin_vols[poc_idx])

    target_va = 0.70 * tot_prof
    cum_va = poc_vol
    lo_i = poc_idx
    hi_i = poc_idx
    while cum_va < target_va and (lo_i > 0 or hi_i < num_bins - 1):
        up_v = bin_vols[hi_i + 1] if hi_i + 1 < num_bins else -1.0
        dn_v = bin_vols[lo_i - 1] if lo_i - 1 >= 0 else -1.0
        if up_v >= dn_v and hi_i + 1 < num_bins:
            hi_i += 1
            cum_va += float(bin_vols[hi_i])
        elif lo_i - 1 >= 0:
            lo_i -= 1
            cum_va += float(bin_vols[lo_i])
        else:
            break

    val_price = float(edges[lo_i])
    vah_price = float(edges[hi_i + 1])

    hvns: List[float] = []
    lvns: List[float] = []
    for i in range(2, num_bins - 2):
        v_i = bin_vols[i]
        if i != poc_idx and v_i >= 0.55 * poc_vol and v_i >= bin_vols[i - 1] and v_i >= bin_vols[i + 1]:
            if not hvns or abs(mids[i] - hvns[-1]) > 2.2 * step:
                hvns.append(round(float(mids[i]), 2))
        if v_i <= 0.28 * poc_vol and v_i <= bin_vols[i - 1] and v_i <= bin_vols[i + 1]:
            if bin_vols[:i].max() >= 0.35 * poc_vol and bin_vols[i + 1 :].max() >= 0.35 * poc_vol:
                if not lvns or abs(mids[i] - lvns[-1]) > 2.5 * step:
                    lvns.append(round(float(mids[i]), 2))

    return {
        "valid": True,
        "poc": round(poc_price, 2),
        "vah": round(vah_price, 2),
        "val": round(val_price, 2),
        "va_coverage_pct": round((cum_va / tot_prof) * 100.0, 1),
        "total_vol": round(tot_prof, 1),
        "bar_vol_sum": round(total_bar_vol, 1),
        "poc_vol": round(poc_vol, 1),
        "hvns": hvns[:4],
        "lvns": lvns[:4],
        "bins": [
            {
                "price": round(float(mids[i]), 2),
                "vol": round(float(bin_vols[i]), 1),
                "pct_of_poc": round(float(bin_vols[i] / poc_vol) * 100.0, 1),
                "in_va": lo_i <= i <= hi_i,
                "is_poc": i == poc_idx,
            }
            for i in range(num_bins)
        ],
    }


def _is_virgin_poc(poc_price: float, subsequent_df: pd.DataFrame) -> bool:
    if subsequent_df.empty or poc_price <= 0:
        return False
    touched = ((subsequent_df["low"] <= poc_price) & (subsequent_df["high"] >= poc_price)).any()
    return not bool(touched)


def compute_poc_migration_steps(
    p1y: Optional[float],
    p6m: Optional[float],
    pq: Optional[float],
    pm: Optional[float],
    pw: Optional[float],
    spot: float,
    atr: float,
) -> Dict[str, Any]:
    """Compute Multi-Horizon POC Migration trajectory (1Y -> 6M -> QTD -> 1M -> 1W)."""
    atr_safe = max(atr or 0.0, spot * 0.006, 0.01)
    seq = [
        {"tf": "1Y", "label": "Annuale", "price": round(float(p1y), 2) if p1y else None, "color": "#0f172a"},
        {"tf": "6M", "label": "6 Mesi", "price": round(float(p6m), 2) if p6m else None, "color": "#475569"},
        {"tf": "QTD", "label": "Trimestrale", "price": round(float(pq), 2) if pq else None, "color": "#6366f1"},
        {"tf": "1M", "label": "Mensile", "price": round(float(pm), 2) if pm else None, "color": "#0ea5e9"},
        {"tf": "1W", "label": "Settimanale", "price": round(float(pw), 2) if pw else None, "color": "#10b981"},
    ]
    valid_p = [x["price"] for x in seq[:4] if x["price"]]
    if len(valid_p) < 2:
        return {
            "id": "MIXED",
            "label_it": "Dati insufficienti",
            "short_it": "↔ Mista",
            "color": "#64748b",
            "note_it": "",
            "spread_pct": 0.0,
            "spread_atr": 0.0,
            "steps": seq,
        }

    v1y = p1y or valid_p[0]
    vq = pq or valid_p[min(2, len(valid_p) - 1)]
    vm = pm or valid_p[-1]
    p_lo, p_hi = min(valid_p), max(valid_p)
    spread_atr = round((p_hi - p_lo) / atr_safe, 2)
    spread_pct = round(((p_hi - p_lo) / spot) * 100.0, 2) if spot > 0 else 0.0
    shift_1y_1m = round((vm - v1y) / atr_safe, 2)
    shift_1y_q = round((vq - v1y) / atr_safe, 2)
    shift_q_1m = round((vm - vq) / atr_safe, 2)

    if spread_atr <= 1.65 or spread_pct <= 4.5:
        mid, mlbl, mshort, mcol = "COMPRESSION", "Compressione Multi-POC ≈", "≈ Base", "#f59e0b"
        mnote = (
            f"I baricentri dei volumi (1Y, 6M, Trim., 1M) sono tutti compressi in una fascia stretta del "
            f"{spread_pct:.1f}% ({spread_atr:.1f} ATR): equilibrio stretto tipico delle basi pronte a sbloccarsi."
        )
    elif vm >= vq - 0.15 * atr_safe and vq >= v1y - 0.35 * atr_safe and shift_1y_1m >= 0.8:
        mid, mlbl, mshort, mcol = "UP_MIGRATION", "Migrazione Rialzista ↑", "↑ Valore", "#10b981"
        mnote = (
            f"Il baricentro dei volumi sale progressivamente nel tempo "
            f"(1Y ${v1y:.1f} → Trim. ${vq:.1f} → 1M ${vm:.1f}, +{shift_1y_1m:.1f} ATR): "
            f"il mercato accetta prezzi sempre più alti con partecipazione reale."
        )
    elif shift_1y_q <= -0.6 and shift_q_1m >= 0.35 and spot >= vm - 0.4 * atr_safe:
        mid, mlbl, mshort, mcol = "REVERSAL_UP", "Inversione POC ↺", "↺ Risalita", "#0ea5e9"
        mnote = (
            f"Dopo una fase di discesa del valore tra 1Y e Trim. (${v1y:.1f} → ${vq:.1f}), "
            f"il POC mensile risale a ${vm:.1f} (+{shift_q_1m:.1f} ATR): primo segnale di ritorno dei compratori."
        )
    elif vm <= vq + 0.15 * atr_safe and vq <= v1y + 0.25 * atr_safe and shift_1y_1m <= -0.8:
        mid, mlbl, mshort, mcol = "DOWN_MIGRATION", "Distribuzione ↓", "↓ Calo", "#ef4444"
        mnote = (
            f"Il baricentro dei volumi scende progressivamente "
            f"(1Y ${v1y:.1f} → Trim. ${vq:.1f} → 1M ${vm:.1f}): i vecchi nodi di volume sopra il prezzo agiscono da soffitto."
        )
    else:
        mid, mlbl, mshort, mcol = "MIXED", "Rotazione Mista ↔", "↔ Mista", "#64748b"
        mnote = f"POC oscillanti senza direzione univoca tra ${p_lo:.1f} e ${p_hi:.1f} (spread {spread_pct:.1f}%)."

    prev_val = None
    for item in seq:
        if item["price"] is not None and prev_val is not None:
            item["delta_pct"] = round(((item["price"] / prev_val) - 1.0) * 100.0, 1)
        else:
            item["delta_pct"] = None
        if item["price"] is not None:
            prev_val = item["price"]

    return {
        "id": mid,
        "label_it": mlbl,
        "short_it": mshort,
        "color": mcol,
        "note_it": mnote,
        "spread_pct": spread_pct,
        "spread_atr": spread_atr,
        "shift_1y_1m_atr": shift_1y_1m,
        "steps": seq,
    }


def compute_anchored_vwap_series(df: pd.DataFrame, anchor_date: str) -> Tuple[Optional[float], List[Optional[float]]]:
    if df.empty or not anchor_date:
        return None, []
    dates = df["date"].values
    tp = (df["high"].values + df["low"].values + df["close"].values) / 3.0
    vol = df["volume"].values
    out: List[Optional[float]] = []
    cum_pv = 0.0
    cum_v = 0.0
    started = False
    last_val: Optional[float] = None
    for d_s, p_i, v_i in zip(dates, tp, vol):
        if not started and d_s >= anchor_date:
            started = True
        if started:
            w = v_i if v_i > 0 else 1.0
            cum_pv += p_i * w
            cum_v += w
            cur = round(cum_pv / cum_v, 2)
            out.append(cur)
            last_val = cur
        else:
            out.append(None)
    return last_val, out


def compute_ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def compute_rsi_series(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_g = gain.ewm(alpha=1.0 / period, adjust=False).mean()
    avg_l = loss.ewm(alpha=1.0 / period, adjust=False).mean()
    rs = avg_g / avg_l.clip(lower=1e-9)
    return 100.0 - (100.0 / (1.0 + rs))


def compute_rsi(series: pd.Series, period: int = 14) -> Optional[float]:
    if len(series) < period + 2:
        return None
    val = compute_rsi_series(series, period).iloc[-1]
    return round(float(val), 1) if pd.notna(val) else None


def compute_atr(df: pd.DataFrame, period: int = 14) -> Tuple[float, float]:
    if len(df) < period + 2:
        c = float(df["close"].iloc[-1]) if not df.empty else 1.0
        return round(c * 0.015, 2), 1.5
    h = df["high"]
    l = df["low"]
    prev_c = df["close"].shift(1)
    tr = pd.concat([(h - l), (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr_val = float(tr.ewm(alpha=1.0 / period, adjust=False).mean().iloc[-1])
    last_c = float(df["close"].iloc[-1])
    return round(atr_val, 2), round((atr_val / last_c) * 100.0, 2)


def classify_swing_ema_signal(
    spot: float, ema9_s: pd.Series, ema21_s: pd.Series, atr: float
) -> Dict[str, Any]:
    """
    2-Week to 1-Month Tactical Swing Signal built on EMA 9 (~2w) & EMA 21 (~1m).
    Much faster & more actionable than EMA 50/200 for 10–21 trading-day horizons.
    """
    e9 = round(float(ema9_s.iloc[-1]), 2)
    e21 = round(float(ema21_s.iloc[-1]), 2)
    atr_safe = max(atr or 0.0, spot * 0.005, 0.01)
    gap_pct = round(((e9 - e21) / max(e21, 0.01)) * 100.0, 2)
    dist_e9_atr = round((spot - e9) / atr_safe, 2)
    dist_e21_atr = round((spot - e21) / atr_safe, 2)

    n = len(ema9_s)
    crossed_up_3d = False
    crossed_dn_3d = False
    if n >= 5:
        diffs = (ema9_s.iloc[-4:] - ema21_s.iloc[-4:]).values
        crossed_up_3d = bool(diffs[-1] > 0 and np.min(diffs[:-1]) <= 0)
        crossed_dn_3d = bool(diffs[-1] < 0 and np.max(diffs[:-1]) >= 0)

    e9_rising = bool(n >= 4 and float(ema9_s.iloc[-1]) >= float(ema9_s.iloc[-4]))

    if crossed_up_3d and spot >= e9 * 0.992:
        sid = "CROSS_UP"
        lbl = "Incrocio EMA 9 > 21 ↑"
        short = "EMA 9>21 ↑"
        tone = "pos"
        note = f"Segnale fresco (ultime 3 sedute): EMA 9 (${e9:.2f}) ha incrociato al rialzo EMA 21 (${e21:.2f}) con prezzo in tenuta."
    elif abs(gap_pct) <= 0.9 and abs(dist_e21_atr) <= 0.9:
        sid = "COMPRESSION"
        lbl = "Compressione EMA 9/21 ≈"
        short = "EMA ≈ Base"
        tone = "warn"
        note = f"EMA 9 (${e9:.2f}) ed EMA 21 (${e21:.2f}) sono compresse entro {abs(gap_pct):.1f}%: molla carica su orizzonte 2 sett.–1 mese."
    elif e9 > e21 and spot >= e21 - 0.35 * atr_safe and (abs(dist_e9_atr) <= 0.65 or abs(dist_e21_atr) <= 0.65):
        sid = "PULLBACK_EMA"
        lbl = "Pullback su EMA 9/21"
        short = "Test EMA 9/21"
        tone = "pos"
        note = f"Trend swing positivo (EMA 9 ${e9:.2f} > EMA 21 ${e21:.2f}) con prezzo a contatto delle medie veloci ({dist_e9_atr:+.1f} ATR da EMA 9): zona ad alto R/R."
    elif e9 > e21 and spot > e9:
        sid = "MOMENTUM_UP"
        lbl = "Spinta EMA 9 > 21" + (" (Esteso)" if dist_e21_atr >= 1.9 else "")
        short = "Spinta 9>21"
        tone = "warn" if dist_e21_atr >= 1.9 else "pos"
        note = f"Prezzo sopra EMA 9 (${e9:.2f}) > EMA 21 (${e21:.2f}, distanza {dist_e21_atr:+.1f} ATR): momentum 2 sett.–1M attivo" + (" ma esteso, meglio non inseguire." if dist_e21_atr >= 1.9 else ".")
    elif spot > e9 and e9_rising:
        sid = "RECLAIM_FAST"
        lbl = "Reclaim Rapido EMA 9 ↑"
        short = "Reclaim EMA 9"
        tone = "info"
        note = f"Primo segnale veloce: prezzo risalito sopra EMA 9 (${e9:.2f}) in giro di svolta verso EMA 21 (${e21:.2f})."
    elif crossed_dn_3d:
        sid = "CROSS_DOWN"
        lbl = "Incrocio EMA 9 < 21 ↓"
        short = "EMA 9<21 ↓"
        tone = "neg"
        note = f"Incrocio ribassista recente: EMA 9 (${e9:.2f}) scesa sotto EMA 21 (${e21:.2f}), momentum 2 sett. indebolito."
    else:
        sid = "WEAK_SWING"
        lbl = "Sotto EMA 9 & 21"
        short = "Sotto 9/21"
        tone = "neg"
        note = f"Prezzo sotto le medie veloci (EMA 9 ${e9:.2f} · EMA 21 ${e21:.2f}): attendere reclaim di EMA 9 prima di anticipare."

    return {
        "id": sid,
        "label_it": lbl,
        "short_it": short,
        "tone": tone,
        "note_it": note,
        "ema9": e9,
        "ema21": e21,
        "gap_pct": gap_pct,
        "dist_e9_atr": dist_e9_atr,
        "dist_e21_atr": dist_e21_atr,
    }


# =============================================================================
# 3. UNIVERSE LOOKUP & BAR LOADING
# =============================================================================
def _load_universe_lookup() -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if UNIVERSE_PATH.exists():
        try:
            u = json.loads(UNIVERSE_PATH.read_text(encoding="utf-8"))
            for b in u.get("core_benchmarks", []):
                out[b["symbol"]] = {**b, "is_core": True}
            for c in u.get("companies", []):
                out[c["symbol"]] = {**c, "is_core": False}
        except Exception:
            pass
    radar_path = PROC_DIR / "screener_radar.json"
    if radar_path.exists():
        try:
            rd = json.loads(radar_path.read_text(encoding="utf-8"))
            for r in rd.get("rows", []):
                sym = r.get("s")
                if not sym:
                    continue
                if sym in out:
                    out[sym]["market_cap_b"] = r.get("mc")
                    out[sym]["asset_type"] = r.get("tp", "USA")
                    out[sym]["cap_tier"] = r.get("ct")
                else:
                    out[sym] = {
                        "symbol": sym,
                        "name": r.get("n") or sym,
                        "gics_sector": r.get("sec") or "Azionario USA",
                        "sector_etf": r.get("etf") or "SPY",
                        "market_cap_b": r.get("mc"),
                        "asset_type": r.get("tp", "USA"),
                        "cap_tier": r.get("ct"),
                        "is_core": False,
                    }
        except Exception:
            pass
    if MKT_TAX_PATH.exists():
        try:
            mt = json.loads(MKT_TAX_PATH.read_text(encoding="utf-8"))
            for g in mt.get("gics_sectors", []):
                out[g["ticker"]] = {
                    "symbol": g["ticker"],
                    "name": f"Settore GICS · {g['name_it']}",
                    "gics_sector": g["name_it"],
                    "sector_etf": g["ticker"],
                    "is_sector_etf": True,
                }
        except Exception:
            pass
    return out


def get_quarter_bounds(ref_date: dt.date) -> Tuple[str, str, str]:
    q = (ref_date.month - 1) // 3 + 1
    q_start = dt.date(ref_date.year, (q - 1) * 3 + 1, 1)
    if q == 1:
        pq_start = dt.date(ref_date.year - 1, 10, 1)
    else:
        pq_start = dt.date(ref_date.year, (q - 2) * 3 + 1, 1)
    pq_end = q_start - dt.timedelta(days=1)
    return q_start.isoformat(), pq_start.isoformat(), pq_end.isoformat()


def load_or_fetch_symbol_bars(
    symbol: str,
    include_intraday: bool = True,
    force_live: bool = False,
    sess: Optional[requests.Session] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, str]:
    sym = symbol.strip().upper().replace(".", "-")
    core_1d = CORE_RAW_DIR / f"{sym}_1d.json"
    core_1h = CORE_RAW_DIR / f"{sym}_1h.json"
    core_15m = CORE_RAW_DIR / f"{sym}_15m.json"

    if not force_live and core_1d.exists() and (not include_intraday or (core_1h.exists() and core_15m.exists())):
        n1d = json.loads(core_1d.read_text(encoding="utf-8"))
        n1h = json.loads(core_1h.read_text(encoding="utf-8")) if (include_intraday and core_1h.exists()) else None
        n15 = json.loads(core_15m.read_text(encoding="utf-8")) if (include_intraday and core_15m.exists()) else None
        return yahoo_node_to_df(n1d, False), yahoo_node_to_df(n1h, True), yahoo_node_to_df(n15, True), "core_cache"

    LIVE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = LIVE_CACHE_DIR / f"{sym}_{'full' if include_intraday else '1d'}.json"
    if not force_live and cache_file.exists():
        age = time.time() - cache_file.stat().st_mtime
        if age <= LIVE_CACHE_TTL_SECONDS:
            blob = json.loads(cache_file.read_text(encoding="utf-8"))
            return (
                yahoo_node_to_df(blob.get("n1d"), False),
                yahoo_node_to_df(blob.get("n1h"), True),
                yahoo_node_to_df(blob.get("n15"), True),
                f"live_cache ({int(age // 60)}m fa)",
            )

    s = sess or requests.Session()
    n1d = fetch_yahoo_ohlcv(sym, "2y", "1d", s)
    n1h = fetch_yahoo_ohlcv(sym, "3mo", "1h", s) if include_intraday else None
    n15 = fetch_yahoo_ohlcv(sym, "60d", "15m", s) if include_intraday else None

    if n1d:
        try:
            cache_file.write_text(json.dumps({"n1d": n1d, "n1h": n1h, "n15": n15}), encoding="utf-8")
        except Exception:
            pass

    return yahoo_node_to_df(n1d, False), yahoo_node_to_df(n1h, True), yahoo_node_to_df(n15, True), "live_web"


def load_benchmark_daily_close(sym: str) -> pd.Series:
    p = CORE_RAW_DIR / f"{sym}_1d.json"
    if not p.exists():
        return pd.Series(dtype=float)
    df = yahoo_node_to_df(json.loads(p.read_text(encoding="utf-8")), False)
    if df.empty:
        return pd.Series(dtype=float)
    return pd.Series(df["close"].values, index=pd.to_datetime(df["date"]))


# =============================================================================
# 4. PURE TECHNICAL MULTI-TIMEFRAME SYMBOL ANALYSIS
# =============================================================================
def analyze_symbol(
    symbol: str,
    include_intraday: bool = True,
    force_live: bool = False,
    sess: Optional[requests.Session] = None,
) -> Dict[str, Any]:
    """Full Pure Technical Multi-Timeframe POC + AVWAP + Volume + RS Analysis."""
    sym = symbol.strip().upper().replace(".", "-")
    univ = _load_universe_lookup()
    meta = univ.get(sym, {"symbol": sym, "name": sym, "gics_sector": "Azionario USA", "sector_etf": "SPY"})

    df_1d, df_1h, df_15m, src_mode = load_or_fetch_symbol_bars(
        sym, include_intraday=include_intraday, force_live=force_live, sess=sess
    )
    if df_1d.empty or len(df_1d) < 30:
        return {"ok": False, "symbol": sym, "error": f"Nessun dato storico valido trovato su Yahoo Finance per '{sym}'."}

    last_date_str = str(df_1d["date"].iloc[-1])
    last_date = dt.date.fromisoformat(last_date_str)
    spot = round(float(df_15m["close"].iloc[-1] if not df_15m.empty else df_1d["close"].iloc[-1]), 2)
    prev_close_1d = float(df_1d["close"].iloc[-2]) if len(df_1d) >= 2 else spot
    chg_1d_pct = round(((spot / prev_close_1d) - 1.0) * 100.0, 2)

    def _ret_bars(df_x: pd.DataFrame, n_bars: int) -> float:
        if len(df_x) <= n_bars:
            return 0.0
        return round(((float(df_x["close"].iloc[-1]) / float(df_x["close"].iloc[-1 - n_bars])) - 1.0) * 100.0, 2)

    ret_5d = _ret_bars(df_1d, 5)
    ret_10d = _ret_bars(df_1d, 10)
    ret_21d = _ret_bars(df_1d, 21)
    ret_63d = _ret_bars(df_1d, 63)

    atr_val, atr_pct = compute_atr(df_1d, 14)
    rsi_1d = compute_rsi(df_1d["close"], 14)
    rsi_1h = compute_rsi(df_1h["close"], 14) if not df_1h.empty else None
    ema9_s = compute_ema(df_1d["close"], 9)
    ema21_s = compute_ema(df_1d["close"], 21)
    ema50_s = compute_ema(df_1d["close"], 50)
    ema200_s = compute_ema(df_1d["close"], min(200, len(df_1d)))
    ema9 = round(float(ema9_s.iloc[-1]), 2)
    ema21 = round(float(ema21_s.iloc[-1]), 2)
    ema50 = round(float(ema50_s.iloc[-1]), 2)
    ema200 = round(float(ema200_s.iloc[-1]), 2) if len(df_1d) >= 120 else None
    ema200_prev = float(ema200_s.iloc[-21]) if len(df_1d) > 22 else float(ema200_s.iloc[0])
    ema200_rising = bool(ema200 is not None and ema200 >= ema200_prev * 0.996)

    swing_sig = classify_swing_ema_signal(spot, ema9_s, ema21_s, atr_val)

    # Volume metrics (RVOL 1d, RVOL 3d median, Dollar Volume $M/d + 3d vs 20d comparison)
    vols_arr = df_1d["volume"].values.astype(np.float64)
    base_vol = float(np.median(vols_arr[-25:-3])) if len(vols_arr) >= 26 else float(np.mean(vols_arr[:-1]))
    if base_vol <= 0:
        base_vol = float(np.mean(vols_arr)) or 1.0
    vol_3d_med = float(np.median(vols_arr[-3:]))
    rvol_1d = round(float(vols_arr[-1] / base_vol), 2)
    rvol_3d = round(float(vol_3d_med / base_vol), 2)
    rvol_eff = max(rvol_1d, rvol_3d)
    dollar_vol_m = round((spot * float(np.mean(vols_arr[-10:]))) / 1e6, 1)
    dollar_vol_3d_m = round((spot * vol_3d_med) / 1e6, 1)
    dollar_vol_20d_m = round((spot * base_vol) / 1e6, 1)

    # Relative Strength & 60d Beta vs SPY and GICS Sector ETF
    s_close = pd.Series(df_1d["close"].values, index=pd.to_datetime(df_1d["date"]))
    spy_s = load_benchmark_daily_close("SPY")
    sec_etf = meta.get("sector_etf") or "SPY"
    sec_s = load_benchmark_daily_close(sec_etf) if sec_etf != "SPY" else spy_s

    beta_spy = 1.0
    corr_spy = 1.0
    rs_spy_10d = 0.0
    rs_spy_21d = 0.0
    rs_spy_63d = 0.0
    rs_sec_10d = 0.0
    rs_sec_21d = 0.0
    rs_sec_63d = 0.0
    sec_ret_10d = 0.0
    sec_ret_21d = 0.0
    sec_ret_63d = 0.0
    rs_series_1d: List[Optional[float]] = []

    if not spy_s.empty:
        al = pd.DataFrame({"sym": s_close, "spy": spy_s}).dropna()
        if len(al) >= 30:
            rets = al.pct_change().dropna().iloc[-63:]
            if len(rets) >= 20 and rets["spy"].var() > 1e-10:
                beta_spy = round(float(rets["sym"].cov(rets["spy"]) / rets["spy"].var()), 2)
                c_v = rets["sym"].corr(rets["spy"])
                corr_spy = round(float(c_v), 2) if pd.notna(c_v) else 0.0
            if len(al) > 10:
                rs_spy_10d = round(((al["sym"].iloc[-1] / al["sym"].iloc[-11]) - (al["spy"].iloc[-1] / al["spy"].iloc[-11])) * 100.0, 2)
            if len(al) > 21:
                rs_spy_21d = round(((al["sym"].iloc[-1] / al["sym"].iloc[-22]) - (al["spy"].iloc[-1] / al["spy"].iloc[-22])) * 100.0, 2)
            if len(al) > 63:
                rs_spy_63d = round(((al["sym"].iloc[-1] / al["sym"].iloc[-64]) - (al["spy"].iloc[-1] / al["spy"].iloc[-64])) * 100.0, 2)
            ratio_s = al["sym"] / al["spy"]
            ratio_map = {d.strftime("%Y-%m-%d"): float(v) for d, v in ratio_s.items()}
            tail_1d_dates = df_1d["date"].iloc[-260:].tolist()
            base_r = next((ratio_map[d] for d in tail_1d_dates if d in ratio_map), None)
            if base_r and base_r > 0:
                rs_series_1d = [round((ratio_map[d] / base_r) * 100.0, 2) if d in ratio_map else None for d in tail_1d_dates]

    if not sec_s.empty:
        if len(sec_s) > 10:
            sec_ret_10d = round(((float(sec_s.iloc[-1]) / float(sec_s.iloc[-11])) - 1.0) * 100.0, 2)
        if len(sec_s) > 21:
            sec_ret_21d = round(((float(sec_s.iloc[-1]) / float(sec_s.iloc[-22])) - 1.0) * 100.0, 2)
        if len(sec_s) > 63:
            sec_ret_63d = round(((float(sec_s.iloc[-1]) / float(sec_s.iloc[-64])) - 1.0) * 100.0, 2)
        if sec_etf != sym:
            al2 = pd.DataFrame({"sym": s_close, "sec": sec_s}).dropna()
            if len(al2) > 10:
                rs_sec_10d = round(((al2["sym"].iloc[-1] / al2["sym"].iloc[-11]) - (al2["sec"].iloc[-1] / al2["sec"].iloc[-11])) * 100.0, 2)
            if len(al2) > 21:
                rs_sec_21d = round(((al2["sym"].iloc[-1] / al2["sym"].iloc[-22]) - (al2["sec"].iloc[-1] / al2["sec"].iloc[-22])) * 100.0, 2)
            if len(al2) > 63:
                rs_sec_63d = round(((al2["sym"].iloc[-1] / al2["sym"].iloc[-64]) - (al2["sec"].iloc[-1] / al2["sec"].iloc[-64])) * 100.0, 2)

    # --- MULTI-TIMEFRAME VOLUME PROFILES & VIRGIN POC DETECTION ---
    q_start, pq_start, pq_end = get_quarter_bounds(last_date)
    ytd_start = f"{last_date.year}-01-01"

    vp_macro = compute_volume_profile(df_1d.iloc[-252:], num_bins=52)
    vp_6m = compute_volume_profile(df_1d.iloc[-126:], num_bins=48)
    vp_3m = compute_volume_profile(df_1d.iloc[-63:], num_bins=44)

    df_qtd = df_1d[df_1d["date"] >= q_start]
    if len(df_qtd) < 10:
        df_qtd = df_1d.iloc[-45:]
    vp_q = compute_volume_profile(df_qtd, num_bins=44)

    df_pq = df_1d[(df_1d["date"] >= pq_start) & (df_1d["date"] <= pq_end)]
    vp_pq = compute_volume_profile(df_pq, num_bins=40) if len(df_pq) >= 15 else {"valid": False}
    pq_virgin = _is_virgin_poc(vp_pq["poc"], df_1d[df_1d["date"] > pq_end]) if vp_pq.get("valid") else False

    if not df_1h.empty and len(df_1h) >= 40:
        uniq_d_1h = sorted(df_1h["date"].unique())
        m_cut = uniq_d_1h[-22] if len(uniq_d_1h) >= 22 else uniq_d_1h[0]
        pm_end_idx = max(0, len(uniq_d_1h) - 23)
        pm_start_idx = max(0, len(uniq_d_1h) - 44)
        df_m_src = df_1h[df_1h["date"] >= m_cut]
        vp_m = compute_volume_profile(df_m_src, num_bins=48)
        df_pm_src = df_1h[(df_1h["date"] >= uniq_d_1h[pm_start_idx]) & (df_1h["date"] <= uniq_d_1h[pm_end_idx])]
        vp_pm = compute_volume_profile(df_pm_src, num_bins=40) if len(df_pm_src) >= 30 else {"valid": False}
        pm_virgin = _is_virgin_poc(vp_pm["poc"], df_m_src) if vp_pm.get("valid") else False
    else:
        df_m_src = df_1d.iloc[-22:]
        vp_m = compute_volume_profile(df_m_src, num_bins=40)
        df_pm_src = df_1d.iloc[-44:-22] if len(df_1d) >= 45 else pd.DataFrame()
        vp_pm = compute_volume_profile(df_pm_src, num_bins=36) if len(df_pm_src) >= 15 else {"valid": False}
        pm_virgin = _is_virgin_poc(vp_pm["poc"], df_m_src) if vp_pm.get("valid") else False

    if not df_15m.empty and len(df_15m) >= 50:
        uniq_d_15 = sorted(df_15m["date"].unique())
        w_cut = uniq_d_15[-6] if len(uniq_d_15) >= 6 else uniq_d_15[0]
        pw_end_idx = max(0, len(uniq_d_15) - 7)
        pw_start_idx = max(0, len(uniq_d_15) - 12)
        df_w_src = df_15m[df_15m["date"] >= w_cut]
        vp_w = compute_volume_profile(df_w_src, num_bins=44)
        df_pw_src = df_15m[(df_15m["date"] >= uniq_d_15[pw_start_idx]) & (df_15m["date"] <= uniq_d_15[pw_end_idx])]
        vp_pw = compute_volume_profile(df_pw_src, num_bins=36) if len(df_pw_src) >= 30 else {"valid": False}
        pw_virgin = _is_virgin_poc(vp_pw["poc"], df_w_src) if vp_pw.get("valid") else False
    elif not df_1h.empty and len(df_1h) >= 25:
        df_w_src = df_1h.iloc[-40:]
        vp_w = compute_volume_profile(df_w_src, num_bins=40)
        vp_pw = {"valid": False}
        pw_virgin = False
    else:
        df_w_src = df_1d.iloc[-10:]
        vp_w = compute_volume_profile(df_w_src, num_bins=32)
        vp_pw = {"valid": False}
        pw_virgin = False

    # --- PURE STRUCTURAL ANCHORED VWAPS (1M, QTD & YTD — NO MACRO EVENTS) ---
    df_1d_view = df_1d.iloc[-260:].reset_index(drop=True)
    m1_start = str(df_1d_view["date"].iloc[max(0, len(df_1d_view) - 22)])
    avwap_1m_val, avwap_1m_1d = compute_anchored_vwap_series(df_1d_view, m1_start)
    avwap_ytd_val, avwap_ytd_1d = compute_anchored_vwap_series(df_1d_view, ytd_start)
    avwap_qtd_val, avwap_qtd_1d = compute_anchored_vwap_series(df_1d_view, q_start)

    poc_mig = compute_poc_migration_steps(
        vp_macro.get("poc"), vp_6m.get("poc"), vp_q.get("poc"), vp_m.get("poc"), vp_w.get("poc"), spot, atr_val
    )

    # --- MULTI-TIMEFRAME LEVEL LADDER & CONFLUENCE CLUSTERS ---
    raw_levels: List[Dict[str, Any]] = []

    def _add_lvl(lid: str, label: str, price: Optional[float], kind: str, tf: str, color: str, virgin: bool = False) -> None:
        if price is None or price <= 0:
            return
        dist_pct = round(((price - spot) / spot) * 100.0, 2)
        dist_atr = round((price - spot) / max(atr_val, 0.01), 2)
        raw_levels.append({
            "id": lid,
            "label": label,
            "price": round(float(price), 2),
            "kind": kind,
            "tf": tf,
            "color": color,
            "virgin": virgin,
            "dist_pct": dist_pct,
            "dist_atr": dist_atr,
            "cluster_id": None,
        })

    if vp_macro.get("valid"):
        _add_lvl("poc_1y", "POC Annuale (1Y)", vp_macro["poc"], "POC", "1Y", "#0f172a")
    if vp_6m.get("valid"):
        _add_lvl("poc_6m", "POC Semestrale (6M)", vp_6m["poc"], "POC", "6M", "#475569")
    if vp_q.get("valid"):
        _add_lvl("poc_q", "POC Trimestrale (QTD)", vp_q["poc"], "POC", "QTD", "#6366f1")
        _add_lvl("vah_q", "VAH Trimestrale", vp_q["vah"], "VA", "QTD", "#818cf8")
        _add_lvl("val_q", "VAL Trimestrale", vp_q["val"], "VA", "QTD", "#818cf8")
    if vp_pq.get("valid"):
        _add_lvl("poc_pq", "POC Trim. Precedente" + (" (VIRGIN!)" if pq_virgin else ""), vp_pq["poc"], "VPOC" if pq_virgin else "POC", "Prev Q", "#a855f7", virgin=pq_virgin)
    if vp_m.get("valid"):
        _add_lvl("poc_m", "POC Mensile (Swing)", vp_m["poc"], "POC", "1M", "#0ea5e9")
        _add_lvl("vah_m", "VAH Mensile", vp_m["vah"], "VA", "1M", "#38bdf8")
        _add_lvl("val_m", "VAL Mensile", vp_m["val"], "VA", "1M", "#38bdf8")
    if vp_pm.get("valid") and pm_virgin:
        _add_lvl("poc_pm", "Virgin POC Mensile Prec.", vp_pm["poc"], "VPOC", "Prev M", "#ec4899", virgin=True)
    if vp_w.get("valid"):
        _add_lvl("poc_w", "POC Settimanale (Tattico)", vp_w["poc"], "POC", "1W", "#10b981")
    if vp_pw.get("valid") and pw_virgin:
        _add_lvl("poc_pw", "Virgin POC Sett. Prec.", vp_pw["poc"], "VPOC", "Prev W", "#f43f5e", virgin=True)

    _add_lvl("avwap_ytd", f"AVWAP YTD ({ytd_start[5:]})", avwap_ytd_val, "AVWAP", "YTD", "#d97706")
    _add_lvl("avwap_qtd", f"AVWAP Trimestre ({q_start[5:]})", avwap_qtd_val, "AVWAP", "QTD", "#f59e0b")
    _add_lvl("avwap_1m", f"AVWAP 1M ({m1_start[5:]})", avwap_1m_val, "AVWAP", "1M", "#ea580c")
    _add_lvl("ema9", "EMA 9 (Veloce · 2 sett.)", ema9, "EMA", "2W", "#8b5cf6")
    _add_lvl("ema21", "EMA 21 (Swing · 1 mese)", ema21, "EMA", "1M", "#2563eb")
    _add_lvl("ema50", "EMA 50 Daily", ema50, "EMA", "1D", "#64748b")
    if ema200:
        _add_lvl("ema200", "EMA 200 Daily", ema200, "EMA", "1D", "#475569")

    raw_levels.sort(key=lambda x: x["price"], reverse=True)
    cluster_tol = max(0.45 * atr_val, spot * 0.004)
    clusters: List[Dict[str, Any]] = []
    cid_counter = 0
    used_idx = set()
    for i in range(len(raw_levels)):
        if i in used_idx or raw_levels[i]["kind"] == "EMA":
            continue
        grp = [i]
        for j in range(i + 1, len(raw_levels)):
            if j in used_idx or raw_levels[j]["kind"] == "EMA":
                continue
            if abs(raw_levels[i]["price"] - raw_levels[j]["price"]) <= cluster_tol:
                grp.append(j)
        if len(grp) >= 2:
            cid_counter += 1
            cname = f"C{cid_counter}"
            for idx_k in grp:
                raw_levels[idx_k]["cluster_id"] = cname
                used_idx.add(idx_k)
            avg_p = round(sum(raw_levels[k]["price"] for k in grp) / len(grp), 2)
            clusters.append({
                "id": cname,
                "price": avg_p,
                "dist_pct": round(((avg_p - spot) / spot) * 100.0, 2),
                "dist_atr": round((avg_p - spot) / max(atr_val, 0.01), 2),
                "members": [raw_levels[k]["label"] for k in grp],
                "side": "RESISTENZA" if avg_p > spot else "SUPPORTO",
            })

    # --- PURE TECHNICAL ASSESSMENT (TREND x POC ZONE x VOLUME x RS) ---
    ref_vp = vp_m if vp_m.get("valid") else vp_q
    ref_poc = ref_vp["poc"]
    ref_vah = ref_vp["vah"]
    ref_val = ref_vp["val"]
    dist_poc_atr = round((spot - ref_poc) / max(atr_val, 0.01), 2)
    dist_poc_pct = round(((spot - ref_poc) / ref_poc) * 100.0, 2)

    va3m_width_pct = (
        ((vp_3m["vah"] - vp_3m["val"]) / spot) * 100.0
        if (vp_3m.get("valid") and spot > 0)
        else 20.0
    )
    poc_3m_val = vp_3m["poc"] if vp_3m.get("valid") else ref_poc
    vol_awakening = (rvol_eff >= 1.55) and (chg_1d_pct > 0.2 or ret_5d > 2.0)

    if (poc_mig["id"] == "COMPRESSION" or va3m_width_pct <= 11.0) and vol_awakening and spot >= poc_3m_val and rs_spy_21d > 0:
        trend_id = "BASE_AWAKENING"
        trend_label = "Risveglio Base"
        trend_note = (
            f"Dopo una base stretta (VA 3M {va3m_width_pct:.1f}%), il prezzo esce sopra il POC 3M (${poc_3m_val:.2f}) "
            f"con esplosione di volumi (RVOL {rvol_eff:.2f}×) e forza relativa positiva ({rs_spy_21d:+.1f}pp vs SPY)."
        )
    elif ema200 and spot > ema200 and ema200_rising and spot >= ema50 * 0.965:
        trend_id = "UPTREND"
        trend_label = "Uptrend Sano"
        trend_note = (
            f"Prezzo (${spot:.2f}) sopra EMA 200 (${ema200:.2f}, in salita) e in tenuta rispetto a EMA 50 (${ema50:.2f}): "
            f"struttura rialzista ordinata di medio-lungo periodo."
        )
    elif (poc_mig["id"] == "REVERSAL_UP" or (spot > ema50 and spot >= poc_3m_val and (avwap_qtd_val is None or spot >= avwap_qtd_val))) and (ret_21d > 2.0 or vol_awakening):
        trend_id = "RECLAIM"
        trend_label = "Reclaim Valore"
        trend_note = (
            f"Il titolo sta riconquistando le aree di valore chiave (sopra EMA 50 ${ema50:.2f} / POC 3M ${poc_3m_val:.2f}) "
            f"con recupero a 1M ({ret_21d:+.1f}%): possibile transizione da debolezza a nuova gamba rialzista."
        )
    elif (ema200 and spot < ema200 and not ema200_rising and poc_mig["id"] == "DOWN_MIGRATION") or (ema200 and spot < ema200 * 0.94 and spot < ema50 and rs_spy_63d < -6.0):
        trend_id = "SLOW_DOWNTREND"
        trend_label = "Downtrend Lento"
        trend_note = (
            f"Prezzo sotto EMA 50 (${ema50:.2f}) ed EMA 200 (${ema200:.2f}) con baricentro volumi in calo o forte sottoperformance "
            f"a 3M ({rs_spy_63d:+.1f}pp vs SPY): rimbalzi vulnerabili alle vecchie aree di volume sopra il prezzo."
        )
    else:
        trend_id = "RANGE_LATERAL"
        trend_label = "Lateralità"
        trend_note = (
            f"Prezzo in fase di transizione/consolidamento attorno alle medie (EMA 50 ${ema50:.2f}"
            + (f", EMA 200 ${ema200:.2f}" if ema200 else "")
            + "): attendere rottura decisa o accumulo sui bordi della Value Area."
        )

    va_band_tol = max(0.25 * atr_val, spot * 0.0035)
    lower_va_span = max(0.0, ref_poc - ref_val)
    if spot > ref_vah + va_band_tol:
        zone_id = "ABOVE_VAH"
        zone_label = "Sopra Value Area (Breakout / Esteso)"
    elif spot < ref_val - va_band_tol:
        zone_id = "BELOW_VAL"
        zone_label = "Sotto Value Area (Vuoto Volumi / LVN)"
    elif abs(spot - ref_val) <= max(0.55 * atr_val, lower_va_span * 0.38) or dist_poc_atr <= -1.25:
        zone_id = "AT_VAL"
        zone_label = "Fascia Bassa Value Area / Test VAL"
    else:
        zone_id = "AT_POC"
        zone_label = "Zona Equilibrio (Intorno al POC 1M)"

    supports = [lv for lv in raw_levels if lv["price"] < spot - 0.15 * atr_val]
    resists = [lv for lv in raw_levels if lv["price"] > spot + 0.15 * atr_val]
    nearest_sup = supports[0] if supports else None
    nearest_res = resists[-1] if resists else None
    virgin_pocs = [lv for lv in raw_levels if lv["virgin"]]

    near_cluster = next((cl for cl in clusters if abs(cl["dist_atr"]) <= 0.75), None)
    above_avwap_q = bool(avwap_qtd_val and spot >= avwap_qtd_val)
    near_avwap_q = bool(avwap_qtd_val and abs(spot - avwap_qtd_val) <= 0.50 * atr_val)
    strong_rs = (rs_spy_21d >= 1.5) or (rs_sec_21d >= 1.5)
    weak_rs = (rs_spy_21d <= -2.5) and (rs_spy_63d <= -2.5)

    # Pure technical setup label & signal quality (NO liquidity regime dependency)
    if trend_id == "SLOW_DOWNTREND":
        setup_tag = "Downtrend Strutturale (Attesa Base / Reclaim)"
        quality = "DEBOLE"
    elif zone_id == "ABOVE_VAH" and dist_poc_atr >= 1.8:
        setup_tag = f"Esteso Sopra VAH (+{dist_poc_atr:.1f} ATR dal POC 1M)"
        quality = "CAUTO"
    elif trend_id == "BASE_AWAKENING":
        setup_tag = f"Risveglio da Base con Volumi (RVOL {rvol_eff:.1f}×)"
        quality = "FORTE"
    elif near_cluster and abs(near_cluster["dist_atr"]) <= 0.45:
        setup_tag = f"Test Cluster {near_cluster['id']} ({len(near_cluster['members'])} livelli)"
        quality = "FORTE" if (trend_id in ("UPTREND", "RECLAIM") and not weak_rs) else "INTERESSANTE"
    elif zone_id == "AT_VAL" and trend_id in ("UPTREND", "RECLAIM"):
        setup_tag = "Pullback su Supporto VAL in Struttura Positiva"
        quality = "FORTE" if strong_rs else "INTERESSANTE"
    elif zone_id == "ABOVE_VAH":
        setup_tag = "Breakout Sopra VAH Mensile" + (" (Leader RS)" if strong_rs else "")
        quality = "FORTE" if (strong_rs and rvol_eff >= 1.25) else "INTERESSANTE"
    elif near_avwap_q:
        setup_tag = "Compressione su AVWAP Trimestrale"
        quality = "INTERESSANTE"
    elif zone_id == "BELOW_VAL":
        setup_tag = f"Sotto VAL / Vuoto di Volume ({dist_poc_atr:+.1f} ATR)"
        quality = "CAUTO"
    elif abs(dist_poc_atr) <= 0.50 and above_avwap_q:
        setup_tag = "Equilibrio Stretto su POC 1M & AVWAP Trim."
        quality = "INTERESSANTE"
    else:
        setup_tag = "Interno alla Value Area (Attesa Bordi)"
        quality = "NEUTRO"

    # Rich, human-readable, non-repetitive technical thesis points
    reasons_pro: List[str] = []
    if near_cluster:
        reasons_pro.append(
            f"Cluster multi-livello {near_cluster['id']} a ${near_cluster['price']:.2f} ({near_cluster['dist_pct']:+.1f}%): "
            f"convergono {', '.join(near_cluster['members'][:3])}."
        )
    if poc_mig["id"] in ("UP_MIGRATION", "COMPRESSION", "REVERSAL_UP"):
        reasons_pro.append(f"Migrazione POC ({poc_mig['short_it']}): {poc_mig['note_it']}")
    if rvol_3d >= 1.45 or rvol_1d >= 1.65:
        reasons_pro.append(
            f"Volumi superiori alla norma: RVOL mediano 3g a {rvol_3d:.2f}× (ultima seduta {rvol_1d:.2f}×), "
            f"controvalore medio ${dollar_vol_m:.0f}M/giorno — segnala interesse istituzionale reale."
        )
    if rs_spy_21d >= 1.5 or rs_spy_63d >= 3.0:
        reasons_pro.append(
            f"Forza Relativa favorevole: {rs_spy_21d:+.1f}pp vs SPY su 1M e {rs_spy_63d:+.1f}pp su 3M"
            + (f" ({rs_sec_21d:+.1f}pp vs settore {sec_etf})." if sec_etf != sym else ".")
        )
    if above_avwap_q and avwap_qtd_val:
        reasons_pro.append(
            f"Prezzo sopra l'AVWAP Trimestrale (${avwap_qtd_val:.2f}): chi ha comprato nel trimestre è mediamente in profitto."
        )
    if virgin_pocs:
        vp0 = min(virgin_pocs, key=lambda x: abs(x["dist_pct"]))
        reasons_pro.append(
            f"Virgin POC non ancora ritestato: {vp0['label']} a ${vp0['price']:.2f} ({vp0['dist_pct']:+.1f}%, {vp0['dist_atr']:+.1f} ATR) — potenziale calamita di prezzo."
        )
    if not reasons_pro:
        reasons_pro.append(
            f"Prezzo a {dist_poc_pct:+.1f}% ({dist_poc_atr:+.1f} ATR) dal POC mensile (${ref_poc:.2f}); RSI(14) daily = {rsi_1d or '—'}."
        )

    risks_con: List[str] = []
    if trend_id == "SLOW_DOWNTREND":
        risks_con.append(f"Struttura in Downtrend Lento: sotto EMA 200 (${ema200:.2f}) e con resistenze di volume sopra il prezzo.")
    if dist_poc_atr >= 1.8:
        risks_con.append(f"Prezzo esteso (+{dist_poc_atr:.1f} ATR sopra il POC 1M): rapporto rischio/rendimento meno favorevole per inseguire.")
    if rsi_1d and rsi_1d >= 72:
        risks_con.append(f"Ipercomprato di breve (RSI daily {rsi_1d:.0f}): elevata probabilità di rifiatamento verso VAH o EMA 20.")
    if weak_rs:
        risks_con.append(f"Sottoperformance persistente rispetto a SPY: {rs_spy_21d:+.1f}pp su 1M e {rs_spy_63d:+.1f}pp su 3M.")
    elif rs_spy_21d < -1.5 and rs_spy_63d > 2.0:
        risks_con.append(f"Rallentamento di breve ({rs_spy_21d:+.1f}pp vs SPY su 1M) all'interno di un trimestre positivo ({rs_spy_63d:+.1f}pp su 3M): monitorare tenuta dei supporti.")
    if rvol_3d < 0.75:
        risks_con.append(f"Volumi spenti negli ultimi 3 giorni (RVOL 3g {rvol_3d:.2f}×): manca ancora la conferma di partecipazione istituzionale.")
    if beta_spy >= 1.45:
        risks_con.append(f"Beta elevato verso SPY ({beta_spy:.2f}×) e volatilità ATR {atr_pct:.1f}%/giorno: calibrare la taglia della posizione.")
    if not risks_con:
        risks_con.append(f"Nessun eccesso tecnico critico rilevato (ATR {atr_pct:.1f}%/g, Beta {beta_spy:.2f}×, RSI {rsi_1d or '—'}).")

    invalidation_px = round((nearest_sup["price"] if nearest_sup else ref_val) - 0.5 * atr_val, 2)
    magnet_px = nearest_res["price"] if nearest_res else round(spot + 1.5 * atr_val, 2)

    # --- BUILD CHART PAYLOADS FOR 15m, 1h, 1d ---
    def _pack_candles(df_x: pd.DataFrame, max_bars: int, avwap_override: Optional[Dict[str, List[Optional[float]]]] = None) -> Dict[str, Any]:
        if df_x.empty:
            return {"available": False}
        sub = df_x.iloc[-max_bars:].reset_index(drop=True)
        vp_vis = compute_volume_profile(sub, num_bins=48)
        _, av_1m_s = compute_anchored_vwap_series(sub, m1_start)
        _, av_q_s = compute_anchored_vwap_series(sub, q_start)
        _, av_y_s = compute_anchored_vwap_series(sub, ytd_start)
        ema9_vals = [round(float(x), 2) for x in compute_ema(sub["close"], 9).values]
        ema21_vals = [round(float(x), 2) for x in compute_ema(sub["close"], 21).values]
        ema50_vals = [round(float(x), 2) for x in compute_ema(sub["close"], 50).values]
        vol_s = pd.Series(sub["volume"].values, dtype=float)
        vol_ma20 = [round(float(x), 0) for x in vol_s.rolling(20, min_periods=1).mean().values]
        rsi_vals = [round(float(x), 1) if pd.notna(x) else None for x in compute_rsi_series(sub["close"], 14).values]

        return {
            "available": True,
            "labels": sub["label"].tolist(),
            "dates": sub["date"].tolist(),
            "ohlc": [[round(r.open, 2), round(r.close, 2), round(r.low, 2), round(r.high, 2)] for r in sub.itertuples()],
            "volumes": [round(float(v), 0) for v in sub["volume"].values],
            "vol_ma20": vol_ma20,
            "rsi14": rsi_vals,
            "ema9": ema9_vals,
            "ema21": ema21_vals,
            "ema50": ema50_vals,
            "avwap_1m": avwap_override["m1"] if avwap_override else av_1m_s,
            "avwap_qtd": avwap_override["qtd"] if avwap_override else av_q_s,
            "avwap_ytd": avwap_override["ytd"] if avwap_override else av_y_s,
            "visible_vp": vp_vis,
        }

    charts = {
        "1d": _pack_candles(df_1d_view, 260, avwap_override={"m1": avwap_1m_1d, "ytd": avwap_ytd_1d, "qtd": avwap_qtd_1d}),
        "1h": _pack_candles(df_1h, 240) if not df_1h.empty else {"available": False},
        "15m": _pack_candles(df_15m, 260) if not df_15m.empty else {"available": False},
    }
    if charts["1d"]["available"]:
        charts["1d"]["rs_vs_spy"] = rs_series_1d if len(rs_series_1d) == len(charts["1d"]["dates"]) else []

    return {
        "ok": True,
        "symbol": sym,
        "name": meta.get("name", sym),
        "gics_sector": meta.get("gics_sector", "Azionario USA"),
        "sector_etf": sec_etf,
        "market_cap_b": meta.get("market_cap_b"),
        "asset_type": meta.get("asset_type", "USA"),
        "cap_tier": meta.get("cap_tier"),
        "source_mode": src_mode,
        "analyzed_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "last_date": last_date_str,
        "spot": spot,
        "chg_1d_pct": chg_1d_pct,
        "ret_5d_pct": ret_5d,
        "ret_10d_pct": ret_10d,
        "ret_21d_pct": ret_21d,
        "ret_63d_pct": ret_63d,
        "atr_14": atr_val,
        "atr_pct": atr_pct,
        "rsi_1d": rsi_1d,
        "rsi_1h": rsi_1h,
        "ema9": ema9,
        "ema21": ema21,
        "ema50": ema50,
        "ema200": ema200,
        "ema200_rising": ema200_rising,
        "swing_signal": swing_sig,
        "rvol_1d": rvol_1d,
        "rvol_3d": rvol_3d,
        "dollar_vol_m": dollar_vol_m,
        "dollar_vol_3d_m": dollar_vol_3d_m,
        "dollar_vol_20d_m": dollar_vol_20d_m,
        "beta_spy": beta_spy,
        "corr_spy": corr_spy,
        "rs_spy_10d_pp": rs_spy_10d,
        "rs_spy_21d_pp": rs_spy_21d,
        "rs_spy_63d_pp": rs_spy_63d,
        "rs_sector_10d_pp": rs_sec_10d,
        "rs_sector_21d_pp": rs_sec_21d,
        "rs_sector_63d_pp": rs_sec_63d,
        "sector_context": {
            "etf": sec_etf,
            "gics_sector": meta.get("gics_sector", "Azionario USA"),
            "ret_10d_pct": sec_ret_10d,
            "ret_21d_pct": sec_ret_21d,
            "ret_63d_pct": sec_ret_63d,
        },
        "profiles": {
            "macro_1y": {k: v for k, v in vp_macro.items() if k != "bins"},
            "half_year_6m": {k: v for k, v in vp_6m.items() if k != "bins"},
            "rolling_3m": {k: v for k, v in vp_3m.items() if k != "bins"},
            "quarterly": {k: v for k, v in vp_q.items() if k != "bins"},
            "prior_q": {**{k: v for k, v in vp_pq.items() if k != "bins"}, "virgin": pq_virgin} if vp_pq.get("valid") else {"valid": False},
            "monthly": {k: v for k, v in vp_m.items() if k != "bins"},
            "prior_m": {**{k: v for k, v in vp_pm.items() if k != "bins"}, "virgin": pm_virgin} if vp_pm.get("valid") else {"valid": False},
            "weekly": {k: v for k, v in vp_w.items() if k != "bins"},
            "prior_w": {**{k: v for k, v in vp_pw.items() if k != "bins"}, "virgin": pw_virgin} if vp_pw.get("valid") else {"valid": False},
        },
        "poc_migration": poc_mig,
        "avwaps": {
            "m1": {"date": m1_start, "value": avwap_1m_val},
            "ytd": {"date": ytd_start, "value": avwap_ytd_val},
            "qtd": {"date": q_start, "value": avwap_qtd_val},
        },
        "ladder": raw_levels,
        "clusters": clusters,
        "assessment": {
            "trend_id": trend_id,
            "trend_label_it": trend_label,
            "trend_note_it": trend_note,
            "zone_id": zone_id,
            "zone_label_it": zone_label,
            "dist_monthly_poc_pct": dist_poc_pct,
            "dist_monthly_poc_atr": dist_poc_atr,
            "setup_tag_it": setup_tag,
            "quality": quality,
            "reasons_pro": reasons_pro,
            "risks_con": risks_con,
            "invalidation_px": invalidation_px,
            "magnet_px": magnet_px,
            "nearest_support": nearest_sup,
            "nearest_resistance": nearest_res,
        },
        "charts": charts,
    }


def build_core_snapshot() -> Dict[str, Any]:
    """Build screener_core.json with pre-computed 5 U.S. ETFs + 11 GICS Sector ETFs + S&P 500 catalog."""
    precomputed: Dict[str, Any] = {}
    for sym in CORE_MULTI_TF:
        precomputed[sym] = analyze_symbol(sym, include_intraday=True, force_live=False)

    etf_rows: List[Dict[str, Any]] = []
    for sym in CORE_SCAN_LIST:
        res = precomputed[sym] if sym in precomputed else analyze_symbol(sym, include_intraday=False, force_live=False)
        if not res.get("ok"):
            continue
        asm = res["assessment"]
        pm = res["profiles"]["monthly"]
        pq = res["profiles"]["quarterly"]
        etf_rows.append({
            "symbol": res["symbol"],
            "name": res["name"],
            "gics_sector": res["gics_sector"],
            "sector_etf": res["sector_etf"],
            "spot": res["spot"],
            "chg_1d_pct": res["chg_1d_pct"],
            "ret_10d_pct": res["ret_10d_pct"],
            "ret_21d_pct": res["ret_21d_pct"],
            "ret_63d_pct": res["ret_63d_pct"],
            "rs_spy_10d_pp": res["rs_spy_10d_pp"],
            "rs_spy_21d_pp": res["rs_spy_21d_pp"],
            "rs_spy_63d_pp": res["rs_spy_63d_pp"],
            "ema9": res["ema9"],
            "ema21": res["ema21"],
            "swing_id": res["swing_signal"]["id"],
            "swing_short_it": res["swing_signal"]["short_it"],
            "swing_tone": res["swing_signal"]["tone"],
            "beta_spy": res["beta_spy"],
            "atr_pct": res["atr_pct"],
            "rsi_1d": res["rsi_1d"],
            "rvol_1d": res["rvol_1d"],
            "rvol_3d": res["rvol_3d"],
            "dollar_vol_m": res["dollar_vol_m"],
            "dollar_vol_3d_m": res["dollar_vol_3d_m"],
            "dollar_vol_20d_m": res["dollar_vol_20d_m"],
            "poc_1y": res["profiles"]["macro_1y"].get("poc"),
            "poc_6m": res["profiles"]["half_year_6m"].get("poc"),
            "poc_3m": res["profiles"]["rolling_3m"].get("poc"),
            "poc_m": pm.get("poc"),
            "vah_m": pm.get("vah"),
            "val_m": pm.get("val"),
            "poc_q": pq.get("poc"),
            "avwap_qtd": res["avwaps"]["qtd"]["value"],
            "dist_poc_pct": asm["dist_monthly_poc_pct"],
            "dist_poc_atr": asm["dist_monthly_poc_atr"],
            "trend_id": asm["trend_id"],
            "trend_label_it": asm["trend_label_it"],
            "mig_id": res["poc_migration"]["id"],
            "mig_short_it": res["poc_migration"]["short_it"],
            "zone_label_it": asm["zone_label_it"],
            "setup_tag_it": asm["setup_tag_it"],
            "quality": asm["quality"],
            "cluster_count": len(res["clusters"]),
            "invalidation_px": asm["invalidation_px"],
            "magnet_px": asm["magnet_px"],
        })

    qual_ord = {"FORTE": 0, "INTERESSANTE": 1, "NEUTRO": 2, "CAUTO": 3, "DEBOLE": 4}
    etf_rows.sort(key=lambda r: (qual_ord.get(r["quality"], 9), -r["rs_spy_21d_pp"]))

    universe = json.loads(UNIVERSE_PATH.read_text(encoding="utf-8")) if UNIVERSE_PATH.exists() else {"count": 0, "companies": [], "core_benchmarks": []}
    compact_companies = [
        {"s": c["symbol"], "n": c["name"], "g": c["gics_sector"], "e": c["sector_etf"]}
        for c in universe.get("companies", [])
    ]

    payload = {
        "metadata": {
            "built_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "today_iso": dt.date.today().isoformat(),
            "spy_last_date": precomputed.get("SPY", {}).get("last_date"),
            "core_precomputed": CORE_MULTI_TF,
        },
        "precomputed": precomputed,
        "core_etfs": etf_rows,
        "universe": {
            "count": universe.get("count", 0),
            "core_benchmarks": universe.get("core_benchmarks", []),
            "companies": compact_companies,
        },
    }

    PROC_DIR.mkdir(parents=True, exist_ok=True)
    out_path = PROC_DIR / "screener_core.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"[screener-core] Built {out_path.name} ({out_path.stat().st_size / 1024:.0f} KB) | SPY={precomputed.get('SPY', {}).get('spot')} | ETFs={len(etf_rows)}")
    return payload


if __name__ == "__main__":
    build_core_snapshot()
