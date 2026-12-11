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
  --bg: #f8f9f7;
  --surface: #ffffff;
  --surface-alt: #f2f4f1;
  --surface-hover: #ecefe9;
  --border: #e5e8e3;
  --border-strong: #cdd3cb;
  --ink: #161a17;
  --ink-secondary: #434d47;
  --muted: #6c7670;
  --accent: #2c6e49;
  --accent-hover: #215739;
  --accent-soft: #eaf3ee;
  --cta-bg: #161a17;
  --cta-hover: #2d342f;
  --warn-bg: #fef7e0;
  --warn-ink: #8a5a00;
  --radius-sm: 8px;
  --radius: 14px;
  --radius-lg: 20px;
  --shadow-sm: 0 1px 2px rgba(15, 23, 18, 0.04);
  --shadow: 0 1px 2px rgba(15, 23, 18, 0.04), 0 8px 24px rgba(15, 23, 18, 0.045);
  --shadow-lg: 0 2px 6px rgba(15, 23, 18, 0.04), 0 18px 40px rgba(15, 23, 18, 0.065);
  --font-sans: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}

* { box-sizing: border-box; }
html { scroll-behavior: smooth; -webkit-font-smoothing: antialiased; -moz-osx-font-smoothing: grayscale; }
body {
  margin: 0;
  font-family: var(--font-sans);
  color: var(--ink);
  background: var(--bg);
  line-height: 1.6;
  font-size: 15px;
}
a { color: var(--accent); text-decoration: none; transition: color 0.15s ease; }
a:hover { color: var(--accent-hover); }
code {
  font-family: var(--font-mono);
  font-size: 0.84em;
  background: var(--surface-alt);
  color: var(--ink);
  padding: 0.12rem 0.38rem;
  border-radius: 5px;
}

/* Minimal Frosted Navigation */
.topbar {
  position: sticky; top: 0; z-index: 100;
  background: rgba(248, 249, 247, 0.86);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--border);
  color: var(--ink);
}
.topbar-inner {
  max-width: 1200px; margin: 0 auto; padding: 0.85rem 1.5rem;
  display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap;
}
.brand-group { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.hub-back {
  color: var(--muted); font-size: 0.82rem; font-weight: 600;
  padding: 0.3rem 0.65rem; border-radius: 999px; border: 1px solid var(--border);
  background: var(--surface); transition: all 0.15s ease;
}
.hub-back:hover { background: var(--surface-alt); color: var(--ink); border-color: var(--border-strong); }
.brand {
  display: inline-flex; align-items: center; gap: 0.6rem;
  color: var(--ink); font-weight: 700; font-size: 1rem; letter-spacing: -0.015em;
}
.brand:hover { color: var(--ink); }
.brand-mark {
  width: 24px; height: 24px; border-radius: 7px;
  background: var(--ink); color: #fff;
  display: inline-flex; align-items: center; justify-content: center;
  flex-shrink: 0;
}
.brand-badge {
  background: var(--surface-alt); color: var(--ink-secondary);
  border: 1px solid var(--border);
  padding: 0.16rem 0.52rem; border-radius: 999px;
  font-family: var(--font-mono); font-size: 0.72rem; font-weight: 600; letter-spacing: 0.03em;
}
.nav-links { display: flex; gap: 0.3rem; flex-wrap: wrap; align-items: center; }
.nav-links a {
  color: var(--ink-secondary); font-weight: 500; font-size: 0.88rem;
  padding: 0.42rem 0.8rem; border-radius: 999px; transition: background 0.15s ease, color 0.15s ease;
}
.nav-links a:hover { background: var(--surface-alt); color: var(--ink); }
.nav-links a.active { background: var(--surface-alt); color: var(--ink); font-weight: 600; }
.nav-links a.cta-pdf {
  background: var(--cta-bg); color: #fff; font-weight: 600; margin-left: 0.25rem;
}
.nav-links a.cta-pdf:hover { background: var(--cta-hover); color: #fff; }

.container { max-width: 1200px; margin: 0 auto; padding: 2.5rem 1.5rem 4.5rem; }

/* Hub Editorial Intro */
.hub-intro {
  padding: 1.5rem 0 2.75rem;
  border-bottom: 1px solid var(--border);
  margin-bottom: 2.75rem;
}
.eyebrow {
  font-family: var(--font-mono);
  font-size: 0.75rem; font-weight: 600; letter-spacing: 0.1em;
  text-transform: uppercase; color: var(--accent);
  margin: 0 0 0.85rem;
}
.hub-intro h1 {
  margin: 0 0 1rem;
  font-size: clamp(2.15rem, 4.2vw, 3.15rem);
  font-weight: 700; line-height: 1.08; letter-spacing: -0.032em;
  color: var(--ink); max-width: 720px;
}
.hub-intro p {
  margin: 0; color: var(--ink-secondary);
  font-size: 1.06rem; line-height: 1.65; max-width: 640px;
}
.spec-strip {
  display: flex; flex-wrap: wrap; gap: 1.5rem; margin-top: 1.75rem;
  font-family: var(--font-mono); font-size: 0.78rem; color: var(--muted);
}
.spec-strip span { display: inline-flex; align-items: center; gap: 0.45rem; }
.spec-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--accent); opacity: 0.75; }

