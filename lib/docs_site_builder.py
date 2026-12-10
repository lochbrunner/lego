#!/usr/bin/env python3
"""Reusable static GitHub Pages documentation site, A4-landscape PDF manual,
and multi-model Collection Hub builder.

Shared across every LEGO model project in this repository:
  - Writes shared `<docs_root>/style.css` and `<docs_root>/.nojekyll`
  - Builds `<docs_root>/<slug>/{index,instructions,parts,print_manual}.html`
  - Compiles `<docs_root>/<slug>/<pdf_filename>` via headless Google Chrome
  - Writes `<docs_root>/<slug>/model_meta.json` and auto-builds the multi-model
    Collection Hub at `<docs_root>/index.html`
"""

from __future__ import annotations

import html
import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


def esc(val: object) -> str:
    return html.escape(str(val), quote=True)


def short_name(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rstrip(" ([-")
    return cut + "…"


@dataclass(frozen=True)
class ModelSiteConfig:
    slug: str
    brand_badge: str
    brand_title: str
    page_title: str
    hero_heading: str
    hero_description_html: str
    scale_badge: str
    checks_badge: str
    hero_img: str
    video_preview_img: str
    video_title: str
    video_subtitle_html: str
    collection_heading: str
    collection_subtitle_html: str
    bom_stem: str
    pdf_filename: str
    pdf_cover_badge: str
    pdf_cover_title: str
    pdf_cover_subtitle_html: str
    parts_footer_html: str
    site_footer_text: str
    build_docs_cmd: str
    model_filter_labels: tuple[tuple[str, str], ...]
    gallery_items: tuple[tuple[str, str], ...]
    hub_summary: str


SHARED_CSS = """\
:root {
  --fendt-green: #1e6b3a;
  --fendt-dark: #134726;
  --fendt-yellow: #f2cd37;
  --rim-red: #c91a09;
  --bg: #f4f6f4;
  --surface: #ffffff;
  --surface-alt: #f8faf8;
  --border: #dce3dc;
  --ink: #1a241d;
  --muted: #526358;
  --radius: 12px;
  --shadow: 0 4px 18px rgba(19, 71, 38, 0.08);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  color: var(--ink);
  background: var(--bg);
  line-height: 1.55;
}
a { color: var(--fendt-green); text-decoration: none; }
a:hover { text-decoration: underline; }

/* Top Navigation */
.topbar {
  position: sticky; top: 0; z-index: 100;
  background: var(--fendt-dark);
  border-bottom: 4px solid var(--fendt-yellow);
  color: #fff;
  box-shadow: 0 2px 12px rgba(0,0,0,0.18);
}
.topbar-inner {
  max-width: 1280px; margin: 0 auto; padding: 0.75rem 1.25rem;
  display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap;
}
.brand-group { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.hub-back {
  color: rgba(255,255,255,0.78); font-size: 0.82rem; font-weight: 700;
  padding: 0.25rem 0.6rem; border-radius: 6px; border: 1px solid rgba(255,255,255,0.22);
}
.hub-back:hover { background: rgba(255,255,255,0.14); color: #fff; text-decoration: none; }
.brand {
  display: flex; align-items: center; gap: 0.65rem;
  color: #fff; font-weight: 800; font-size: 1.15rem; letter-spacing: 0.01em;
}
.brand:hover { text-decoration: none; }
.brand-badge {
  background: var(--fendt-yellow); color: var(--fendt-dark);
  padding: 0.15rem 0.5rem; border-radius: 6px; font-size: 0.78rem; font-weight: 900; letter-spacing: 0.06em;
}
.nav-links { display: flex; gap: 0.4rem; flex-wrap: wrap; align-items: center; }
.nav-links a {
  color: rgba(255,255,255,0.88); font-weight: 600; font-size: 0.92rem;
  padding: 0.45rem 0.85rem; border-radius: 8px; transition: background 0.15s;
}
.nav-links a:hover, .nav-links a.active { background: rgba(255,255,255,0.16); color: #fff; text-decoration: none; }
.nav-links a.cta-pdf {
  background: var(--fendt-yellow); color: var(--fendt-dark); font-weight: 800;
}
.nav-links a.cta-pdf:hover { background: #ffe05c; }

.container { max-width: 1280px; margin: 0 auto; padding: 1.75rem 1.25rem 3.5rem; }

/* Hero */
.hero {
  background: linear-gradient(135deg, #134726 0%, #1e6b3a 60%, #277c46 100%);
  color: #fff; border-radius: 18px; padding: 2.2rem;
  display: grid; grid-template-columns: 1.05fr 1.15fr; gap: 2rem; align-items: center;
  box-shadow: 0 10px 30px rgba(19, 71, 38, 0.22);
  margin-bottom: 2rem;
}
.hero h1 { margin: 0 0 0.65rem; font-size: 2.25rem; line-height: 1.15; }
.hero p { margin: 0 0 1.25rem; color: rgba(255,255,255,0.9); font-size: 1.03rem; }
.pill-row { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 1.35rem; }
.pill {
  background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.24);
  padding: 0.28rem 0.7rem; border-radius: 999px; font-size: 0.82rem; font-weight: 600;
}
.pill.gold { background: var(--fendt-yellow); color: var(--fendt-dark); border-color: transparent; font-weight: 800; }
.btn-row { display: flex; flex-wrap: wrap; gap: 0.65rem; }
.btn {
  display: inline-flex; align-items: center; gap: 0.45rem;
  padding: 0.65rem 1.15rem; border-radius: 10px; font-weight: 700; font-size: 0.94rem;
  border: none; cursor: pointer; transition: transform 0.12s, box-shadow 0.12s;
}
.btn:hover { transform: translateY(-1px); text-decoration: none; }
.btn-primary { background: var(--fendt-yellow); color: var(--fendt-dark); box-shadow: 0 4px 12px rgba(0,0,0,0.18); }
.btn-secondary { background: rgba(255,255,255,0.16); color: #fff; border: 1px solid rgba(255,255,255,0.3); }
.btn-green { background: var(--fendt-green); color: #fff; }
.btn-outline { background: #fff; color: var(--fendt-dark); border: 1.5px solid var(--border); }
.hero-media img, .hero-media video {
  width: 100%; border-radius: 14px; display: block;
  box-shadow: 0 10px 28px rgba(0,0,0,0.32); background: #d9dde0;
}

/* Cards & Grids */
.section-title {
  font-size: 1.55rem; margin: 2.2rem 0 0.4rem; color: var(--fendt-dark);
  display: flex; align-items: center; gap: 0.6rem;
}
.section-sub { margin: 0 0 1.25rem; color: var(--muted); }
.grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 1.2rem; }
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(400px, 1fr)); gap: 1.25rem; }
.card {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  box-shadow: var(--shadow); overflow: hidden; display: flex; flex-direction: column;
}
.card img { width: 100%; aspect-ratio: 4 / 3; object-fit: cover; display: block; background: #e8ece8; }
.card-body { padding: 1.15rem 1.25rem; flex: 1; display: flex; flex-direction: column; gap: 0.5rem; }
.card-body h3 { margin: 0; font-size: 1.12rem; color: var(--fendt-dark); }
.card-body p { margin: 0; font-size: 0.92rem; color: var(--muted); }
.card-meta { font-size: 0.82rem; font-weight: 700; color: var(--fendt-green); margin-top: auto; padding-top: 0.5rem; }
.card-dashed {
  background: var(--surface-alt); border: 2px dashed #bfd0c3; border-radius: var(--radius);
  padding: 2rem 1.5rem; display: flex; flex-direction: column; justify-content: center;
  align-items: flex-start; gap: 0.6rem; color: var(--muted);
}
.card-dashed h3 { margin: 0; color: var(--fendt-dark); }

/* Video section */
.video-box {
  background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
  padding: 1.25rem; box-shadow: var(--shadow); overflow: hidden;
}
.video-box video {
  width: 100%; max-height: 540px; border-radius: 12px; display: block; background: #cfd3d6;
}

/* Download Banner */
.download-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 0.9rem;
}
.dl-card {
  background: var(--surface); border: 1.5px solid var(--border); border-radius: 12px;
  padding: 1rem 1.1rem; display: flex; flex-direction: column; gap: 0.35rem;
  box-shadow: var(--shadow);
}
.dl-card strong { color: var(--fendt-dark); font-size: 1rem; }
.dl-card span { color: var(--muted); font-size: 0.85rem; }
.dl-card a { margin-top: 0.45rem; font-weight: 700; font-size: 0.9rem; }

/* Instructions Layout */
.book-tabs { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 1.4rem; }
.book-tab {
  background: var(--surface); border: 1.5px solid var(--border); color: var(--ink);
  padding: 0.55rem 1rem; border-radius: 10px; font-weight: 700; font-size: 0.9rem;
  cursor: pointer; transition: all 0.15s;
}
.book-tab:hover { border-color: var(--fendt-green); }
.book-tab.active { background: var(--fendt-green); color: #fff; border-color: var(--fendt-green); }

.book-banner {
  background: var(--fendt-dark); color: #fff; border-radius: 14px;
  padding: 1.25rem 1.5rem; margin-bottom: 1.25rem;
  display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap;
}
.book-banner h2 { margin: 0 0 0.25rem; font-size: 1.45rem; }
.book-banner p { margin: 0; color: rgba(255,255,255,0.85); font-size: 0.92rem; }

.step-card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
  box-shadow: var(--shadow); margin-bottom: 1.5rem; overflow: hidden;
}
.step-header {
  background: var(--surface-alt); border-bottom: 1px solid var(--border);
  padding: 0.85rem 1.25rem; display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; flex-wrap: wrap;
}
.step-num-badge {
  background: var(--fendt-green); color: #fff; font-weight: 900; font-size: 1rem;
  padding: 0.25rem 0.7rem; border-radius: 8px;
}
.step-title { font-size: 1.12rem; font-weight: 800; color: var(--ink); margin: 0; flex: 1; }
.step-done-toggle {
  display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.86rem; font-weight: 700;
  color: var(--muted); cursor: pointer; user-select: none;
}
.step-body { display: grid; grid-template-columns: 340px 1fr; gap: 0; }
.step-callout {
  background: #f2f6f2; border-right: 1px solid var(--border); padding: 1rem;
  display: flex; flex-direction: column; gap: 0.55rem;
}
.callout-title {
  font-size: 0.78rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.06em;
  color: var(--fendt-dark); display: flex; justify-content: space-between;
}
.callout-list { display: flex; flex-direction: column; gap: 0.32rem; max-height: 440px; overflow-y: auto; }
.part-chip {
  background: #fff; border: 1px solid #d9e2da; border-radius: 8px;
  padding: 0.35rem 0.55rem; display: grid; grid-template-columns: 16px 34px 1fr;
  align-items: center; gap: 0.45rem; font-size: 0.82rem;
}
.swatch {
  width: 14px; height: 14px; border-radius: 4px; border: 1px solid rgba(0,0,0,0.28); display: inline-block;
}
.part-qty { font-weight: 900; color: var(--fendt-dark); font-size: 0.88rem; }
.part-desc { line-height: 1.25; }
.part-desc code { font-size: 0.78rem; background: #eef2ee; padding: 0.05rem 0.3rem; border-radius: 4px; }
.part-desc small { display: block; color: var(--muted); font-size: 0.75rem; }

.step-visual { padding: 1rem 1.25rem; display: flex; flex-direction: column; gap: 0.75rem; }
.step-visual img {
  width: 100%; border-radius: 10px; border: 1px solid var(--border);
  cursor: zoom-in; background: #e8ece8; display: block;
}
.step-note {
  margin: 0; font-size: 0.93rem; color: var(--ink);
  background: #fdfae8; border-left: 4px solid var(--fendt-yellow);
  padding: 0.65rem 0.9rem; border-radius: 6px;
}

/* Parts Table */
.controls-bar {
  display: flex; flex-wrap: wrap; gap: 0.65rem; align-items: center; justify-content: space-between;
  margin-bottom: 1rem; background: var(--surface); padding: 0.9rem 1.1rem;
  border-radius: 12px; border: 1px solid var(--border);
}
.search-input {
  padding: 0.5rem 0.85rem; border: 1.5px solid var(--border); border-radius: 8px;
  font-size: 0.92rem; min-width: 240px; flex: 1;
}
.filter-pills { display: flex; flex-wrap: wrap; gap: 0.4rem; }
.filter-pill {
  padding: 0.4rem 0.75rem; border-radius: 8px; border: 1px solid var(--border);
  background: var(--surface-alt); font-weight: 700; font-size: 0.82rem; cursor: pointer;
}
.filter-pill.active { background: var(--fendt-green); color: #fff; border-color: var(--fendt-green); }

.progress-wrap {
  background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  padding: 0.75rem 1rem; margin-bottom: 1rem;
}
.progress-bar {
  height: 10px; background: #e3e9e4; border-radius: 999px; overflow: hidden; margin-top: 0.4rem;
}
.progress-fill { height: 100%; background: var(--fendt-green); width: 0%; transition: width 0.2s; }

.table-wrap {
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
  overflow-x: auto; box-shadow: var(--shadow);
}
table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
th {
  text-align: left; background: var(--fendt-dark); color: #fff;
  padding: 0.65rem 0.75rem; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.04em;
}
td { padding: 0.55rem 0.75rem; border-bottom: 1px solid #edf1ed; vertical-align: middle; }
tr.checked { opacity: 0.5; background: #f4faf4; }
.tag-warn {
  background: #fff3cd; color: #856404; padding: 0.15rem 0.45rem; border-radius: 5px;
  font-size: 0.74rem; font-weight: 700;
}
.tag-ok {
  background: #e4f4e8; color: #1b6535; padding: 0.15rem 0.45rem; border-radius: 5px;
  font-size: 0.74rem; font-weight: 700;
}

/* Lightbox */
.lightbox {
  display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.85);
  z-index: 999; align-items: center; justify-content: center; padding: 1.5rem; cursor: zoom-out;
}
.lightbox.open { display: flex; }
.lightbox img { max-width: 95vw; max-height: 92vh; border-radius: 12px; box-shadow: 0 12px 40px rgba(0,0,0,0.5); }

footer {
  text-align: center; color: var(--muted); font-size: 0.85rem;
  border-top: 1px solid var(--border); padding: 1.5rem 1rem; margin-top: 2.5rem;
}

@media (max-width: 880px) {
  .hero { grid-template-columns: 1fr; padding: 1.5rem; }
  .step-body { grid-template-columns: 1fr; }
  .step-callout { border-right: none; border-bottom: 1px solid var(--border); }
  .callout-list { max-height: 240px; }
}
"""


def _nav_html(cfg: ModelSiteConfig, inst: dict, bom: dict, active: str) -> str:
    def cls(name: str) -> str:
        return ' class="active"' if active == name else ""

    return f"""\
<header class="topbar">
  <div class="topbar-inner">
    <div class="brand-group">
      <a class="hub-back" href="../index.html">← All Models</a>
      <a class="brand" href="index.html">
        <span class="brand-badge">{esc(cfg.brand_badge)}</span>
        <span>{esc(cfg.brand_title)}</span>
      </a>
    </div>
    <nav class="nav-links">
      <a href="index.html"{cls("index")}>Overview &amp; Video</a>
      <a href="../viewer/index.html?model={esc(cfg.slug)}">3D WebGPU Viewer</a>
      <a href="instructions.html"{cls("instructions")}>Build Instructions ({inst['total_steps']} Steps)</a>
      <a href="parts.html"{cls("parts")}>Unified Parts List ({bom['total_pieces']:,} pcs)</a>
      <a href="{esc(cfg.pdf_filename)}" class="cta-pdf" download>Download PDF Manual</a>
    </nav>
  </div>
</header>"""


def _build_index_html(cfg: ModelSiteConfig, inst: dict, bom: dict, youtube_id: str = "") -> str:
    books_cards = []
    for b in inst["books"]:
        books_cards.append(
            f"""\
    <div class="card">
      <img src="{esc(b['hero_img'])}" alt="{esc(b['title'])}" loading="lazy">
      <div class="card-body">
        <h3>Book {b['book_num']}: {esc(b['title'])}</h3>
        <p>{esc(b['subtitle'])}</p>
        <div class="card-meta">{b['total_pieces']} pieces · {b['step_count']} build steps · <a href="instructions.html#{esc(b['book_id'])}">Open Book {b['book_num']} →</a></div>
      </div>
    </div>"""
        )

    gal_html = "\n".join(
        f"""\
    <div class="card">
      <img src="{esc(src)}" alt="{esc(cap)}" loading="lazy" onclick="openLightbox(this.src)">
      <div class="card-body"><p>{esc(cap)}</p></div>
    </div>"""
        for src, cap in cfg.gallery_items
    )

    if youtube_id:
        video_section = f"""\
  <h2 class="section-title">{esc(cfg.video_title)}</h2>
  <p class="section-sub">{cfg.video_subtitle_html}</p>
  <div class="video-box" style="aspect-ratio:16/9;">
    <iframe src="https://www.youtube-nocookie.com/embed/{esc(youtube_id)}" title="{esc(cfg.video_title)}" style="width:100%;height:100%;border:0;" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe>
  </div>"""
    else:
        video_section = f"""\
  <!-- Showcase Video: Once uploaded to YouTube, re-run `{esc(cfg.build_docs_cmd)} --youtube-id YOUR_ID --skip-pdf` -->
  <h2 class="section-title">{esc(cfg.video_title)}</h2>
  <p class="section-sub">{cfg.video_subtitle_html}</p>
  <div class="video-box" style="position:relative;">
    <img src="{esc(cfg.video_preview_img)}" alt="{esc(cfg.video_title)} Preview" style="width:100%;display:block;border-radius:10px;cursor:zoom-in;" onclick="openLightbox(this.src)">
    <div style="margin-top:0.85rem;padding:0.85rem 1.2rem;border-radius:10px;background:#134726;color:#fff;font-size:0.9rem;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;">
      <span><strong>HD Showcase Video</strong> — Rendered locally in Blender 5.3 (YouTube embed coming soon).</span>
      <span style="opacity:0.85;font-size:0.82rem;">Run <code>{esc(cfg.build_docs_cmd)} --youtube-id &lt;ID&gt; --skip-pdf</code> to embed</span>
    </div>
  </div>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(cfg.page_title)}</title>
  <link rel="stylesheet" href="../style.css">
</head>
<body>
{_nav_html(cfg, inst, bom, "index")}
<main class="container">
  <section class="hero">
    <div>
      <div class="pill-row">
        <span class="pill gold">{esc(cfg.scale_badge)}</span>
        <span class="pill">{bom['total_pieces']:,} Pieces · {bom['unique_lots']} Lots</span>
        <span class="pill">{esc(cfg.checks_badge)}</span>
        <span class="pill">{bom['errors']} BOM Errors</span>
      </div>
      <h1>{esc(cfg.hero_heading)}</h1>
      <p>{cfg.hero_description_html}</p>
      <div class="btn-row">
        <a class="btn btn-primary" href="../viewer/index.html?model={esc(cfg.slug)}">Interactive 3D WebGPU Viewer</a>
        <a class="btn btn-secondary" href="instructions.html">Start Building ({inst['total_steps']} Steps)</a>
        <a class="btn btn-secondary" href="{esc(cfg.pdf_filename)}" download>Download PDF Manual</a>
        <a class="btn btn-secondary" href="parts.html">Unified Parts List</a>
      </div>
    </div>
    <div class="hero-media">
      <img src="{esc(cfg.hero_img)}" alt="{esc(cfg.hero_heading)}">
    </div>
  </section>

{video_section}

  <h2 class="section-title">{esc(cfg.collection_heading)}</h2>
  <p class="section-sub">{cfg.collection_subtitle_html}</p>
  <div class="grid-3">
{chr(10).join(books_cards)}
  </div>

  <h2 class="section-title">Single Unified Ordering BOM ({bom['total_pieces']:,} Pieces · {bom['unique_lots']} Lots)</h2>
  <p class="section-sub">Validated against the official Rebrickable catalog ({bom['errors']} errors). Upload directly to BrickLink, Rebrickable, or LEGO Pick a Brick.</p>
  <div class="download-grid">
    <div class="dl-card">
      <strong>BrickLink Wanted List XML</strong>
      <span>Direct 1-click upload via BrickLink → Wanted List → Upload XML.</span>
      <a href="bom/{esc(cfg.bom_stem)}_bricklink.xml" download>Download XML →</a>
    </div>
    <div class="dl-card">
      <strong>LEGO Pick a Brick CSV</strong>
      <span>Official LEGO Element IDs &amp; quantities for direct PaB import.</span>
      <a href="bom/{esc(cfg.bom_stem)}_pab.csv" download>Download PaB CSV →</a>
    </div>
    <div class="dl-card">
      <strong>Rebrickable Custom List CSV</strong>
      <span>Part numbers, Rebrickable color IDs &amp; quantities.</span>
      <a href="bom/{esc(cfg.bom_stem)}_rebrickable.csv" download>Download CSV →</a>
    </div>
    <div class="dl-card">
      <strong>Printable PDF Build Manual</strong>
      <span>Complete {inst['total_books']}-book, {inst['total_steps']}-step illustrated instruction manual (A4 landscape).</span>
      <a href="{esc(cfg.pdf_filename)}" download>Download PDF →</a>
    </div>
  </div>

  <h2 class="section-title">Studio &amp; Mechanical Action Gallery</h2>
  <p class="section-sub">Click any image to view full resolution.</p>
  <div class="grid-2">
{gal_html}
  </div>
</main>
<div class="lightbox" id="lightbox" onclick="this.classList.remove('open')"><img id="lbImg" alt=""></div>
<footer>{esc(cfg.site_footer_text)}</footer>
<script>
function openLightbox(src) {{
  document.getElementById('lbImg').src = src;
  document.getElementById('lightbox').classList.add('open');
}}
</script>
</body>
</html>
"""


def _build_instructions_html(cfg: ModelSiteConfig, inst: dict, bom: dict) -> str:
    tabs = []
    sections = []
    for i, b in enumerate(inst["books"]):
        act = " active" if i == 0 else ""
        tabs.append(
            f'<button class="book-tab{act}" data-book="{esc(b["book_id"])}" onclick="selectBook(\'{esc(b["book_id"])}\')">'
            f'Book {b["book_num"]}: {esc(b["title"].split(" (")[0])} ({b["step_count"]} steps)</button>'
        )
        step_cards = []
        for s in b["steps"]:
            chips = []
            for p in s["parts"]:
                chips.append(
                    f"""\
          <div class="part-chip">
            <span class="swatch" style="background:{esc(p['hex'])}" title="{esc(p['color'])}"></span>
            <span class="part-qty">{p['qty']}×</span>
            <div class="part-desc"><code>{esc(p['part'])}</code> {esc(p['color'])}<small>{esc(p['name'])}</small></div>
          </div>"""
                )
            step_cards.append(
                f"""\
      <article class="step-card" id="{esc(s['step_id'])}">
        <div class="step-header">
          <span class="step-num-badge">Step {s['step_num']} / {b['step_count']}</span>
          <h3 class="step-title">{esc(s['title'])}</h3>
          <label class="step-done-toggle">
            <input type="checkbox" data-step-done="{esc(s['step_id'])}" onchange="toggleStepDone(this)">
            Built ✓
          </label>
        </div>
        <div class="step-body">
          <aside class="step-callout">
            <div class="callout-title">
              <span>Parts for this step</span>
              <span>+{s['pieces_added']} pcs ({s['pieces_cumulative']}/{b['total_pieces']})</span>
            </div>
            <div class="callout-list">
{chr(10).join(chips)}
            </div>
          </aside>
          <div class="step-visual">
            <img src="{esc(s['image'])}" alt="Book {b['book_num']} Step {s['step_num']}: {esc(s['title'])}" loading="lazy" onclick="openLightbox(this.src)">
            <p class="step-note">{esc(s['note'])}</p>
          </div>
        </div>
      </article>"""
            )

        disp = "" if i == 0 else ' style="display:none"'
        sections.append(
            f"""\
  <section class="book-section" id="book-{esc(b['book_id'])}" data-book="{esc(b['book_id'])}"{disp}>
    <div class="book-banner">
      <div>
        <h2>Book {b['book_num']}: {esc(b['title'])}</h2>
        <p>{esc(b['subtitle'])} · <strong>{b['total_pieces']} pieces</strong> across <strong>{b['step_count']} steps</strong></p>
      </div>
      <div class="btn-row">
        <a class="btn btn-secondary" href="bom/{esc(b['bom_stem'])}_bricklink.xml" download>Book {b['book_num']} BrickLink XML</a>
        <a class="btn btn-primary" href="{esc(cfg.pdf_filename)}" download>Full PDF Manual</a>
      </div>
    </div>
{chr(10).join(step_cards)}
  </section>"""
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Building Instructions — {esc(cfg.brand_title)}</title>
  <link rel="stylesheet" href="../style.css">
</head>
<body>
{_nav_html(cfg, inst, bom, "instructions")}
<main class="container">
  <h1 class="section-title" style="margin-top:0.2rem">Step-by-Step Building Instructions</h1>
  <p class="section-sub">{inst['total_steps']} progressive illustrated steps across {inst['total_books']} build books ({inst['total_pieces']:,} total pieces). Click any render to zoom; check off completed steps as you build.</p>

  <div class="book-tabs">
    <button class="book-tab" data-book="all" onclick="selectBook('all')">Show All {inst['total_books']} Books</button>
    {chr(10).join(tabs)}
  </div>

{chr(10).join(sections)}
</main>
<div class="lightbox" id="lightbox" onclick="this.classList.remove('open')"><img id="lbImg" alt=""></div>
<footer>
  {esc(cfg.site_footer_text)} · {inst['total_steps']} Verified Steps · <a href="{esc(cfg.pdf_filename)}" download>Download Printable PDF</a>
</footer>
<script>
const STORAGE_PREFIX = {json.dumps(cfg.slug + "_step_")};
function selectBook(id) {{
  document.querySelectorAll('.book-tab').forEach(btn => btn.classList.toggle('active', btn.dataset.book === id));
  document.querySelectorAll('.book-section').forEach(sec => {{
    sec.style.display = (id === 'all' || sec.dataset.book === id) ? '' : 'none';
  }});
  if (id !== 'all') history.replaceState(null, '', '#' + id);
}}
function openLightbox(src) {{
  document.getElementById('lbImg').src = src;
  document.getElementById('lightbox').classList.add('open');
}}
function toggleStepDone(cb) {{
  localStorage.setItem(STORAGE_PREFIX + cb.dataset.stepDone, cb.checked ? '1' : '0');
}}
window.addEventListener('DOMContentLoaded', () => {{
  document.querySelectorAll('input[data-step-done]').forEach(cb => {{
    cb.checked = localStorage.getItem(STORAGE_PREFIX + cb.dataset.stepDone) === '1';
  }});
  const h = (location.hash || '').replace('#', '');
  if (h && document.querySelector('.book-tab[data-book="' + h + '"]')) selectBook(h);
}});
</script>
</body>
</html>
"""


def _build_parts_html(cfg: ModelSiteConfig, inst: dict, bom: dict) -> str:
    bom_json_inline = json.dumps(bom)
    filter_buttons = [
        f'<button class="filter-pill active" data-model="all" onclick="setModel(\'all\')">All {len(cfg.model_filter_labels)} Models</button>'
    ]
    for mkey, mlabel in cfg.model_filter_labels:
        filter_buttons.append(
            f'<button class="filter-pill" data-model="{esc(mkey)}" onclick="setModel(\'{esc(mkey)}\')">{esc(mlabel)}</button>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Unified Parts List ({bom['total_pieces']:,} pcs) — {esc(cfg.brand_title)}</title>
  <link rel="stylesheet" href="../style.css">
</head>
<body>
{_nav_html(cfg, inst, bom, "parts")}
<main class="container">
  <h1 class="section-title" style="margin-top:0.2rem">Unified Ordering Parts List &amp; Sorting Checklist</h1>
  <p class="section-sub">
    Single merged BOM for {esc(cfg.brand_title)}:
    <strong>{bom['total_pieces']:,} pieces</strong> across <strong>{bom['unique_lots']} unique lots</strong> ({bom['errors']} unavailable parts).
  </p>

  <div class="download-grid" style="margin-bottom:1.25rem">
    <div class="dl-card">
      <strong>BrickLink Wanted List XML</strong>
      <span>Complete collection ({bom['unique_lots']} lots)</span>
      <a href="bom/{esc(cfg.bom_stem)}_bricklink.xml" download>Download XML →</a>
    </div>
    <div class="dl-card">
      <strong>LEGO Pick a Brick CSV</strong>
      <span>Official LEGO Element IDs + quantities</span>
      <a href="bom/{esc(cfg.bom_stem)}_pab.csv" download>Download PaB CSV →</a>
    </div>
    <div class="dl-card">
      <strong>Rebrickable CSV</strong>
      <span>Import directly as a Rebrickable Custom List</span>
      <a href="bom/{esc(cfg.bom_stem)}_rebrickable.csv" download>Download CSV →</a>
    </div>
    <div class="dl-card">
      <strong>Markdown BOM Table</strong>
      <span>Plain-text reference with set counts &amp; notes</span>
      <a href="bom/{esc(cfg.bom_stem)}_bom.md" download>Download MD →</a>
    </div>
  </div>

  <div class="progress-wrap">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem">
      <strong id="progressLabel">Sorted: 0 / {bom['total_pieces']} pieces (0%)</strong>
      <button class="filter-pill" onclick="clearChecklist()">Reset Checkboxes</button>
    </div>
    <div class="progress-bar"><div class="progress-fill" id="progressFill"></div></div>
  </div>

  <div class="controls-bar">
    <input class="search-input" id="searchInput" type="search" placeholder="Filter by part ID, Element ID, color, or part name..." oninput="renderTable()">
    <div class="filter-pills">
      {chr(10).join(filter_buttons)}
    </div>
  </div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th style="width:36px">✓</th>
          <th style="width:62px">Qty</th>
          <th style="width:92px">Part ID</th>
          <th style="width:170px">Color</th>
          <th>Part Name</th>
          <th style="width:105px">Element ID</th>
          <th style="width:140px">Status</th>
        </tr>
      </thead>
      <tbody id="bomTbody"></tbody>
    </table>
  </div>
</main>
<footer>{cfg.parts_footer_html}</footer>
<script>
const BOM = {bom_json_inline};
const BOM_PREFIX = {json.dumps(cfg.slug + "_bom_")};
let currentModel = 'all';

function lotKey(lot) {{ return BOM_PREFIX + lot.part + '_' + lot.rb_color; }}

function setModel(m) {{
  currentModel = m;
  document.querySelectorAll('.filter-pill[data-model]').forEach(b => b.classList.toggle('active', b.dataset.model === m));
  renderTable();
}}

function clearChecklist() {{
  BOM.lots.forEach(l => localStorage.removeItem(lotKey(l)));
  renderTable();
}}

function toggleLot(key, cb) {{
  localStorage.setItem(key, cb.checked ? '1' : '0');
  cb.closest('tr').classList.toggle('checked', cb.checked);
  updateProgress();
}}

function activeQty(lot) {{
  return currentModel === 'all' ? lot.qty : (lot.models[currentModel] || 0);
}}

function updateProgress() {{
  let total = 0, done = 0;
  for (const lot of BOM.lots) {{
    const q = activeQty(lot);
    if (!q) continue;
    total += q;
    if (localStorage.getItem(lotKey(lot)) === '1') done += q;
  }}
  const pct = total ? Math.round((done / total) * 100) : 0;
  document.getElementById('progressLabel').textContent = `Sorted: ${{done}} / ${{total}} pieces (${{pct}}%)`;
  document.getElementById('progressFill').style.width = pct + '%';
}}

function renderTable() {{
  const q = (document.getElementById('searchInput').value || '').trim().toLowerCase();
  const tbody = document.getElementById('bomTbody');
  const rows = [];
  for (const lot of BOM.lots) {{
    const qty = activeQty(lot);
    if (!qty) continue;
    if (q) {{
      const hay = `${{lot.part}} ${{lot.name}} ${{lot.color}} ${{lot.element_id || ''}}`.toLowerCase();
      if (!hay.includes(q)) continue;
    }}
    const k = lotKey(lot);
    const checked = localStorage.getItem(k) === '1';
    const badge = lot.status === 'WARN'
      ? `<span class="tag-warn">Rare / New (${{lot.set_count}} set)</span>`
      : `<span class="tag-ok">Common (${{lot.set_count}} sets)</span>`;
    rows.push(`
      <tr class="${{checked ? 'checked' : ''}}">
        <td><input type="checkbox" ${{checked ? 'checked' : ''}} onchange="toggleLot('${{k}}', this)"></td>
        <td><strong>${{qty}}×</strong></td>
        <td><code>${{lot.part}}</code></td>
        <td><span class="swatch" style="background:${{lot.hex}};vertical-align:middle;margin-right:6px"></span>${{lot.color}}</td>
        <td>${{lot.name}}</td>
        <td><code>${{lot.element_id || '—'}}</code></td>
        <td>${{badge}}</td>
      </tr>`);
  }}
  tbody.innerHTML = rows.join('');
  updateProgress();
}}

window.addEventListener('DOMContentLoaded', renderTable);
</script>
</body>
</html>
"""


def _build_print_manual_html(cfg: ModelSiteConfig, inst: dict, bom: dict) -> str:
    """Clean A4-landscape printable LEGO manual HTML -> compiled to PDF via headless Chrome."""
    pages: list[str] = []

    pages.append(
        f"""\
<section class="page cover-page">
  <div class="cover-top">
    <div class="cover-badge">{esc(cfg.pdf_cover_badge)}</div>
    <h1>{esc(cfg.pdf_cover_title)}</h1>
    <h2>{cfg.pdf_cover_subtitle_html}</h2>
  </div>
  <div class="cover-hero">
    <img src="{esc(cfg.hero_img)}" alt="{esc(cfg.pdf_cover_title)} Cover">
  </div>
  <div class="cover-footer">
    <div><strong>{bom['total_pieces']}</strong><span>Total Pieces</span></div>
    <div><strong>{bom['unique_lots']}</strong><span>Unique Lots</span></div>
    <div><strong>{inst['total_books']} Books</strong><span>{inst['total_steps']} Build Steps</span></div>
    <div><strong>{esc(cfg.checks_badge)}</strong><span>Zero-Clash Validated</span></div>
  </div>
</section>"""
    )

    for b in inst["books"]:
        pages.append(
            f"""\
<section class="page book-cover">
  <div class="bc-left">
    <div class="cover-badge">BOOK {b['book_num']} OF {inst['total_books']}</div>
    <h1>{esc(b['title'])}</h1>
    <p>{esc(b['subtitle'])}</p>
    <div class="bc-stats">
      <span><strong>{b['total_pieces']}</strong> pieces</span>
      <span><strong>{b['step_count']}</strong> assembly steps</span>
    </div>
  </div>
  <div class="bc-right">
    <img src="{esc(b['hero_img'])}" alt="{esc(b['title'])}">
  </div>
</section>"""
        )

        for s in b["steps"]:
            chips = []
            for p in s["parts"]:
                chips.append(
                    f"""\
      <div class="p-item">
        <span class="sw" style="background:{esc(p['hex'])}"></span>
        <span class="pq">{p['qty']}×</span>
        <span class="pn"><code>{esc(p['part'])}</code> {esc(p['color'])} — {esc(short_name(p['name'], 36))}</span>
      </div>"""
                )
            pages.append(
                f"""\
<section class="page step-page">
  <div class="sp-head">
    <span class="sp-book">Book {b['book_num']}: {esc(b['title'])}</span>
    <span class="sp-num">STEP {s['step_num']} / {b['step_count']}</span>
    <span class="sp-title">{esc(s['title'])}</span>
    <span class="sp-count">+{s['pieces_added']} pcs ({s['pieces_cumulative']}/{b['total_pieces']})</span>
  </div>
  <div class="sp-main">
    <div class="sp-parts">
      <div class="sp-parts-hdr">PARTS REQUIRED</div>
      <div class="sp-parts-grid">
{chr(10).join(chips)}
      </div>
    </div>
    <div class="sp-img-col">
      <img src="{esc(s['image'])}" alt="Step {s['step_num']}">
      <div class="sp-note">{esc(s['note'])}</div>
    </div>
  </div>
</section>"""
            )

    lots = bom["lots"]
    per_page = 48
    for start in range(0, len(lots), per_page):
        chunk = lots[start : start + per_page]
        mid = (len(chunk) + 1) // 2
        cols_html = []
        for sub in (chunk[:mid], chunk[mid:]):
            rlist = []
            for l in sub:
                rlist.append(
                    f"<tr><td><strong>{l['qty']}×</strong></td>"
                    f"<td><code>{esc(l['part'])}</code></td>"
                    f"<td><span class='sw' style='background:{esc(l['hex'])}'></span> {esc(l['color'])}</td>"
                    f"<td>{esc(short_name(l['name'], 32))}</td>"
                    f"<td><code>{esc(l['element_id'] or '-')}</code></td></tr>"
                )
            cols_html.append(
                f"<table class='bom-tbl'><thead><tr><th>Qty</th><th>Part</th><th>Color</th><th>Name</th><th>ElemID</th></tr></thead>"
                f"<tbody>{''.join(rlist)}</tbody></table>"
            )
        pg_idx = start // per_page + 1
        pg_tot = (len(lots) + per_page - 1) // per_page
        pages.append(
            f"""\
<section class="page bom-page">
  <div class="sp-head">
    <span class="sp-book">UNIFIED COMPLETE COLLECTION BOM</span>
    <span class="sp-num">PAGE {pg_idx} / {pg_tot}</span>
    <span class="sp-title">{bom['total_pieces']} Total Pieces · {bom['unique_lots']} Unique Lots ({bom['errors']} Errors)</span>
  </div>
  <div class="bom-cols">
    {''.join(cols_html)}
  </div>
</section>"""
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{esc(cfg.pdf_cover_title)} — Printable LEGO Building Instructions</title>
  <style>
    @page {{ size: A4 landscape; margin: 8mm; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
      color: #1a241d; background: #fff; -webkit-print-color-adjust: exact; print-color-adjust: exact;
    }}
    .page {{
      width: 281mm; height: 194mm; page-break-after: always; break-after: page;
      display: flex; flex-direction: column; overflow: hidden;
      border: 1px solid #d9e2da; border-radius: 6px;
    }}
    .page:last-child {{ page-break-after: auto; break-after: auto; }}
    .cover-page {{
      background: linear-gradient(135deg, #134726 0%, #1e6b3a 65%, #277c46 100%);
      color: #fff; border: none; padding: 10mm 14mm; justify-content: space-between;
    }}
    .cover-badge {{
      display: inline-block; background: #f2cd37; color: #134726;
      font-weight: 900; font-size: 9pt; letter-spacing: 0.08em; padding: 2mm 4mm; border-radius: 4px;
    }}
    .cover-top h1 {{ margin: 3mm 0 1mm; font-size: 32pt; line-height: 1.05; }}
    .cover-top h2 {{ margin: 0; font-size: 14pt; font-weight: 500; opacity: 0.92; }}
    .cover-hero {{ flex: 1; display: flex; align-items: center; justify-content: center; min-height: 0; margin: 4mm 0; }}
    .cover-hero img {{ max-height: 100%; max-width: 78%; border-radius: 8px; box-shadow: 0 6mm 14mm rgba(0,0,0,0.35); }}
    .cover-footer {{
      display: grid; grid-template-columns: repeat(4, 1fr); gap: 5mm;
      border-top: 1px solid rgba(255,255,255,0.28); padding-top: 4mm;
    }}
    .cover-footer strong {{ display: block; font-size: 16pt; color: #f2cd37; }}
    .cover-footer span {{ font-size: 8.5pt; opacity: 0.88; }}
    .book-cover {{
      flex-direction: row; background: #f4f7f4; padding: 12mm; gap: 10mm; align-items: center;
    }}
    .bc-left {{ flex: 1; }}
    .bc-left h1 {{ margin: 4mm 0 3mm; font-size: 24pt; color: #134726; line-height: 1.12; }}
    .bc-left p {{ margin: 0 0 6mm; font-size: 11pt; color: #4a5a4f; line-height: 1.5; }}
    .bc-stats {{ display: flex; gap: 6mm; font-size: 11pt; color: #1e6b3a; }}
    .bc-right {{ flex: 1.25; height: 100%; display: flex; align-items: center; justify-content: center; }}
    .bc-right img {{ max-width: 100%; max-height: 100%; border-radius: 8px; border: 1px solid #d0dad2; }}
    .sp-head {{
      background: #134726; color: #fff; padding: 3mm 5mm;
      display: flex; align-items: center; gap: 4mm; border-bottom: 2.5px solid #f2cd37;
    }}
    .sp-book {{ font-size: 8.5pt; opacity: 0.85; font-weight: 600; }}
    .sp-num {{
      background: #f2cd37; color: #134726; font-weight: 900; font-size: 10pt;
      padding: 1mm 3mm; border-radius: 4px;
    }}
    .sp-title {{ font-size: 11.5pt; font-weight: 800; flex: 1; }}
    .sp-count {{ font-size: 8.5pt; font-weight: 700; opacity: 0.9; }}
    .sp-main {{ flex: 1; display: grid; grid-template-columns: 84mm 1fr; min-height: 0; }}
    .sp-parts {{
      background: #f2f6f2; border-right: 1px solid #d5dfd7; padding: 3mm 3.5mm;
      display: flex; flex-direction: column; overflow: hidden;
    }}
    .sp-parts-hdr {{
      font-size: 7.5pt; font-weight: 900; letter-spacing: 0.08em; color: #134726;
      margin-bottom: 2mm; border-bottom: 1px solid #c9d5cb; padding-bottom: 1mm;
    }}
    .sp-parts-grid {{ display: flex; flex-direction: column; gap: 1.1mm; }}
    .p-item {{
      background: #fff; border: 0.6px solid #d8e1da; border-radius: 3px;
      padding: 1mm 1.6mm; display: grid; grid-template-columns: 3.5mm 7mm 1fr;
      align-items: center; gap: 1.5mm; font-size: 7pt; line-height: 1.2;
    }}
    .sw {{
      width: 3.2mm; height: 3.2mm; border-radius: 1.5px; border: 0.5px solid rgba(0,0,0,0.35);
      display: inline-block; vertical-align: middle;
    }}
    .pq {{ font-weight: 900; color: #134726; font-size: 7.5pt; }}
    .pn code {{ background: #eef2ee; padding: 0 1mm; border-radius: 2px; font-weight: 700; }}
    .sp-img-col {{
      padding: 3.5mm 5mm; display: flex; flex-direction: column; justify-content: space-between;
      align-items: center; min-height: 0; background: #fff;
    }}
    .sp-img-col img {{
      max-width: 100%; max-height: 152mm; object-fit: contain;
      border-radius: 6px; border: 1px solid #e1e7e2;
    }}
    .sp-note {{
      width: 100%; margin-top: 2.5mm; font-size: 8.5pt; line-height: 1.35;
      background: #fdfae8; border-left: 3px solid #f2cd37; padding: 2mm 3mm; border-radius: 3px;
    }}
    .bom-cols {{
      flex: 1; display: grid; grid-template-columns: 1fr 1fr; gap: 4mm; padding: 3.5mm 4mm;
      align-items: start;
    }}
    .bom-tbl {{ width: 100%; border-collapse: collapse; font-size: 6.7pt; }}
    .bom-tbl th {{
      background: #e9f0ea; color: #134726; text-align: left; padding: 1.1mm 1.5mm;
      border-bottom: 1px solid #c5d3c8; font-size: 6.6pt;
    }}
    .bom-tbl td {{ padding: 0.9mm 1.5mm; border-bottom: 0.5px solid #ebefec; }}
    .bom-tbl code {{ font-size: 6.5pt; }}
  </style>
</head>
<body>
{chr(10).join(pages)}
</body>
</html>
"""


def rebuild_hub_index(docs_root: Path) -> None:
    """Auto-discover every `docs/<slug>/model_meta.json` and build the root GitHub Pages Collection Hub."""
    entries = []
    for meta_path in sorted(docs_root.glob("*/model_meta.json")):
        entries.append(json.loads(meta_path.read_text(encoding="utf-8")))

    cards = []
    for m in entries:
        slug = m["slug"]
        cards.append(
            f"""\
    <div class="card">
      <a href="{esc(slug)}/index.html">
        <img src="{esc(slug)}/{esc(m['hero_img'])}" alt="{esc(m['title'])}">
      </a>
      <div class="card-body">
        <div class="pill-row" style="margin-bottom:0.4rem;">
          <span class="pill gold" style="font-size:0.75rem">{esc(m['scale_badge'])}</span>
          <span class="pill" style="background:#edf3ee;color:#134726;border-color:#d0ddd3;font-size:0.75rem">{m['total_pieces']:,} pcs · {m['total_steps']} steps</span>
        </div>
        <h3><a href="{esc(slug)}/index.html">{esc(m['title'])}</a></h3>
        <p>{esc(m['summary'])}</p>
        <div class="btn-row" style="margin-top:auto;padding-top:0.75rem;">
          <a class="btn btn-green" href="{esc(slug)}/index.html" style="padding:0.45rem 0.9rem;font-size:0.86rem;">Open Model →</a>
          <a class="btn btn-primary" href="viewer/index.html?model={esc(slug)}" style="padding:0.45rem 0.85rem;font-size:0.86rem;box-shadow:none;">3D WebGPU</a>
          <a class="btn btn-outline" href="{esc(slug)}/instructions.html" style="padding:0.45rem 0.85rem;font-size:0.86rem;">Instructions</a>
          <a class="btn btn-outline" href="{esc(slug)}/{esc(m['pdf_filename'])}" download style="padding:0.45rem 0.85rem;font-size:0.86rem;">PDF</a>
        </div>
      </div>
    </div>"""
        )

    cards.append(
        """\
    <div class="card-dashed">
      <span class="pill" style="background:#e9f0ea;color:#134726;border-color:#c9d8cd;">UPCOMING BUILDS</span>
      <h3>More Mechanical LEGO Machines Coming Soon</h3>
      <p>
        This repository uses a shared programmatic LDraw + Blender 5.3 pipeline (<code>lib/</code>) designed
        for realistic, physically validated functional machines — classic tractors, cranes, and construction equipment.
      </p>
      <p style="font-size:0.84rem;">
        Every new model lives in its own top-level folder and publishes automatically to this hub.
      </p>
    </div>"""
    )

    hub_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Functional LEGO Machines — LDraw &amp; Blender MOC Collection</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="index.html">
      <span class="brand-badge">LEGO MOCs</span>
      <span>Functional Mechanical Machines</span>
    </a>
    <nav class="nav-links">
      <a href="index.html" class="active">All Models ({len(entries)})</a>
      <a href="viewer/index.html" class="cta-pdf">3D WebGPU Viewer</a>
    </nav>
  </div>
</header>
<main class="container">
  <section class="hero" style="grid-template-columns:1fr;padding:2rem 2.25rem;">
    <div>
      <div class="pill-row">
        <span class="pill gold">Programmatic LDraw + Blender 5.3</span>
        <span class="pill">Zero-Clash Validated</span>
        <span class="pill">Rebrickable &amp; BrickLink Ready</span>
      </div>
      <h1>Realistic Functional LEGO Machines</h1>
      <p style="max-width:780px;margin-bottom:0;">
        Custom mechanical LEGO MOCs engineered in Python/LDraw, kinematically simulated in Blender 5.3,
        and published with illustrated step-by-step instructions, printable A4 PDFs, and single-click ordering BOMs.
      </p>
    </div>
  </section>

  <h2 class="section-title">Available Models</h2>
  <p class="section-sub">Select a model to browse its illustrated build manual, interactive parts list, and downloadable PDF.</p>
  <div class="grid-2">
{chr(10).join(cards)}
  </div>
</main>
<footer>
  Functional LEGO Mechanical MOC Collection · Shared LDraw + Blender 5.3 Pipeline
</footer>
</body>
</html>
"""
    (docs_root / ".nojekyll").write_text("", encoding="utf-8")
    (docs_root / "style.css").write_text(SHARED_CSS, encoding="utf-8")
    (docs_root / "index.html").write_text(hub_html, encoding="utf-8")


def build_model_site(
    cfg: ModelSiteConfig,
    *,
    docs_root: Path,
    renders_dir: Path,
    hero_globs: tuple[str, ...],
    youtube_id: str = "",
    skip_pdf: bool = False,
) -> Path:
    """Build `<docs_root>/<cfg.slug>/` static site + PDF, and refresh the root hub `docs/index.html`."""
    model_docs = docs_root / cfg.slug
    inst = json.loads((model_docs / "data" / "instructions.json").read_text(encoding="utf-8"))
    bom = json.loads((model_docs / "data" / "collection_bom.json").read_text(encoding="utf-8"))

    hero_dir = model_docs / "img" / "hero"
    hero_dir.mkdir(parents=True, exist_ok=True)
    if renders_dir.exists():
        for pattern in hero_globs:
            for p in renders_dir.glob(pattern):
                shutil.copy2(p, hero_dir / p.name)

    (model_docs / "index.html").write_text(_build_index_html(cfg, inst, bom, youtube_id=youtube_id), encoding="utf-8")
    (model_docs / "instructions.html").write_text(_build_instructions_html(cfg, inst, bom), encoding="utf-8")
    (model_docs / "parts.html").write_text(_build_parts_html(cfg, inst, bom), encoding="utf-8")
    print_html = model_docs / "print_manual.html"
    print_html.write_text(_build_print_manual_html(cfg, inst, bom), encoding="utf-8")

    meta = {
        "slug": cfg.slug,
        "title": cfg.hero_heading,
        "summary": cfg.hub_summary,
        "scale_badge": cfg.scale_badge,
        "hero_img": cfg.hero_img,
        "pdf_filename": cfg.pdf_filename,
        "total_pieces": bom["total_pieces"],
        "unique_lots": bom["unique_lots"],
        "total_books": inst["total_books"],
        "total_steps": inst["total_steps"],
    }
    (model_docs / "model_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    rebuild_hub_index(docs_root)

    if not skip_pdf:
        pdf_out = model_docs / cfg.pdf_filename
        cmd = [
            "google-chrome",
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_out.resolve()}",
            print_html.resolve().as_uri(),
        ]
        print(f"Generating print-ready PDF via headless Google Chrome -> {pdf_out} ...")
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Generated PDF manual: {pdf_out} ({pdf_out.stat().st_size / (1024 * 1024):.2f} MB)")

    print(f"Generated GitHub Pages site: {model_docs}/ and updated hub {docs_root / 'index.html'}")
    return model_docs
