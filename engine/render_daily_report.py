#!/usr/bin/env python3
"""
Executive, Modern-Web-Guidance-compliant HTML Report builder for Stock Screener Daily Brief.

Features:
- Starts cleanly from Section 1 ("1. Riepilogo Universo & Breadth Tecnica") down,
  with only a slim 1-line sticky utility bar (title, section quick-jump, theme toggle).
- Emerald & Slate institutional palette matching the desktop Stock Screener app.
- Light/dark theme support (<meta name="color-scheme">, :root color-scheme, manual toggle).
- Accessible typography (rem units, tabular-nums, text-wrap: balance/pretty, 76ch prose cap).
- Accessible sortable tables (<button aria-description="Sortable"> inside <th scope="col">,
  aria-sort, Intl.Collator + numeric parsing, DOM row move without innerHTML rebuild,
  role="status" live announcements, sticky first column & sticky thead).
- Automatic semantic pill styling for persistence badges (ROCCIA / CONFERMATO) and
  non-color + color cues for downside break limits and upside targets.
"""

from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent
RADAR_JSON = ROOT / "engine_data" / "processed" / "screener_radar.json"
DAILY_DIR = ROOT / "reports" / "daily"


def slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return clean[:48] or "sec"


def inline_md(text: str) -> str:
    esc = html.escape(text)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", esc)
    esc = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', esc)
    # Semantic badge polish (color + symbol, WCAG 1.4.1)
    esc = esc.replace("<code>ROCCIA</code>", '<span class="pill pill-rock">★ ROCCIA</span>')
    esc = esc.replace("<code>CONFERMATO</code>", '<span class="pill pill-conf">● CONFERMATO</span>')
    esc = esc.replace("<code>IN RAFF.</code>", '<span class="pill pill-warn">▲ IN RAFF.</span>')
    esc = esc.replace("<code>IN RAFFORZAMENTO</code>", '<span class="pill pill-warn">▲ IN RAFF.</span>')
    esc = esc.replace("<code>NUOVO PICCO</code>", '<span class="pill pill-peak">⚡ NUOVO PICCO</span>')
    esc = esc.replace("<code>UP_MIGRATION</code>", '<span class="pill pill-up">↑ UP_MIGRATION</span>')
    esc = esc.replace("<code>REVERSAL_UP</code>", '<span class="pill pill-conf">↺ REVERSAL_UP</span>')
    esc = esc.replace("<code>COMPRESSION</code>", '<span class="pill pill-warn">≈ COMPRESSION</span>')
    esc = esc.replace("<code>DOWN_MIGRATION</code>", '<span class="pill pill-down">↓ DOWN_MIGRATION</span>')
    return esc


def trim_before_section_1(md_text: str) -> str:
    lines = md_text.splitlines()
    for idx, ln in enumerate(lines):
        if re.match(r"^##\s+", ln.strip()):
            return "\n".join(lines[idx:])
    return md_text


def _numeric_sort_key(raw: str) -> Tuple[bool, str]:
    """Extract leading signed numeric value for accurate numeric sorting."""
    plain = re.sub(r"[`*_]", "", raw).strip()
    m = re.search(r"([+\-−]?\$?\d[\d,\.]*)", plain)
    if not m:
        return False, plain
    num_s = m.group(1).replace("$", "").replace(",", "").replace("−", "-")
    try:
        float(num_s)
        return True, num_s
    except ValueError:
        return False, plain


def _infer_col_type(col_vals: List[str]) -> str:
    if not col_vals:
        return "text"
    hits = sum(1 for v in col_vals if _numeric_sort_key(v)[0])
    return "number" if hits >= max(1, int(len(col_vals) * 0.7)) else "text"


