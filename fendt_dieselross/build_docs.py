#!/usr/bin/env python3
"""Build the GitHub Pages static site (docs/fendt_dieselross/), WebGPU 3D viewer assets &
kinematic rig descriptors, A4-landscape PDF manual, and refresh the root Collection Hub (docs/index.html).

Usage:
    python3 fendt_dieselross/build_docs.py
    python3 fendt_dieselross/build_docs.py --youtube-id <YOUTUBE_ID> --skip-pdf
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent
ROOT = MODEL_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.docs_site_builder import ModelSiteConfig, build_model_site
from lib.webgpu_exporter import WebGPUModelEntry, export_webgpu_collection

FENDT_SITE = ModelSiteConfig(
    slug="fendt_dieselross",
    brand_badge="FENDT F24",
    brand_title="Dieselross LEGO Collection",
    page_title="Fendt Dieselross F24 — LEGO Technic Collection & Building Instructions",
    hero_heading="Classic 1950s Fendt Dieselross F24 + Four Rear Implements",
    hero_description_html=(
        "Designed programmatically in LDraw and kinematically validated in Blender 5.3. "
        "Features exposed left-side drag-link steering (<em>Lenkstange</em>), a working 2-cylinder piston engine, "
        "spinning rear PTO, self-locking worm-gear 3-point hitch, folding 14-stud <em>Mähbalken</em>, "
        "and four quick-attach 1950s farm utilities."
    ),
    scale_badge="~1:11 Scale Functional MOC",
    checks_badge="15/15 Physical Checks Passed",
    hero_img="img/hero/fendt_v2_ref_front_left.png",
    video_preview_img="img/hero/fendt_v2_action_hood_hitch.png",
    video_title="Blender 5.3 Functional Mechanism Showcase",
    video_subtitle_html=(
        "9-second 360° HD studio turntable demonstrating lock-to-lock drag-link steering, rolling drivetrain "
        "&amp; PTO, folding <em>Mähbalken</em>, hinged stepped bonnet, and worm-gear 3-point hitch."
    ),
    collection_heading="Complete 5-Book Collection",
    collection_subtitle_html=(
        "Every implement couples physically onto the tractor's rear 3-point hitch or <em>Ackerschiene</em> "
        "drawbar with zero overlaps."
    ),
    bom_stem="fendt_complete_collection",
    pdf_filename="fendt_dieselross_instructions.pdf",
    pdf_cover_badge="OFFICIAL MOC BUILD MANUAL · SCALE ~1:11",
    pdf_cover_title="Fendt Dieselross F24",
    pdf_cover_subtitle_html="+ Side <em>Mähbalken</em> &amp; Four Classic 1950s Rear Implements",
    parts_footer_html=(
        "Note: Option B front rim <code>86652</code> in Red (Element ID <code>6613799</code>, Qty 2) is a "
        "new-for-2026 LEGO element, and 3L friction pin <code>6558</code> in Black is widely stocked on BrickLink "
        "(or interchangeable with Blue <code>42924</code>); all other lots are widely stocked current LEGO parts."
    ),
    site_footer_text="Fendt Dieselross F24 LEGO MOC · Programmatic LDraw + Blender 5.3 Pipeline · Ready for GitHub Pages",
    build_docs_cmd="python3 fendt_dieselross/build_docs.py",
    model_filter_labels=(
        ("tractor", "Tractor"),
        ("kreiselheuer", "Kreiselheuer"),
        ("kartoffelroder", "Kartoffelroder"),
        ("drehpflug", "Volldrehpflug"),
        ("kipper", "Einachs-Kipper"),
    ),
    gallery_items=(
        ("img/hero/fendt_v2_ref_front_left.png", "Fendt Dieselross F24 — Reference Front-Left 3/4 (Option B Slim Front Wheels)"),
        ("img/hero/fendt_v2_front_right_mower.png", "14-Stud Bright-Red Mähbalken in Grass-Cutting Position"),
        ("img/hero/fendt_v2_action_hood_hitch.png", "Fendt Dieselross F24 Coupled with the Einachs-Kipper Tipping Trailer"),
        ("img/hero/fendt_v2_rear_open.png", "Airy Open Rear End — Hinged Fenders, Tubular Handrails, PTO & Worm-Gear Hitch"),
        ("img/hero/impl_kreiselheuer_lifted.png", "Kreiselheuer — Lifted Parallel on 3-Point Hitch"),
        ("img/hero/impl_kartoffelroder_lifted.png", "Kartoffelroder (Schleuderradroder) — 6-Spoked Spinner & Fangkorb"),
        ("img/hero/impl_drehpflug_flip.png", "Zweischar-Volldrehpflug — Mid-Air 180° Reversible Turnover Action"),
        ("img/hero/impl_kipper_tipping.png", "Einachs-Kipper — 40° Hydraulic Tipping Action with Telescoping Ram & Swinging Tailgate"),
    ),
    hub_summary=(
        "Open-frame 1950s Fendt Dieselross F24 with exposed towball drag-link steering, 2-cylinder piston engine, "
        "spinning rear PTO, worm-gear 3-point hitch, clutched & folding 14-stud Mähbalken, and four classic interchangeable "
        "rear farm implements (Kreiselheuer, Kartoffelroder, Volldrehpflug, Einachs-Kipper)."
    ),
    # Pure German localized configuration
    brand_title_de="Dieselross LEGO-Kollektion",
    page_title_de="Fendt Dieselross F24 — LEGO Technic Kollektion & Bauanleitung",
    hero_heading_de="Klassischer 1950er Fendt Dieselross F24 + Vier Anbaugeräte",
    hero_description_html_de=(
        "Programmatisch in LDraw konstruiert und kinematisch über jeden Freiheitsgrad geprüft. "
        "Mit freiliegender Lenkstange, laufendem 2-Zylinder-Kolbenmotor, angetriebener Heckzapfwelle, "
        "selbsthemmendem Schneckengetriebe-Dreipunkt-Kraftheber, kuppel- und klappbarem Mähbalken "
        "sowie vier klassischen 1950er-Anbaugeräten."
    ),
    scale_badge_de="Maßstab ~1:11 Funktionsmodell",
    checks_badge_de="15/15 Physik-Prüfungen bestanden",
    video_title_de="Funktions- & Kinematik-Vorschau",
    video_subtitle_html_de=(
        "360°-Studioansicht mit Lenkeinschlag über die Lenkstange, laufendem Antriebsstrang &amp; Zapfwelle, "
        "klappbarem Mähbalken, aufklappbarer Stufenhaube und Dreipunkt-Kraftheber."
    ),
    collection_heading_de="Komplette 5-Hefte-Kollektion",
    collection_subtitle_html_de=(
        "Jedes Anbaugerät koppelt mechanisch exakt an den Dreipunkt-Kraftheber oder die Ackerschiene des Traktors — "
        "vollständig kollisionsfrei."
    ),
    pdf_filename_de="fendt_dieselross_bauanleitung_de.pdf",
    pdf_cover_badge_de="OFFIZIELLE MOC-BAUANLEITUNG · MASSSTAB ~1:11",
    pdf_cover_title_de="Fendt Dieselross F24",
    pdf_cover_subtitle_html_de="+ Seiten-Mähbalken &amp; vier klassische 1950er-Anbaugeräte",
    parts_footer_html_de=(
        "Hinweis: Die schmale Vorderradfelge <code>86652</code> in Rot (Element-ID <code>6613799</code>, 2×) ist ein "
        "neues 2026er LEGO-Element, und der schwarze 3L-Pin <code>6558</code> ist auf BrickLink weit verbreitet "
        "(oder durch den blauen <code>42924</code> ersetzbar); alle übrigen Positionen sind aktuelle Standardteile."
    ),
    site_footer_text_de="Fendt Dieselross F24 LEGO MOC · Programmatische LDraw- & Blender-Pipeline",
    model_filter_labels_de=(
        ("tractor", "Traktor"),
        ("kreiselheuer", "Kreiselheuer"),
        ("kartoffelroder", "Kartoffelroder"),
        ("drehpflug", "Volldrehpflug"),
        ("kipper", "Einachs-Kipper"),
    ),
    gallery_items_de=(
        ("img/hero/fendt_v2_ref_front_left.png", "Fendt Dieselross F24 — Vorderansicht links (3/4)"),
        ("img/hero/fendt_v2_front_right_mower.png", "Roter Seiten-Mähbalken in Arbeitsstellung"),
        ("img/hero/fendt_v2_action_hood_hitch.png", "Fendt Dieselross F24 im Gespann mit angekoppeltem Einachs-Kipper"),
        ("img/hero/fendt_v2_rear_open.png", "Offenes Heck — Kotflügel, Haltebügel, Zapfwelle & Dreipunkt-Kraftheber"),
        ("img/hero/impl_kreiselheuer_lifted.png", "Kreiselheuer — am Dreipunkt-Kraftheber mit Gelenkwelle gekoppelt"),
        ("img/hero/impl_kartoffelroder_lifted.png", "Kartoffelroder (Schleuderradroder) — 6-armiges Schleuderrad & Fangkorb"),
        ("img/hero/impl_drehpflug_flip.png", "Zweischar-Volldrehpflug — 180°-Wendemechanik am Dreipunkt-Kraftheber"),
        ("img/hero/impl_kipper_tipping.png", "Einachs-Kipper — Holzkippbrücke mit Hydraulikzylinder & schwenkbarer Heckklappe"),
    ),
    hub_summary_de=(
        "Klassischer 1950er Fendt Dieselross F24 in offener Rahmenbauweise mit freiliegender Lenkstange, "
        "2-Zylinder-Kolbenmotor, Heckzapfwelle, Schneckengetriebe-Dreipunkt-Kraftheber, kuppel- und klappbarem Mähbalken "
        "sowie vier austauschbaren Anbaugeräten (Kreiselheuer, Kartoffelroder, Volldrehpflug, Einachs-Kipper)."
    ),
)


def _tractor_base_rig(default_mower: float = 0.0) -> dict:
    """Declarative WebGPU kinematic rig matching fendt_dieselross/rig_tractor.py with exact closed-loop DOF linkages."""
    default_clutch = 1 if default_mower <= 10.0 else 0
    mower_engaged_gate = [
        {"slider": "mower_clutch", "min": 0.5},
        {"slider": "mower_fold_deg", "max": 10.0},
    ]
    return {
        "reparent": [{"child": "mower_knife_blade", "parent": "mower_bar_hinged"}],
        "sliders": [
            {"id": "steer_deg", "label": "Front Steering & Drag-Link", "min": -26, "max": 26, "default": 0, "unit": "°"},
            {"id": "drive_deg", "label": "Drive / PTO / Engine / Knife", "min": 0, "max": 720, "default": 0, "unit": "°"},
            {"id": "mower_clutch", "label": "Mähbalken PTO Clutch (0=OFF, 1=ON)", "min": 0, "max": 1, "step": 1, "default": default_clutch, "unit": ""},
            {"id": "mower_fold_deg", "label": "Mähbalken Fold (auto-OFF >10°)", "min": 0, "max": 65, "default": default_mower, "unit": "°"},
            {"id": "hitch_deg", "label": "3-Point Rear Hitch Lift", "min": -12, "max": 32, "default": 0, "unit": "°"},
            {"id": "hood_open_deg", "label": "Stepped Bonnet Open", "min": 0, "max": 42, "default": 0, "unit": "°"},
        ],
        "bindings": [
            {"submodel": "rear_wheel_left", "terms": [{"slider": "drive_deg", "axis": "rx", "op": "scale", "k": -1}]},
            {"submodel": "rear_wheel_right", "terms": [{"slider": "drive_deg", "axis": "rx", "op": "scale", "k": -1}]},
            {"submodel": "rear_diff", "terms": [{"slider": "drive_deg", "axis": "rx", "op": "scale", "k": -1}]},
            {"submodel": "driveshaft_pto", "terms": [{"slider": "drive_deg", "axis": "rz", "op": "scale", "k": 1.4}]},
            {"submodel": "driveshaft_engine", "terms": [{"slider": "drive_deg", "axis": "rz", "op": "scale", "k": 1.4}]},
            {"submodel": "engine_crank", "terms": [{"slider": "drive_deg", "axis": "rz", "op": "scale", "k": -1.4}]},
            # Exact closed-loop 2-cylinder crankshaft -> conrod -> piston kinematics (0.00 LDU error at all drive_deg!):
            {
                "submodel": "engine_conrod_1",
                "space": "parent",
                "terms": [
                    {"slider": "drive_deg", "axis": "tx", "op": "cos", "freq": -1.4, "phase": 90, "amp": -10},
                    {"slider": "drive_deg", "axis": "ty", "op": "sin", "freq": -1.4, "phase": 90, "amp": -10, "offset": 10},
                    {"slider": "drive_deg", "axis": "rz", "op": "conrod_deg", "freq": -1.4, "phase": 90, "r": 10, "L": 40},
                ],
            },
            {
                "submodel": "engine_piston_1",
                "space": "parent",
                "terms": [{"slider": "drive_deg", "axis": "ty", "op": "piston_dy", "freq": -1.4, "phase": 90, "r": 10, "L": 40}],
            },
            {
                "submodel": "engine_conrod_2",
                "space": "parent",
                "terms": [
                    {"slider": "drive_deg", "axis": "tx", "op": "cos", "freq": -1.4, "phase": -90, "amp": -10},
                    {"slider": "drive_deg", "axis": "ty", "op": "sin", "freq": -1.4, "phase": -90, "amp": -10, "offset": -10},
                    {"slider": "drive_deg", "axis": "rz", "op": "conrod_deg", "freq": -1.4, "phase": -90, "r": 10, "L": 40},
                ],
            },
            {
                "submodel": "engine_piston_2",
                "space": "parent",
                "terms": [{"slider": "drive_deg", "axis": "ty", "op": "piston_dy", "freq": -1.4, "phase": -90, "r": 10, "L": 40}],
            },
            {"submodel": "front_knuckle_left", "terms": [{"slider": "steer_deg", "axis": "ry", "op": "scale", "k": 1}]},
            {"submodel": "front_knuckle_right", "terms": [{"slider": "steer_deg", "axis": "ry", "op": "scale", "k": 1}]},
            {
                "submodel": "steering_tierod",
                "space": "parent",
                "terms": [
                    {"slider": "steer_deg", "axis": "tx", "op": "sin", "amp": 40},
                    {"slider": "steer_deg", "axis": "tz", "op": "one_minus_cos", "amp": -40},
                ],
            },
            {"submodel": "steering_pitman", "terms": [{"slider": "steer_deg", "axis": "rx", "op": "scale", "k": -1}]},
            {
                "submodel": "steering_draglink",
                "space": "parent",
                "terms": [
                    {"slider": "steer_deg", "axis": "tz", "op": "sin", "amp": -40},
                    {"slider": "steer_deg", "axis": "ty", "op": "one_minus_cos", "amp": -40},
                    {"slider": "steer_deg", "axis": "rx", "op": "one_minus_cos", "amp": 8.8147},
                    {"slider": "steer_deg", "axis": "ry", "op": "one_minus_cos", "amp": 8.8147, "offset": 0.2204},
                ],
            },
            {"submodel": "steering_box_input", "terms": [{"slider": "steer_deg", "axis": "ry", "op": "scale", "k": 4}]},
            {"submodel": "steering_uj_spider", "terms": [{"slider": "steer_deg", "axis": "ry", "op": "scale", "k": 4}]},
            {"submodel": "steering_column", "terms": [{"slider": "steer_deg", "axis": "ry", "op": "scale", "k": 4}]},
            # Mähbalken driving-ring clutch & unified closed-loop crank-slider-fold kinematics (0.00 LDU Pitman lock across 0..65°!):
            {"submodel": "mower_clutch_gear", "terms": [{"slider": "drive_deg", "axis": "rz", "op": "scale", "k": -1.4}]},
            {
                "submodel": "mower_clutch_ring",
                "space": "parent",
                "terms": [{"op": "const", "axis": "tz", "amp": 10, "gate": mower_engaged_gate, "invertGate": True}],
            },
            {
                "submodel": "mower_clutch_lever",
                "terms": [{"op": "const", "axis": "ry", "amp": 14, "gate": mower_engaged_gate, "invertGate": True}],
            },
            {
                "submodel": "mower_eccentric",
                "terms": [{"axis": "rz", "op": "mower_crank_deg"}],
            },
            {
                "submodel": "mower_pitman_rod",
                "space": "parent",
                "terms": [
                    {"axis": "tx", "op": "mower_pitman_tx"},
                    {"axis": "ty", "op": "mower_pitman_ty"},
                    {"axis": "rz", "op": "mower_pitman_deg"},
                ],
            },
            {"submodel": "mower_bar_hinged", "terms": [{"slider": "mower_fold_deg", "axis": "rz", "op": "scale", "k": -1}]},
            {
                "submodel": "mower_knife_blade",
                "space": "parent",
                "terms": [{"axis": "tx", "op": "mower_knife_dx"}],
            },
            {"submodel": "hitch_worm_lever", "terms": [{"slider": "hitch_deg", "axis": "rz", "op": "scale", "k": 24}]},
            {"submodel": "hitch_rockshaft", "terms": [{"slider": "hitch_deg", "axis": "rx", "op": "scale", "k": 1}]},
            {"submodel": "hitch_lower_arms", "terms": [{"slider": "hitch_deg", "axis": "rx", "op": "scale", "k": 1}]},
            {
                "submodel": "hitch_lift_rods",
                "space": "parent",
                "terms": [
                    {"slider": "hitch_deg", "axis": "ty", "op": "sin", "amp": -40},
                    {"slider": "hitch_deg", "axis": "tz", "op": "one_minus_cos", "amp": -40},
                ],
            },
            {"submodel": "hitch_top_link", "terms": [{"slider": "hitch_deg", "axis": "rx", "op": "hitch_4bar_top"}]},
            {"submodel": "hood_hinged", "terms": [{"slider": "hood_open_deg", "axis": "rx", "op": "scale", "k": -1}]},
        ],
        "demo": {
            "steer_deg": [[0, 0], [1.2, 25], [2.6, -25], [4.0, 18], [6.5, 22], [8.5, 0], [9.5, 0]],
            "drive_deg": [[0, 0], [2.5, 0], [6.0, 720], [9.5, 720]],
            "mower_clutch": [[0, default_clutch], [3.7, default_clutch], [3.9, 0], [8.8, 0], [9.0, default_clutch], [9.5, default_clutch]],
            "mower_fold_deg": [[0, default_mower], [3.8, default_mower], [5.2, 65], [7.6, 65], [9.0, default_mower], [9.5, default_mower]],
            "hitch_deg": [[0, 0], [5.0, 0], [6.4, 32], [7.8, 32], [9.0, 0], [9.5, 0]],
            "hood_open_deg": [[0, 0], [5.2, 0], [6.5, 42], [7.8, 42], [9.0, 0], [9.5, 0]],
        },
    }


def _hitch_4bar_implement_binding(root_sub: str) -> dict:
    """Exact Category-1 4-bar 3-point hitch lift & natural tail-up pitch around lower hitch eyes (0, -114, 200)."""
    return {
        "submodel": root_sub,
        "space": "parent",
        "pivot": [0, -114, 200],
        "terms": [
            {"slider": "hitch_deg", "axis": "ty", "op": "sin", "amp": -120},
            {"slider": "hitch_deg", "axis": "tz", "op": "one_minus_cos", "amp": -120},
            {"slider": "hitch_deg", "axis": "rx", "op": "hitch_4bar_pitch"},
        ],
    }


def write_fendt_webgpu_rigs(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)

    # 1. Tractor solo
    (data_dir / "rig_tractor.json").write_text(json.dumps(_tractor_base_rig(0.0), indent=2), encoding="utf-8")

    # 2. Tractor + Kreiselheuer (reparent moving drivetrain/rotors under frame; Zapfwelle front UJ & Cardan stay anchored at tractor PTO Z=112!)
    r_ted = _tractor_base_rig(65.0)
    for child in ("impl_tedder_pto_rear_uj", "impl_tedder_pto", "impl_tedder_cross_shaft", "impl_tedder_rotor_left", "impl_tedder_rotor_right"):
        r_ted["reparent"].append({"child": child, "parent": "impl_tedder_frame"})
    r_ted["bindings"].append(_hitch_4bar_implement_binding("impl_tedder_frame"))
    r_ted["bindings"].extend([
        {
            "submodel": "impl_tedder_pto_front_uj",
            "rotOrder": "xyz",
            "terms": [
                {"slider": "hitch_deg", "axis": "rx", "op": "pto_cardan_pitch", "k": 0.5, "zFront": 112, "zRear": 216},
                {"slider": "drive_deg", "axis": "rz", "op": "scale", "k": 1.4},
            ],
        },
        {
            "submodel": "impl_tedder_pto_cardan",
            "rotOrder": "xyz",
            "terms": [
                {"slider": "hitch_deg", "axis": "rx", "op": "pto_cardan_pitch", "k": 1.0, "zFront": 112, "zRear": 216},
                {"slider": "drive_deg", "axis": "rz", "op": "scale", "k": 1.4},
            ],
        },
        {
            "submodel": "impl_tedder_pto_rear_uj",
            "rotOrder": "xyz",
            "terms": [
                {"slider": "hitch_deg", "axis": "rx", "op": "pto_cardan_pitch", "k": 0.5, "zFront": 112, "zRear": 216},
                {"slider": "hitch_deg", "axis": "rx", "op": "hitch_impl_pitch", "k": -0.5},
                {"slider": "drive_deg", "axis": "rz", "op": "scale", "k": 1.4},
            ],
        },
        {"submodel": "impl_tedder_pto", "terms": [{"slider": "drive_deg", "axis": "rz", "op": "scale", "k": 1.4}]},
        {"submodel": "impl_tedder_cross_shaft", "terms": [{"slider": "drive_deg", "axis": "rx", "op": "scale", "k": 1.4}]},
        {"submodel": "impl_tedder_rotor_left", "terms": [{"slider": "drive_deg", "axis": "ry", "op": "scale", "k": 1.4}]},
        {"submodel": "impl_tedder_rotor_right", "terms": [{"slider": "drive_deg", "axis": "ry", "op": "scale", "k": -1.4}]},
    ])
    (data_dir / "rig_kreiselheuer.json").write_text(json.dumps(r_ted, indent=2), encoding="utf-8")

    # 3. Tractor + Kartoffelroder (reparent gearbox/spinner under frame; Zapfwelle front UJ & Cardan articulate from tractor PTO Z=112!)
    r_rod = _tractor_base_rig(65.0)
    for child in ("impl_roder_pto_rear_uj", "impl_roder_pto", "impl_roder_spinner"):
        r_rod["reparent"].append({"child": child, "parent": "impl_roder_frame"})
    r_rod["bindings"].append(_hitch_4bar_implement_binding("impl_roder_frame"))
    r_rod["bindings"].extend([
        {
            "submodel": "impl_roder_pto_front_uj",
            "rotOrder": "xyz",
            "terms": [
                {"slider": "hitch_deg", "axis": "rx", "op": "pto_cardan_pitch", "k": 0.5, "zFront": 112, "zRear": 216},
                {"slider": "drive_deg", "axis": "rz", "op": "scale", "k": 1.4},
            ],
        },
        {
            "submodel": "impl_roder_pto_cardan",
            "rotOrder": "xyz",
            "terms": [
                {"slider": "hitch_deg", "axis": "rx", "op": "pto_cardan_pitch", "k": 1.0, "zFront": 112, "zRear": 216},
                {"slider": "drive_deg", "axis": "rz", "op": "scale", "k": 1.4},
            ],
        },
        {
            "submodel": "impl_roder_pto_rear_uj",
            "rotOrder": "xyz",
            "terms": [
                {"slider": "hitch_deg", "axis": "rx", "op": "pto_cardan_pitch", "k": 0.5, "zFront": 112, "zRear": 216},
                {"slider": "hitch_deg", "axis": "rx", "op": "hitch_impl_pitch", "k": -0.5},
                {"slider": "drive_deg", "axis": "rz", "op": "scale", "k": 1.4},
            ],
        },
        {"submodel": "impl_roder_pto", "terms": [{"slider": "drive_deg", "axis": "rz", "op": "scale", "k": 1.4}]},
        {"submodel": "impl_roder_spinner", "terms": [{"slider": "drive_deg", "axis": "rz", "op": "scale", "k": -1.4}]},
    ])
    (data_dir / "rig_kartoffelroder.json").write_text(json.dumps(r_rod, indent=2), encoding="utf-8")

    # 4. Tractor + Drehpflug (adds 180 deg turnover slider!)
    r_pl = _tractor_base_rig(65.0)
    r_pl["reparent"].append({"child": "impl_plow_body", "parent": "impl_plow_headstock"})
    r_pl["sliders"].append({"id": "plow_flip_deg", "label": "Plow 180° Turnover", "min": 0, "max": 180, "default": 0, "unit": "°"})
    r_pl["bindings"].append(_hitch_4bar_implement_binding("impl_plow_headstock"))
    r_pl["bindings"].append({"submodel": "impl_plow_body", "terms": [{"slider": "plow_flip_deg", "axis": "rz", "op": "scale", "k": 1}]})
    r_pl["demo"]["hitch_deg"] = [[0, 0], [2.5, 0], [3.6, 30], [7.2, 30], [8.5, 0], [9.5, 0]]
    r_pl["demo"]["plow_flip_deg"] = [[0, 0], [4.0, 0], [6.5, 180], [8.5, 180], [9.5, 0]]
    (data_dir / "rig_drehpflug.json").write_text(json.dumps(r_pl, indent=2), encoding="utf-8")

    # 5. Tractor + Einachs-Kipper (Ackerschiene locked at drawbar height; adds 42 deg hydraulic tipping bed + swinging tailgate!)
    r_kip = _tractor_base_rig(65.0)
    r_kip["sliders"] = [s for s in r_kip["sliders"] if s["id"] != "hitch_deg"]
    r_kip["reparent"].append({"child": "impl_kipper_tailgate", "parent": "impl_kipper_bed"})
    r_kip["sliders"].append({"id": "trailer_tip_deg", "label": "Hydraulic Trailer Tip", "min": 0, "max": 42, "default": 0, "unit": "°"})
    r_kip["bindings"].extend([
        {"submodel": "impl_kipper_wheels", "terms": [{"slider": "drive_deg", "axis": "rx", "op": "scale", "k": -1.9183}]},
        {"submodel": "impl_kipper_ram", "space": "parent", "terms": [{"slider": "trailer_tip_deg", "axis": "ty", "op": "sin", "amp": -95}]},
        {"submodel": "impl_kipper_bed", "terms": [{"slider": "trailer_tip_deg", "axis": "rx", "op": "scale", "k": -1}]},
        {"submodel": "impl_kipper_tailgate", "terms": [{"slider": "trailer_tip_deg", "axis": "rx", "op": "scale", "k": 1}]},
    ])
    r_kip["demo"]["hitch_deg"] = [[0, 0], [9.5, 0]]
    r_kip["demo"]["trailer_tip_deg"] = [[0, 0], [3.0, 0], [5.0, 40], [7.2, 40], [8.8, 0], [9.5, 0]]
    (data_dir / "rig_kipper.json").write_text(json.dumps(r_kip, indent=2), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Fendt Dieselross GitHub Pages site, WebGPU assets, and PDF manual.")
    ap.add_argument("--youtube-id", default="", help="Optional YouTube video ID to embed on index.html")
    ap.add_argument("--skip-pdf", action="store_true", help="Skip regenerating the PDF manual")
    ap.add_argument("--force-parts", action="store_true", help="Recompile all LDraw binary parts for WebGPU")
    args = ap.parse_args()

    docs_root = ROOT / "docs"
    model_docs = docs_root / FENDT_SITE.slug
    write_fendt_webgpu_rigs(model_docs / "data")

    from lib.validate_buildability import parse_mpd_flattened

    def _pcs(mpd: Path) -> int:
        placed = parse_mpd_flattened(mpd)
        yokes = sum(1 for p in placed if p.part.lower() == "62520")
        spiders = sum(1 for p in placed if p.part.lower() == "62519")
        return len(placed) - 2 * min(spiders, yokes // 2)

    def _entry(mid: str, title: str, desc: str, mpd_name: str, rig: str, cam: tuple[float, float]) -> WebGPUModelEntry:
        mp = models_dir / mpd_name
        return WebGPUModelEntry(mid, title, f"{_pcs(mp)} pcs · {desc}", mp, rig, cam)

    models_dir = MODEL_DIR / "models"
    export_webgpu_collection(
        slug=FENDT_SITE.slug,
        collection_title="Fendt Dieselross F24 Collection",
        models=(
            _entry("fendt_dieselross", "Fendt Dieselross F24 + Mähbalken", "Working Steering, Engine, PTO, Hitch & Clutched Mower", "fendt_dieselross.mpd", "data/rig_tractor.json", (-38.0, 20.0)),
            _entry("fendt_with_kreiselheuer", "Fendt + Kreiselheuer (Hay Tedder)", "Coupled Articulating Zapfwelle Twin-Rotor Tedder", "fendt_with_kreiselheuer.mpd", "data/rig_kreiselheuer.json", (218.0, 22.0)),
            _entry("fendt_with_kartoffelroder", "Fendt + Kartoffelroder (Potato Digger)", "Coupled Articulating Zapfwelle 6-Spoked Digger", "fendt_with_kartoffelroder.mpd", "data/rig_kartoffelroder.json", (215.0, 22.0)),
            _entry("fendt_with_drehpflug", "Fendt + Zweischar-Volldrehpflug", "Coupled 180° Reversible Moldboard Plow", "fendt_with_drehpflug.mpd", "data/rig_drehpflug.json", (218.0, 22.0)),
            _entry("fendt_with_kipper", "Fendt + Einachs-Kipper (Tipping Trailer)", "Coupled Hydraulic Tipping Wooden Trailer", "fendt_with_kipper.mpd", "data/rig_kipper.json", (222.0, 24.0)),
            _entry("impl_kreiselheuer", "Standalone: Kreiselheuer", "Book 2 Implement", "impl_kreiselheuer.mpd", "", (215.0, 24.0)),
            _entry("impl_kartoffelroder", "Standalone: Kartoffelroder", "Book 3 Implement", "impl_kartoffelroder.mpd", "", (142.0, 24.0)),
            _entry("impl_drehpflug", "Standalone: Volldrehpflug", "Book 4 Implement", "impl_drehpflug.mpd", "", (220.0, 24.0)),
            _entry("impl_kipper", "Standalone: Einachs-Kipper", "Book 5 Implement", "impl_kipper.mpd", "", (220.0, 24.0)),
        ),
        docs_root=docs_root,
        force_recompile_parts=args.force_parts,
    )

    build_model_site(
        FENDT_SITE,
        docs_root=docs_root,
        renders_dir=MODEL_DIR / "renders",
        hero_globs=("fendt_v2_*.png", "impl_*.png"),
        youtube_id=args.youtube_id,
        skip_pdf=args.skip_pdf,
    )


if __name__ == "__main__":
    main()
