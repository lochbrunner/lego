#!/usr/bin/env python3
"""Build the complete static GitHub Pages documentation site (docs/) AND print-ready PDF manual
(docs/fendt_dieselross_instructions.pdf) for the Fendt Dieselross F24 + 4 Rear Implements.

Reads:
  - docs/data/instructions.json  (28 rendered step PNGs + exact per-step validated parts)
  - docs/data/collection_bom.json (unified 1,061-piece / 185-lot ordering BOM)
  - renders/fendt_v2_*.png & renders/impl_*.png (copied into docs/img/hero/)

Generates:
  - docs/.nojekyll
  - docs/style.css
  - docs/index.html              (Landing showcase + embedded video + gallery + downloads)
  - docs/instructions.html       (Interactive 5-Book / 28-Step LEGO manual with callout boxes)
  - docs/parts.html              (Interactive searchable/filterable Parts Checklist + 1-click BOMs)
  - docs/print_manual.html       (A4 landscape print-engineered LEGO instruction book)
  - docs/fendt_dieselross_instructions.pdf (Generated via headless Google Chrome --print-to-pdf)
"""

from __future__ import annotations

import html
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"


def esc(val: object) -> str:
    return html.escape(str(val), quote=True)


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

/* Video section */
.video-box {
  background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
  padding: 1.25rem; box-shadow: var(--shadow);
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
.book-tabs {
  display: flex; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 1.4rem;
}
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
.step-body {
  display: grid; grid-template-columns: 340px 1fr; gap: 0;
}
.step-callout {
  background: #f2f6f2; border-right: 1px solid var(--border); padding: 1rem;
  display: flex; flex-direction: column; gap: 0.55rem;
}
.callout-title {
  font-size: 0.78rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.06em;
  color: var(--fendt-dark); display: flex; justify-content: space-between;
}
.callout-list {
  display: flex; flex-direction: column; gap: 0.32rem; max-height: 440px; overflow-y: auto;
}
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


def nav_html(active: str) -> str:
    def cls(name: str) -> str:
        return ' class="active"' if active == name else ""

    return f"""\
<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="index.html">
      <span class="brand-badge">FENDT F24</span>
      <span>Dieselross LEGO Collection</span>
    </a>
    <nav class="nav-links">
      <a href="index.html"{cls("index")}>Overview &amp; Video</a>
      <a href="instructions.html"{cls("instructions")}>Build Instructions (28 Steps)</a>
      <a href="parts.html"{cls("parts")}>Unified Parts List (1,061 pcs)</a>
      <a href="fendt_dieselross_instructions.pdf" class="cta-pdf" download>Download PDF Manual</a>
    </nav>
  </div>
</header>"""


def build_index_html(inst: dict, bom: dict, youtube_id: str = "") -> str:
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

    gallery_items = [
        ("img/hero/fendt_v2_ref_front_left.png", "Fendt Dieselross F24 — Reference Front-Left 3/4 (Option B Slim Front Wheels)"),
        ("img/hero/fendt_v2_front_right_mower.png", "12-Stud Bright-Red Mähbalken in Grass-Cutting Position"),
        ("img/hero/fendt_v2_action_hood_hitch.png", "Stepped Bonnet Open (+52°), 2-Cyl Engine, Folded Mower & Raised 3-Point Hitch"),
        ("img/hero/fendt_v2_rear_open.png", "Airy Open Rear End — Hinged Fenders, Tubular Handrails, PTO & Worm-Gear Hitch"),
        ("img/hero/impl_kreiselheuer_lifted.png", "Kreiselheuer — Lifted Parallel on 3-Point Hitch"),
        ("img/hero/impl_kartoffelroder_lifted.png", "Kartoffelroder (Schleuderradroder) — 8-Spoked Spinner & Fangkorb"),
        ("img/hero/impl_drehpflug_flip.png", "Zweischar-Volldrehpflug — Mid-Air 180° Reversible Turnover Action"),
        ("img/hero/impl_kipper_tipping.png", "Einachs-Kipper — 40° Hydraulic Tipping Action with Telescoping Ram & Swinging Tailgate"),
    ]
    gal_html = "\n".join(
        f"""\
    <div class="card">
      <img src="{esc(src)}" alt="{esc(cap)}" loading="lazy" onclick="openLightbox(this.src)">
      <div class="card-body"><p>{esc(cap)}</p></div>
    </div>"""
        for src, cap in gallery_items
    )

    if youtube_id:
        video_section = f"""\
  <h2 class="section-title">Blender 5.3 Functional Mechanism Showcase</h2>
  <p class="section-sub">9-second 360° HD studio turntable demonstrating lock-to-lock drag-link steering, rolling drivetrain &amp; PTO, folding <em>Mähbalken</em>, hinged stepped bonnet, and worm-gear 3-point hitch.</p>
  <div class="video-box" style="aspect-ratio:16/9;">
    <iframe src="https://www.youtube-nocookie.com/embed/{esc(youtube_id)}" title="Fendt Dieselross F24 Blender Showcase" style="width:100%;height:100%;border:0;" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe>
  </div>"""
    else:
        video_section = """\
  <!-- Showcase Video: Once uploaded to YouTube, re-run `python3 scripts/build_docs_site.py --youtube-id YOUR_ID` (or replace this block with an iframe) -->
  <h2 class="section-title">Blender 5.3 Functional Mechanism Showcase</h2>
  <p class="section-sub">9-second 360° HD studio turntable demonstrating lock-to-lock drag-link steering, rolling drivetrain &amp; PTO, folding <em>Mähbalken</em>, hinged stepped bonnet, and worm-gear 3-point hitch.</p>
  <div class="video-box" style="position:relative;">
    <img src="img/hero/fendt_v2_action_hood_hitch.png" alt="Fendt Dieselross F24 Functional Showcase Preview" style="width:100%;display:block;cursor:zoom-in;" onclick="openLightbox(this.src)">
    <div style="padding:0.85rem 1.2rem;background:#134726;color:#fff;font-size:0.9rem;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;">
      <span><strong>HD Showcase Video</strong> — Rendered locally in Blender 5.3 (YouTube embed coming soon).</span>
      <span style="opacity:0.85;font-size:0.82rem;">Run <code>python3 scripts/build_docs_site.py --youtube-id &lt;ID&gt;</code> to embed</span>
    </div>
  </div>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Fendt Dieselross F24 — LEGO Technic Collection &amp; Building Instructions</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
{nav_html("index")}
<main class="container">
  <section class="hero">
    <div>
      <div class="pill-row">
        <span class="pill gold">~1:11 Scale Functional MOC</span>
        <span class="pill">{bom['total_pieces']} Pieces · {bom['unique_lots']} Lots</span>
        <span class="pill">15/15 Physical Checks Passed</span>
        <span class="pill">0 BOM Errors</span>
      </div>
      <h1>Classic 1950s Fendt Dieselross F24 + Four Rear Implements</h1>
      <p>
        Designed programmatically in LDraw and kinematically validated in Blender 5.3.
        Features exposed left-side drag-link steering (<em>Lenkstange</em>), a working 2-cylinder piston engine,
        spinning rear PTO, self-locking worm-gear 3-point hitch, folding 12-stud <em>Mähbalken</em>,
        and four quick-attach 1950s farm utilities.
      </p>
      <div class="btn-row">
        <a class="btn btn-primary" href="instructions.html">Start Building (28 Steps)</a>
        <a class="btn btn-secondary" href="fendt_dieselross_instructions.pdf" download>Download PDF Manual</a>
        <a class="btn btn-secondary" href="parts.html">Unified Parts List</a>
      </div>
    </div>
    <div class="hero-media">
      <img src="img/hero/fendt_v2_ref_front_left.png" alt="Fendt Dieselross F24 LEGO Model">
    </div>
  </section>

{video_section}

  <h2 class="section-title">Complete 5-Book Collection</h2>
  <p class="section-sub">Every implement couples physically onto the tractor's rear 3-point hitch or <em>Ackerschiene</em> drawbar with zero overlaps.</p>
  <div class="grid-3">
{chr(10).join(books_cards)}
  </div>

  <h2 class="section-title">Single Unified Ordering BOM ({bom['total_pieces']} Pieces · {bom['unique_lots']} Lots)</h2>
  <p class="section-sub">Validated against the official Rebrickable catalog (0 errors). Upload directly to BrickLink, Rebrickable, or LEGO Pick a Brick.</p>
  <div class="download-grid">
    <div class="dl-card">
      <strong>BrickLink Wanted List XML</strong>
      <span>Direct 1-click upload via BrickLink → Wanted List → Upload XML.</span>
      <a href="bom/fendt_complete_collection_bricklink.xml" download>Download XML →</a>
    </div>
    <div class="dl-card">
      <strong>LEGO Pick a Brick CSV</strong>
      <span>Official LEGO Element IDs &amp; quantities for direct PaB import.</span>
      <a href="bom/fendt_complete_collection_pab.csv" download>Download PaB CSV →</a>
    </div>
    <div class="dl-card">
      <strong>Rebrickable Custom List CSV</strong>
      <span>Part numbers, Rebrickable color IDs &amp; quantities.</span>
      <a href="bom/fendt_complete_collection_rebrickable.csv" download>Download CSV →</a>
    </div>
    <div class="dl-card">
      <strong>Printable PDF Build Manual</strong>
      <span>Complete 5-book, 28-step illustrated instruction manual (A4 landscape).</span>
      <a href="fendt_dieselross_instructions.pdf" download>Download PDF →</a>
    </div>
  </div>

  <h2 class="section-title">Studio &amp; Mechanical Action Gallery</h2>
  <p class="section-sub">Click any image to view full resolution.</p>
  <div class="grid-2">
{gal_html}
  </div>
</main>
<div class="lightbox" id="lightbox" onclick="this.classList.remove('open')"><img id="lbImg" alt=""></div>
<footer>
  Fendt Dieselross F24 LEGO MOC · Programmatic LDraw + Blender 5.3 Pipeline · Ready for GitHub Pages
</footer>
<script>
function openLightbox(src) {{
  document.getElementById('lbImg').src = src;
  document.getElementById('lightbox').classList.add('open');
}}
</script>
</body>
</html>
"""


def build_instructions_html(inst: dict) -> str:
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
        <a class="btn btn-primary" href="fendt_dieselross_instructions.pdf" download>Full PDF Manual</a>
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
  <title>Building Instructions — Fendt Dieselross F24 LEGO Collection</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
{nav_html("instructions")}
<main class="container">
  <h1 class="section-title" style="margin-top:0.2rem">Step-by-Step Building Instructions</h1>
  <p class="section-sub">28 progressive illustrated steps across 5 build books ({inst['total_pieces']} total pieces). Click any render to zoom; check off completed steps as you build.</p>

  <div class="book-tabs">
    <button class="book-tab" data-book="all" onclick="selectBook('all')">Show All 5 Books</button>
    {chr(10).join(tabs)}
  </div>

{chr(10).join(sections)}
</main>
<div class="lightbox" id="lightbox" onclick="this.classList.remove('open')"><img id="lbImg" alt=""></div>
<footer>
  Fendt Dieselross F24 LEGO MOC · 28 Verified Steps · <a href="fendt_dieselross_instructions.pdf" download>Download Printable PDF</a>
</footer>
<script>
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
  localStorage.setItem('step_' + cb.dataset.stepDone, cb.checked ? '1' : '0');
}}
window.addEventListener('DOMContentLoaded', () => {{
  document.querySelectorAll('input[data-step-done]').forEach(cb => {{
    cb.checked = localStorage.getItem('step_' + cb.dataset.stepDone) === '1';
  }});
  const h = (location.hash || '').replace('#', '');
  if (h && document.querySelector('.book-tab[data-book="' + h + '"]')) selectBook(h);
}});
</script>
</body>
</html>
"""


def build_parts_html(bom: dict) -> str:
    bom_json_inline = json.dumps(bom)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Unified Parts List (1,061 pcs) — Fendt Dieselross F24 LEGO Collection</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
{nav_html("parts")}
<main class="container">
  <h1 class="section-title" style="margin-top:0.2rem">Unified Ordering Parts List &amp; Sorting Checklist</h1>
  <p class="section-sub">
    Single merged BOM for the Fendt Dieselross F24 + all 4 interchangeable rear implements:
    <strong>{bom['total_pieces']} pieces</strong> across <strong>{bom['unique_lots']} unique lots</strong> (0 unavailable parts).
  </p>

  <div class="download-grid" style="margin-bottom:1.25rem">
    <div class="dl-card">
      <strong>BrickLink Wanted List XML</strong>
      <span>Complete 5-model collection (185 lots)</span>
      <a href="bom/fendt_complete_collection_bricklink.xml" download>Download XML →</a>
    </div>
    <div class="dl-card">
      <strong>LEGO Pick a Brick CSV</strong>
      <span>Official LEGO Element IDs + quantities</span>
      <a href="bom/fendt_complete_collection_pab.csv" download>Download PaB CSV →</a>
    </div>
    <div class="dl-card">
      <strong>Rebrickable CSV</strong>
      <span>Import directly as a Rebrickable Custom List</span>
      <a href="bom/fendt_complete_collection_rebrickable.csv" download>Download CSV →</a>
    </div>
    <div class="dl-card">
      <strong>Markdown BOM Table</strong>
      <span>Plain-text reference with set counts &amp; notes</span>
      <a href="bom/fendt_complete_collection_bom.md" download>Download MD →</a>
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
      <button class="filter-pill active" data-model="all" onclick="setModel('all')">All 5 Models</button>
      <button class="filter-pill" data-model="tractor" onclick="setModel('tractor')">Tractor</button>
      <button class="filter-pill" data-model="kreiselheuer" onclick="setModel('kreiselheuer')">Kreiselheuer</button>
      <button class="filter-pill" data-model="kartoffelroder" onclick="setModel('kartoffelroder')">Kartoffelroder</button>
      <button class="filter-pill" data-model="drehpflug" onclick="setModel('drehpflug')">Volldrehpflug</button>
      <button class="filter-pill" data-model="kipper" onclick="setModel('kipper')">Einachs-Kipper</button>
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
<footer>
  Note: Option B front rim <code>86652</code> in Red (Element ID <code>6613799</code>, Qty 2) is a new-for-2026 LEGO element; all other 184 lots are widely stocked common parts.
</footer>
<script>
const BOM = {bom_json_inline};
let currentModel = 'all';

function lotKey(lot) {{ return 'bom_' + lot.part + '_' + lot.rb_color; }}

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
      ? `<span class="tag-warn">2026 New (${{lot.set_count}} set)</span>`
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
      </tr>
    `);
  }}
  tbody.innerHTML = rows.join('');
  updateProgress();
}}

window.addEventListener('DOMContentLoaded', renderTable);
</script>
</body>
</html>
"""


