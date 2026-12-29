#!/usr/bin/env python3
"""
Cloud-native orchestrator for Stock Screener USA & ADR (>= $10B) on Antigravity Remote Agents.

Commands:
  python3 engine/cloud_pipeline.py prepare
      1. Downloads rolling 5Y SQLite cache (`us_universe_ohlcv.sqlite.gz`) from GitHub Release `data-cache`
         if available (works via public download, Antigravity Network Secret, or GITHUB_TOKEN).
      2. Restores `daily_scores` multi-day persistence from `persistence/daily_scores_history.json.gz`
         so score persistence is never lost even on a cold DB rebuild.
      3. Runs `engine/radar_engine.py` (delta OHLCV sync + >5Y FIFO tail prune + Multi-POC 5Y/3Y/1Y
         + Target/Stop levels + 10-session persistence).
      4. Exports compact `persistence/daily_scores_history.json.gz` (~75 KB) for git tracking.
      5. Writes `engine_data/processed/brief_inputs.json` with `status: READY | ALREADY_EXISTS`.

  python3 engine/cloud_pipeline.py publish --md reports/daily/<YYYY-MM-DD>_screener_brief.md [--no-push]
      1. Ensures Markdown starts cleanly from `## 1.` and updates `reports/daily/LATEST_SCREENER_BRIEF.md`.
      2. Renders executive HTML to `reports/daily/<date>_screener_brief.html`,
         `reports/daily/LATEST_SCREENER_BRIEF.html`, and root `report.html`.
      3. Rebuilds `data/mobile_bundle.json` for the Cloudflare Workers iPhone PWA.
      4. Commits and pushes updated report/bundle/persistence to `origin/main` (auto-deploys Cloudflare).
      5. Compresses (`VACUUM` + `gzip -6`) and uploads rolling 5Y SQLite to GitHub Release `data-cache`
         (non-fatal if GitHub Releases write auth is not configured yet).
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

ROOT = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT / "engine"
PROC_DIR = ROOT / "engine_data" / "processed"
RADAR_DB = PROC_DIR / "us_universe_ohlcv.sqlite"
RADAR_JSON = PROC_DIR / "screener_radar.json"
BRIEF_INPUTS_JSON = PROC_DIR / "brief_inputs.json"

REPORTS_DIR = ROOT / "reports" / "daily"
LATEST_MD = REPORTS_DIR / "LATEST_SCREENER_BRIEF.md"
LATEST_HTML = REPORTS_DIR / "LATEST_SCREENER_BRIEF.html"
ROOT_REPORT_HTML = ROOT / "report.html"

PWA_DATA_DIR = ROOT / "data"
BUNDLE_JSON = PWA_DATA_DIR / "mobile_bundle.json"

PERSIST_DIR = ROOT / "persistence"
PERSIST_GZ = PERSIST_DIR / "daily_scores_history.json.gz"

DEFAULT_REPO = os.environ.get("SCREENER_GH_REPO", "lambertidavide1995-byte/stock-screener-mobile")
CACHE_TAG = "data-cache"
CACHE_ASSET_NAME = "us_universe_ohlcv.sqlite.gz"

sys.path.insert(0, str(ENGINE_DIR))


def _gh_headers(accept: str = "application/vnd.github+json") -> Dict[str, str]:
    headers = {
        "Accept": accept,
        "User-Agent": "StockScreener-CloudPipeline/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if tok.strip():
        headers["Authorization"] = f"Bearer {tok.strip()}"
    return headers


def _detect_repo_slug() -> str:
    try:
        p = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=5,
        )
        url = (p.stdout or "").strip()
        m = re.search(r"github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$", url)
        if m:
            return m.group(1)
    except Exception:
        pass
    return DEFAULT_REPO


def download_sqlite_cache(repo: str) -> bool:
    """Downloads rolling 5Y SQLite from GitHub Release `data-cache` if available."""
    if RADAR_DB.exists() and RADAR_DB.stat().st_size > 10_000_000:
        print(f"[cloud-cache] Local SQLite already present ({RADAR_DB.stat().st_size / 1048576:.1f} MB), skipping download.")
        return True

    PROC_DIR.mkdir(parents=True, exist_ok=True)
    api_url = f"https://api.github.com/repos/{repo}/releases/tags/{CACHE_TAG}"
    try:
        r = requests.get(api_url, headers=_gh_headers(), timeout=20)
        if r.status_code != 200:
            print(f"[cloud-cache] Release '{CACHE_TAG}' not found or inaccessible (HTTP {r.status_code}); will build 5Y DB cleanly.")
            return False
        rel = r.json()
        assets = rel.get("assets") or []
        asset = next((a for a in assets if a.get("name") == CACHE_ASSET_NAME), None)
        if not asset:
            print(f"[cloud-cache] Asset '{CACHE_ASSET_NAME}' missing in release '{CACHE_TAG}'.")
            return False

        # Prefer API asset URL with octet-stream so private repos + Network Secret auth both work
        dl_url = asset.get("url") or asset.get("browser_download_url")
        dl_headers = _gh_headers(accept="application/octet-stream")
        print(f"[cloud-cache] Downloading {CACHE_ASSET_NAME} ({asset.get('size', 0) / 1048576:.1f} MB)...")
        with requests.get(dl_url, headers=dl_headers, stream=True, timeout=180, allow_redirects=True) as dr:
            if dr.status_code != 200:
                print(f"[cloud-cache] Download failed (HTTP {dr.status_code}).")
                return False
            gz_tmp = PROC_DIR / (CACHE_ASSET_NAME + ".tmp")
            with open(gz_tmp, "wb") as f:
                for chunk in dr.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        f.write(chunk)

        db_tmp = PROC_DIR / "us_universe_ohlcv.sqlite.tmp"
        with gzip.open(gz_tmp, "rb") as fin, open(db_tmp, "wb") as fout:
            shutil.copyfileobj(fin, fout, length=1024 * 512)
        gz_tmp.unlink(missing_ok=True)
        os.replace(db_tmp, RADAR_DB)
        print(f"[cloud-cache] Restored 5Y SQLite ({RADAR_DB.stat().st_size / 1048576:.1f} MB).")
        return True
    except Exception as e:
        print(f"[cloud-cache] Download skipped ({type(e).__name__}: {e}).")
        return False


def upload_sqlite_cache(repo: str) -> bool:
    """Compacts & uploads rolling 5Y SQLite to GitHub Release `data-cache` (replacing prior asset)."""
    if not RADAR_DB.exists():
        print("[cloud-cache] No SQLite DB to upload.")
        return False

    headers = _gh_headers()
    api_base = f"https://api.github.com/repos/{repo}/releases"
    try:
        # 1. Check or create release `data-cache`
        r = requests.get(f"{api_base}/tags/{CACHE_TAG}", headers=headers, timeout=20)
        if r.status_code == 404:
            create_payload = {
                "tag_name": CACHE_TAG,
                "name": "Rolling 5Y OHLCV Cache",
                "body": "Automated rolling 5-year FIFO SQLite cache for Stock Screener Cloud Automation.",
                "draft": False,
                "prerelease": False,
            }
            cr = requests.post(api_base, headers=headers, json=create_payload, timeout=20)
            if cr.status_code not in (200, 201):
                print(
                    f"[cloud-cache] Release upload skipped (HTTP {cr.status_code} creating release; "
                    "add GitHub Network Secret or GITHUB_TOKEN with Contents:write for 25s delta-sync)."
                )
                return False
            rel = cr.json()
        elif r.status_code == 200:
            rel = r.json()
        else:
            print(f"[cloud-cache] Release lookup returned HTTP {r.status_code}; skipping cache upload.")
            return False

        # 2. Compact a clean snapshot copy via VACUUM + gzip-6
        with tempfile.TemporaryDirectory() as td:
            snap_db = Path(td) / "us_universe_ohlcv.sqlite"
            gz_path = Path(td) / CACHE_ASSET_NAME
            src_conn = sqlite3.connect(str(RADAR_DB))
            dst_conn = sqlite3.connect(str(snap_db))
            src_conn.backup(dst_conn)
            src_conn.close()
            dst_conn.execute("PRAGMA journal_mode=DELETE;")
            dst_conn.execute("VACUUM;")
            dst_conn.close()

            with open(snap_db, "rb") as fin, gzip.open(gz_path, "wb", compresslevel=6) as fout:
                shutil.copyfileobj(fin, fout, length=1024 * 512)
            gz_size = gz_path.stat().st_size
            print(f"[cloud-cache] Prepared {CACHE_ASSET_NAME} ({gz_size / 1048576:.1f} MB).")

            # 3. Delete existing asset with same name before uploading fresh one
            for a in rel.get("assets") or []:
                if a.get("name") == CACHE_ASSET_NAME:
                    del_r = requests.delete(a["url"], headers=headers, timeout=20)
                    if del_r.status_code not in (200, 204):
                        print(
                            f"[cloud-cache] Release upload skipped (HTTP {del_r.status_code} deleting old asset; "
                            "GitHub write auth required)."
                        )
                        return False

            upload_tmpl = rel.get("upload_url", "")
            upload_base = upload_tmpl.split("{")[0]
            upload_url = f"{upload_base}?name={CACHE_ASSET_NAME}"
            up_headers = _gh_headers()
            up_headers["Content-Type"] = "application/gzip"
            up_headers["Content-Length"] = str(gz_size)
            with open(gz_path, "rb") as fh:
                ur = requests.post(upload_url, headers=up_headers, data=fh, timeout=240)
            if ur.status_code in (200, 201):
                print(f"[cloud-cache] Uploaded fresh {CACHE_ASSET_NAME} ({gz_size / 1048576:.1f} MB) to release '{CACHE_TAG}'.")
                return True
            print(f"[cloud-cache] Upload skipped (HTTP {ur.status_code}: {ur.text[:200]}).")
            return False
    except Exception as e:
        print(f"[cloud-cache] Upload skipped ({type(e).__name__}: {e}).")
        return False


def restore_daily_scores_from_git() -> int:
    """Seeds `daily_scores` in SQLite from git-tracked `persistence/daily_scores_history.json.gz`."""
    if not PERSIST_GZ.exists():
        return 0
    import radar_engine as re_mod

    PROC_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(RADAR_DB))
    re_mod._init_db(conn)
    existing = conn.execute("SELECT COUNT(*) FROM daily_scores").fetchone()[0]
    if existing >= 5000:
        conn.close()
        return 0

    try:
        with gzip.open(PERSIST_GZ, "rt", encoding="utf-8") as f:
            payload = json.load(f)
        rows = payload.get("rows") or []
        if rows:
            conn.executemany(
                """
                INSERT OR IGNORE INTO daily_scores
                (symbol, obs_date, score, is_interesting, mig, trend, zone, close, rs1m, rvol_eff)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.commit()
            print(f"[cloud-persist] Restored {len(rows)} historical daily_scores rows from {PERSIST_GZ.name}.")
        conn.close()
        return len(rows)
    except Exception as e:
        conn.close()
        print(f"[cloud-persist] Restore skipped ({type(e).__name__}: {e}).")
        return 0