/* Hub Featured Showcase Card */
.hub-feature {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow);
  overflow: hidden;
  display: grid; grid-template-columns: 1.15fr 1fr;
  transition: box-shadow 0.22s ease, border-color 0.22s ease;
  margin-bottom: 1.5rem;
}
.hub-feature:hover {
  box-shadow: var(--shadow-lg);
  border-color: var(--border-strong);
}
.hub-feature-media {
  background: #eff1ee;
  overflow: hidden;
  display: flex; align-items: center; justify-content: center;
  min-height: 320px;
}
.hub-feature-media img {
  width: 100%; height: 100%; object-fit: cover; display: block;
  transition: transform 0.45s cubic-bezier(0.22, 1, 0.36, 1);
}
.hub-feature:hover .hub-feature-media img { transform: scale(1.025); }
.hub-feature-body {
  padding: 2.25rem 2.25rem 2rem;
  display: flex; flex-direction: column; justify-content: center; gap: 0.9rem;
}
.hub-feature-body h2 {
  margin: 0; font-size: 1.55rem; font-weight: 700; line-height: 1.2; letter-spacing: -0.024em;
  color: var(--ink);
}
.hub-feature-body h2 a { color: inherit; }
.hub-feature-body h2 a:hover { color: var(--accent); }
.hub-feature-body p {
  margin: 0; color: var(--ink-secondary); font-size: 0.94rem; line-height: 1.65;
}
.meta-row {
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem;
}
.meta-tag {
  font-family: var(--font-mono); font-size: 0.74rem; font-weight: 500;
  color: var(--ink-secondary); background: var(--surface-alt);
  border: 1px solid var(--border);
  padding: 0.24rem 0.62rem; border-radius: 999px;
}
.meta-tag.accent {
  background: var(--accent-soft); color: var(--accent); border-color: transparent; font-weight: 600;
}
.upcoming-note {
  display: flex; align-items: center; justify-content: space-between; gap: 1.25rem; flex-wrap: wrap;
  padding: 1.15rem 1.4rem;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  color: var(--ink-secondary);
  font-size: 0.88rem;
  margin-top: 2rem;
}
.upcoming-note strong { color: var(--ink); font-weight: 600; margin-right: 0.35rem; }
.upcoming-note .meta-tag { flex-shrink: 0; }