def md_to_html_with_toc(md_text: str) -> Tuple[str, List[Tuple[str, str]]]:
    lines = trim_before_section_1(md_text).splitlines()
    out: List[str] = []
    toc: List[Tuple[str, str]] = []
    i = 0
    in_ul = False
    in_ol = False
    tbl_idx = 0
    card_open = False

    def close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    def close_card() -> None:
        nonlocal card_open
        if card_open:
            out.append("</article>")
            card_open = False

    while i < len(lines):
        s = lines[i].strip()
        if not s:
            close_lists()
            i += 1
            continue
        if s in ("---", "***", "___"):
            close_lists()
            close_card()
            out.append("<hr>")
            i += 1
            continue
        m_h = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m_h:
            close_lists()
            lvl = len(m_h.group(1))
            title_raw = m_h.group(2).strip()
            if lvl == 2:
                close_card()
                sid = slugify(title_raw)
                short_lbl = re.sub(r"^\d+[A-Z]?\.\s*", "", title_raw)
                short_lbl = short_lbl.split("(")[0].strip()
                if len(short_lbl) > 24:
                    short_lbl = short_lbl[:23].rstrip() + "…"
                toc.append((sid, short_lbl))
                out.append(f'<h2 id="{sid}">{inline_md(title_raw)}</h2>')
            elif lvl == 3 and re.match(r"^\d+\.\s+\*\*[A-Z0-9.\-]+\*\*", title_raw):
                close_card()
                out.append('<article class="setup-card">')
                out.append(f"<h3>{inline_md(title_raw)}</h3>")
                card_open = True
            else:
                close_card()
                out.append(f"<h{lvl}>{inline_md(title_raw)}</h{lvl}>")
            i += 1
            continue
        if "|" in s and i + 1 < len(lines) and re.match(r"^\|?[\s:\-]+\|[\s:\-|]+$", lines[i + 1].strip()):
            close_lists()
            headers = [c.strip() for c in s.strip("|").split("|")]
            i += 2
            body_rows = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                row_cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                while len(row_cells) < len(headers):
                    row_cells.append("")
                body_rows.append(row_cells[: len(headers)])
                i += 1
            tbl_idx += 1
            tid = f"tbl-{tbl_idx}"
            col_types = [
                _infer_col_type([r[c_i] for r in body_rows]) for c_i in range(len(headers))
            ]
            sortable = len(body_rows) >= 4
            out.append(
                f'<div class="table-wrap" role="region" tabindex="0" aria-label="Tabella dati {tbl_idx}">'
                f'<table id="{tid}" class="data-table{" is-sortable" if sortable else ""}"><thead><tr>'
            )
            for c_i, h in enumerate(headers):
                dtype = col_types[c_i]
                num_cls = ' class="is-num"' if dtype == "number" else ""
                if sortable:
                    out.append(
                        f'<th scope="col" data-type="{dtype}"{num_cls}>'
                        f'<button type="button" class="sort-btn" commandfor="{tid}" command="--sort" aria-description="Ordinabile">'
                        f'<span>{inline_md(h)}</span><span class="sort-ico" aria-hidden="true">↕</span>'
                        f"</button></th>"
                    )
                else:
                    out.append(f'<th scope="col"{num_cls}>{inline_md(h)}</th>')
            out.append("</tr></thead><tbody>")
            for row in body_rows:
                out.append("<tr>")
                for c_i, cell in enumerate(row):
                    dtype = col_types[c_i]
                    is_num, raw_val = _numeric_sort_key(cell)
                    dv = f' data-value="{html.escape(raw_val)}"' if (dtype == "number" and is_num) else ""
                    cls_list = []
                    if dtype == "number":
                        cls_list.append("is-num")
                    h_low = headers[c_i].lower()
                    if "stop" in h_low or "ribasso" in h_low:
                        cls_list.append("cell-stop")
                    elif "target" in h_low:
                        cls_list.append("cell-target")
                    cls_attr = f' class="{" ".join(cls_list)}"' if cls_list else ""
                    out.append(f"<td{cls_attr}{dv}>{inline_md(cell)}</td>")
                out.append("</tr>")
            out.append("</tbody></table></div>")
            continue
        if s.startswith(">"):
            close_lists()
            qlines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                qlines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            cls = "callout"
            icon = "ℹ"
            if qlines and re.match(r"^\[!(WARNING|CAUTION|IMPORTANT|NOTE|TIP)\]", qlines[0]):
                tag = qlines[0].strip("[]!").lower()
                cls = f"callout callout-{tag}"
                icon = "⚠" if tag in ("warning", "caution") else "ℹ"
                qlines = qlines[1:]
            out.append(
                f'<div class="{cls}"><span class="callout-ico" aria-hidden="true">{icon}</span>'
                f'<div>{"<br>".join(inline_md(q) for q in qlines if q)}</div></div>'
            )
            continue
        m_ul = re.match(r"^[-*]\s+(.*)$", s)
        if m_ul:
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{inline_md(m_ul.group(1))}</li>")
            i += 1
            continue
        m_ol = re.match(r"^\d+\.\s+(.*)$", s)
        if m_ol:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{inline_md(m_ol.group(1))}</li>")
            i += 1
            continue
        close_lists()
        out.append(f"<p>{inline_md(s)}</p>")
        i += 1

    close_lists()
    close_card()
    return "\n".join(out), toc


