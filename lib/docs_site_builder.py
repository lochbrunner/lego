#!/usr/bin/env python3
"""Reusable static GitHub Pages documentation site, bilingual (EN + DE) multi-step
A4-landscape PDF manual, and multi-model Collection Hub builder.

Shared across every LEGO model project in this repository:
  - Writes shared `<docs_root>/style.css` and `<docs_root>/.nojekyll`
  - Builds pure English (`index.html`, `instructions.html`, `parts.html`, `print_manual.html`)
    and pure German (`index_de.html`, `instructions_de.html`, `parts_de.html`, `print_manual_de.html`)
  - Official-LEGO-style manuals: pure #FFFFFF renders, image-only step parts boxes (no descriptions
    or serial numbers inside steps), sub-assembly isolation frames, multi-step pages (2-up & 2x2),
    and a full visual Parts Glossary / Teileglossar at the end
  - Compiles BOTH English & German A4-landscape PDFs via headless Google Chrome
  - Writes `<docs_root>/<slug>/model_meta.json` and auto-builds both `<docs_root>/index.html`
    and `<docs_root>/index_de.html`
"""

from __future__ import annotations

import concurrent.futures
import html
import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from lib.instruction_webgpu_renderer import COLOR_DE
from lib.part_names_de import is_large_part, part_name_de, part_size_badge


def esc(val: object) -> str:
    return html.escape(str(val), quote=True)