/* Model Page Hero (Airy Light Editorial Card) */
.hero {
  background: var(--surface);
  color: var(--ink);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 2.25rem;
  display: grid; grid-template-columns: 1.05fr 1.15fr; gap: 2.25rem; align-items: center;
  box-shadow: var(--shadow);
  margin-bottom: 2.5rem;
}
.hero h1 {
  margin: 0 0 0.75rem; font-size: clamp(1.75rem, 3vw, 2.3rem);
  font-weight: 700; line-height: 1.14; letter-spacing: -0.028em; color: var(--ink);
}
.hero p { margin: 0 0 1.4rem; color: var(--ink-secondary); font-size: 0.98rem; line-height: 1.65; }
.pill-row { display: flex; flex-wrap: wrap; gap: 0.45rem; margin-bottom: 1.15rem; }
.pill {
  background: var(--surface-alt); border: 1px solid var(--border); color: var(--ink-secondary);
  padding: 0.24rem 0.65rem; border-radius: 999px;
  font-family: var(--font-mono); font-size: 0.74rem; font-weight: 500;
}
.pill.gold {
  background: var(--accent-soft); color: var(--accent); border-color: transparent; font-weight: 600;
}
.btn-row { display: flex; flex-wrap: wrap; gap: 0.55rem; }
.btn {
  display: inline-flex; align-items: center; gap: 0.45rem;
  padding: 0.58rem 1.05rem; border-radius: 999px; font-weight: 600; font-size: 0.88rem;
  border: 1px solid transparent; cursor: pointer;
  transition: transform 0.14s ease, background 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease;
}
.btn:hover { transform: translateY(-1px); }
.btn-primary {
  background: var(--cta-bg); color: #fff;
  box-shadow: 0 2px 8px rgba(22, 26, 23, 0.12);
}
.btn-primary:hover { background: var(--cta-hover); color: #fff; }
.btn-secondary {
  background: var(--surface); color: var(--ink); border-color: var(--border-strong);
}
.btn-secondary:hover { background: var(--surface-alt); color: var(--ink); border-color: #b4bdb3; }
.btn-green {
  background: var(--accent); color: #fff;
}
.btn-green:hover { background: var(--accent-hover); color: #fff; }
.btn-outline {
  background: var(--surface); color: var(--ink-secondary); border-color: var(--border);
}
.btn-outline:hover { background: var(--surface-alt); color: var(--ink); border-color: var(--border-strong); }
.hero-media img, .hero-media video {
  width: 100%; border-radius: var(--radius); display: block;
  border: 1px solid var(--border); background: #eff1ee;
}

/* Section Headings & Grids */
.section-head {
  display: flex; align-items: baseline; justify-content: space-between; gap: 1rem; flex-wrap: wrap;
  margin-bottom: 1.25rem;
}
.section-title {
  font-size: 1.38rem; font-weight: 700; letter-spacing: -0.022em;
  margin: 2.75rem 0 0.35rem; color: var(--ink);
  display: flex; align-items: center; gap: 0.5rem;
}
.section-sub { margin: 0 0 1.4rem; color: var(--muted); font-size: 0.95rem; }
.grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: 1.25rem; }
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 1.25rem; }

.card {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  box-shadow: var(--shadow-sm); overflow: hidden; display: flex; flex-direction: column;
  transition: transform 0.18s ease, box-shadow 0.2s ease, border-color 0.2s ease;
}
.card:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow);
  border-color: var(--border-strong);
}
.card img { width: 100%; aspect-ratio: 4 / 3; object-fit: cover; display: block; background: #eff1ee; }
.card-body { padding: 1.25rem 1.35rem; flex: 1; display: flex; flex-direction: column; gap: 0.5rem; }
.card-body h3 { margin: 0; font-size: 1.06rem; font-weight: 700; letter-spacing: -0.015em; color: var(--ink); }
.card-body h3 a { color: inherit; }
.card-body h3 a:hover { color: var(--accent); }
.card-body p { margin: 0; font-size: 0.9rem; color: var(--ink-secondary); line-height: 1.58; }
.card-meta {
  font-family: var(--font-mono); font-size: 0.77rem; font-weight: 500;
  color: var(--muted); margin-top: auto; padding-top: 0.65rem;
  border-top: 1px solid var(--surface-alt);
}
.card-meta a { font-family: var(--font-sans); font-weight: 600; color: var(--accent); }

/* Video section */
.video-box {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg);
  padding: 1rem; box-shadow: var(--shadow-sm); overflow: hidden;
}
.video-box video {
  width: 100%; max-height: 540px; border-radius: var(--radius); display: block; background: #eff1ee;
}
.video-caption {
  margin-top: 0.85rem; padding: 0.85rem 1.15rem; border-radius: var(--radius-sm);
  background: var(--surface-alt); border: 1px solid var(--border); color: var(--ink-secondary);
  font-size: 0.88rem; display: flex; justify-content: space-between; align-items: center;
  flex-wrap: wrap; gap: 0.5rem;
}
.video-caption strong { color: var(--ink); }