def export_daily_scores_to_git(max_sessions: int = 15) -> int:
    """Exports last `max_sessions` trading days of `daily_scores` to compact gzipped JSON (~75 KB)."""
    if not RADAR_DB.exists():
        return 0
    PERSIST_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(RADAR_DB))
    dates = [
        r[0]
        for r in conn.execute(
            "SELECT DISTINCT obs_date FROM daily_scores ORDER BY obs_date DESC LIMIT ?",
            (max_sessions,),
        ).fetchall()
    ]
    if not dates:
        conn.close()
        return 0
    dates.sort()
    ph = ",".join("?" for _ in dates)
    rows = conn.execute(
        f"""
        SELECT symbol, obs_date, score, is_interesting, mig, trend, zone, close, rs1m, rvol_eff
        FROM daily_scores
        WHERE obs_date IN ({ph})
        ORDER BY obs_date ASC, symbol ASC
        """,
        dates,
    ).fetchall()
    conn.close()

    payload = {
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sessions": dates,
        "rows": rows,
    }
    with gzip.open(PERSIST_GZ, "wt", encoding="utf-8", compresslevel=6) as f:
        json.dump(payload, f, separators=(",", ":"), ensure_ascii=False)
    print(f"[cloud-persist] Exported {len(rows)} rows across {len(dates)} sessions -> {PERSIST_GZ.name} ({PERSIST_GZ.stat().st_size // 1024} KB).")
    return len(rows)