def short_name(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rstrip(" ([-")
    return cut + "…"


def build_print_manual_html(inst: dict, bom: dict) -> str:
    """Clean A4-landscape printable LEGO manual HTML -> compiled to PDF via headless Chrome."""
    pages: list[str] = []

    # Cover Page
    pages.append(
        f"""\
<section class="page cover-page">
  <div class="cover-top">
    <div class="cover-badge">OFFICIAL MOC BUILD MANUAL · SCALE ~1:11</div>
    <h1>Fendt Dieselross F24</h1>
    <h2>+ Side <em>Mähbalken</em> &amp; Four Classic 1950s Rear Implements</h2>
  </div>
  <div class="cover-hero">
    <img src="img/hero/fendt_v2_ref_front_left.png" alt="Fendt Dieselross F24 Cover">
  </div>
  <div class="cover-footer">
    <div><strong>{bom['total_pieces']}</strong><span>Total Pieces</span></div>
    <div><strong>{bom['unique_lots']}</strong><span>Unique Lots</span></div>
    <div><strong>5 Books</strong><span>28 Build Steps</span></div>
    <div><strong>15 / 15 PASS</strong><span>Zero-Clash Validated</span></div>
  </div>
</section>"""
    )

    # All 5 Books + 28 Steps (1 crisp A4 landscape page per step + compact book title header!)
    for b in inst["books"]:
        # Book cover page
        pages.append(
            f"""\
<section class="page book-cover">
  <div class="bc-left">
    <div class="cover-badge">BOOK {b['book_num']} OF 5</div>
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

        # Individual step pages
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

    # Compact Final Unified Parts Inventory Pages (48 lots = 24 rows x 2 cols -> 4 balanced pages for 185 lots!)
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
    <span class="sp-title">{bom['total_pieces']} Total Pieces · {bom['unique_lots']} Unique Lots (0 Errors)</span>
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
  <title>Fendt Dieselross F24 — Printable LEGO Building Instructions</title>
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

    /* Cover */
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

    /* Book Cover */
    .book-cover {{
      flex-direction: row; background: #f4f7f4; padding: 12mm; gap: 10mm; align-items: center;
    }}
    .bc-left {{ flex: 1; }}
    .bc-left h1 {{ margin: 4mm 0 3mm; font-size: 24pt; color: #134726; line-height: 1.12; }}
    .bc-left p {{ margin: 0 0 6mm; font-size: 11pt; color: #4a5a4f; line-height: 1.5; }}
    .bc-stats {{ display: flex; gap: 6mm; font-size: 11pt; color: #1e6b3a; }}
    .bc-right {{ flex: 1.25; height: 100%; display: flex; align-items: center; justify-content: center; }}
    .bc-right img {{ max-width: 100%; max-height: 100%; border-radius: 8px; border: 1px solid #d0dad2; }}

    /* Step Page */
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

    /* BOM Pages */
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


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Build GitHub Pages static site and PDF manual.")
    ap.add_argument("--youtube-id", default="", help="Optional YouTube video ID to embed on index.html")
    ap.add_argument("--skip-pdf", action="store_true", help="Skip regenerating the PDF manual")
    args = ap.parse_args()

    inst = json.loads((DOCS / "data" / "instructions.json").read_text(encoding="utf-8"))
    bom = json.loads((DOCS / "data" / "collection_bom.json").read_text(encoding="utf-8"))

    # Copy all 14 crisp studio hero renders into docs/img/hero/
    hero_dir = DOCS / "img" / "hero"
    hero_dir.mkdir(parents=True, exist_ok=True)
    for p in list((ROOT / "renders").glob("fendt_v2_*.png")) + list((ROOT / "renders").glob("impl_*.png")):
        shutil.copy2(p, hero_dir / p.name)

    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS / "style.css").write_text(SHARED_CSS, encoding="utf-8")
    (DOCS / "index.html").write_text(build_index_html(inst, bom, youtube_id=args.youtube_id), encoding="utf-8")
    (DOCS / "instructions.html").write_text(build_instructions_html(inst), encoding="utf-8")
    (DOCS / "parts.html").write_text(build_parts_html(bom), encoding="utf-8")
    print_html = DOCS / "print_manual.html"
    print_html.write_text(build_print_manual_html(inst, bom), encoding="utf-8")

    if not args.skip_pdf:
        pdf_out = DOCS / "fendt_dieselross_instructions.pdf"
        cmd = [
            "google-chrome",
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_out.resolve()}",
            print_html.resolve().as_uri(),
        ]
        print("Generating print-ready PDF via headless Google Chrome...")
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        print(f"Generated PDF manual: {pdf_out} ({pdf_out.stat().st_size / (1024 * 1024):.2f} MB)")
    print("Generated GitHub Pages static site in docs/ (index.html, instructions.html, parts.html, style.css, .nojekyll)")


if __name__ == "__main__":
    main()