/* Download Cards */
.download-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 1rem;
}
.dl-card {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 1.15rem 1.25rem; display: flex; flex-direction: column; gap: 0.35rem;
  box-shadow: var(--shadow-sm); transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.dl-card:hover { border-color: var(--border-strong); box-shadow: var(--shadow); }
.dl-card strong { color: var(--ink); font-size: 0.96rem; font-weight: 700; }
.dl-card span { color: var(--muted); font-size: 0.84rem; line-height: 1.5; }
.dl-card a { margin-top: auto; padding-top: 0.6rem; font-weight: 600; font-size: 0.86rem; color: var(--accent); }

/* Instructions Layout */
.book-tabs { display: flex; flex-wrap: wrap; gap: 0.45rem; margin-bottom: 1.5rem; }
.book-tab {
  background: var(--surface); border: 1px solid var(--border); color: var(--ink-secondary);
  padding: 0.5rem 0.95rem; border-radius: 999px; font-weight: 600; font-size: 0.86rem;
  cursor: pointer; transition: all 0.15s ease; font-family: inherit;
}
.book-tab:hover { border-color: var(--border-strong); color: var(--ink); background: var(--surface-alt); }
.book-tab.active { background: var(--cta-bg); color: #fff; border-color: var(--cta-bg); }

.book-banner {
  background: var(--surface); color: var(--ink);
  border: 1px solid var(--border); border-radius: var(--radius);
  padding: 1.35rem 1.5rem; margin-bottom: 1.5rem; box-shadow: var(--shadow-sm);
  display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap;
}
.book-banner h2 { margin: 0 0 0.25rem; font-size: 1.3rem; letter-spacing: -0.02em; color: var(--ink); }
.book-banner p { margin: 0; color: var(--muted); font-size: 0.9rem; }
.book-banner p strong { color: var(--ink); }

.step-card {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  box-shadow: var(--shadow-sm); margin-bottom: 1.5rem; overflow: hidden;
}
.step-header {
  background: var(--surface-alt); border-bottom: 1px solid var(--border);
  padding: 0.85rem 1.25rem; display: flex; align-items: center; justify-content: space-between; gap: 0.8rem; flex-wrap: wrap;
}
.step-num-badge {
  background: var(--surface); color: var(--ink); border: 1px solid var(--border-strong);
  font-family: var(--font-mono); font-weight: 700; font-size: 0.82rem;
  padding: 0.24rem 0.65rem; border-radius: 999px;
}
.step-title { font-size: 1.04rem; font-weight: 700; color: var(--ink); margin: 0; flex: 1; letter-spacing: -0.01em; }
.step-done-toggle {
  display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.84rem; font-weight: 600;
  color: var(--muted); cursor: pointer; user-select: none;
}
.step-body { display: grid; grid-template-columns: 330px 1fr; gap: 0; }
.step-callout {
  background: #fafbf9; border-right: 1px solid var(--border); padding: 1rem;
  display: flex; flex-direction: column; gap: 0.6rem;
}
.callout-title {
  font-family: var(--font-mono); font-size: 0.72rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em;
  color: var(--muted); display: flex; justify-content: space-between;
}
.callout-list { display: flex; flex-direction: column; gap: 0.35rem; max-height: 440px; overflow-y: auto; }
.part-chip {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-sm);
  padding: 0.38rem 0.55rem; display: grid; grid-template-columns: 16px 34px 1fr;
  align-items: center; gap: 0.45rem; font-size: 0.82rem;
}
.swatch {
  width: 14px; height: 14px; border-radius: 4px; border: 1px solid rgba(0,0,0,0.2); display: inline-block;
}
.part-qty { font-family: var(--font-mono); font-weight: 700; color: var(--ink); font-size: 0.84rem; }
.part-desc { line-height: 1.28; }
.part-desc code { font-size: 0.76rem; }
.part-desc small { display: block; color: var(--muted); font-size: 0.75rem; }

.step-visual { padding: 1.15rem 1.25rem; display: flex; flex-direction: column; gap: 0.8rem; }
.step-visual img {
  width: 100%; border-radius: 10px; border: 1px solid var(--border);
  cursor: zoom-in; background: #eff1ee; display: block;
}
.step-note {
  margin: 0; font-size: 0.9rem; color: var(--ink-secondary);
  background: var(--surface-alt); border-left: 3px solid var(--accent);
  padding: 0.7rem 0.95rem; border-radius: 0 8px 8px 0;
}

/* Parts Table */
.controls-bar {
  display: flex; flex-wrap: wrap; gap: 0.65rem; align-items: center; justify-content: space-between;
  margin-bottom: 1rem; background: var(--surface); padding: 0.85rem 1rem;
  border-radius: var(--radius); border: 1px solid var(--border);
}
.search-input {
  padding: 0.52rem 0.9rem; border: 1px solid var(--border-strong); border-radius: 999px;
  font-size: 0.9rem; min-width: 240px; flex: 1; font-family: inherit;
  background: var(--bg); color: var(--ink); outline: none; transition: border-color 0.15s ease, background 0.15s ease;
}
.search-input:focus { border-color: var(--ink); background: var(--surface); }
.filter-pills { display: flex; flex-wrap: wrap; gap: 0.35rem; }
.filter-pill {
  padding: 0.38rem 0.8rem; border-radius: 999px; border: 1px solid var(--border);
  background: var(--surface); color: var(--ink-secondary); font-weight: 600; font-size: 0.8rem;
  cursor: pointer; font-family: inherit; transition: all 0.15s ease;
}
.filter-pill:hover { background: var(--surface-alt); color: var(--ink); }
.filter-pill.active { background: var(--cta-bg); color: #fff; border-color: var(--cta-bg); }

.progress-wrap {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 0.85rem 1.1rem; margin-bottom: 1rem;
}
.progress-bar {
  height: 7px; background: var(--surface-alt); border-radius: 999px; overflow: hidden; margin-top: 0.55rem;
}
.progress-fill { height: 100%; background: var(--accent); width: 0%; transition: width 0.2s ease; border-radius: 999px; }

.table-wrap {
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  overflow-x: auto; box-shadow: var(--shadow-sm);
}
table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
th {
  text-align: left; background: var(--surface-alt); color: var(--muted);
  border-bottom: 1px solid var(--border);
  padding: 0.72rem 0.85rem; font-family: var(--font-mono); font-size: 0.73rem;
  font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em;
}
td { padding: 0.62rem 0.85rem; border-bottom: 1px solid var(--surface-alt); vertical-align: middle; color: var(--ink-secondary); }
tbody tr:hover { background: #fafbf9; }
tr.checked { opacity: 0.45; background: var(--surface-alt); }
.tag-warn {
  background: var(--warn-bg); color: var(--warn-ink); padding: 0.2rem 0.58rem; border-radius: 999px;
  font-size: 0.73rem; font-weight: 600; white-space: nowrap; display: inline-block;
}
.tag-ok {
  background: var(--accent-soft); color: var(--accent); padding: 0.2rem 0.58rem; border-radius: 999px;
  font-size: 0.73rem; font-weight: 600; white-space: nowrap; display: inline-block;
}

/* Lightbox */
.lightbox {
  display: none; position: fixed; inset: 0; background: rgba(15, 20, 17, 0.84);
  backdrop-filter: blur(6px);
  z-index: 999; align-items: center; justify-content: center; padding: 1.5rem; cursor: zoom-out;
}
.lightbox.open { display: flex; }
.lightbox img { max-width: 95vw; max-height: 92vh; border-radius: 14px; box-shadow: 0 20px 50px rgba(0,0,0,0.45); }

footer {
  max-width: 1200px; margin: 3rem auto 0;
  color: var(--muted); font-size: 0.82rem;
  border-top: 1px solid var(--border); padding: 1.75rem 1.5rem 2.5rem;
  display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.75rem;
}

@media (max-width: 900px) {
  .hub-feature { grid-template-columns: 1fr; }
  .hub-feature-media { min-height: 240px; }
  .hub-feature-body { padding: 1.5rem; }
  .hero { grid-template-columns: 1fr; padding: 1.5rem; gap: 1.5rem; }
  .step-body { grid-template-columns: 1fr; }
  .step-callout { border-right: none; border-bottom: 1px solid var(--border); }
  .callout-list { max-height: 240px; }
  .grid-2 { grid-template-columns: 1fr; }
}
@media (max-width: 600px) {
  .topbar-inner { padding: 0.75rem 1rem; }
  .container { padding: 1.5rem 1rem 3rem; }
  .hub-intro { padding: 0.75rem 0 1.75rem; margin-bottom: 1.75rem; }
}
"""


FONTS_HEAD = """\
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">"""

BRAND_MARK_SVG = (
    '<span class="brand-mark" aria-hidden="true">'
    '<svg width="14" height="14" viewBox="0 0 14 14" fill="none">'
    '<rect x="1.5" y="4.5" width="11" height="8" rx="1.5" stroke="currentColor" stroke-width="1.4"/>'
    '<rect x="3.5" y="2" width="2.5" height="2.5" rx="0.6" fill="currentColor"/>'
    '<rect x="8" y="2" width="2.5" height="2.5" rx="0.6" fill="currentColor"/>'
    '</svg></span>'
)


def _nav_html(cfg: ModelSiteConfig, inst: dict, bom: dict, active: str) -> str:
    def cls(name: str) -> str:
        return ' class="active"' if active == name else ""

    return f"""\
<header class="topbar">
  <div class="topbar-inner">
    <div class="brand-group">
      <a class="hub-back" href="../index.html">← All Models</a>
      <a class="brand" href="index.html">
        {BRAND_MARK_SVG}
        <span>{esc(cfg.brand_title)}</span>
        <span class="brand-badge">{esc(cfg.brand_badge)}</span>
      </a>
    </div>
    <nav class="nav-links">
      <a href="index.html"{cls("index")}>Overview</a>
      <a href="../viewer/index.html?model={esc(cfg.slug)}">3D Viewer</a>
      <a href="instructions.html"{cls("instructions")}>Instructions ({inst['total_steps']})</a>
      <a href="parts.html"{cls("parts")}>Parts ({bom['total_pieces']:,})</a>
      <a href="{esc(cfg.pdf_filename)}" class="cta-pdf" download>PDF Manual</a>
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
    <div class="video-caption">
      <span><strong>HD Showcase Video</strong> — Rendered locally in Blender 5.3 (YouTube embed coming soon).</span>
      <span style="font-size:0.8rem;">Run <code>{esc(cfg.build_docs_cmd)} --youtube-id &lt;ID&gt; --skip-pdf</code> to embed</span>
    </div>
  </div>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{esc(cfg.hub_summary)}">
  <title>{esc(cfg.page_title)}</title>
{FONTS_HEAD}
  <link rel="stylesheet" href="../style.css">
</head>
<body>
{_nav_html(cfg, inst, bom, "index")}
<main class="container">
  <section class="hero">
    <div>
      <p class="eyebrow">{esc(cfg.scale_badge)} · {bom['errors']} BOM Errors</p>
      <h1>{esc(cfg.hero_heading)}</h1>
      <p>{cfg.hero_description_html}</p>
      <div class="meta-row" style="margin-bottom:1.35rem;">
        <span class="meta-tag accent">{bom['total_pieces']:,} pieces · {bom['unique_lots']} lots</span>
        <span class="meta-tag">{esc(cfg.checks_badge)}</span>
      </div>
      <div class="btn-row">
        <a class="btn btn-primary" href="../viewer/index.html?model={esc(cfg.slug)}">Interactive 3D Viewer</a>
        <a class="btn btn-secondary" href="instructions.html">Instructions ({inst['total_steps']} Steps)</a>
        <a class="btn btn-outline" href="{esc(cfg.pdf_filename)}" download>PDF Manual</a>
        <a class="btn btn-outline" href="parts.html">Parts List</a>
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
  <meta name="description" content="Step-by-step illustrated LEGO building instructions for {esc(cfg.brand_title)} ({inst['total_steps']} steps, {inst['total_pieces']:,} pieces).">
  <title>Building Instructions — {esc(cfg.brand_title)}</title>
{FONTS_HEAD}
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
  <meta name="description" content="Unified BrickLink, Pick a Brick, and Rebrickable ordering parts list for {esc(cfg.brand_title)} ({bom['total_pieces']:,} pieces, {bom['unique_lots']} lots).">
  <title>Unified Parts List ({bom['total_pieces']:,} pcs) — {esc(cfg.brand_title)}</title>
{FONTS_HEAD}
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

    if len(entries) <= 2:
        models_html_items = []
        for m in entries:
            slug = m["slug"]
            models_html_items.append(
                f"""\
  <article class="hub-feature">
    <a class="hub-feature-media" href="{esc(slug)}/index.html">
      <img src="{esc(slug)}/{esc(m['hero_img'])}" alt="{esc(m['title'])}">
    </a>
    <div class="hub-feature-body">
      <div class="meta-row">
        <span class="meta-tag accent">{esc(m['scale_badge'])}</span>
        <span class="meta-tag">{m['total_pieces']:,} pieces · {m['total_books']} books · {m['total_steps']} steps</span>
      </div>
      <h2><a href="{esc(slug)}/index.html">{esc(m['title'])}</a></h2>
      <p>{esc(m['summary'])}</p>
      <div class="btn-row" style="margin-top:0.4rem;">
        <a class="btn btn-primary" href="{esc(slug)}/index.html">Explore Model →</a>
        <a class="btn btn-secondary" href="viewer/index.html?model={esc(slug)}">3D Viewer</a>
        <a class="btn btn-outline" href="{esc(slug)}/instructions.html">Instructions</a>
        <a class="btn btn-outline" href="{esc(slug)}/{esc(m['pdf_filename'])}" download>PDF</a>
      </div>
    </div>
  </article>"""
            )
        models_section = "\n".join(models_html_items)
    else:
        cards = []
        for m in entries:
            slug = m["slug"]
            cards.append(
                f"""\
    <article class="card">
      <a href="{esc(slug)}/index.html">
        <img src="{esc(slug)}/{esc(m['hero_img'])}" alt="{esc(m['title'])}">
      </a>
      <div class="card-body">
        <div class="meta-row">
          <span class="meta-tag accent">{esc(m['scale_badge'])}</span>
          <span class="meta-tag">{m['total_pieces']:,} pcs · {m['total_steps']} steps</span>
        </div>
        <h3><a href="{esc(slug)}/index.html">{esc(m['title'])}</a></h3>
        <p>{esc(m['summary'])}</p>
        <div class="btn-row" style="margin-top:auto;padding-top:0.75rem;">
          <a class="btn btn-primary" href="{esc(slug)}/index.html" style="padding:0.44rem 0.9rem;font-size:0.84rem;">Explore →</a>
          <a class="btn btn-secondary" href="viewer/index.html?model={esc(slug)}" style="padding:0.44rem 0.85rem;font-size:0.84rem;">3D Viewer</a>
          <a class="btn btn-outline" href="{esc(slug)}/instructions.html" style="padding:0.44rem 0.85rem;font-size:0.84rem;">Steps</a>
          <a class="btn btn-outline" href="{esc(slug)}/{esc(m['pdf_filename'])}" download style="padding:0.44rem 0.85rem;font-size:0.84rem;">PDF</a>
        </div>
      </div>
    </article>"""
            )
        models_section = f'  <div class="grid-2">\n{chr(10).join(cards)}\n  </div>'

    count_label = f"{len(entries)} {'model' if len(entries) == 1 else 'models'}"
    hub_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Custom mechanical LEGO MOCs engineered in Python and LDraw, simulated in Blender, with interactive 3D viewer, illustrated instructions, A4 PDFs, and verified ordering BOMs.">
  <title>Functional LEGO Machines — LDraw &amp; Blender MOC Collection</title>
{FONTS_HEAD}
  <link rel="stylesheet" href="style.css">
</head>
<body>
<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="index.html">
      {BRAND_MARK_SVG}
      <span>Functional LEGO Machines</span>
    </a>
    <nav class="nav-links">
      <a href="index.html" class="active">Models ({len(entries)})</a>
      <a href="viewer/index.html" class="cta-pdf">3D Viewer</a>
    </nav>
  </div>
</header>
<main class="container">
  <section class="hub-intro">
    <p class="eyebrow">LDraw · Blender · WebGPU</p>
    <h1>Functional LEGO Machines</h1>
    <p>
      Mechanical MOCs engineered programmatically in Python and LDraw, kinematically verified across every
      degree of freedom, and published with interactive 3D inspection, illustrated manuals, and ready-to-order BOMs.
    </p>
    <div class="spec-strip">
      <span><i class="spec-dot"></i>Zero-clash 3D verified</span>
      <span><i class="spec-dot"></i>Rebrickable &amp; BrickLink ready</span>
      <span><i class="spec-dot"></i>Interactive 3D viewer &amp; A4 PDFs</span>
    </div>
  </section>

  <div class="section-head">
    <h2 class="section-title" style="margin:0;">Collection</h2>
    <span style="font-family:var(--font-mono);font-size:0.8rem;color:var(--muted);">{count_label}</span>
  </div>

{models_section}

  <aside class="upcoming-note">
    <div>
      <strong>More mechanical builds in progress.</strong>
      <span>Built on the shared <code>lib/</code> LDraw + Blender pipeline — classic tractors, cranes, and construction machinery publish here automatically.</span>
    </div>
    <span class="meta-tag">Open Pipeline</span>
  </aside>
</main>
<footer>
  <span>Functional LEGO Machines · LDraw &amp; Blender Pipeline</span>
  <span><a href="viewer/index.html">Interactive 3D Viewer</a></span>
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