def md_to_html(md_text: str) -> str:
    body, _ = md_to_html_with_toc(md_text)
    return body


def build_html(md_path: Path, out_html: Path, latest_html: Path) -> None:
    meta = {}
    if RADAR_JSON.exists():
        try:
            meta = json.loads(RADAR_JSON.read_text(encoding="utf-8")).get("metadata", {})
        except Exception:
            meta = {}
    md_text = md_path.read_text(encoding="utf-8")
    bar_date = meta.get("latest_bar_date", md_path.stem.split("_")[0])
    built_at = meta.get("built_at", "")
    hist_y = meta.get("history_window_years", 5)
    body_html, toc = md_to_html_with_toc(md_text)

    toc_links = "".join(f'<a href="#{sid}">{html.escape(lbl)}</a>' for sid, lbl in toc)

    doc = f"""<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Stock Screener Daily Brief — {html.escape(str(bar_date))}</title>
<style>
  :root {{
    color-scheme: light dark;
    --bg: light-dark(#f4f6f9, #0b1120);
    --surface: light-dark(#ffffff, #111827);
    --surface-alt: light-dark(#f8fafc, #172033);
    --ink: light-dark(#0f172a, #f1f5f9);
    --ink-muted: light-dark(#475569, #94a3b8);
    --border: light-dark(#e2e8f0, #1f2937);
    --border-strong: light-dark(#cbd5e1, #334155);
    --accent: light-dark(#059669, #10b981);
    --accent-soft: light-dark(#ecfdf5, rgba(16, 185, 129, 0.16));
    --blue: light-dark(#0284c7, #38bdf8);
    --blue-soft: light-dark(#e0f2fe, rgba(56, 189, 248, 0.16));
    --amber: light-dark(#b45309, #fbbf24);
    --amber-soft: light-dark(#fef3c7, rgba(251, 191, 36, 0.16));
    --red: light-dark(#b91c1c, #f87171);
    --red-soft: light-dark(#fee2e2, rgba(248, 113, 113, 0.16));
    --focus: light-dark(#047857, #34d399);
    --scroll-thumb: light-dark(#94a3b8, #475569);
    scrollbar-color: var(--scroll-thumb) transparent;
  }}
  :root[data-theme="light"] {{ color-scheme: light; }}
  :root[data-theme="dark"] {{ color-scheme: dark; }}

  *, *::before, *::after {{ box-sizing: border-box; }}
  html {{
    scrollbar-gutter: stable;
    scroll-padding-top: 4.5rem;
  }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
    font-size: 0.92rem;
    line-height: 1.56;
    text-align: start;
    -webkit-font-smoothing: antialiased;
  }}
  :where(h2, h3, th) {{ text-wrap: balance; }}
  :where(p, li) {{ text-wrap: pretty; overflow-wrap: break-word; }}
  .sr-only {{
    position: absolute;
    inline-size: 1px;
    block-size: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }}

  /* Compact 1-line sticky utility bar */
  .util-bar {{
    position: sticky;
    top: 0;
    z-index: 30;
    background: color-mix(in oklab, var(--surface) 92%, transparent);
    backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--border);
  }}
  .util-inner {{
    max-inline-size: 76rem;
    margin-inline: auto;
    padding: 0.55rem 1.25rem;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.6rem 1rem;
  }}
  .util-brand {{
    display: flex;
    align-items: baseline;
    gap: 0.6rem;
    font-size: 0.88rem;
  }}
  .util-brand strong {{ font-weight: 800; letter-spacing: -0.015em; color: var(--ink); }}
  .util-meta {{ font-size: 0.78rem; color: var(--ink-muted); font-variant-numeric: tabular-nums; }}
  .util-nav {{
    display: flex;
    align-items: center;
    gap: 0.35rem;
    overflow-x: auto;
    max-inline-size: 100%;
    scrollbar-width: none;
  }}
  .util-nav::-webkit-scrollbar {{ display: none; }}
  .util-nav a {{
    text-decoration: none;
    color: var(--ink-muted);
    font-size: 0.78rem;
    font-weight: 600;
    padding: 0.32rem 0.62rem;
    border-radius: 999px;
    white-space: nowrap;
    border: 1px solid transparent;
  }}
  .util-nav a:hover {{ color: var(--ink); background: var(--surface-alt); border-color: var(--border); }}
  .util-nav a:focus-visible, .theme-btn:focus-visible, .sort-btn:focus-visible, .table-wrap:focus-visible {{
    outline: 2px solid var(--focus);
    outline-offset: 2px;
  }}
  .theme-btn {{
    appearance: none;
    background: var(--surface-alt);
    color: var(--ink);
    border: 1px solid var(--border-strong);
    border-radius: 999px;
    min-block-size: 2rem;
    padding: 0.25rem 0.72rem;
    font-size: 0.78rem;
    font-weight: 600;
    cursor: pointer;
    white-space: nowrap;
  }}
  .theme-btn:hover {{ border-color: var(--accent); }}

  /* Main report paper */
  .wrap {{
    max-inline-size: 76rem;
    margin: 1.1rem auto 3rem;
    padding-inline: 1.1rem;
  }}
  .content {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 1.6rem 1.85rem 2rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
  }}
  h2 {{
    font-size: clamp(1.12rem, 1rem + 0.5vw, 1.32rem);
    font-weight: 800;
    letter-spacing: -0.02em;
    margin: 2rem 0 0.85rem;
    padding-bottom: 0.45rem;
    border-bottom: 2px solid var(--border);
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }}
  h2::before {{
    content: "";
    inline-size: 4px;
    block-size: 1.05em;
    border-radius: 999px;
    background: var(--accent);
    flex-shrink: 0;
  }}
  h2:first-child {{ margin-top: 0; }}
  h3 {{
    font-size: 1rem;
    font-weight: 700;
    margin: 1.35rem 0 0.55rem;
    color: var(--ink);
  }}
  h4 {{ font-size: 0.9rem; font-weight: 700; margin: 1rem 0 0.45rem; color: var(--ink-muted); }}
  p, li {{ max-inline-size: 86ch; }}
  ul, ol {{ padding-inline-start: 1.25rem; margin: 0.45rem 0 0.85rem; }}
  li {{ margin-bottom: 0.35rem; }}
  hr {{ border: none; border-top: 1px solid var(--border); margin: 1.5rem 0; }}

  /* Setup catalyst cards */
  .setup-card {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-inline-start: 3px solid var(--accent);
    border-radius: 11px;
    padding: 0.95rem 1.15rem;
    margin: 0.85rem 0;
  }}
  .setup-card h3 {{
    margin-top: 0;
    margin-bottom: 0.5rem;
    font-size: 0.98rem;
  }}
  .setup-card ul {{ margin-bottom: 0; }}

  /* Accessible sortable tables with sticky first column */
  .table-wrap {{
    overflow-x: auto;
    margin: 0.65rem 0 1.2rem;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--surface);
  }}
  table.data-table {{
    width: 100%;
    min-inline-size: 38rem;
    border-collapse: separate;
    border-spacing: 0;
    font-size: 0.82rem;
    font-variant-numeric: tabular-nums;
  }}
  .data-table thead th {{
    position: sticky;
    top: 0;
    z-index: 2;
    background: var(--surface-alt);
    color: var(--ink-muted);
    font-size: 0.72rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    border-bottom: 1px solid var(--border-strong);
    padding: 0.6rem 0.68rem;
    text-align: start;
    white-space: nowrap;
  }}
  .data-table thead th:has(> button) {{ padding: 0; }}
  .sort-btn {{
    appearance: none;
    border: none;
    background: transparent;
    color: inherit;
    font: inherit;
    text-transform: inherit;
    letter-spacing: inherit;
    width: 100%;
    min-block-size: 2.2rem;
    padding: 0.55rem 0.68rem;
    display: inline-flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.35rem;
    cursor: pointer;
    text-align: start;
  }}
  .sort-btn:hover {{ color: var(--ink); background: color-mix(in oklab, var(--accent) 8%, transparent); }}
  .sort-ico {{ opacity: 0.45; font-size: 0.72rem; }}
  th[aria-sort="ascending"] .sort-ico,
  th[aria-sort="descending"] .sort-ico {{ opacity: 1; color: var(--accent); }}
  th[aria-sort="ascending"] .sort-ico::after {{ content: " ↑"; }}
  th[aria-sort="descending"] .sort-ico::after {{ content: " ↓"; }}
  th[aria-sort] .sort-ico {{ font-size: 0; }}
  th[aria-sort] .sort-ico::after {{ font-size: 0.78rem; }}

  .data-table td {{
    padding: 0.54rem 0.68rem;
    border-bottom: 1px solid var(--border);
    white-space: nowrap;
    vertical-align: middle;
  }}
  .data-table tbody tr:last-child td {{ border-bottom: none; }}
  .data-table tbody tr:nth-child(even) td {{ background: color-mix(in oklab, var(--surface-alt) 45%, var(--surface)); }}
  .data-table tbody tr:hover td {{ background: var(--accent-soft); }}
  .is-num {{ text-align: end; }}
  .cell-stop strong {{ color: var(--red); }}
  .cell-target strong {{ color: var(--accent); }}

  /* Inline code & semantic pills */
  code {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    color: var(--ink);
    padding: 0.08rem 0.36rem;
    border-radius: 5px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 0.78rem;
    font-variant-numeric: tabular-nums;
  }}
  .pill {{
    display: inline-flex;
    align-items: center;
    gap: 0.22rem;
    padding: 0.14rem 0.5rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 700;
    line-height: 1.3;
    border: 1px solid transparent;
    white-space: nowrap;
  }}
  .pill-rock, .pill-up {{ background: var(--accent-soft); color: var(--accent); border-color: color-mix(in oklab, var(--accent) 30%, transparent); }}
  .pill-conf {{ background: var(--blue-soft); color: var(--blue); border-color: color-mix(in oklab, var(--blue) 30%, transparent); }}
  .pill-warn {{ background: var(--amber-soft); color: var(--amber); border-color: color-mix(in oklab, var(--amber) 30%, transparent); }}
  .pill-peak, .pill-down {{ background: var(--red-soft); color: var(--red); border-color: color-mix(in oklab, var(--red) 30%, transparent); }}

  /* Callouts */
  .callout {{
    display: flex;
    gap: 0.7rem;
    align-items: flex-start;
    background: var(--blue-soft);
    border: 1px solid color-mix(in oklab, var(--blue) 28%, transparent);
    border-inline-start: 4px solid var(--blue);
    padding: 0.8rem 1rem;
    border-radius: 9px;
    margin: 0.85rem 0;
    font-size: 0.86rem;
  }}
  .callout-warning {{
    background: var(--amber-soft);
    border-color: color-mix(in oklab, var(--amber) 28%, transparent);
    border-inline-start-color: var(--amber);
  }}
  .callout-caution {{
    background: var(--red-soft);
    border-color: color-mix(in oklab, var(--red) 28%, transparent);
    border-inline-start-color: var(--red);
  }}
  .callout-ico {{ font-size: 1rem; line-height: 1.4; flex-shrink: 0; }}

  @media (max-width: 720px) {{
    .wrap {{ padding-inline: 0.55rem; margin-top: 0.65rem; }}
    .content {{ padding: 1.05rem 0.95rem; border-radius: 10px; }}
  }}
  @media (forced-colors: active) {{
    .pill, .setup-card, .callout {{ border: 1px solid CanvasText; }}
  }}
  @media print {{
    .util-bar {{ display: none; }}
    body {{ background: #fff; color: #000; }}
    .wrap {{ max-inline-size: 100%; margin: 0; padding: 0; }}
    .content {{ border: none; box-shadow: none; padding: 0; }}
  }}
</style>
</head>
<body>
  <header class="util-bar">
    <div class="util-inner">
      <div class="util-brand">
        <strong>Stock Screener · {html.escape(str(bar_date))}</strong>
        <span class="util-meta">Storico {hist_y}Y rolling · Build {html.escape(str(built_at))}</span>
      </div>
      <nav class="util-nav" aria-label="Salta alla sezione">
        {toc_links}
      </nav>
      <button type="button" class="theme-btn" id="themeToggle" aria-label="Cambia tema chiaro o scuro">Tema: Auto</button>
    </div>
  </header>

  <main class="wrap">
    <div class="content">
      {body_html}
    </div>
  </main>

  <div id="sortStatus" class="sr-only" role="status" aria-live="polite"></div>

  <script>
    // 1. Accessible sortable tables (Modern Web Guidance: invoker commands + click fallback, DOM row move)
    (() => {{
      const collator = new Intl.Collator('it', {{ numeric: true, sensitivity: 'base' }});
      const status = document.getElementById('sortStatus');

      function sortTableBy(table, button) {{
        const th = button.closest('th');
        const tbody = table.tBodies[0];
        if (!th || !tbody) return;
        const dir = th.getAttribute('aria-sort') === 'ascending' ? 'descending' : 'ascending';
        for (const h of table.tHead.rows[0].cells) h.removeAttribute('aria-sort');
        th.setAttribute('aria-sort', dir);

        const idx = th.cellIndex;
        const type = th.dataset.type || 'text';
        const factor = dir === 'ascending' ? 1 : -1;
        const rows = [...tbody.rows];
        const keyed = rows.map((row) => {{
          const cell = row.cells[idx];
          const raw = cell?.dataset?.value ?? cell?.textContent?.trim() ?? '';
          return {{ row, val: type === 'number' ? parseFloat(raw) : raw }};
        }});
        keyed.sort((a, b) => {{
          if (type === 'number') {{
            const na = Number.isFinite(a.val) ? a.val : -Infinity;
            const nb = Number.isFinite(b.val) ? b.val : -Infinity;
            return factor * (na - nb);
          }}
          return factor * collator.compare(String(a.val), String(b.val));
        }});
        for (const {{ row }} of keyed) {{
          if (typeof tbody.moveBefore === 'function') tbody.moveBefore(row, null);
          else tbody.appendChild(row);
        }}
        if (status) status.textContent = `Ordinato per ${{button.textContent.trim()}}, ${{dir === 'ascending' ? 'crescente' : 'decrescente'}}`;
      }}

      const supportsCmd = 'commandForElement' in HTMLButtonElement.prototype;
      document.querySelectorAll('table.is-sortable').forEach((table) => {{
        table.addEventListener('command', (ev) => {{
          if (ev.command === '--sort' && ev.source) sortTableBy(table, ev.source);
        }});
        if (!supportsCmd) {{
          table.tHead.querySelectorAll('button[command="--sort"]').forEach((btn) => {{
            btn.addEventListener('click', () => sortTableBy(table, btn));
          }});
        }}
      }});
    }})();

    // 2. Theme toggle (Auto / Chiaro / Scuro)
    (() => {{
      const btn = document.getElementById('themeToggle');
      const modes = ['auto', 'light', 'dark'];
      const labels = {{ auto: 'Tema: Auto', light: 'Tema: Chiaro', dark: 'Tema: Scuro' }};
      let cur = localStorage.getItem('screener-brief-theme') || 'auto';
      function apply(m) {{
        cur = modes.includes(m) ? m : 'auto';
        if (cur === 'auto') document.documentElement.removeAttribute('data-theme');
        else document.documentElement.setAttribute('data-theme', cur);
        btn.textContent = labels[cur];
        localStorage.setItem('screener-brief-theme', cur);
      }}
      btn.addEventListener('click', () => apply(modes[(modes.indexOf(cur) + 1) % modes.length]));
      apply(cur);
    }})();
  </script>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    latest_html.write_text(doc, encoding="utf-8")
    print(f"[render-screener] Written {out_html.name} ({out_html.stat().st_size // 1024} KB) and {latest_html.name}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build executive HTML report for Stock Screener Daily Brief")
    ap.add_argument("--md", required=True, help="Path to Markdown brief file")
    args = ap.parse_args()
    md_path = Path(args.md).resolve()
    out_html = md_path.with_suffix(".html")
    latest_html = DAILY_DIR / "LATEST_SCREENER_BRIEF.html"
    build_html(md_path, out_html, latest_html)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