def _strip_preamble_before_sec1(md_text: str) -> str:
    m = re.search(r"(?m)^##\s*1\.", md_text)
    if m and m.start() > 0:
        return md_text[m.start():].lstrip()
    return md_text


def build_mobile_bundle() -> Dict[str, Any]:
    import render_daily_report as rdr

    PWA_DATA_DIR.mkdir(parents=True, exist_ok=True)
    radar = json.loads(RADAR_JSON.read_text(encoding="utf-8")) if RADAR_JSON.exists() else {}
    meta = radar.get("metadata", {})
    summ = radar.get("summary", {})
    rows = radar.get("rows", [])

    top_rows = [r for r in rows if r.get("int") == 1]
    top_rows.sort(key=lambda r: (r.get("sc", 0), r.get("rs1m", 0)), reverse=True)
    top_rows = top_rows[:12]

    persistent_rows = summ.get("persistent_top", [])[:20]

    brief_html = ""
    if LATEST_MD.exists():
        brief_html = rdr.md_to_html(LATEST_MD.read_text(encoding="utf-8"))

    core_payload = {
        "meta": {
            "latest_bar_date": meta.get("latest_bar_date", ""),
            "built_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "history_window_years": meta.get("history_window_years", 5),
            "persistence_sessions": meta.get("persistence_sessions", 0),
            "analyzed_count": summ.get("analyzed_count", 0),
            "interesting_count": summ.get("interesting_count", 0),
        },
        "sector_etfs": meta.get("sector_etfs", {}),
        "by_migration": summ.get("by_migration", {}),
        "top_rows": top_rows,
        "persistent_rows": persistent_rows,
        "brief_html": brief_html,
    }
    h = hashlib.sha256(
        json.dumps(
            {
                "d": core_payload["meta"]["latest_bar_date"],
                "t": len(top_rows),
                "b": brief_html[:4000],
                "p": persistent_rows[:5],
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:12]
    core_payload["meta"]["dataHash"] = h

    BUNDLE_JSON.write_text(json.dumps(core_payload, ensure_ascii=False), encoding="utf-8")
    print(
        f"[cloud-pwa] Built {BUNDLE_JSON.name} ({BUNDLE_JSON.stat().st_size // 1024} KB, "
        f"hash={h}, top={len(top_rows)}, pers={len(persistent_rows)})"
    )
    return core_payload


def cmd_prepare(recompute_only: bool = False, skip_cache_download: bool = False) -> int:
    import radar_engine as re_mod

    repo = _detect_repo_slug()
    if not skip_cache_download:
        download_sqlite_cache(repo)
    restore_daily_scores_from_git()

    if recompute_only:
        re_mod.build_radar_snapshot()
    else:
        res = re_mod.sync_universe_and_fetch_ohlcv(
            progress_cb=lambda s, t, m: print(f"[{s}/{t}] {m}")
        )
        print("[cloud-radar] Sync result:", {k: v for k, v in res.items() if k != "summary"})

    export_daily_scores_to_git()

    radar = json.loads(RADAR_JSON.read_text(encoding="utf-8"))
    meta = radar.get("metadata", {})
    summ = radar.get("summary", {})
    rows = radar.get("rows", [])
    latest_date = str(meta.get("latest_bar_date") or "")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    target_md = REPORTS_DIR / f"{latest_date}_screener_brief.md"
    existing_briefs = sorted(
        p for p in REPORTS_DIR.glob("*_screener_brief.md") if p.name != target_md.name
    )
    prev_brief = str(existing_briefs[-1].relative_to(ROOT)) if existing_briefs else ""

    status = "ALREADY_EXISTS" if (latest_date and target_md.exists()) else "READY"

    top12 = [r for r in rows if r.get("int") == 1]
    top12.sort(key=lambda r: (r.get("sc", 0), r.get("rs1m", 0)), reverse=True)
    top12 = top12[:12]

    digest = {
        "status": status,
        "latest_bar_date": latest_date,
        "target_md_path": f"reports/daily/{latest_date}_screener_brief.md" if latest_date else "",
        "prev_brief_path": prev_brief,
        "metadata": {
            "latest_bar_date": latest_date,
            "history_window_years": meta.get("history_window_years", 5),
            "persistence_sessions": meta.get("persistence_sessions", 0),
            "persistence_dates": meta.get("persistence_dates", []),
            "sector_etfs": meta.get("sector_etfs", {}),
        },
        "summary": {
            "analyzed_count": summ.get("analyzed_count", 0),
            "interesting_count": summ.get("interesting_count", 0),
            "by_migration": summ.get("by_migration", {}),
            "by_trend": summ.get("by_trend", {}),
            "by_zone": summ.get("by_zone", {}),
            "entrants": summ.get("entrants", [])[:20],
            "exits": summ.get("exits", [])[:20],
        },
        "top12": top12,
        "persistent_top15": summ.get("persistent_top", [])[:15],
    }
    BRIEF_INPUTS_JSON.write_text(json.dumps(digest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[cloud-prepare] status={status} | latest_bar_date={latest_date} | "
        f"top12={len(top12)} | persistent={len(digest['persistent_top15'])} | "
        f"inputs={BRIEF_INPUTS_JSON.relative_to(ROOT)}"
    )
    return 0


def _run_git(args: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["git"] + args, cwd=str(ROOT), capture_output=True, text=True)


def cmd_publish(md_arg: str, no_push: bool = False, no_cache_upload: bool = False) -> int:
    import render_daily_report as rdr

    md_path = Path(md_arg)
    if not md_path.is_absolute():
        md_path = (ROOT / md_path).resolve()
    if not md_path.exists():
        print(f"[cloud-publish] ERROR: Markdown file not found: {md_path}", file=sys.stderr)
        return 1

    raw_md = md_path.read_text(encoding="utf-8")
    clean_md = _strip_preamble_before_sec1(raw_md)
    if clean_md != raw_md:
        md_path.write_text(clean_md, encoding="utf-8")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    LATEST_MD.write_text(clean_md, encoding="utf-8")

    out_html = md_path.with_suffix(".html")
    rdr.build_html(md_path, out_html, LATEST_HTML)
    shutil.copy2(LATEST_HTML, ROOT_REPORT_HTML)
    print(f"[cloud-publish] Updated {ROOT_REPORT_HTML.name} ({ROOT_REPORT_HTML.stat().st_size // 1024} KB).")

    bundle = build_mobile_bundle()
    export_daily_scores_to_git()

    if not no_push:
        if not _run_git(["config", "user.name"]).stdout.strip():
            _run_git(["config", "user.name", "Stock Screener Cloud Bot"])
        if not _run_git(["config", "user.email"]).stdout.strip():
            _run_git(["config", "user.email", "screener-cloud@local"])

        stage_paths = [
            "data/mobile_bundle.json",
            "report.html",
            "reports/daily",
        ]
        if PERSIST_GZ.exists():
            stage_paths.append("persistence/daily_scores_history.json.gz")
        _run_git(["add"] + stage_paths)

        st = _run_git(["status", "--porcelain"]).stdout.strip()
        if st:
            date_lbl = bundle["meta"].get("latest_bar_date") or dt.date.today().isoformat()
            h = bundle["meta"].get("dataHash", "")
            c = _run_git(["commit", "-m", f"Sync Screener Brief {date_lbl} ({h})"])
            if c.returncode != 0:
                print(f"[cloud-publish] git commit failed: {(c.stderr or c.stdout).strip()}", file=sys.stderr)
                return 1
            # Rebase safely in case another commit landed
            _run_git(["pull", "--rebase", "--autostash", "origin", "main"])
            p = _run_git(["push", "origin", "main"])
            if p.returncode != 0:
                print(f"[cloud-publish] git push failed: {(p.stderr or p.stdout).strip()}", file=sys.stderr)
                return 1
            print("[cloud-publish] Pushed to origin/main! Cloudflare Workers will deploy within ~20s.")
        else:
            print("[cloud-publish] Working tree clean; nothing to push.")

    if not no_cache_upload:
        repo = _detect_repo_slug()
        upload_sqlite_cache(repo)

    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Cloud pipeline for Stock Screener USA & ADR")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prepare", help="Download 5Y cache, run radar_engine, build brief_inputs.json")
    p_prep.add_argument("--recompute-only", action="store_true", help="Skip Yahoo/TV network fetch and recompute from SQLite")
    p_prep.add_argument("--skip-cache-download", action="store_true", help="Do not download SQLite cache from GitHub Release")

    p_pub = sub.add_parser("publish", help="Render HTML + PWA bundle, push to GitHub/Cloudflare, upload 5Y cache")
    p_pub.add_argument("--md", required=True, help="Path to daily Markdown brief")
    p_pub.add_argument("--no-push", action="store_true", help="Skip git commit/push")
    p_pub.add_argument("--no-cache-upload", action="store_true", help="Skip GitHub Release SQLite upload")

    args = ap.parse_args()
    if args.cmd == "prepare":
        return cmd_prepare(
            recompute_only=args.recompute_only,
            skip_cache_download=args.skip_cache_download,
        )
    if args.cmd == "publish":
        return cmd_publish(
            md_arg=args.md,
            no_push=args.no_push,
            no_cache_upload=args.no_cache_upload,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