def short_name(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rstrip(" ([-")
    return cut + "…"


def fmt_num(n: int, lang: str) -> str:
    s = f"{n:,}"
    return s.replace(",", ".") if lang == "de" else s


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
    # Pure German localized fields
    brand_title_de: str = ""
    page_title_de: str = ""
    hero_heading_de: str = ""
    hero_description_html_de: str = ""
    scale_badge_de: str = ""
    checks_badge_de: str = ""
    video_title_de: str = ""
    video_subtitle_html_de: str = ""
    collection_heading_de: str = ""
    collection_subtitle_html_de: str = ""
    pdf_filename_de: str = ""
    pdf_cover_badge_de: str = ""
    pdf_cover_title_de: str = ""
    pdf_cover_subtitle_html_de: str = ""
    parts_footer_html_de: str = ""
    site_footer_text_de: str = ""
    model_filter_labels_de: tuple[tuple[str, str], ...] = ()
    gallery_items_de: tuple[tuple[str, str], ...] = ()
    hub_summary_de: str = ""


def _cfg_field(cfg: ModelSiteConfig, name: str, lang: str):
    if lang == "de":
        val = getattr(cfg, f"{name}_de", None)
        if val:
            return val
    return getattr(cfg, name)


def _pdf_name(cfg: ModelSiteConfig, lang: str) -> str:
    if lang == "de":
        if cfg.pdf_filename_de:
            return cfg.pdf_filename_de
        return cfg.pdf_filename.replace(".pdf", "_de.pdf")
    return cfg.pdf_filename


def _page_href(base: str, lang: str) -> str:
    return f"{base}_de.html" if lang == "de" else f"{base}.html"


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
  --crimson: #c93326;
  --crimson-soft: #fdf0ee;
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
  background: rgba(248, 249, 247, 0.88);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--border);
  color: var(--ink);
}
.topbar-inner {
  max-width: 1240px; margin: 0 auto; padding: 0.85rem 1.5rem;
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
.nav-links { display: flex; gap: 0.28rem; flex-wrap: wrap; align-items: center; }
.nav-links a {
  color: var(--ink-secondary); font-weight: 500; font-size: 0.87rem;
  padding: 0.42rem 0.78rem; border-radius: 999px; transition: background 0.15s ease, color 0.15s ease;
}
.nav-links a:hover { background: var(--surface-alt); color: var(--ink); }
.nav-links a.active { background: var(--surface-alt); color: var(--ink); font-weight: 600; }
.nav-links a.cta-pdf {
  background: var(--cta-bg); color: #fff; font-weight: 600; margin-left: 0.2rem;
}
.nav-links a.cta-pdf:hover { background: var(--cta-hover); color: #fff; }

/* Language Switcher Pill */
.lang-switch {
  display: inline-flex; align-items: center;
  background: var(--surface); border: 1px solid var(--border);
  border-radius: 999px; padding: 2px; margin-left: 0.35rem;
}
.lang-switch a, .lang-switch span {
  font-family: var(--font-mono); font-size: 0.72rem; font-weight: 600;
  padding: 0.22rem 0.52rem; border-radius: 999px; line-height: 1.2;
}
.lang-switch a { color: var(--muted); }
.lang-switch a:hover { color: var(--ink); background: var(--surface-alt); }
.lang-switch span.lang-cur { background: var(--ink); color: #fff; }

.container { max-width: 1240px; margin: 0 auto; padding: 2.5rem 1.5rem 4.5rem; }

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
.hub-feature:hover { box-shadow: var(--shadow-lg); border-color: var(--border-strong); }
.hub-feature-media {
  background: #ffffff;
  overflow: hidden;
  display: flex; align-items: center; justify-content: center;
  min-height: 320px; padding: 1rem;
}
.hub-feature-media img {
  width: 100%; height: 100%; object-fit: contain; display: block;
  transition: transform 0.45s cubic-bezier(0.22, 1, 0.36, 1);
}
.hub-feature:hover .hub-feature-media img { transform: scale(1.025); }
.hub-feature-body {
  padding: 2.25rem 2.25rem 2rem;
  display: flex; flex-direction: column; justify-content: center; gap: 0.9rem;
  border-left: 1px solid var(--border);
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
.meta-row { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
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

/* Model Page Hero (Airy Pure-White Editorial Card) */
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
.btn-outline {
  background: var(--surface); color: var(--ink-secondary); border-color: var(--border);
}
.btn-outline:hover { background: var(--surface-alt); color: var(--ink); border-color: var(--border-strong); }
.hero-media img, .hero-media video {
  width: 100%; border-radius: var(--radius); display: block;
  border: 1px solid var(--border); background: #ffffff;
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
.card:hover { transform: translateY(-2px); box-shadow: var(--shadow); border-color: var(--border-strong); }
.card img {
  width: 100%; aspect-ratio: 4 / 3; object-fit: contain; display: block;
  background: #ffffff; padding: 0.5rem; border-bottom: 1px solid var(--surface-alt);
}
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
.video-box img, .video-box video {
  width: 100%; max-height: 520px; object-fit: contain; border-radius: var(--radius); display: block; background: #ffffff;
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

/* Instructions Multi-Step Layout (Official LEGO Style) */
.book-tabs { display: flex; flex-wrap: wrap; gap: 0.45rem; margin-bottom: 1.5rem; align-items: center; }
.book-tab {
  background: var(--surface); border: 1px solid var(--border); color: var(--ink-secondary);
  padding: 0.5rem 0.95rem; border-radius: 999px; font-weight: 600; font-size: 0.85rem;
  cursor: pointer; transition: all 0.15s ease; font-family: inherit;
}
.book-tab:hover { border-color: var(--border-strong); color: var(--ink); background: var(--surface-alt); }
.book-tab.active { background: var(--cta-bg); color: #fff; border-color: var(--cta-bg); }
.book-tab-link {
  margin-left: auto; font-size: 0.84rem; font-weight: 600; color: var(--accent);
  padding: 0.45rem 0.85rem; border-radius: 999px; border: 1px solid var(--border); background: var(--surface);
}
.book-tab-link:hover { background: var(--accent-soft); border-color: transparent; }

.book-banner {
  background: var(--surface); color: var(--ink);
  border: 1px solid var(--border); border-radius: var(--radius);
  padding: 1.25rem 1.5rem; margin-bottom: 1.25rem; box-shadow: var(--shadow-sm);
  display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap;
}
.book-banner h2 { margin: 0 0 0.25rem; font-size: 1.28rem; letter-spacing: -0.02em; color: var(--ink); }
.book-banner p { margin: 0; color: var(--muted); font-size: 0.9rem; }
.book-banner p strong { color: var(--ink); }

.steps-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1.25rem;
  margin-bottom: 2.25rem;
}
.step-card {
  background: #ffffff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow-sm);
  overflow: hidden;
  display: flex; flex-direction: column;
}
.step-card.span-2 { grid-column: 1 / -1; }
.step-card.is-subassembly {
  border: 1.5px solid #c5d6cc;
  box-shadow: 0 1px 2px rgba(44, 110, 73, 0.06);
}
.step-card.is-combine {
  border: 1.5px solid #2c6e49;
}
.step-header {
  background: #ffffff;
  border-bottom: 1px solid var(--surface-alt);
  padding: 0.72rem 1rem;
  display: flex; align-items: center; justify-content: space-between; gap: 0.65rem; flex-wrap: wrap;
}
.step-card.is-subassembly .step-header { background: #f7faf8; }
.step-head-left { display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; min-width: 0; flex: 1; }
.step-num-big {
  font-family: var(--font-sans); font-weight: 800; font-size: 1.35rem; line-height: 1;
  letter-spacing: -0.03em; color: var(--ink); min-width: 1.7rem;
}
.step-badge-sub {
  font-family: var(--font-mono); font-size: 0.68rem; font-weight: 600; text-transform: uppercase;
  letter-spacing: 0.04em; background: var(--accent-soft); color: var(--accent);
  padding: 0.16rem 0.52rem; border-radius: 999px;
}
.step-badge-combine {
  font-family: var(--font-mono); font-size: 0.68rem; font-weight: 700; text-transform: uppercase;
  letter-spacing: 0.04em; background: var(--crimson-soft); color: var(--crimson);
  padding: 0.16rem 0.52rem; border-radius: 999px;
}
.step-badge-flip {
  font-family: var(--font-mono); font-size: 0.68rem; font-weight: 700; text-transform: uppercase;
  letter-spacing: 0.04em; background: var(--warn-bg); color: var(--warn-ink);
  padding: 0.16rem 0.52rem; border-radius: 999px;
}
.step-title {
  font-size: 0.94rem; font-weight: 600; color: var(--ink-secondary);
  margin: 0; letter-spacing: -0.01em;
}
.step-done-toggle {
  display: inline-flex; align-items: center; gap: 0.35rem; font-size: 0.78rem; font-weight: 600;
  color: var(--muted); cursor: pointer; user-select: none; white-space: nowrap;
}

/* Official-LEGO Image-Only Parts Callout Box (official photo + qty + length badge; NO descriptions/serials!) */
.step-parts-bar {
  background: #fafbf9;
  border-bottom: 1px solid var(--surface-alt);
  padding: 0.6rem 0.95rem;
  display: flex; flex-wrap: wrap; gap: 0.45rem; align-items: center;
}
.part-tile {
  background: #ffffff;
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 0.25rem 0.46rem 0.25rem 0.32rem;
  display: inline-flex; align-items: center; gap: 0.35rem;
}
.part-tile img {
  width: 44px; height: 44px; object-fit: contain; display: block; background: #ffffff;
}
.part-tile.lg img {
  width: 82px; height: 52px;
}
.part-tile-meta {
  display: flex; flex-direction: column; align-items: flex-start; gap: 0.16rem; line-height: 1;
}
.part-tile-qty {
  font-family: var(--font-sans); font-weight: 800; font-size: 0.88rem; color: var(--ink);
  letter-spacing: -0.01em;
}
.part-size-pill {
  font-family: var(--font-mono); font-size: 0.66rem; font-weight: 700; line-height: 1.1;
  background: #161a17; color: #ffffff;
  padding: 0.1rem 0.36rem; border-radius: 999px; white-space: nowrap;
}

/* Official-LEGO Inline Baugruppe Sub-Steps Box */
.step-substeps-box {
  background: #f6faf7;
  border: 1.5px solid #bfd3c6;
  border-radius: 12px;
  padding: 0.65rem 0.8rem;
  display: flex; flex-direction: column; gap: 0.55rem;
}
.substeps-head {
  display: flex; align-items: center; justify-content: space-between; gap: 0.5rem;
}
.substeps-lbl {
  font-family: var(--font-mono); font-size: 0.7rem; font-weight: 700;
  text-transform: uppercase; letter-spacing: 0.06em; color: var(--accent);
}
.substeps-qty-badge {
  font-family: var(--font-sans); font-size: 0.88rem; font-weight: 900;
  background: var(--crimson); color: #ffffff;
  padding: 0.14rem 0.6rem; border-radius: 999px; letter-spacing: -0.01em;
}
.substeps-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(185px, 1fr)); gap: 0.6rem;
}
.substep-card {
  background: #ffffff; border: 1px solid #d5e2da; border-radius: 10px;
  padding: 0.48rem 0.55rem; display: flex; flex-direction: column; gap: 0.4rem;
}
.substep-card.is-new-group {
  border-left: 3px solid var(--accent);
}
.substep-top {
  display: flex; align-items: flex-start; gap: 0.36rem; flex-wrap: wrap;
}
.substep-num {
  width: 22px; height: 22px; border-radius: 50%; flex-shrink: 0;
  background: var(--accent); color: #ffffff;
  font-family: var(--font-sans); font-weight: 800; font-size: 0.76rem;
  display: inline-flex; align-items: center; justify-content: center;
}
.substep-lbl {
  font-family: var(--font-mono); font-size: 0.66rem; font-weight: 700;
  text-transform: uppercase; letter-spacing: 0.04em;
  background: #e8f3ec; color: var(--accent);
  padding: 0.14rem 0.42rem; border-radius: 999px; white-space: nowrap; align-self: center;
}
.substep-qty {
  font-family: var(--font-sans); font-size: 0.74rem; font-weight: 900;
  background: var(--crimson); color: #ffffff;
  padding: 0.1rem 0.44rem; border-radius: 999px; white-space: nowrap; align-self: center;
}
.substep-parts {
  display: flex; flex-wrap: wrap; gap: 0.28rem; align-items: center; flex: 1;
}
.substep-parts .part-tile { padding: 0.14rem 0.3rem 0.14rem 0.2rem; border-radius: 7px; gap: 0.24rem; }
.substep-parts .part-tile img { width: 32px; height: 32px; }
.substep-parts .part-tile.lg img { width: 58px; height: 38px; }
.substep-parts .part-tile-qty { font-size: 0.76rem; }
.substep-parts .part-size-pill { font-size: 0.6rem; padding: 0.06rem 0.28rem; }
.substep-img {
  width: 100%; max-height: 165px; object-fit: contain; cursor: zoom-in; display: block;
  margin: auto 0; background: #ffffff;
}

.step-visual {
  padding: 0.75rem 1rem 0.95rem;
  display: flex; flex-direction: column; gap: 0.65rem;
  background: #ffffff; flex: 1; justify-content: space-between;
}
.step-visual-stage {
  position: relative; display: flex; align-items: center; justify-content: center;
  gap: 0.75rem; flex: 1; min-height: 220px; background: #ffffff;
}
.step-visual-stage > img.step-main-img {
  width: 100%; max-height: 430px; object-fit: contain;
  cursor: zoom-in; background: #ffffff; display: block; margin: 0 auto;
}
.step-card.span-2 .step-visual-stage > img.step-main-img { max-height: 520px; }
.step-inset-box {
  flex-shrink: 0; width: 175px;
  background: #fafbf9; border: 1.5px solid #cbd9cf; border-radius: 10px;
  padding: 0.4rem; display: flex; flex-direction: column; align-items: center; gap: 0.25rem;
  align-self: flex-start;
}
.step-card.span-2 .step-inset-box { width: 225px; }
.step-inset-lbl {
  font-family: var(--font-mono); font-size: 0.64rem; font-weight: 700;
  text-transform: uppercase; letter-spacing: 0.05em; color: var(--accent);
}
.step-inset-box img {
  width: 100%; max-height: 140px; object-fit: contain; cursor: zoom-in; background: #ffffff;
  border-radius: 6px; padding: 3px; display: block;
}
.step-dual-grid {
  display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; width: 100%; align-items: center;
}
.step-dual-grid.cols-3 {
  grid-template-columns: 1fr 1fr 1fr;
}
.step-dual-pane {
  display: flex; flex-direction: column; align-items: center; gap: 0.3rem;
  border: 1px solid var(--surface-alt); border-radius: 10px; padding: 0.45rem; background: #ffffff;
}
.step-dual-pane.is-detail {
  border: 1.5px solid #e6b8b3; background: #fffdfc;
}
.step-dual-pane img {
  width: 100%; max-height: 380px; object-fit: contain; cursor: zoom-in; display: block;
}
.step-dual-tag {
  font-family: var(--font-mono); font-size: 0.66rem; font-weight: 600;
  color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em;
}
.step-dual-pane.is-detail .step-dual-tag { color: var(--crimson); font-weight: 700; }
.step-note {
  margin: 0; font-size: 0.84rem; color: var(--ink-secondary); line-height: 1.48;
  background: var(--surface-alt); border-left: 3px solid var(--accent);
  padding: 0.55rem 0.8rem; border-radius: 0 7px 7px 0;
}

/* Visual Parts Glossary Section (at End of Manual) */
.glossary-section {
  margin-top: 3rem; padding-top: 2rem; border-top: 1px solid var(--border);
}
.glossary-grid {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 0.8rem;
}
.glossary-card {
  background: #ffffff; border: 1px solid var(--border); border-radius: 12px;
  padding: 0.65rem 0.8rem; display: grid; grid-template-columns: 60px 1fr; gap: 0.75rem;
  align-items: center;
}
.glossary-thumb {
  width: 58px; height: 58px; object-fit: contain; background: #ffffff;
  border: 1px solid var(--surface-alt); border-radius: 8px; padding: 3px; display: block;
}
.glossary-meta { min-width: 0; }
.glossary-top {
  display: flex; align-items: baseline; justify-content: space-between; gap: 0.4rem; margin-bottom: 0.15rem;
}
.glossary-qty { font-family: var(--font-mono); font-weight: 700; font-size: 0.86rem; color: var(--ink); }
.glossary-ids { font-family: var(--font-mono); font-size: 0.72rem; color: var(--muted); }
.glossary-name { font-size: 0.82rem; font-weight: 600; color: var(--ink); line-height: 1.3; margin-bottom: 0.2rem; }
.glossary-color { display: inline-flex; align-items: center; gap: 0.35rem; font-size: 0.76rem; color: var(--muted); }

/* Parts Table */
.swatch {
  width: 13px; height: 13px; border-radius: 3.5px; border: 1px solid rgba(0,0,0,0.22); display: inline-block; flex-shrink: 0;
}
.parts-thumb {
  width: 40px; height: 40px; object-fit: contain; background: #ffffff;
  border: 1px solid var(--border); border-radius: 6px; padding: 2px; display: block;
}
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
td { padding: 0.55rem 0.8rem; border-bottom: 1px solid var(--surface-alt); vertical-align: middle; color: var(--ink-secondary); }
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
.dl-links { display: flex; flex-wrap: wrap; gap: 0.4rem 0.9rem; margin-top: auto; padding-top: 0.6rem; align-items: center; }
.dl-links a { margin-top: 0; padding-top: 0; }
.dl-links a.dl-alt { color: var(--ink-secondary); font-weight: 500; font-size: 0.81rem; }
.dl-links a.dl-alt:hover { color: var(--accent); }
.spares-bar {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.65rem 1rem;
  background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
  padding: 0.75rem 1rem; margin-bottom: 1rem;
}
.spares-note { font-size: 0.8rem; color: var(--muted); line-height: 1.45; margin: 0; flex: 1 1 280px; }
.spare-badge {
  display: inline-block; margin-left: 0.28rem;
  background: var(--accent-soft); color: var(--accent);
  font-family: var(--font-mono); font-size: 0.68rem; font-weight: 700;
  padding: 0.08rem 0.38rem; border-radius: 999px; vertical-align: middle;
}

/* Lightbox */
.lightbox {
  display: none; position: fixed; inset: 0; background: rgba(15, 20, 17, 0.84);
  backdrop-filter: blur(6px);
  z-index: 999; align-items: center; justify-content: center; padding: 1.5rem; cursor: zoom-out;
}
.lightbox.open { display: flex; }
.lightbox img { max-width: 95vw; max-height: 92vh; border-radius: 14px; background: #ffffff; box-shadow: 0 20px 50px rgba(0,0,0,0.45); }

footer {
  max-width: 1240px; margin: 3rem auto 0;
  color: var(--muted); font-size: 0.82rem;
  border-top: 1px solid var(--border); padding: 1.75rem 1.5rem 2.5rem;
  display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.75rem;
}

@media (max-width: 960px) {
  .hub-feature { grid-template-columns: 1fr; }
  .hub-feature-media { min-height: 240px; }
  .hub-feature-body { padding: 1.5rem; border-left: none; border-top: 1px solid var(--border); }
  .hero { grid-template-columns: 1fr; padding: 1.5rem; gap: 1.5rem; }
  .steps-grid { grid-template-columns: 1fr; }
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
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">"""

BRAND_MARK_SVG = (
    '<span class="brand-mark" aria-hidden="true">'
    '<svg width="14" height="14" viewBox="0 0 14 14" fill="none">'
    '<rect x="1.5" y="4.5" width="11" height="8" rx="1.5" stroke="currentColor" stroke-width="1.4"/>'
    '<rect x="3.5" y="2" width="2.5" height="2.5" rx="0.6" fill="currentColor"/>'
    '<rect x="8" y="2" width="2.5" height="2.5" rx="0.6" fill="currentColor"/>'
    '</svg></span>'
)


def _lang_switch_html(en_href: str, de_href: str, lang: str) -> str:
    if lang == "de":
        return (
            f'<span class="lang-switch" aria-label="Sprache">'
            f'<a href="{esc(en_href)}">EN</a>'
            f'<span class="lang-cur">DE</span>'
            f'</span>'
        )
    return (
        f'<span class="lang-switch" aria-label="Language">'
        f'<span class="lang-cur">EN</span>'
        f'<a href="{esc(de_href)}">DE</a>'
        f'</span>'
    )


def _nav_html(cfg: ModelSiteConfig, inst: dict, bom: dict, active: str, lang: str) -> str:
    def cls(name: str) -> str:
        return ' class="active"' if active == name else ""

    is_de = lang == "de"
    hub_href = "../index_de.html" if is_de else "../index.html"
    idx_href = _page_href("index", lang)
    ins_href = _page_href("instructions", lang)
    pts_href = _page_href("parts", lang)
    pdf_href = _pdf_name(cfg, lang)
    brand_title = _cfg_field(cfg, "brand_title", lang)

    en_self = f"{active}.html"
    de_self = f"{active}_de.html"

    lbl_back = "← Alle Modelle" if is_de else "← All Models"
    lbl_overview = "Übersicht" if is_de else "Overview"
    lbl_3d = "3D-Ansicht" if is_de else "3D Viewer"
    lbl_inst = f"Bauanleitung ({inst['total_steps']})" if is_de else f"Instructions ({inst['total_steps']})"
    lbl_parts = f"Teileliste ({fmt_num(bom['total_pieces'], lang)})" if is_de else f"Parts ({fmt_num(bom['total_pieces'], lang)})"
    lbl_pdf = "PDF-Anleitung" if is_de else "PDF Manual"

    return f"""\
<header class="topbar">
  <div class="topbar-inner">
    <div class="brand-group">
      <a class="hub-back" href="{hub_href}">{lbl_back}</a>
      <a class="brand" href="{idx_href}">
        {BRAND_MARK_SVG}
        <span>{esc(brand_title)}</span>
        <span class="brand-badge">{esc(cfg.brand_badge)}</span>
      </a>
    </div>
    <nav class="nav-links">
      <a href="{idx_href}"{cls("index")}>{lbl_overview}</a>
      <a href="../viewer/index.html?model={esc(cfg.slug)}">{lbl_3d}</a>
      <a href="{ins_href}"{cls("instructions")}>{lbl_inst}</a>
      <a href="{pts_href}"{cls("parts")}>{lbl_parts}</a>
      <a href="{esc(pdf_href)}" class="cta-pdf" download>{lbl_pdf}</a>
      {_lang_switch_html(en_self, de_self, lang)}
    </nav>
  </div>
</header>"""


def _book_title(b: dict, lang: str) -> str:
    return b.get("title_de", b["title"]) if lang == "de" else b["title"]


def _book_subtitle(b: dict, lang: str) -> str:
    return b.get("subtitle_de", b["subtitle"]) if lang == "de" else b["subtitle"]


def _step_title(s: dict, lang: str) -> str:
    return s.get("title_de", s["title"]) if lang == "de" else s["title"]


def _step_note(s: dict, lang: str) -> str:
    return s.get("note_de", s["note"]) if lang == "de" else s["note"]


def _sub_label(s: dict, lang: str) -> str:
    if lang == "de":
        return s.get("subassembly_label_de") or s.get("subassembly_label") or s.get("subassembly", "")
    return s.get("subassembly_label") or s.get("subassembly", "")


def _build_index_html(cfg: ModelSiteConfig, inst: dict, bom: dict, *, lang: str, youtube_id: str = "") -> str:
    is_de = lang == "de"
    ins_href = _page_href("instructions", lang)
    pts_href = _page_href("parts", lang)
    pdf_href = _pdf_name(cfg, lang)

    books_cards = []
    for b in inst["books"]:
        btitle = _book_title(b, lang)
        bsub = _book_subtitle(b, lang)
        b_meta = (
            f"{fmt_num(b['total_pieces'], lang)} Teile · {b['step_count']} Bauschritte · "
            f"<a href=\"{ins_href}#{esc(b['book_id'])}\">Heft {b['book_num']} öffnen →</a>"
            if is_de
            else f"{fmt_num(b['total_pieces'], lang)} pieces · {b['step_count']} build steps · "
            f"<a href=\"{ins_href}#{esc(b['book_id'])}\">Open Book {b['book_num']} →</a>"
        )
        book_prefix = f"Heft {b['book_num']}" if is_de else f"Book {b['book_num']}"
        books_cards.append(
            f"""\
    <div class="card">
      <img src="{esc(b['hero_img'])}" alt="{esc(btitle)}" loading="lazy">
      <div class="card-body">
        <h3>{book_prefix}: {esc(btitle)}</h3>
        <p>{esc(bsub)}</p>
        <div class="card-meta">{b_meta}</div>
      </div>
    </div>"""
        )

    gal_items = _cfg_field(cfg, "gallery_items", lang)
    gal_html = "\n".join(
        f"""\
    <div class="card">
      <img src="{esc(src)}" alt="{esc(cap)}" loading="lazy" onclick="openLightbox(this.src)">
      <div class="card-body"><p>{esc(cap)}</p></div>
    </div>"""
        for src, cap in gal_items
    )

    vid_title = _cfg_field(cfg, "video_title", lang)
    vid_sub = _cfg_field(cfg, "video_subtitle_html", lang)
    if youtube_id:
        video_section = f"""\
  <h2 class="section-title">{esc(vid_title)}</h2>
  <p class="section-sub">{vid_sub}</p>
  <div class="video-box" style="aspect-ratio:16/9;">
    <iframe src="https://www.youtube-nocookie.com/embed/{esc(youtube_id)}" title="{esc(vid_title)}" style="width:100%;height:100%;border:0;" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe>
  </div>"""
    else:
        vid_cap = (
            "<strong>HD-Funktionsvideo</strong> — Lokal in Blender 5.3 gerendert (YouTube-Einbettung folgt)."
            if is_de
            else "<strong>HD Showcase Video</strong> — Rendered locally in Blender 5.3 (YouTube embed coming soon)."
        )
        video_section = f"""\
  <h2 class="section-title">{esc(vid_title)}</h2>
  <p class="section-sub">{vid_sub}</p>
  <div class="video-box">
    <img src="{esc(cfg.video_preview_img)}" alt="{esc(vid_title)}" style="cursor:zoom-in;" onclick="openLightbox(this.src)">
    <div class="video-caption">
      <span>{vid_cap}</span>
    </div>
  </div>"""

    eyebrow = (
        f"{esc(_cfg_field(cfg, 'scale_badge', lang))} · {bom['errors']} Stücklistenfehler"
        if is_de
        else f"{esc(_cfg_field(cfg, 'scale_badge', lang))} · {bom['errors']} BOM Errors"
    )
    pieces_pill = (
        f"{fmt_num(bom['total_pieces'], lang)} Teile · {bom['unique_lots']} Positionen"
        if is_de
        else f"{fmt_num(bom['total_pieces'], lang)} pieces · {bom['unique_lots']} lots"
    )

    btn_3d = "Interaktive 3D-Ansicht" if is_de else "Interactive 3D Viewer"
    btn_inst = f"Bauanleitung ({inst['total_steps']} Schritte)" if is_de else f"Instructions ({inst['total_steps']} Steps)"
    btn_pdf = "PDF-Bauanleitung (DE)" if is_de else "PDF Manual (EN)"
    btn_parts = "Teileliste" if is_de else "Parts List"

    bom_h2 = (
        f"Gesamt-Bestellstückliste ({fmt_num(bom['total_pieces'], lang)} Teile · {bom['unique_lots']} Positionen)"
        if is_de
        else f"Single Unified Ordering BOM ({fmt_num(bom['total_pieces'], lang)} Pieces · {bom['unique_lots']} Lots)"
    )
    bom_sub = (
        f"Gegen den offiziellen Rebrickable-Katalog geprüft ({bom['errors']} Fehler). Direkt für BrickLink, Rebrickable oder LEGO Pick a Brick."
        if is_de
        else f"Validated against the official Rebrickable catalog ({bom['errors']} errors). Upload directly to BrickLink, Rebrickable, or LEGO Pick a Brick."
    )

    if is_de:
        dl_cards = f"""\
    <div class="dl-card">
      <strong>BrickLink Wanted List XML</strong>
      <span>Direkter 1-Klick-Import über BrickLink → Wanted List → Upload XML.</span>
      <div class="dl-links">
        <a href="bom/{esc(cfg.bom_stem)}_bricklink.xml" download>Exakt →</a>
        <a class="dl-alt" href="bom/{esc(cfg.bom_stem)}_with_spares_bricklink.xml" download>+ Reserve-Teile →</a>
      </div>
    </div>
    <div class="dl-card">
      <strong>LEGO Pick a Brick CSV</strong>
      <span>Offizielle LEGO Element-IDs &amp; Stückzahlen für den direkten PaB-Import.</span>
      <div class="dl-links">
        <a href="bom/{esc(cfg.bom_stem)}_pab.csv" download>Exakt →</a>
        <a class="dl-alt" href="bom/{esc(cfg.bom_stem)}_with_spares_pab.csv" download>+ Reserve-Teile →</a>
      </div>
    </div>
    <div class="dl-card">
      <strong>Rebrickable Custom List CSV</strong>
      <span>Teilenummern, Rebrickable-Farbcodes &amp; Stückzahlen.</span>
      <div class="dl-links">
        <a href="bom/{esc(cfg.bom_stem)}_rebrickable.csv" download>Exakt →</a>
        <a class="dl-alt" href="bom/{esc(cfg.bom_stem)}_with_spares_rebrickable.csv" download>+ Reserve-Teile →</a>
      </div>
    </div>
    <div class="dl-card">
      <strong>Druckbare PDF-Bauanleitung (Deutsch)</strong>
      <span>Komplette Bauanleitung in {inst['total_books']} Heften mit {inst['total_steps']} Schritten &amp; Teileglossar (A4 Querformat).</span>
      <a href="{esc(pdf_href)}" download>PDF herunterladen →</a>
    </div>"""
        gal_h2 = "Studio- &amp; Funktionsgalerie"
        gal_sub = "Klicke auf ein Bild für die Vollbildansicht."
    else:
        dl_cards = f"""\
    <div class="dl-card">
      <strong>BrickLink Wanted List XML</strong>
      <span>Direct 1-click upload via BrickLink → Wanted List → Upload XML.</span>
      <div class="dl-links">
        <a href="bom/{esc(cfg.bom_stem)}_bricklink.xml" download>Exact →</a>
        <a class="dl-alt" href="bom/{esc(cfg.bom_stem)}_with_spares_bricklink.xml" download>+ Smart Spares →</a>
      </div>
    </div>
    <div class="dl-card">
      <strong>LEGO Pick a Brick CSV</strong>
      <span>Official LEGO Element IDs &amp; quantities for direct PaB import.</span>
      <div class="dl-links">
        <a href="bom/{esc(cfg.bom_stem)}_pab.csv" download>Exact →</a>
        <a class="dl-alt" href="bom/{esc(cfg.bom_stem)}_with_spares_pab.csv" download>+ Smart Spares →</a>
      </div>
    </div>
    <div class="dl-card">
      <strong>Rebrickable Custom List CSV</strong>
      <span>Part numbers, Rebrickable color IDs &amp; quantities.</span>
      <div class="dl-links">
        <a href="bom/{esc(cfg.bom_stem)}_rebrickable.csv" download>Exact →</a>
        <a class="dl-alt" href="bom/{esc(cfg.bom_stem)}_with_spares_rebrickable.csv" download>+ Smart Spares →</a>
      </div>
    </div>
    <div class="dl-card">
      <strong>Printable PDF Build Manual (English)</strong>
      <span>Complete {inst['total_books']}-book, {inst['total_steps']}-step illustrated instruction manual with Parts Glossary (A4 landscape).</span>
      <a href="{esc(pdf_href)}" download>Download PDF →</a>
    </div>"""
        gal_h2 = "Studio &amp; Mechanical Action Gallery"
        gal_sub = "Click any image to view full resolution."

    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{esc(_cfg_field(cfg, 'hub_summary', lang))}">
  <title>{esc(_cfg_field(cfg, 'page_title', lang))}</title>
{FONTS_HEAD}
  <link rel="stylesheet" href="../style.css">
</head>
<body>
{_nav_html(cfg, inst, bom, "index", lang)}
<main class="container">
  <section class="hero">
    <div>
      <p class="eyebrow">{eyebrow}</p>
      <h1>{esc(_cfg_field(cfg, 'hero_heading', lang))}</h1>
      <p>{_cfg_field(cfg, 'hero_description_html', lang)}</p>
      <div class="meta-row" style="margin-bottom:1.35rem;">
        <span class="meta-tag accent">{pieces_pill}</span>
        <span class="meta-tag">{esc(_cfg_field(cfg, 'checks_badge', lang))}</span>
      </div>
      <div class="btn-row">
        <a class="btn btn-primary" href="../viewer/index.html?model={esc(cfg.slug)}">{btn_3d}</a>
        <a class="btn btn-secondary" href="{ins_href}">{btn_inst}</a>
        <a class="btn btn-outline" href="{esc(pdf_href)}" download>{btn_pdf}</a>
        <a class="btn btn-outline" href="{pts_href}">{btn_parts}</a>
      </div>
    </div>
    <div class="hero-media">
      <img src="{esc(cfg.hero_img)}" alt="{esc(_cfg_field(cfg, 'hero_heading', lang))}">
    </div>
  </section>

{video_section}

  <h2 class="section-title">{esc(_cfg_field(cfg, 'collection_heading', lang))}</h2>
  <p class="section-sub">{_cfg_field(cfg, 'collection_subtitle_html', lang)}</p>
  <div class="grid-3">
{chr(10).join(books_cards)}
  </div>

  <h2 class="section-title">{bom_h2}</h2>
  <p class="section-sub">{bom_sub}</p>
  <div class="download-grid">
{dl_cards}
  </div>

  <h2 class="section-title">{gal_h2}</h2>
  <p class="section-sub">{gal_sub}</p>
  <div class="grid-2">
{gal_html}
  </div>
</main>
<div class="lightbox" id="lightbox" onclick="this.classList.remove('open')"><img id="lbImg" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" alt=""></div>
<footer>{esc(_cfg_field(cfg, 'site_footer_text', lang))}</footer>
<script>
function openLightbox(src) {{
  document.getElementById('lbImg').src = src;
  document.getElementById('lightbox').classList.add('open');
}}
</script>
</body>
</html>
"""


def _part_badge_val(p: dict, lang: str) -> str:
    if lang == "de":
        return str(p.get("size_badge_de") or part_size_badge(p["part"], "de") or "")
    return str(p.get("size_badge") or part_size_badge(p["part"], "en") or "")


def _part_is_large(p: dict) -> bool:
    return bool(p.get("large") or is_large_part(p["part"]))


def _web_part_tile(p: dict, lang: str) -> str:
    img_src = p.get("img") or f"img/parts/{p['part']}_{p['rb_color']}.png"
    badge = _part_badge_val(p, lang)
    lg_cls = " lg" if _part_is_large(p) else ""
    pill = f'<span class="part-size-pill">{esc(badge)}</span>' if badge else ""
    return (
        f'<div class="part-tile{lg_cls}">'
        f'<img src="{esc(img_src)}" alt="" loading="lazy">'
        f'<div class="part-tile-meta"><span class="part-tile-qty">{p["qty"]}×</span>{pill}</div>'
        f'</div>'
    )


def _pdf_part_tile(p: dict, lang: str) -> str:
    img_src = p.get("img") or f"img/parts/{p['part']}_{p['rb_color']}.png"
    badge = _part_badge_val(p, lang)
    lg_cls = " lg" if _part_is_large(p) else ""
    pill = f'<span class="pt-size">{esc(badge)}</span>' if badge else ""
    return (
        f'<div class="pt{lg_cls}">'
        f'<img src="{esc(img_src)}" alt="">'
        f'<div class="pt-meta"><span class="pt-qty">{p["qty"]}×</span>{pill}</div>'
        f'</div>'
    )


def _build_instructions_html(cfg: ModelSiteConfig, inst: dict, bom: dict, *, lang: str) -> str:
    is_de = lang == "de"
    pdf_href = _pdf_name(cfg, lang)
    brand_title = _cfg_field(cfg, "brand_title", lang)

    # Map subassembly id -> localized label across all steps
    sub_labels_map: dict[str, str] = {}
    for b in inst["books"]:
        for s in b["steps"]:
            if s.get("subassembly"):
                sub_labels_map[s["subassembly"]] = _sub_label(s, lang)

    tabs = []
    sections = []
    for i, b in enumerate(inst["books"]):
        act = " active" if i == 0 else ""
        btitle = _book_title(b, lang)
        bsub = _book_subtitle(b, lang)
        short_btitle = btitle.split(" (")[0]
        book_lbl = f"Heft {b['book_num']}" if is_de else f"Book {b['book_num']}"
        steps_word = "Schritte" if is_de else "steps"
        tabs.append(
            f'<button class="book-tab{act}" data-book="{esc(b["book_id"])}" onclick="selectBook(\'{esc(b["book_id"])}\')">'
            f'{book_lbl}: {esc(short_btitle)} ({b["step_count"]} {steps_word})</button>'
        )

        step_cards = []
        for s in b["steps"]:
            stitle = _step_title(s, lang)
            snote = _step_note(s, lang)
            sub_id = s.get("subassembly", "")
            combines = s.get("combines", [])
            substeps = s.get("substeps", []) or []
            callout_qty = int(s.get("callout_qty", 1) or 1)
            page_span = int(s.get("page_span", 1))
            alt_img = s.get("alt_image", "")
            detail_img = s.get("detail_image", "")
            inset_img = s.get("inset_image", "")

            card_classes = ["step-card"]
            if page_span >= 2 or len(substeps) >= 2 or (substeps and (alt_img or detail_img)) or (alt_img and detail_img):
                card_classes.append("span-2")
            if sub_id:
                card_classes.append("is-subassembly")
            elif combines:
                card_classes.append("is-combine")

            badge_parts = []
            if sub_id:
                slbl = _sub_label(s, lang)
                snum = s.get("subassembly_step", 1)
                badge_parts.append(
                    f'<span class="step-badge-sub">Baugruppe: {esc(slbl)} · {snum}</span>'
                    if is_de
                    else f'<span class="step-badge-sub">Sub-Assembly: {esc(slbl)} · {snum}</span>'
                )
            if combines:
                clbls = ", ".join(sub_labels_map.get(c, c) for c in combines)
                badge_parts.append(
                    f'<span class="step-badge-combine">Einsetzen: {esc(clbls)}</span>'
                    if is_de
                    else f'<span class="step-badge-combine">Combine: {esc(clbls)}</span>'
                )
            flip_b = s.get("flip_badge", "")
            if flip_b == "flip_down":
                badge_parts.append(
                    '<span class="step-badge-flip">↻ 180° umdrehen</span>'
                    if is_de
                    else '<span class="step-badge-flip">↻ Flip 180° Upside-Down</span>'
                )
            elif flip_b == "flip_up":
                badge_parts.append(
                    '<span class="step-badge-flip">↻ 180° zurückdrehen</span>'
                    if is_de
                    else '<span class="step-badge-flip">↻ Flip 180° Right-Side-Up</span>'
                )
            badge_html = " ".join(badge_parts)

            # Official LEGO style: official part picture + bold qty + length/size badge (NO descriptions/serials!)
            tiles = [_web_part_tile(p, lang) for p in s["parts"]]
            parts_bar_html = (
                f"""\
        <div class="step-parts-bar">
          {chr(10).join(tiles)}
        </div>"""
                if tiles
                else ""
            )

            # Optional inline numbered Baugruppe sub-steps callout box (supports 1 or multiple independent Baugruppen)
            substeps_html = ""
            if substeps:
                has_multi_grp = any(ss.get("reset_substeps") for ss in substeps)
                ss_cards = []
                for ss in substeps:
                    ss_tiles = "".join(_web_part_tile(p, lang) for p in ss.get("parts", []))
                    ss_lbl_txt = (ss.get("label_de") or ss.get("label") or "") if is_de else (ss.get("label") or "")
                    ss_lbl_html = f'<span class="substep-lbl">{esc(ss_lbl_txt)}</span>' if ss_lbl_txt else ""
                    ss_qty_n = int(ss.get("qty", 1) or 1)
                    ss_qty_html = f'<span class="substep-qty">{ss_qty_n}×</span>' if ss_qty_n > 1 else ""
                    ss_cls = "substep-card is-new-group" if ss.get("reset_substeps") else "substep-card"
                    ss_cards.append(
                        f"""\
            <div class="{ss_cls}">
              <div class="substep-top">
                <span class="substep-num">{ss['sub_num']}</span>
                {ss_lbl_html}{ss_qty_html}
                <div class="substep-parts">{ss_tiles}</div>
              </div>
              <img class="substep-img" src="{esc(ss['image'])}" alt="" loading="lazy" onclick="openLightbox(this.src)">
            </div>"""
                    )
                if has_multi_grp:
                    ss_title = "Baugruppen vorab bauen" if is_de else "Build Sub-Assemblies First"
                else:
                    ss_title = "Baugruppe vorab bauen" if is_de else "Build Sub-Assembly First"
                qty_badge = (
                    f'<span class="substeps-qty-badge">{callout_qty}×</span>'
                    if callout_qty > 1 and not has_multi_grp
                    else ""
                )
                substeps_html = f"""\
          <div class="step-substeps-box">
            <div class="substeps-head">
              <span class="substeps-lbl">{ss_title}</span>
              {qty_badge}
            </div>
            <div class="substeps-grid">
{chr(10).join(ss_cards)}
            </div>
          </div>"""

            lbl_v1 = "Ansicht 1" if is_de else "View 1"
            lbl_alt = (
                (s.get("alt_label_de") or "↻ Rück- / Gegenansicht")
                if is_de
                else (s.get("alt_label") or "↻ Alternate / Rear View")
            )
            lbl_det = "🔍 Detail: Verbindung" if is_de else "🔍 Connection Detail"

            if alt_img and detail_img:
                visual_stage = f"""\
          <div class="step-dual-grid cols-3">
            <div class="step-dual-pane">
              <span class="step-dual-tag">{lbl_v1}</span>
              <img src="{esc(s['image'])}" alt="{book_lbl} {s['step_num']}: {esc(stitle)}" loading="lazy" onclick="openLightbox(this.src)">
            </div>
            <div class="step-dual-pane">
              <span class="step-dual-tag">{esc(lbl_alt)}</span>
              <img src="{esc(alt_img)}" alt="{book_lbl} {s['step_num']} ({esc(lbl_alt)})" loading="lazy" onclick="openLightbox(this.src)">
            </div>
            <div class="step-dual-pane is-detail">
              <span class="step-dual-tag">{lbl_det}</span>
              <img src="{esc(detail_img)}" alt="{book_lbl} {s['step_num']} ({lbl_det})" loading="lazy" onclick="openLightbox(this.src)">
            </div>
          </div>"""
            elif detail_img:
                visual_stage = f"""\
          <div class="step-dual-grid">
            <div class="step-dual-pane">
              <span class="step-dual-tag">{'Übersicht' if is_de else 'Overview'}</span>
              <img src="{esc(s['image'])}" alt="{book_lbl} {s['step_num']}: {esc(stitle)}" loading="lazy" onclick="openLightbox(this.src)">
            </div>
            <div class="step-dual-pane is-detail">
              <span class="step-dual-tag">{lbl_det}</span>
              <img src="{esc(detail_img)}" alt="{book_lbl} {s['step_num']} ({lbl_det})" loading="lazy" onclick="openLightbox(this.src)">
            </div>
          </div>"""
            elif alt_img:
                visual_stage = f"""\
          <div class="step-dual-grid">
            <div class="step-dual-pane">
              <span class="step-dual-tag">{lbl_v1}</span>
              <img src="{esc(s['image'])}" alt="{book_lbl} {s['step_num']}: {esc(stitle)}" loading="lazy" onclick="openLightbox(this.src)">
            </div>
            <div class="step-dual-pane">
              <span class="step-dual-tag">{esc(lbl_alt)}</span>
              <img src="{esc(alt_img)}" alt="{book_lbl} {s['step_num']} ({esc(lbl_alt)})" loading="lazy" onclick="openLightbox(this.src)">
            </div>
          </div>"""
            elif inset_img:
                lbl_ins = "Neues Bauteil →" if is_de else "New Part →"
                visual_stage = f"""\
          <div class="step-visual-stage">
            <div class="step-inset-box">
              <span class="step-inset-lbl">{lbl_ins}</span>
              <img src="{esc(inset_img)}" alt="" loading="lazy" onclick="openLightbox(this.src)">
            </div>
            <img class="step-main-img" src="{esc(s['image'])}" alt="{book_lbl} {s['step_num']}: {esc(stitle)}" loading="lazy" onclick="openLightbox(this.src)">
          </div>"""
            else:
                visual_stage = f"""\
          <div class="step-visual-stage">
            <img class="step-main-img" src="{esc(s['image'])}" alt="{book_lbl} {s['step_num']}: {esc(stitle)}" loading="lazy" onclick="openLightbox(this.src)">
          </div>"""

            done_lbl = "Fertig ✓" if is_de else "Built ✓"
            step_cards.append(
                f"""\
      <article class="{' '.join(card_classes)}" id="{esc(s['step_id'])}">
        <div class="step-header">
          <div class="step-head-left">
            <span class="step-num-big">{s['step_num']}</span>
            {badge_html}
            <h3 class="step-title">{esc(stitle)}</h3>
          </div>
          <label class="step-done-toggle">
            <input type="checkbox" data-step-done="{esc(s['step_id'])}" onchange="toggleStepDone(this)">
            {done_lbl}
          </label>
        </div>
{parts_bar_html}
        <div class="step-visual">
{substeps_html}
{visual_stage}
          <p class="step-note">{esc(snote)}</p>
        </div>
      </article>"""
            )

        disp = "" if i == 0 else ' style="display:none"'
        banner_meta = (
            f"{esc(bsub)} · <strong>{fmt_num(b['total_pieces'], lang)} Teile</strong> in <strong>{b['step_count']} Bauschritten</strong>"
            if is_de
            else f"{esc(bsub)} · <strong>{fmt_num(b['total_pieces'], lang)} pieces</strong> across <strong>{b['step_count']} steps</strong>"
        )
        btn_bl = f"Heft {b['book_num']} BrickLink XML" if is_de else f"Book {b['book_num']} BrickLink XML"
        btn_pdf = "Komplette PDF-Anleitung" if is_de else "Full PDF Manual"
        sections.append(
            f"""\
  <section class="book-section" id="book-{esc(b['book_id'])}" data-book="{esc(b['book_id'])}"{disp}>
    <div class="book-banner">
      <div>
        <h2>{book_lbl}: {esc(btitle)}</h2>
        <p>{banner_meta}</p>
      </div>
      <div class="btn-row">
        <a class="btn btn-secondary" href="bom/{esc(b['bom_stem'])}_bricklink.xml" download>{btn_bl}</a>
        <a class="btn btn-primary" href="{esc(pdf_href)}" download>{btn_pdf}</a>
      </div>
    </div>
    <div class="steps-grid">
{chr(10).join(step_cards)}
    </div>
  </section>"""
        )

    # End-of-manual Visual Parts Glossary (Official Picture + Qty + Description + Part ID + Element ID + Color)
    glossary_cards = []
    for lot in bom["lots"]:
        img_src = lot.get("img") or f"img/parts/{lot['part']}_{lot['rb_color']}.png"
        cname = lot.get("color_de", lot["color"]) if is_de else lot["color"]
        pname = lot.get("name_de", lot["name"]) if is_de else lot["name"]
        el_str = f" · ID {lot['element_id']}" if lot.get("element_id") else ""
        glossary_cards.append(
            f"""\
      <div class="glossary-card">
        <img class="glossary-thumb" src="{esc(img_src)}" alt="{esc(pname)}" loading="lazy">
        <div class="glossary-meta">
          <div class="glossary-top">
            <span class="glossary-qty">{lot['qty']}×</span>
            <span class="glossary-ids">#{esc(lot['part'])}{esc(el_str)}</span>
          </div>
          <div class="glossary-name">{esc(pname)}</div>
          <div class="glossary-color"><span class="swatch" style="background:{esc(lot['hex'])}"></span>{esc(cname)}</div>
        </div>
      </div>"""
        )

    if is_de:
        page_title = f"Bauanleitung — {brand_title}"
        meta_desc = f"Schritt-für-Schritt-Bauanleitung für {brand_title} ({inst['total_steps']} Schritte, {fmt_num(inst['total_pieces'], lang)} Teile) mit offiziellen Teilebildern und Teileglossar."
        h1_txt = "Schritt-für-Schritt-Bauanleitung"
        sub_txt = (
            f"{inst['total_steps']} kompakte Bauschritte in {inst['total_books']} Heften ({fmt_num(inst['total_pieces'], lang)} Teile) "
            f"mit separaten Baugruppen, gestrichelten Hilfslinien und offiziellen Teilebildern. "
            f"Alle Teilenamen und Seriennummern findest du im <a href=\"#glossary\">Teileglossar am Ende</a>."
        )
        show_all_lbl = f"Alle {inst['total_books']} Hefte anzeigen"
        gloss_jump = "Teileglossar ↓"
        gloss_h2 = f"Teileglossar ({fmt_num(bom['total_pieces'], lang)} Teile · {bom['unique_lots']} Positionen)"
        gloss_sub = "Vollständige Übersicht aller benötigten LEGO-Elemente mit offiziellem Teilebild, Bezeichnung, Teilenummer, Element-ID und Farbe."
        foot_txt = f"{esc(_cfg_field(cfg, 'site_footer_text', lang))} · {inst['total_steps']} geprüfte Bauschritte · <a href=\"{esc(pdf_href)}\" download>Druckbare PDF herunterladen</a>"
    else:
        page_title = f"Building Instructions — {brand_title}"
        meta_desc = f"Step-by-step illustrated LEGO building instructions for {brand_title} ({inst['total_steps']} steps, {fmt_num(inst['total_pieces'], lang)} pieces) with official part photos and Parts Glossary."
        h1_txt = "Step-by-Step Building Instructions"
        sub_txt = (
            f"{inst['total_steps']} compact steps across {inst['total_books']} build books ({fmt_num(inst['total_pieces'], lang)} total pieces) "
            f"with isolated sub-assemblies, dotted helper arrows, and official part photos. "
            f"Full part descriptions &amp; serial numbers are listed in the <a href=\"#glossary\">Parts Glossary below</a>."
        )
        show_all_lbl = f"Show All {inst['total_books']} Books"
        gloss_jump = "Parts Glossary ↓"
        gloss_h2 = f"Parts Glossary ({fmt_num(bom['total_pieces'], lang)} Pieces · {bom['unique_lots']} Unique Lots)"
        gloss_sub = "Complete reference of every LEGO element used in this collection with official catalog photo, description, Part ID, LEGO Element ID, and color."
        foot_txt = f"{esc(_cfg_field(cfg, 'site_footer_text', lang))} · {inst['total_steps']} Verified Steps · <a href=\"{esc(pdf_href)}\" download>Download Printable PDF</a>"

    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{esc(meta_desc)}">
  <title>{esc(page_title)}</title>
{FONTS_HEAD}
  <link rel="stylesheet" href="../style.css">
</head>
<body>
{_nav_html(cfg, inst, bom, "instructions", lang)}
<main class="container">
  <h1 class="section-title" style="margin-top:0.2rem">{h1_txt}</h1>
  <p class="section-sub">{sub_txt}</p>

  <div class="book-tabs">
    <button class="book-tab" data-book="all" onclick="selectBook('all')">{show_all_lbl}</button>
    {chr(10).join(tabs)}
    <a class="book-tab-link" href="#glossary">{gloss_jump}</a>
  </div>

{chr(10).join(sections)}

  <section class="glossary-section" id="glossary">
    <h2 class="section-title" style="margin-top:0">{gloss_h2}</h2>
    <p class="section-sub">{gloss_sub}</p>
    <div class="glossary-grid">
{chr(10).join(glossary_cards)}
    </div>
  </section>
</main>
<div class="lightbox" id="lightbox" onclick="this.classList.remove('open')"><img id="lbImg" src="data:image/gif;base64,R0lGODlhAQABAAAAACw=" alt=""></div>
<footer>{foot_txt}</footer>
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


def _build_parts_html(cfg: ModelSiteConfig, inst: dict, bom: dict, *, lang: str) -> str:
    is_de = lang == "de"
    bom_json_inline = json.dumps(bom)
    brand_title = _cfg_field(cfg, "brand_title", lang)
    filter_labels = _cfg_field(cfg, "model_filter_labels", lang)
    total_pcs = int(bom["total_pieces"])
    total_spares = int(bom.get("total_spares", 0))
    total_order = int(bom.get("total_order_pieces", total_pcs + total_spares))
    spare_lots = int(bom.get("spare_lots", 0))

    all_lbl = f"Alle {len(filter_labels)} Modelle" if is_de else f"All {len(filter_labels)} Models"
    filter_buttons = [
        f'<button class="filter-pill active" data-model="all" onclick="setModel(\'all\')">{all_lbl}</button>'
    ]
    for mkey, mlabel in filter_labels:
        filter_buttons.append(
            f'<button class="filter-pill" data-model="{esc(mkey)}" onclick="setModel(\'{esc(mkey)}\')">{esc(mlabel)}</button>'
        )

    if is_de:
        page_title = f"Teileliste ({fmt_num(total_pcs, lang)} Teile) — {brand_title}"
        meta_desc = f"Einheitliche Bestell-Teileliste für BrickLink, LEGO Pick a Brick und Rebrickable ({fmt_num(total_pcs, lang)} Teile, {bom['unique_lots']} Positionen)."
        h1_txt = "Gesamt-Teileliste &amp; Sortier-Checkliste"
        sub_txt = (
            f"Komplette Stückliste für {esc(brand_title)}: "
            f"<strong>{fmt_num(total_pcs, lang)} Teile</strong> in <strong>{bom['unique_lots']} Positionen</strong> "
            f"({bom['errors']} nicht verfügbare Teile) — optional mit <strong>+{total_spares} Reserve-Teilen</strong> "
            f"(<strong>{fmt_num(total_order, lang)} Teile</strong>)."
        )
        spares_exact_btn = f"Exakte Stückzahl ({fmt_num(total_pcs, lang)} Teile)"
        spares_on_btn = f"+ Reserve-Teile ({fmt_num(total_order, lang)} Teile · +{total_spares})"
        spares_note = (
            f"Die Teile-Reserve ergänzt +10 % bei Technic-Pins &amp; Buchsen, +1–2 bei 1×1-Lichtern, Clips, Zähnen &amp; Käseecken "
            f"sowie +5 % bei allen Großmengen ab 10 Stück ({spare_lots} Positionen; keine Extra-Reifen, Felgen, Zahnräder oder Einzelteile)."
        )
        dl_cards = f"""\
    <div class="dl-card">
      <strong>BrickLink Wanted List XML</strong>
      <span id="dlDescBl">Exakte Stückzahl ({fmt_num(total_pcs, lang)} Teile · {bom['unique_lots']} Positionen)</span>
      <a id="dlLinkBl" href="bom/{esc(cfg.bom_stem)}_bricklink.xml" download>XML herunterladen →</a>
    </div>
    <div class="dl-card">
      <strong>LEGO Pick a Brick CSV</strong>
      <span id="dlDescPab">Offizielle LEGO Element-IDs + exakte Stückzahlen</span>
      <a id="dlLinkPab" href="bom/{esc(cfg.bom_stem)}_pab.csv" download>PaB-CSV herunterladen →</a>
    </div>
    <div class="dl-card">
      <strong>Rebrickable CSV</strong>
      <span id="dlDescRb">Direkter Import als Rebrickable Custom List (exakt)</span>
      <a id="dlLinkRb" href="bom/{esc(cfg.bom_stem)}_rebrickable.csv" download>CSV herunterladen →</a>
    </div>
    <div class="dl-card">
      <strong>Markdown-Stückliste</strong>
      <span id="dlDescMd">Textübersicht mit Set-Häufigkeit &amp; Hinweisen</span>
      <a id="dlLinkMd" href="bom/{esc(cfg.bom_stem)}_bom.md" download>MD herunterladen →</a>
    </div>"""
        prog_init = f"Sortiert: 0 / {total_pcs} Teile (0%)"
        reset_lbl = "Häkchen zurücksetzen"
        search_ph = "Filtern nach Teilenummer, Element-ID, Farbe oder Beschreibung..."
        th_img, th_qty, th_part, th_col, th_name, th_el, th_st = "Bild", "Anz.", "Teil-Nr.", "Farbe", "Bezeichnung", "Element-ID", "Status"
        js_sorted_word = "Sortiert"
        js_pcs_word = "Teile"
        js_rare = "Selten / Neu"
        js_common = "Gängig"
        js_set_sg, js_set_pl = "Set", "Sets"
        js_dl_meta = {
            "exact": {
                "bl": f"Exakte Stückzahl ({fmt_num(total_pcs, lang)} Teile · {bom['unique_lots']} Positionen)",
                "pab": "Offizielle LEGO Element-IDs + exakte Stückzahlen",
                "rb": "Direkter Import als Rebrickable Custom List (exakt)",
                "md": "Textübersicht mit Set-Häufigkeit & Hinweisen",
            },
            "spares": {
                "bl": f"Inkl. +{total_spares} Reserve-Teile ({fmt_num(total_order, lang)} Teile · {bom['unique_lots']} Positionen)",
                "pab": f"Offizielle LEGO Element-IDs inkl. +{total_spares} Reserve-Teile",
                "rb": f"Rebrickable Custom List inkl. +{total_spares} Reserve-Teile",
                "md": "Textübersicht mit Spalten Exakt / +Reserve / Bestellmenge",
            },
        }
    else:
        page_title = f"Unified Parts List ({fmt_num(total_pcs, lang)} pcs) — {brand_title}"
        meta_desc = f"Unified BrickLink, Pick a Brick, and Rebrickable ordering parts list for {brand_title} ({fmt_num(total_pcs, lang)} pieces, {bom['unique_lots']} lots)."
        h1_txt = "Unified Ordering Parts List &amp; Sorting Checklist"
        sub_txt = (
            f"Single merged BOM for {esc(brand_title)}: "
            f"<strong>{fmt_num(total_pcs, lang)} pieces</strong> across <strong>{bom['unique_lots']} unique lots</strong> "
            f"({bom['errors']} unavailable parts) — or switch to <strong>+{total_spares} smart spares</strong> "
            f"(<strong>{fmt_num(total_order, lang)} pcs</strong>)."
        )
        spares_exact_btn = f"Exact Build ({fmt_num(total_pcs, lang)} pcs)"
        spares_on_btn = f"+ Smart Spares ({fmt_num(total_order, lang)} pcs · +{total_spares})"
        spares_note = (
            f"Smart spares add +10% on Technic pins &amp; bushes, +1–2 on 1×1 lights, clips, slopes &amp; teeth, "
            f"plus +5% on all high-quantity lots ≥10 pcs ({spare_lots} lots; 0 extras on tires, rims, gears, or low-count parts)."
        )
        dl_cards = f"""\
    <div class="dl-card">
      <strong>BrickLink Wanted List XML</strong>
      <span id="dlDescBl">Exact build ({fmt_num(total_pcs, lang)} pcs · {bom['unique_lots']} lots)</span>
      <a id="dlLinkBl" href="bom/{esc(cfg.bom_stem)}_bricklink.xml" download>Download XML →</a>
    </div>
    <div class="dl-card">
      <strong>LEGO Pick a Brick CSV</strong>
      <span id="dlDescPab">Official LEGO Element IDs + exact build quantities</span>
      <a id="dlLinkPab" href="bom/{esc(cfg.bom_stem)}_pab.csv" download>Download PaB CSV →</a>
    </div>
    <div class="dl-card">
      <strong>Rebrickable CSV</strong>
      <span id="dlDescRb">Import directly as a Rebrickable Custom List (exact)</span>
      <a id="dlLinkRb" href="bom/{esc(cfg.bom_stem)}_rebrickable.csv" download>Download CSV →</a>
    </div>
    <div class="dl-card">
      <strong>Markdown BOM Table</strong>
      <span id="dlDescMd">Plain-text reference with set counts &amp; notes</span>
      <a id="dlLinkMd" href="bom/{esc(cfg.bom_stem)}_bom.md" download>Download MD →</a>
    </div>"""
        prog_init = f"Sorted: 0 / {total_pcs} pieces (0%)"
        reset_lbl = "Reset Checkboxes"
        search_ph = "Filter by part ID, Element ID, color, or part name..."
        th_img, th_qty, th_part, th_col, th_name, th_el, th_st = "Photo", "Qty", "Part ID", "Color", "Part Name", "Element ID", "Status"
        js_sorted_word = "Sorted"
        js_pcs_word = "pieces"
        js_rare = "Rare / New"
        js_common = "Common"
        js_set_sg, js_set_pl = "set", "sets"
        js_dl_meta = {
            "exact": {
                "bl": f"Exact build ({fmt_num(total_pcs, lang)} pcs · {bom['unique_lots']} lots)",
                "pab": "Official LEGO Element IDs + exact build quantities",
                "rb": "Import directly as a Rebrickable Custom List (exact)",
                "md": "Plain-text reference with set counts & notes",
            },
            "spares": {
                "bl": f"Includes +{total_spares} smart spares ({fmt_num(total_order, lang)} pcs · {bom['unique_lots']} lots)",
                "pab": f"Official LEGO Element IDs incl. +{total_spares} smart spares",
                "rb": f"Rebrickable Custom List incl. +{total_spares} smart spares",
                "md": "Plain-text table with Exact / +Spare / Order columns",
            },
        }

    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{esc(meta_desc)}">
  <title>{esc(page_title)}</title>
{FONTS_HEAD}
  <link rel="stylesheet" href="../style.css">
</head>
<body>
{_nav_html(cfg, inst, bom, "parts", lang)}
<main class="container">
  <h1 class="section-title" style="margin-top:0.2rem">{h1_txt}</h1>
  <p class="section-sub">{sub_txt}</p>

  <div class="spares-bar">
    <div class="filter-pills">
      <button class="filter-pill active" data-spares="0" onclick="setSpares(false)">{spares_exact_btn}</button>
      <button class="filter-pill" data-spares="1" onclick="setSpares(true)">{spares_on_btn}</button>
    </div>
    <p class="spares-note">{spares_note}</p>
  </div>

  <div class="download-grid" style="margin-bottom:1.25rem">
{dl_cards}
  </div>

  <div class="progress-wrap">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem">
      <strong id="progressLabel">{prog_init}</strong>
      <button class="filter-pill" onclick="clearChecklist()">{reset_lbl}</button>
    </div>
    <div class="progress-bar"><div class="progress-fill" id="progressFill"></div></div>
  </div>

  <div class="controls-bar">
    <input class="search-input" id="searchInput" type="search" placeholder="{esc(search_ph)}" oninput="renderTable()">
    <div class="filter-pills">
      {chr(10).join(filter_buttons)}
    </div>
  </div>

  <div class="table-wrap">
    <table>
      <thead>
        <tr>
          <th style="width:36px">✓</th>
          <th style="width:54px">{th_img}</th>
          <th style="width:94px">{th_qty}</th>
          <th style="width:90px">{th_part}</th>
          <th style="width:165px">{th_col}</th>
          <th>{th_name}</th>
          <th style="width:105px">{th_el}</th>
          <th style="width:145px">{th_st}</th>
        </tr>
      </thead>
      <tbody id="bomTbody"></tbody>
    </table>
  </div>
</main>
<footer>{_cfg_field(cfg, 'parts_footer_html', lang)}</footer>
<script>
const BOM = {bom_json_inline};
const BOM_PREFIX = {json.dumps(cfg.slug + "_bom_")};
const BOM_STEM = {json.dumps(cfg.bom_stem)};
const DL_META = {json.dumps(js_dl_meta)};
const IS_DE = {json.dumps(is_de)};
let currentModel = 'all';
let includeSpares = false;

function lotKey(lot) {{ return BOM_PREFIX + lot.part + '_' + lot.rb_color; }}

function setSpares(on) {{
  includeSpares = !!on;
  document.querySelectorAll('.filter-pill[data-spares]').forEach(b => b.classList.toggle('active', (b.dataset.spares === '1') === includeSpares));
  const stem = includeSpares ? (BOM_STEM + '_with_spares') : BOM_STEM;
  const meta = includeSpares ? DL_META.spares : DL_META.exact;
  document.getElementById('dlLinkBl').href = `bom/${{stem}}_bricklink.xml`;
  document.getElementById('dlLinkPab').href = `bom/${{stem}}_pab.csv`;
  document.getElementById('dlLinkRb').href = `bom/${{stem}}_rebrickable.csv`;
  document.getElementById('dlLinkMd').href = `bom/${{stem}}_bom.md`;
  document.getElementById('dlDescBl').textContent = meta.bl;
  document.getElementById('dlDescPab').textContent = meta.pab;
  document.getElementById('dlDescRb').textContent = meta.rb;
  document.getElementById('dlDescMd').textContent = meta.md;
  renderTable();
}}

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

function activeCounts(lot) {{
  const base = currentModel === 'all' ? lot.qty : (lot.models[currentModel] || 0);
  if (!base) return {{ base: 0, spare: 0, total: 0 }};
  const spare = includeSpares
    ? (currentModel === 'all' ? (lot.spare_qty || 0) : ((lot.models_spares && lot.models_spares[currentModel]) || 0))
    : 0;
  return {{ base, spare, total: base + spare }};
}}

function updateProgress() {{
  let total = 0, done = 0;
  for (const lot of BOM.lots) {{
    const c = activeCounts(lot);
    if (!c.total) continue;
    total += c.total;
    if (localStorage.getItem(lotKey(lot)) === '1') done += c.total;
  }}
  const pct = total ? Math.round((done / total) * 100) : 0;
  document.getElementById('progressLabel').textContent = `{js_sorted_word}: ${{done}} / ${{total}} {js_pcs_word} (${{pct}}%)`;
  document.getElementById('progressFill').style.width = pct + '%';
}}

function renderTable() {{
  const q = (document.getElementById('searchInput').value || '').trim().toLowerCase();
  const tbody = document.getElementById('bomTbody');
  const rows = [];
  for (const lot of BOM.lots) {{
    const c = activeCounts(lot);
    if (!c.total) continue;
    const cname = IS_DE ? (lot.color_de || lot.color) : lot.color;
    const pname = IS_DE ? (lot.name_de || lot.name) : lot.name;
    if (q) {{
      const hay = `${{lot.part}} ${{pname}} ${{lot.name}} ${{cname}} ${{lot.color}} ${{lot.element_id || ''}}`.toLowerCase();
      if (!hay.includes(q)) continue;
    }}
    const k = lotKey(lot);
    const checked = localStorage.getItem(k) === '1';
    const setWord = lot.set_count === 1 ? {json.dumps(js_set_sg)} : {json.dumps(js_set_pl)};
    const badge = lot.status === 'WARN'
      ? `<span class="tag-warn">{js_rare} (${{lot.set_count}} ${{setWord}})</span>`
      : `<span class="tag-ok">{js_common} (${{lot.set_count}} ${{setWord}})</span>`;
    const imgSrc = lot.img || `img/parts/${{lot.part}}_${{lot.rb_color}}.png`;
    const qtyHtml = c.spare > 0
      ? `<strong>${{c.total}}×</strong><span class="spare-badge">+${{c.spare}}</span>`
      : `<strong>${{c.base}}×</strong>`;
    rows.push(`
      <tr class="${{checked ? 'checked' : ''}}">
        <td><input type="checkbox" ${{checked ? 'checked' : ''}} onchange="toggleLot('${{k}}', this)"></td>
        <td><img class="parts-thumb" src="${{imgSrc}}" alt="" loading="lazy"></td>
        <td style="white-space:nowrap">${{qtyHtml}}</td>
        <td><code>${{lot.part}}</code></td>
        <td><span class="swatch" style="background:${{lot.hex}};vertical-align:middle;margin-right:6px"></span>${{cname}}</td>
        <td>${{pname}}</td>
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


def _pack_steps_into_pages(steps: list[dict]) -> list[tuple[str, list[dict]]]:
    """Pack book steps into official-LEGO multi-step A4 landscape spreads.

    Returns list of `(layout, chunk)` where `layout` is:
      - `"grid1"`: full-page 1-up showcase (for `page_span >= 2`, multi-substep Baugruppen, or 3-view steps)
      - `"grid4"`: 2x2 quad page (4 compact steps with <= 5 unique parts & no substeps/detail/alt/combine)
      - `"grid2"`: 2-up side-by-side page (2 standard steps)
    """
    pages: list[tuple[str, list[dict]]] = []
    n = len(steps)
    i = 0

    def needs_full_page(s: dict) -> bool:
        subs = s.get("substeps") or []
        has_alt = bool(s.get("alt_image"))
        has_det = bool(s.get("detail_image"))
        return (
            int(s.get("page_span", 1)) >= 2
            or len(subs) >= 2
            or (bool(subs) and (has_alt or has_det))
            or (has_alt and has_det)
        )

    def is_compact(s: dict) -> bool:
        return (
            not needs_full_page(s)
            and len(s.get("parts", [])) <= 5
            and not s.get("combines")
            and not s.get("alt_image")
            and not s.get("detail_image")
            and not s.get("inset_image")
            and not s.get("substeps")
        )

    while i < n:
        s = steps[i]
        if needs_full_page(s):
            pages.append(("grid1", [s]))
            i += 1
            continue
        # Try 2x2 quad when 4 consecutive compact steps exist
        if i + 3 < n and all(is_compact(steps[k]) for k in range(i, i + 4)):
            pages.append(("grid4", steps[i : i + 4]))
            i += 4
            continue
        # Pair 2 steps side-by-side when next step also fits in grid2
        if i + 1 < n and not needs_full_page(steps[i + 1]):
            pages.append(("grid2", steps[i : i + 2]))
            i += 2
            continue
        pages.append(("grid1", [s]))
        i += 1
    return pages


def _build_print_manual_html(cfg: ModelSiteConfig, inst: dict, bom: dict, *, lang: str) -> str:
    """Modern minimal pure-white A4-landscape multi-step LEGO manual HTML -> compiled to PDF via headless Chrome.

    Features:
      - Pure #FFFFFF white canvas (zero heavy dark-green slabs)
      - Multi-step packing: 2-up side-by-side & 2x2 quad pages, plus full-page 1-up major showcases
      - Official-LEGO image-only step parts boxes with length/size badges (4L, 15L, 2x6, 16Z) & larger beam thumbnails
      - Inline numbered Baugruppe sub-step boxes (1 -> 2 -> 3 + 2x badges), zoomed Connection Detail panes & 180° flip badges
      - Full visual Parts Glossary / Teileglossar at the end (with pure German part names in DE)
    """
    is_de = lang == "de"
    pages: list[str] = []

    sub_labels_map: dict[str, str] = {}
    for b in inst["books"]:
        for s in b["steps"]:
            if s.get("subassembly"):
                sub_labels_map[s["subassembly"]] = _sub_label(s, lang)

    cover_badge = _cfg_field(cfg, "pdf_cover_badge", lang)
    cover_title = _cfg_field(cfg, "pdf_cover_title", lang)
    cover_sub = _cfg_field(cfg, "pdf_cover_subtitle_html", lang)
    checks_lbl = _cfg_field(cfg, "checks_badge", lang)

    if is_de:
        cf1, cf2, cf3_a, cf3_b, cf4 = (
            "Teile gesamt",
            "Einzelpositionen",
            f"{inst['total_books']} Hefte",
            f"{inst['total_steps']} Bauschritte",
            "Kollisionsfrei geprüft",
        )
    else:
        cf1, cf2, cf3_a, cf3_b, cf4 = (
            "Total Pieces",
            "Unique Lots",
            f"{inst['total_books']} Books",
            f"{inst['total_steps']} Build Steps",
            "Zero-Clash Validated",
        )

    # 1. Clean Minimal Pure-White Cover Page
    pages.append(
        f"""\
<section class="page cover-page">
  <div class="cover-top">
    <div class="cover-badge">{esc(cover_badge)}</div>
    <h1>{esc(cover_title)}</h1>
    <h2>{cover_sub}</h2>
  </div>
  <div class="cover-hero">
    <img src="{esc(cfg.hero_img)}" alt="{esc(cover_title)}">
  </div>
  <div class="cover-footer">
    <div><strong>{fmt_num(bom['total_pieces'], lang)}</strong><span>{cf1}</span></div>
    <div><strong>{bom['unique_lots']}</strong><span>{cf2}</span></div>
    <div><strong>{cf3_a}</strong><span>{cf3_b}</span></div>
    <div><strong>{esc(checks_lbl)}</strong><span>{cf4}</span></div>
  </div>
</section>"""
    )

    page_counter = 1
    for b in inst["books"]:
        btitle = _book_title(b, lang)
        bsub = _book_subtitle(b, lang)
        page_counter += 1
        book_tag = (
            f"HEFT {b['book_num']} VON {inst['total_books']}"
            if is_de
            else f"BOOK {b['book_num']} OF {inst['total_books']}"
        )
        stat_pcs = f"<strong>{fmt_num(b['total_pieces'], lang)}</strong> {'Teile' if is_de else 'pieces'}"
        stat_stp = f"<strong>{b['step_count']}</strong> {'Bauschritte' if is_de else 'build steps'}"

        pages.append(
            f"""\
<section class="page book-cover">
  <div class="bc-left">
    <div class="cover-badge">{book_tag}</div>
    <h1>{esc(btitle)}</h1>
    <p>{esc(bsub)}</p>
    <div class="bc-stats">
      <span>{stat_pcs}</span>
      <span>{stat_stp}</span>
    </div>
  </div>
  <div class="bc-right">
    <img src="{esc(b['hero_img'])}" alt="{esc(btitle)}">
  </div>
</section>"""
        )

        packed = _pack_steps_into_pages(b["steps"])
        book_short = f"{'Heft' if is_de else 'Book'} {b['book_num']}: {btitle.split(' (')[0]}"

        for layout, chunk in packed:
            page_counter += 1
            cells_html = []
            for s in chunk:
                stitle = _step_title(s, lang)
                snote = _step_note(s, lang)
                sub_id = s.get("subassembly", "")
                combines = s.get("combines", [])
                substeps = s.get("substeps", []) or []
                callout_qty = int(s.get("callout_qty", 1) or 1)
                alt_img = s.get("alt_image", "")
                detail_img = s.get("detail_image", "")
                inset_img = s.get("inset_image", "")

                cell_cls = ["step-cell"]
                if sub_id:
                    cell_cls.append("cell-sub")
                elif combines:
                    cell_cls.append("cell-combine")

                badges = []
                if sub_id:
                    slbl = _sub_label(s, lang)
                    snum = s.get("subassembly_step", 1)
                    badges.append(
                        f'<span class="c-badge sub">Baugruppe: {esc(slbl)} · {snum}</span>'
                        if is_de
                        else f'<span class="c-badge sub">Sub-Assembly: {esc(slbl)} · {snum}</span>'
                    )
                if combines:
                    clbls = ", ".join(sub_labels_map.get(c, c) for c in combines)
                    badges.append(
                        f'<span class="c-badge comb">Einsetzen: {esc(clbls)}</span>'
                        if is_de
                        else f'<span class="c-badge comb">Combine: {esc(clbls)}</span>'
                    )
                flip_b = s.get("flip_badge", "")
                if flip_b == "flip_down":
                    badges.append(
                        '<span class="c-badge flip">↻ 180° umdrehen</span>'
                        if is_de
                        else '<span class="c-badge flip">↻ Flip 180°</span>'
                    )
                elif flip_b == "flip_up":
                    badges.append(
                        '<span class="c-badge flip">↻ 180° zurück</span>'
                        if is_de
                        else '<span class="c-badge flip">↻ Flip Back 180°</span>'
                    )
                badge_html = " ".join(badges)

                # Image-ONLY step parts callout (official photo + bold qty + length/size badge!)
                ptiles = [_pdf_part_tile(p, lang) for p in s["parts"]]
                parts_box = f'<div class="c-parts">{"".join(ptiles)}</div>' if ptiles else ""

                # Optional inline numbered Baugruppe sub-steps callout strip (supports 1 or multiple independent Baugruppen)
                substeps_box = ""
                if substeps:
                    has_multi_grp = any(ss.get("reset_substeps") for ss in substeps)
                    ss_items = []
                    for ss in substeps:
                        ss_pt = "".join(_pdf_part_tile(p, lang) for p in ss.get("parts", []))
                        ss_lbl_txt = (ss.get("label_de") or ss.get("label") or "") if is_de else (ss.get("label") or "")
                        ss_lbl_html = f'<span class="c-ss-tag">{esc(ss_lbl_txt)}</span>' if ss_lbl_txt else ""
                        ss_qty_n = int(ss.get("qty", 1) or 1)
                        ss_qty_html = f'<span class="c-ss-subqty">{ss_qty_n}×</span>' if ss_qty_n > 1 else ""
                        ss_cls = "c-ss-card is-new-group" if ss.get("reset_substeps") else "c-ss-card"
                        ss_items.append(
                            f"""\
          <div class="{ss_cls}">
            <div class="c-ss-top">
              <span class="c-ss-num">{ss['sub_num']}</span>
              {ss_lbl_html}{ss_qty_html}
              <div class="c-ss-parts">{ss_pt}</div>
            </div>
            <div class="c-ss-img"><img src="{esc(ss['image'])}" alt=""></div>
          </div>"""
                        )
                    if has_multi_grp:
                        ss_lbl = "BAUGRUPPEN VORAB BAUEN" if is_de else "BUILD SUB-ASSEMBLIES FIRST"
                    else:
                        ss_lbl = "BAUGRUPPE VORAB BAUEN" if is_de else "BUILD SUB-ASSEMBLY FIRST"
                    qty_html = (
                        f'<span class="c-ss-qty">{callout_qty}×</span>'
                        if callout_qty > 1 and not has_multi_grp
                        else ""
                    )
                    ncols = min(4, len(substeps))
                    substeps_box = f"""\
        <div class="c-substeps">
          <div class="c-ss-head">
            <span class="c-ss-lbl">{ss_lbl}</span>
            {qty_html}
          </div>
          <div class="c-ss-grid cols-{ncols}">
{chr(10).join(ss_items)}
          </div>
        </div>"""

                v1 = "Ansicht 1" if is_de else "View 1"
                v_alt = (
                    (s.get("alt_label_de") or "↻ Rück- / Gegenansicht")
                    if is_de
                    else (s.get("alt_label") or "↻ Rear / Alt View")
                )
                v_det = "🔍 Detail: Verbindung" if is_de else "🔍 Connection Detail"

                if alt_img and detail_img:
                    img_area = f"""\
        <div class="c-dual cols-3">
          <div class="c-dual-pane"><span>{v1}</span><img src="{esc(s['image'])}" alt=""></div>
          <div class="c-dual-pane"><span>{esc(v_alt)}</span><img src="{esc(alt_img)}" alt=""></div>
          <div class="c-dual-pane is-detail"><span>{v_det}</span><img src="{esc(detail_img)}" alt=""></div>
        </div>"""
                elif detail_img:
                    img_area = f"""\
        <div class="c-dual">
          <div class="c-dual-pane"><span>{'Übersicht' if is_de else 'Overview'}</span><img src="{esc(s['image'])}" alt=""></div>
          <div class="c-dual-pane is-detail"><span>{v_det}</span><img src="{esc(detail_img)}" alt=""></div>
        </div>"""
                elif alt_img:
                    img_area = f"""\
        <div class="c-dual">
          <div class="c-dual-pane"><span>{v1}</span><img src="{esc(s['image'])}" alt=""></div>
          <div class="c-dual-pane"><span>{esc(v_alt)}</span><img src="{esc(alt_img)}" alt=""></div>
        </div>"""
                elif inset_img and layout != "grid4":
                    ins_lbl = "Neues Bauteil →" if is_de else "New Part →"
                    img_area = f"""\
        <div class="c-stage-inset">
          <div class="c-inset">
            <span>{ins_lbl}</span>
            <img src="{esc(inset_img)}" alt="">
          </div>
          <div class="c-img-wrap">
            <img src="{esc(s['image'])}" alt="">
          </div>
        </div>"""
                else:
                    img_area = f"""\
        <div class="c-img-wrap">
          <img src="{esc(s['image'])}" alt="">
        </div>"""

                note_html = f'<div class="c-note">{esc(snote)}</div>' if layout != "grid4" else ""

                if substeps_box:
                    body_inner = f"""\
      <div class="c-body has-substeps">
        {substeps_box}
        <div class="c-main-row">
          {parts_box}
          {img_area}
        </div>
      </div>"""
                else:
                    body_inner = f"""\
      <div class="c-body">
        {parts_box}
        {img_area}
      </div>"""

                cells_html.append(
                    f"""\
    <div class="{' '.join(cell_cls)}">
      <div class="c-top">
        <span class="c-num">{s['step_num']}</span>
        <div class="c-meta">
          {badge_html}
          <span class="c-title">{esc(stitle)}</span>
        </div>
      </div>
{body_inner}
      {note_html}
    </div>"""
                )

            s_first = chunk[0]["step_num"]
            s_last = chunk[-1]["step_num"]
            step_range = (
                f"{'Schritt' if is_de else 'Step'} {s_first}"
                if s_first == s_last
                else f"{'Schritte' if is_de else 'Steps'} {s_first}–{s_last}"
            )
            pages.append(
                f"""\
<section class="page steps-page">
  <div class="pg-bar">
    <span class="pg-book">{esc(book_short)}</span>
    <span class="pg-range">{step_range} / {b['step_count']}</span>
    <span class="pg-num">{page_counter}</span>
  </div>
  <div class="steps-canvas {layout}">
{chr(10).join(cells_html)}
  </div>
</section>"""
            )

    # Visual Parts Glossary Pages at End of Manual (Official Photo + Qty + Localized Name + Part ID + Element ID + Color)
    lots = bom["lots"]
    per_page = 27
    gloss_total_pages = (len(lots) + per_page - 1) // per_page
    gloss_hdr = "TEILEGLOSSAR · VOLLSTÄNDIGE STÜCKLISTE" if is_de else "PARTS GLOSSARY · COMPLETE REFERENCE"

    for start in range(0, len(lots), per_page):
        page_counter += 1
        chunk = lots[start : start + per_page]
        pg_idx = start // per_page + 1
        g_items = []
        for l in chunk:
            img_src = l.get("img") or f"img/parts/{l['part']}_{l['rb_color']}.png"
            cname = l.get("color_de", l["color"]) if is_de else l["color"]
            pname = l.get("name_de", l["name"]) if is_de else l["name"]
            el_str = f" · ID {l['element_id']}" if l.get("element_id") else ""
            g_items.append(
                f"""\
    <div class="gl-item">
      <img src="{esc(img_src)}" alt="">
      <div class="gl-info">
        <div class="gl-row1">
          <strong>{l['qty']}×</strong>
          <code>#{esc(l['part'])}{esc(el_str)}</code>
        </div>
        <div class="gl-name">{esc(short_name(pname, 44))}</div>
        <div class="gl-col"><span class="sw" style="background:{esc(l['hex'])}"></span>{esc(cname)}</div>
      </div>
    </div>"""
            )
        gloss_summary = (
            f"{fmt_num(bom['total_pieces'], lang)} Teile · {bom['unique_lots']} Positionen · Seite {pg_idx}/{gloss_total_pages}"
            if is_de
            else f"{fmt_num(bom['total_pieces'], lang)} Pieces · {bom['unique_lots']} Unique Lots · Page {pg_idx}/{gloss_total_pages}"
        )
        pages.append(
            f"""\
<section class="page glossary-page">
  <div class="pg-bar">
    <span class="pg-book">{gloss_hdr}</span>
    <span class="pg-range">{gloss_summary}</span>
    <span class="pg-num">{page_counter}</span>
  </div>
  <div class="gl-grid">
{chr(10).join(g_items)}
  </div>
</section>"""
        )

    doc_title = (
        f"{cover_title} — Druckbare LEGO Bauanleitung (Deutsch)"
        if is_de
        else f"{cover_title} — Printable LEGO Building Instructions"
    )

    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <title>{esc(doc_title)}</title>
  <style>
    @page {{ size: A4 landscape; margin: 7mm; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      color: #161a17; background: #ffffff;
      -webkit-print-color-adjust: exact; print-color-adjust: exact;
    }}
    .page {{
      width: 283mm; height: 196mm;
      page-break-after: always; break-after: page;
      display: flex; flex-direction: column; overflow: hidden;
      background: #ffffff;
      border: 0.35mm solid #e2e6e1; border-radius: 3mm;
    }}
    .page:last-child {{ page-break-after: auto; break-after: auto; }}

    /* Pure-White Minimal Cover Page */
    .cover-page {{
      padding: 9mm 12mm 8mm; justify-content: space-between; background: #ffffff;
    }}
    .cover-badge {{
      display: inline-block; background: #eaf3ee; color: #2c6e49;
      font-weight: 800; font-size: 8.5pt; letter-spacing: 0.09em;
      padding: 1.5mm 3.8mm; border-radius: 99px;
    }}
    .cover-top h1 {{
      margin: 3mm 0 1.2mm; font-size: 30pt; font-weight: 800;
      line-height: 1.04; letter-spacing: -0.03em; color: #161a17;
    }}
    .cover-top h2 {{
      margin: 0; font-size: 13pt; font-weight: 500; color: #4a554e;
    }}
    .cover-hero {{
      flex: 1; display: flex; align-items: center; justify-content: center;
      min-height: 0; margin: 2mm 0; background: #ffffff;
    }}
    .cover-hero img {{
      max-height: 100%; max-width: 88%; object-fit: contain;
    }}
    .cover-footer {{
      display: grid; grid-template-columns: repeat(4, 1fr); gap: 5mm;
      border-top: 0.4mm solid #e2e6e1; padding-top: 4mm;
    }}
    .cover-footer strong {{ display: block; font-size: 14.5pt; font-weight: 800; color: #161a17; }}
    .cover-footer span {{ font-size: 8.2pt; color: #6c7670; }}

    /* Book Divider Page */
    .book-cover {{
      flex-direction: row; background: #ffffff; padding: 11mm 13mm; gap: 9mm; align-items: center;
    }}
    .bc-left {{ flex: 0.9; }}
    .bc-left h1 {{
      margin: 4mm 0 3mm; font-size: 24pt; font-weight: 800;
      color: #161a17; line-height: 1.1; letter-spacing: -0.025em;
    }}
    .bc-left p {{ margin: 0 0 6mm; font-size: 10.5pt; color: #4a554e; line-height: 1.5; }}
    .bc-stats {{ display: flex; gap: 6mm; font-size: 10.5pt; color: #2c6e49; }}
    .bc-right {{ flex: 1.35; height: 100%; display: flex; align-items: center; justify-content: center; background: #ffffff; }}
    .bc-right img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}

    /* Running Top Header Bar */
    .pg-bar {{
      height: 7.5mm; padding: 0 4.5mm;
      display: flex; align-items: center; justify-content: space-between; gap: 4mm;
      border-bottom: 0.35mm solid #e5e8e3; background: #fafbf9; flex-shrink: 0;
    }}
    .pg-book {{ font-size: 7.8pt; font-weight: 700; color: #434d47; letter-spacing: 0.02em; }}
    .pg-range {{ font-size: 7.6pt; font-weight: 600; color: #6c7670; }}
    .pg-num {{
      font-size: 7.8pt; font-weight: 800; color: #161a17;
      background: #ecefe9; padding: 0.5mm 2.3mm; border-radius: 99px;
    }}

    /* Multi-Step Spreads (1-up, 2-up, 2x2 quad) — Maximized Space for Models! */
    .steps-canvas {{
      flex: 1; min-height: 0; display: grid; padding: 2.4mm; gap: 2.4mm; background: #ffffff;
    }}
    .steps-canvas.grid1 {{ grid-template-columns: 1fr; grid-template-rows: 1fr; }}
    .steps-canvas.grid2 {{ grid-template-columns: 1fr 1fr; grid-template-rows: 1fr; }}
    .steps-canvas.grid4 {{ grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; }}

    .step-cell {{
      border: 0.3mm solid #e5e8e3; border-radius: 2.2mm;
      padding: 2mm 2.6mm; display: flex; flex-direction: column; min-height: 0;
      background: #ffffff; overflow: hidden;
    }}
    .step-cell.cell-sub {{ border: 0.45mm solid #b9d2c3; }}
    .step-cell.cell-combine {{ border: 0.45mm solid #2c6e49; }}

    .c-top {{
      display: flex; align-items: center; gap: 2mm; margin-bottom: 1.2mm; flex-shrink: 0;
    }}
    .c-num {{
      font-size: 15.5pt; font-weight: 900; line-height: 1; color: #161a17;
      letter-spacing: -0.03em; min-width: 6.5mm;
    }}
    .grid4 .c-num {{ font-size: 12.5pt; min-width: 5mm; }}
    .c-meta {{ display: flex; align-items: center; gap: 1.5mm; flex-wrap: wrap; min-width: 0; flex: 1; }}
    .c-badge {{
      font-size: 6pt; font-weight: 800; text-transform: uppercase; letter-spacing: 0.04em;
      padding: 0.45mm 1.7mm; border-radius: 99px; white-space: nowrap;
    }}
    .c-badge.sub {{ background: #eaf3ee; color: #2c6e49; }}
    .c-badge.comb {{ background: #fdf0ee; color: #c93326; }}
    .c-badge.flip {{ background: #fef7e0; color: #8a5a00; }}
    .c-title {{
      font-size: 8pt; font-weight: 600; color: #434d47;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }}
    .grid4 .c-title {{ font-size: 7pt; }}

    /* Step Content: Image-only Parts Box with Length Badges + Larger Beams + Sub-Steps + Detail Views */
    .c-body {{
      flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 1.4mm; overflow: hidden;
    }}
    .grid1 .c-body:not(.has-substeps) {{ flex-direction: row; align-items: stretch; gap: 3mm; }}
    .c-main-row {{
      flex: 1; min-height: 0; min-width: 0; display: flex; gap: 2.2mm; align-items: stretch; overflow: hidden;
    }}
    .grid2 .c-main-row {{ flex-direction: column; gap: 1.2mm; }}
    .c-parts {{
      display: flex; flex-wrap: wrap; gap: 1.1mm; align-content: flex-start;
      background: #fafbf9; border: 0.25mm solid #e5e8e3; border-radius: 1.8mm;
      padding: 1.1mm 1.5mm; flex-shrink: 0;
    }}
    .grid1 .c-parts {{
      width: 56mm; flex-direction: row; align-content: flex-start; gap: 1.4mm; padding: 1.8mm;
    }}
    .pt {{
      background: #ffffff; border: 0.25mm solid #e5e8e3; border-radius: 1.4mm;
      padding: 0.45mm 1.1mm 0.45mm 0.55mm;
      display: inline-flex; align-items: center; gap: 0.8mm;
    }}
    .pt img {{ width: 8.6mm; height: 8.6mm; object-fit: contain; display: block; }}
    .pt.lg img {{ width: 15.5mm; height: 10.2mm; }}
    .pt-meta {{ display: flex; flex-direction: column; align-items: flex-start; gap: 0.35mm; line-height: 1; }}
    .pt-qty {{ font-size: 7.4pt; font-weight: 800; color: #161a17; }}
    .pt-size {{
      font-size: 5.4pt; font-weight: 800; color: #ffffff; background: #161a17;
      padding: 0.25mm 1.15mm; border-radius: 99px; white-space: nowrap;
    }}
    .grid4 .pt img {{ width: 6.6mm; height: 6.6mm; }}
    .grid4 .pt.lg img {{ width: 11.8mm; height: 7.8mm; }}
    .grid4 .pt-qty {{ font-size: 6.4pt; }}
    .grid4 .pt-size {{ font-size: 4.8pt; padding: 0.18mm 0.9mm; }}
    .grid1 .pt img {{ width: 10mm; height: 10mm; }}
    .grid1 .pt.lg img {{ width: 18.5mm; height: 11.5mm; }}
    .grid1 .pt-qty {{ font-size: 8pt; }}
    .grid1 .pt-size {{ font-size: 5.8pt; }}

    /* Inline Numbered Baugruppe Sub-Steps Strip */
    .c-substeps {{
      background: #f6faf7; border: 0.4mm solid #bfd3c6; border-radius: 2mm;
      padding: 1.3mm 1.8mm; display: flex; flex-direction: column; gap: 1mm;
      flex-shrink: 0; height: 58mm; overflow: hidden;
    }}
    .grid2 .c-substeps {{ height: 48mm; }}
    .c-ss-head {{
      display: flex; align-items: center; justify-content: space-between; gap: 2mm; flex-shrink: 0;
    }}
    .c-ss-lbl {{
      font-size: 6pt; font-weight: 800; letter-spacing: 0.05em; color: #2c6e49;
    }}
    .c-ss-qty {{
      font-size: 7.6pt; font-weight: 900; color: #ffffff; background: #c93326;
      padding: 0.25mm 2mm; border-radius: 99px; line-height: 1.1;
    }}
    .c-ss-grid {{
      flex: 1; min-height: 0; display: grid; gap: 1.6mm;
    }}
    .c-ss-grid.cols-1 {{ grid-template-columns: 1fr; }}
    .c-ss-grid.cols-2 {{ grid-template-columns: 1fr 1fr; }}
    .c-ss-grid.cols-3 {{ grid-template-columns: 1fr 1fr 1fr; }}
    .c-ss-grid.cols-4 {{ grid-template-columns: 1fr 1fr 1fr 1fr; }}
    .c-ss-card {{
      background: #ffffff; border: 0.25mm solid #d5e2da; border-radius: 1.5mm;
      padding: 1mm 1.4mm; display: flex; flex-direction: column; gap: 0.8mm;
      min-height: 0; min-width: 0; overflow: hidden;
    }}
    .c-ss-card.is-new-group {{ border-left: 0.7mm solid #2c6e49; }}
    .c-ss-top {{ display: flex; align-items: flex-start; gap: 1mm; flex-shrink: 0; flex-wrap: wrap; }}
    .c-ss-num {{
      width: 4.6mm; height: 4.6mm; border-radius: 50%; flex-shrink: 0;
      background: #2c6e49; color: #ffffff; font-size: 6.8pt; font-weight: 800;
      display: inline-flex; align-items: center; justify-content: center;
    }}
    .c-ss-tag {{
      font-size: 5.5pt; font-weight: 800; text-transform: uppercase; letter-spacing: 0.03em;
      background: #e8f3ec; color: #2c6e49; padding: 0.35mm 1.4mm; border-radius: 99px;
      white-space: nowrap; align-self: center;
    }}
    .c-ss-subqty {{
      font-size: 6.4pt; font-weight: 900; color: #ffffff; background: #c93326;
      padding: 0.2mm 1.4mm; border-radius: 99px; white-space: nowrap; align-self: center;
    }}
    .c-ss-parts {{ display: flex; flex-wrap: wrap; gap: 0.7mm; flex: 1; min-width: 0; }}
    .c-ss-parts .pt {{ padding: 0.3mm 0.8mm 0.3mm 0.4mm; gap: 0.5mm; border-radius: 1.1mm; }}
    .c-ss-parts .pt img {{ width: 6.4mm; height: 6.4mm; }}
    .c-ss-parts .pt.lg img {{ width: 11.5mm; height: 7.4mm; }}
    .c-ss-parts .pt-qty {{ font-size: 6.2pt; }}
    .c-ss-parts .pt-size {{ font-size: 4.6pt; padding: 0.15mm 0.8mm; }}
    .c-ss-img {{
      flex: 1; min-height: 0; display: flex; align-items: center; justify-content: center; overflow: hidden;
    }}
    .c-ss-img img {{ max-width: 100%; max-height: 100%; object-fit: contain; display: block; }}

    .c-img-wrap {{
      flex: 1; min-height: 0; min-width: 0; display: flex; align-items: center; justify-content: center;
      background: #ffffff; overflow: hidden;
    }}
    .c-img-wrap img {{
      width: 100%; height: 100%; object-fit: contain; display: block;
    }}

    /* Isolated "New Part" Mini Inset Window alongside main attachment render */
    .c-stage-inset {{
      flex: 1; min-height: 0; min-width: 0; display: flex; gap: 2mm; align-items: stretch;
    }}
    .c-inset {{
      width: 34mm; flex-shrink: 0; align-self: flex-start;
      background: #fafbf9; border: 0.4mm solid #c5d6cc; border-radius: 2mm;
      padding: 1.2mm; display: flex; flex-direction: column; align-items: center; gap: 0.8mm;
    }}
    .grid1 .c-inset {{ width: 52mm; padding: 1.8mm; }}
    .c-inset span {{
      font-size: 5.8pt; font-weight: 800; text-transform: uppercase; letter-spacing: 0.04em;
      color: #2c6e49; white-space: nowrap;
    }}
    .grid1 .c-inset span {{ font-size: 6.8pt; }}
    .c-inset img {{
      width: 100%; max-height: 30mm; object-fit: contain; background: #ffffff;
      border-radius: 1.2mm; padding: 0.8mm; display: block;
    }}
    .grid1 .c-inset img {{ max-height: 46mm; }}

    /* Side-by-Side Dual / Detail / Triple Views */
    .c-dual {{
      flex: 1; min-height: 0; min-width: 0;
      display: grid; grid-template-columns: 1fr 1fr; gap: 2mm; align-items: stretch;
    }}
    .c-dual.cols-3 {{
      grid-template-columns: 1fr 1fr 1fr;
    }}
    .c-dual-pane {{
      min-height: 0; min-width: 0; border: 0.25mm solid #ecefe9; border-radius: 1.8mm;
      padding: 1.1mm; display: flex; flex-direction: column; align-items: center; gap: 0.7mm;
      background: #ffffff; overflow: hidden;
    }}
    .c-dual-pane.is-detail {{
      border: 0.45mm solid #e6b8b3; background: #fffdfc;
    }}
    .c-dual-pane span {{
      font-size: 6pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em;
      color: #6c7670; flex-shrink: 0;
    }}
    .c-dual-pane.is-detail span {{ color: #c93326; font-weight: 800; }}
    .c-dual-pane img {{
      flex: 1; min-height: 0; width: 100%; height: 100%; object-fit: contain; display: block;
    }}

    .c-note {{
      margin-top: 1.2mm; font-size: 7pt; line-height: 1.3; color: #434d47;
      background: #f5f7f5; border-left: 0.85mm solid #2c6e49;
      padding: 1mm 2mm; border-radius: 0 1.2mm 1.2mm 0; flex-shrink: 0;
    }}

    /* Visual Parts Glossary at End of Manual */
    .gl-grid {{
      flex: 1; min-height: 0; padding: 3mm 3.8mm;
      display: grid; grid-template-columns: repeat(3, 1fr);
      grid-template-rows: repeat(9, 1fr); gap: 1.8mm 2.6mm;
      background: #ffffff;
    }}
    .gl-item {{
      border: 0.25mm solid #e5e8e3; border-radius: 1.8mm;
      padding: 0.9mm 1.6mm; display: grid; grid-template-columns: 13.5mm 1fr;
      gap: 1.8mm; align-items: center; overflow: hidden; background: #ffffff;
    }}
    .gl-item img {{ width: 13mm; height: 13mm; object-fit: contain; display: block; }}
    .gl-info {{ min-width: 0; }}
    .gl-row1 {{ display: flex; justify-content: space-between; align-items: baseline; gap: 1.5mm; }}
    .gl-row1 strong {{ font-size: 8pt; font-weight: 800; color: #161a17; }}
    .gl-row1 code {{ font-size: 6.2pt; color: #6c7670; background: #f2f4f1; padding: 0.2mm 1mm; border-radius: 1mm; }}
    .gl-name {{
      font-size: 6.7pt; font-weight: 600; color: #161a17; line-height: 1.2;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin: 0.5mm 0;
    }}
    .gl-col {{ font-size: 6.3pt; color: #6c7670; display: flex; align-items: center; gap: 1.2mm; }}
    .sw {{
      width: 2.6mm; height: 2.6mm; border-radius: 0.8mm;
      border: 0.25mm solid rgba(0,0,0,0.28); display: inline-block; flex-shrink: 0;
    }}
  </style>
</head>
<body>
{chr(10).join(pages)}
</body>
</html>
"""


def _build_hub_html(entries: list[dict], *, lang: str) -> str:
    is_de = lang == "de"
    idx_file = "index_de.html" if is_de else "index.html"
    ins_file = "instructions_de.html" if is_de else "instructions.html"

    def m_field(m: dict, key: str) -> str:
        if is_de and m.get(f"{key}_de"):
            return str(m[f"{key}_de"])
        return str(m[key])

    if len(entries) <= 2:
        items = []
        for m in entries:
            slug = m["slug"]
            mtitle = m_field(m, "title")
            msum = m_field(m, "summary")
            mscale = m_field(m, "scale_badge")
            mpdf = m.get("pdf_filename_de", m["pdf_filename"]) if is_de else m["pdf_filename"]
            meta_txt = (
                f"{fmt_num(m['total_pieces'], lang)} Teile · {m['total_books']} Hefte · {m['total_steps']} Schritte"
                if is_de
                else f"{fmt_num(m['total_pieces'], lang)} pieces · {m['total_books']} books · {m['total_steps']} steps"
            )
            btn_exp = "Modell ansehen →" if is_de else "Explore Model →"
            btn_3d = "3D-Ansicht" if is_de else "3D Viewer"
            btn_ins = "Bauanleitung" if is_de else "Instructions"
            btn_pdf = "PDF (DE)" if is_de else "PDF (EN)"
            items.append(
                f"""\
  <article class="hub-feature">
    <a class="hub-feature-media" href="{esc(slug)}/{idx_file}">
      <img src="{esc(slug)}/{esc(m['hero_img'])}" alt="{esc(mtitle)}">
    </a>
    <div class="hub-feature-body">
      <div class="meta-row">
        <span class="meta-tag accent">{esc(mscale)}</span>
        <span class="meta-tag">{meta_txt}</span>
      </div>
      <h2><a href="{esc(slug)}/{idx_file}">{esc(mtitle)}</a></h2>
      <p>{esc(msum)}</p>
      <div class="btn-row" style="margin-top:0.4rem;">
        <a class="btn btn-primary" href="{esc(slug)}/{idx_file}">{btn_exp}</a>
        <a class="btn btn-secondary" href="viewer/index.html?model={esc(slug)}">{btn_3d}</a>
        <a class="btn btn-outline" href="{esc(slug)}/{ins_file}">{btn_ins}</a>
        <a class="btn btn-outline" href="{esc(slug)}/{esc(mpdf)}" download>{btn_pdf}</a>
      </div>
    </div>
  </article>"""
            )
        models_section = "\n".join(items)
    else:
        cards = []
        for m in entries:
            slug = m["slug"]
            mtitle = m_field(m, "title")
            msum = m_field(m, "summary")
            mscale = m_field(m, "scale_badge")
            mpdf = m.get("pdf_filename_de", m["pdf_filename"]) if is_de else m["pdf_filename"]
            meta_txt = (
                f"{fmt_num(m['total_pieces'], lang)} Teile · {m['total_steps']} Schritte"
                if is_de
                else f"{fmt_num(m['total_pieces'], lang)} pcs · {m['total_steps']} steps"
            )
            cards.append(
                f"""\
    <article class="card">
      <a href="{esc(slug)}/{idx_file}">
        <img src="{esc(slug)}/{esc(m['hero_img'])}" alt="{esc(mtitle)}">
      </a>
      <div class="card-body">
        <div class="meta-row">
          <span class="meta-tag accent">{esc(mscale)}</span>
          <span class="meta-tag">{meta_txt}</span>
        </div>
        <h3><a href="{esc(slug)}/{idx_file}">{esc(mtitle)}</a></h3>
        <p>{esc(msum)}</p>
        <div class="btn-row" style="margin-top:auto;padding-top:0.75rem;">
          <a class="btn btn-primary" href="{esc(slug)}/{idx_file}" style="padding:0.44rem 0.9rem;font-size:0.84rem;">{'Ansehen →' if is_de else 'Explore →'}</a>
          <a class="btn btn-secondary" href="viewer/index.html?model={esc(slug)}" style="padding:0.44rem 0.85rem;font-size:0.84rem;">{'3D-Ansicht' if is_de else '3D Viewer'}</a>
          <a class="btn btn-outline" href="{esc(slug)}/{ins_file}" style="padding:0.44rem 0.85rem;font-size:0.84rem;">{'Anleitung' if is_de else 'Steps'}</a>
          <a class="btn btn-outline" href="{esc(slug)}/{esc(mpdf)}" download style="padding:0.44rem 0.85rem;font-size:0.84rem;">PDF</a>
        </div>
      </div>
    </article>"""
            )
        models_section = f'  <div class="grid-2">\n{chr(10).join(cards)}\n  </div>'

    if is_de:
        count_label = f"{len(entries)} {'Modell' if len(entries) == 1 else 'Modelle'}"
        page_title = "Funktionale LEGO-Maschinen — LDraw &amp; Blender MOC-Sammlung"
        meta_desc = "Mechanische LEGO-MOCs in Python und LDraw konstruiert, kinematisch geprüft, mit interaktiver 3D-Ansicht, deutschen &amp; englischen Bauanleitungen, A4-PDFs und geprüften Stücklisten."
        brand_lbl = "Funktionale LEGO-Maschinen"
        nav_models = f"Modelle ({len(entries)})"
        nav_3d = "3D-Ansicht"
        intro_p = (
            "Mechanische MOCs programmatisch in Python und LDraw konstruiert, über jeden Freiheitsgrad "
            "kinematisch und kollisionsfrei geprüft und veröffentlicht mit interaktiver 3D-Ansicht, "
            "bebilderten Bauanleitungen und bestellfertigen Stücklisten."
        )
        sp1, sp2, sp3 = "3D-kollisionsfrei geprüft", "Rebrickable- &amp; BrickLink-fertig", "Interaktive 3D-Ansicht &amp; A4-PDFs"
        coll_h2 = "Sammlung"
        up_strong = "Weitere Funktionsmodelle in Arbeit."
        up_text = "Aufgebaut auf der gemeinsamen <code>lib/</code> LDraw- &amp; Blender-Pipeline — klassische Traktoren, Kräne und Baumaschinen erscheinen hier automatisch."
        up_tag = "Offene Pipeline"
        foot_l = "Funktionale LEGO-Maschinen · LDraw &amp; Blender Pipeline"
        foot_r = "Interaktive 3D-Ansicht"
    else:
        count_label = f"{len(entries)} {'model' if len(entries) == 1 else 'models'}"
        page_title = "Functional LEGO Machines — LDraw &amp; Blender MOC Collection"
        meta_desc = "Custom mechanical LEGO MOCs engineered in Python and LDraw, simulated in Blender, with interactive 3D viewer, illustrated instructions, A4 PDFs, and verified ordering BOMs."
        brand_lbl = "Functional LEGO Machines"
        nav_models = f"Models ({len(entries)})"
        nav_3d = "3D Viewer"
        intro_p = (
            "Mechanical MOCs engineered programmatically in Python and LDraw, kinematically verified across every "
            "degree of freedom, and published with interactive 3D inspection, illustrated manuals, and ready-to-order BOMs."
        )
        sp1, sp2, sp3 = "Zero-clash 3D verified", "Rebrickable &amp; BrickLink ready", "Interactive 3D viewer &amp; A4 PDFs"
        coll_h2 = "Collection"
        up_strong = "More mechanical builds in progress."
        up_text = "Built on the shared <code>lib/</code> LDraw + Blender pipeline — classic tractors, cranes, and construction machinery publish here automatically."
        up_tag = "Open Pipeline"
        foot_l = "Functional LEGO Machines · LDraw &amp; Blender Pipeline"
        foot_r = "Interactive 3D Viewer"

    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{meta_desc}">
  <title>{page_title}</title>
{FONTS_HEAD}
  <link rel="stylesheet" href="style.css">
</head>
<body>
<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="{idx_file}">
      {BRAND_MARK_SVG}
      <span>{brand_lbl}</span>
    </a>
    <nav class="nav-links">
      <a href="{idx_file}" class="active">{nav_models}</a>
      <a href="viewer/index.html" class="cta-pdf">{nav_3d}</a>
      {_lang_switch_html("index.html", "index_de.html", lang)}
    </nav>
  </div>
</header>
<main class="container">
  <section class="hub-intro">
    <p class="eyebrow">LDraw · Blender · WebGPU</p>
    <h1>{brand_lbl}</h1>
    <p>{intro_p}</p>
    <div class="spec-strip">
      <span><i class="spec-dot"></i>{sp1}</span>
      <span><i class="spec-dot"></i>{sp2}</span>
      <span><i class="spec-dot"></i>{sp3}</span>
    </div>
  </section>

  <div class="section-head">
    <h2 class="section-title" style="margin:0;">{coll_h2}</h2>
    <span style="font-family:var(--font-mono);font-size:0.8rem;color:var(--muted);">{count_label}</span>
  </div>

{models_section}

  <aside class="upcoming-note">
    <div>
      <strong>{up_strong}</strong>
      <span>{up_text}</span>
    </div>
    <span class="meta-tag">{up_tag}</span>
  </aside>
</main>
<footer>
  <span>{foot_l}</span>
  <span><a href="viewer/index.html">{foot_r}</a></span>
</footer>
</body>
</html>
"""


def rebuild_hub_index(docs_root: Path) -> None:
    """Auto-discover every `docs/<slug>/model_meta.json` and build both EN & DE root Hubs."""
    entries = []
    for meta_path in sorted(docs_root.glob("*/model_meta.json")):
        entries.append(json.loads(meta_path.read_text(encoding="utf-8")))

    (docs_root / ".nojekyll").write_text("", encoding="utf-8")
    (docs_root / "style.css").write_text(SHARED_CSS, encoding="utf-8")
    (docs_root / "index.html").write_text(_build_hub_html(entries, lang="en"), encoding="utf-8")
    (docs_root / "index_de.html").write_text(_build_hub_html(entries, lang="de"), encoding="utf-8")


def _compile_pdf(print_html: Path, pdf_out: Path, *, max_mb: float = 85.0) -> None:
    def _run_chrome(src_html: Path, dst_pdf: Path) -> float:
        cmd = [
            "google-chrome",
            "--headless",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={dst_pdf.resolve()}",
            src_html.resolve().as_uri(),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return dst_pdf.stat().st_size / (1024 * 1024)

    print(f"Generating print-ready PDF via headless Google Chrome -> {pdf_out} ...")
    html_text = print_html.read_text(encoding="utf-8")
    model_docs = print_html.parent
    png_refs = sorted(set(re.findall(r'src="(img/(?:steps|hero)/[^"]+\.png)"', html_text)))
    est_png_mb = sum((model_docs / r).stat().st_size for r in png_refs if (model_docs / r).exists()) / (1024 * 1024)

    if est_png_mb <= max_mb * 0.96:
        mb = _run_chrome(print_html, pdf_out)
        if mb <= max_mb:
            print(f"Generated PDF manual: {pdf_out} ({mb:.2f} MB, lossless PNG)")
            return
        print(
            f"  Lossless PDF is {mb:.2f} MB (> {max_mb:.0f} MB GitHub limit); "
            "re-encoding step/hero streams at full resolution with 4:4:4 print-grade JPEG..."
        )
    else:
        print(
            f"  Step/hero PNGs total {est_png_mb:.1f} MB (> {max_mb:.0f} MB GitHub limit); "
            "encoding step/hero streams at full resolution with 4:4:4 print-grade JPEG..."
        )

    # Full pixel resolution (zero downscaling) using 4:4:4 chroma print-grade JPEG (/DCTDecode verbatim passthrough).
    from PIL import Image

    for quality in (92, 90, 88):
        with tempfile.TemporaryDirectory(prefix="lego_pdf_hires_") as td_str:
            td = Path(td_str)
            (td / "img" / "steps").mkdir(parents=True, exist_ok=True)
            (td / "img" / "hero").mkdir(parents=True, exist_ok=True)
            parts_src = model_docs / "img" / "parts"
            if parts_src.exists():
                (td / "img" / "parts").symlink_to(parts_src.resolve())

            def _convert_one(rel_png: str) -> None:
                src = model_docs / rel_png
                dst = td / (rel_png[:-4] + ".jpg")
                if src.exists():
                    with Image.open(src) as im:
                        im.convert("RGB").save(dst, format="JPEG", quality=quality, subsampling=0, optimize=True)

            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(_convert_one, png_refs))

            patched_html = re.sub(
                r'src="(img/(?:steps|hero)/[^"]+)\.png"',
                r'src="\1.jpg"',
                html_text,
            )
            tmp_html = td / print_html.name
            tmp_html.write_text(patched_html, encoding="utf-8")
            mb = _run_chrome(tmp_html, pdf_out)
            if mb <= max_mb:
                print(f"Generated PDF manual: {pdf_out} ({mb:.2f} MB, full-res 4:4:4 JPEG Q{quality})")
                return

    print(f"Generated PDF manual: {pdf_out} ({mb:.2f} MB, full-res 4:4:4 JPEG Q88)")


def build_model_site(
    cfg: ModelSiteConfig,
    *,
    docs_root: Path,
    renders_dir: Path,
    hero_globs: tuple[str, ...],
    youtube_id: str = "",
    skip_pdf: bool = False,
) -> Path:
    """Build pure-EN & pure-DE `<docs_root>/<cfg.slug>/` static sites + PDFs, and refresh root hubs."""
    model_docs = docs_root / cfg.slug
    inst = json.loads((model_docs / "data" / "instructions.json").read_text(encoding="utf-8"))
    bom = json.loads((model_docs / "data" / "collection_bom.json").read_text(encoding="utf-8"))

    # Enrich BOM lots with local official part photo paths, German color names & German part descriptions
    parts_img_dir = model_docs / "img" / "parts"
    for lot in bom.get("lots", []):
        rel_img = f"img/parts/{lot['part']}_{lot['rb_color']}.png"
        if (parts_img_dir / f"{lot['part']}_{lot['rb_color']}.png").exists():
            lot["img"] = rel_img
        lot["color_de"] = COLOR_DE.get(lot["color"], lot["color"])
        lot["name_de"] = part_name_de(lot["part"], lot["name"])

    hero_dir = model_docs / "img" / "hero"
    hero_dir.mkdir(parents=True, exist_ok=True)
    if renders_dir.exists():
        for pattern in hero_globs:
            for p in renders_dir.glob(pattern):
                dest = hero_dir / p.name
                # Only overwrite if destination doesn't exist or source is newer
                if not dest.exists() or p.stat().st_mtime > dest.stat().st_mtime:
                    shutil.copy2(p, dest)

    # Pure English pages
    (model_docs / "index.html").write_text(
        _build_index_html(cfg, inst, bom, lang="en", youtube_id=youtube_id), encoding="utf-8"
    )
    (model_docs / "instructions.html").write_text(
        _build_instructions_html(cfg, inst, bom, lang="en"), encoding="utf-8"
    )
    (model_docs / "parts.html").write_text(
        _build_parts_html(cfg, inst, bom, lang="en"), encoding="utf-8"
    )
    print_html_en = model_docs / "print_manual.html"
    print_html_en.write_text(
        _build_print_manual_html(cfg, inst, bom, lang="en"), encoding="utf-8"
    )

    # Pure German pages
    (model_docs / "index_de.html").write_text(
        _build_index_html(cfg, inst, bom, lang="de", youtube_id=youtube_id), encoding="utf-8"
    )
    (model_docs / "instructions_de.html").write_text(
        _build_instructions_html(cfg, inst, bom, lang="de"), encoding="utf-8"
    )
    (model_docs / "parts_de.html").write_text(
        _build_parts_html(cfg, inst, bom, lang="de"), encoding="utf-8"
    )
    print_html_de = model_docs / "print_manual_de.html"
    print_html_de.write_text(
        _build_print_manual_html(cfg, inst, bom, lang="de"), encoding="utf-8"
    )

    meta = {
        "slug": cfg.slug,
        "title": cfg.hero_heading,
        "title_de": _cfg_field(cfg, "hero_heading", "de"),
        "summary": cfg.hub_summary,
        "summary_de": _cfg_field(cfg, "hub_summary", "de"),
        "scale_badge": cfg.scale_badge,
        "scale_badge_de": _cfg_field(cfg, "scale_badge", "de"),
        "hero_img": cfg.hero_img,
        "pdf_filename": _pdf_name(cfg, "en"),
        "pdf_filename_de": _pdf_name(cfg, "de"),
        "total_pieces": bom["total_pieces"],
        "unique_lots": bom["unique_lots"],
        "total_books": inst["total_books"],
        "total_steps": inst["total_steps"],
    }
    (model_docs / "model_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    rebuild_hub_index(docs_root)

    if not skip_pdf:
        _compile_pdf(print_html_en, model_docs / _pdf_name(cfg, "en"))
        _compile_pdf(print_html_de, model_docs / _pdf_name(cfg, "de"))

    print(
        f"Generated EN + DE GitHub Pages site: {model_docs}/ and updated hubs "
        f"{docs_root / 'index.html'} & {docs_root / 'index_de.html'}"
    )
    return model_docs
