#!/usr/bin/env python3
"""Render progressive step-by-step LEGO building instruction images in Blender 5.3
for the Fendt Dieselross F24 + Mähbalken AND all 4 rear implements (28 total steps),
and emit docs/fendt_dieselross/data/instructions.json with exact per-step validated callouts.

Usage:
    blender --background --python fendt_dieselross/render_instructions.py
"""

from __future__ import annotations

import sys
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parent
ROOT = MODEL_DIR.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lib.instruction_renderer import BookSpec, StepSpec, render_instruction_books


BOOKS: tuple[BookSpec, ...] = (
    BookSpec(
        book_id="tractor",
        book_num=1,
        title="Fendt Dieselross F24 + Mähbalken",
        subtitle="Classic 1950s Open-Frame 1:11 Scale Tractor with Working Steering, 2-Cyl Engine, PTO, 3-Point Hitch & Folding Side Mower",
        mpd_path=MODEL_DIR / "models" / "fendt_dieselross.mpd",
        hero_img="img/hero/fendt_v2_ref_front_left.png",
        bom_stem="fendt_dieselross",
        steps=(
            StepSpec(
                "tractor_s01",
                "Green Cast-Iron Backbone & Narrow Nose Spine",
                "Assemble the Black 5×7 differential frame (64179), twin Fendt Green lower/upper rails, narrow X=±20 front nose spine (40490), and vertical rail tie posts locked with Black 2780 friction pins.",
                (("chassis_frame", 0, 45),),
                -42.0, 26.0,
            ),
            StepSpec(
                "tractor_s02",
                "Engine Cradle, Steering Gearbox & Rear Axle Trumpets",
                "Add the upper engine crank bearings, perpendicular 15100 steering box walls, compact Green rear axle trumpets (Achstrichter), and pinned 3700 driver footplates.",
                (("chassis_frame", 45, 95),),
                -46.0, 28.0,
            ),
            StepSpec(
                "tractor_s03",
                "Front Axle Bolster, Hitch Tower & Worm Box",
                "Pin the front 3700 bolster stack (hole at exact Y=-78 for Option B front wheels) onto the nose spine with a 3L axle, and build the open Green rear 3-point hitch towers and top worm-gear bearing box.",
                (("chassis_frame", 95, 122),),
                -40.0, 24.0,
            ),
            StepSpec(
                "tractor_s04",
                "Rear Differential, Spinning PTO & Forward Driveshaft",
                "Install the 62821 28T bevel differential inside the 5×7 frame, mesh the rear PTO 20T bevel pinion & spline sleeve behind it, and install the forward 16T engine driveshaft.",
                (("rear_diff", None, None), ("driveshaft_pto", None, None), ("driveshaft_engine", None, None)),
                215.0, 26.0,
            ),
            StepSpec(
                "tractor_s05",
                "2-Cylinder Inline Dieselross Piston Engine & Fan",
                "Mount the twin Technic cylinders (2850b) with Green valve cover, crankshaft throws (2853a) phased 180° apart, yellow pistons & conrods, front flywheel pulley, and 3-blade radiator fan.",
                (("engine_block", None, None), ("engine_crank", None, None), ("engine_piston_1", None, None), ("engine_piston_2", None, None)),
                -38.0, 26.0,
            ),
            StepSpec(
                "tractor_s06",
                "Slim Green Front Axle, Option B Wheels & Mini-Mudguards",
                "Build the monolithic pinned 9L Green front axle beam, fit both steerable kingpin knuckles with Option B slim tall 32019 matte rubber tires on Red 86652 6-lug rims, and attach the curved Green front mini-mudguards.",
                (("front_axle_beam", None, None), ("front_knuckle_left", None, None), ("front_knuckle_right", None, None)),
                -36.0, 22.0,
            ),
            StepSpec(
                "tractor_s07",
                "Exposed Drag-Link Steering & Massive Rear Tractor Wheels",
                "Connect the rigid 11L rear tie-rod, left-side Pitman arm, exposed 13L Green side drag-link (Lenkstange), tall slanted steering column with U-joint & 3-spoke wheel, and slide on both 107×44 Red-rim rear tractor wheels.",
                (("steering_tierod", None, None), ("steering_pitman", None, None), ("steering_draglink", None, None), ("steering_column", None, None), ("rear_wheel_left", None, None), ("rear_wheel_right", None, None)),
                -46.0, 22.0,
            ),
            StepSpec(
                "tractor_s08",
                "Self-Locking Worm-Gear Rear 3-Point Hitch",
                "Insert the 27938 1L worm gear with Red lift handle into the top box, meshing with the 24T rockshaft gear (3648b) to lift the lower draft arms and top link smoothly via twin vertical lift rods.",
                (("hitch_worm_lever", None, None), ("hitch_rockshaft", None, None), ("hitch_lower_arms", None, None), ("hitch_top_link", None, None)),
                214.0, 22.0,
            ),
            StepSpec(
                "tractor_s09",
                "Mähbalken Under-Chassis Bracket & Hardwood Pitman Drive",
                "Pin the vertical 7L Green mower drop bracket and Red lower hinge clevis on the right side, hang the under-belly eccentric crank flywheel, and link the Reddish Brown 7L Technic pitman rod (Treibholz).",
                (("mower_mount", None, None), ("mower_eccentric", None, None), ("mower_pitman_rod", None, None)),
                48.0, 22.0,
            ),
            StepSpec(
                "tractor_s10",
                "12-Stud Bright-Red Mähbalken Cutter Bar, Knife & Swath Board",
                "Bridge the Red hinge shoe to the 12-stud bright-Red cutter bar via a Red 3700 Technic brick, attach all 12 Flat Silver finger guards, nest the reciprocating LBG serrated knife bar, and clip on the Red swath board & guide rod.",
                (("mower_bar_hinged", None, None), ("mower_knife_blade", None, None)),
                44.0, 24.0,
            ),
            StepSpec(
                "tractor_s11",
                "Round Headlights, Left Cylindrical Muffler & Dashboard Cowl",
                "Pin both round bug-eye headlights and the chunky Black left muffler + tall vertical exhaust stack onto the engine cradle, then build the anchored Green cowl with real 3937 bonnet hinge bases, vintage dials, and gear/throttle levers.",
                (("body_static", 0, 44),),
                -42.0, 22.0,
            ),
            StepSpec(
                "tractor_s12",
                "High-Perched Sprung Medium Nougat Bucket Pan Seat",
                "Pin the seat crossbeam bridge across the upper rails, stack the stepped Black leaf-spring stalk, and top it with the sculpted Medium Nougat pan seat & Black backrest edge trim.",
                (("body_static", 44, 62),),
                218.0, 24.0,
            ),
            StepSpec(
                "tractor_s13",
                "Left Hinged Arched Green Rear Fender & Tubular Handrail",
                "Pin the slim vertical Green fender stay onto the left rear axle trumpet, mount the tiled 4×6 crown, attach front & rear arched wings via 2540/61252 bar-clip hinges, build the tubular Green handrail with 11090 bar-holders, and snap on the vintage marker lights.",
                (("body_static", 62, 109),),
                -132.0, 24.0,
            ),
            StepSpec(
                "tractor_s14",
                "Right Hinged Arched Green Rear Fender & Tubular Handrail",
                "Build and attach the mirror-symmetric right arched clamshell rear fender, tubular Green handrail (Kotflügel-Bügel), and rear taillight cluster.",
                (("body_static", 109, 156),),
                138.0, 24.0,
            ),
            StepSpec(
                "tractor_s15",
                "Stepped-Side Hinged Green Bonnet Frame & Yellow Stripes",
                "Build the hinged Green bonnet shell with real 3938 hinge top plates, high-cut engine waist sides featuring the bright Yellow Dieselross stripe, deep radiator cheeks, and structural 4×6 top bridge plates.",
                (("hood_hinged", 0, 52),),
                -40.0, 20.0,
            ),
            StepSpec(
                "tractor_s16",
                "Rounded Bonnet Crown & Exact-Pitch White Radiator Grille",
                "Finish the bonnet with smooth curved 15068 green shoulders, tiled crown spine, chrome filler cap, exact 40-LDU SNOT grille backing, Yellow FENDT nose emblem, and tall White vertical radiator slats. Tractor complete!",
                (("hood_hinged", 52, 105),),
                -38.0, 18.0,
            ),
        ),
    ),
    BookSpec(
        book_id="kreiselheuer",
        book_num=2,
        title="Kreiselheuer (Rotary Hay Tedder)",
        subtitle="PTO-Driven Twin-Rotor Fahr Red & Yellow Hay Tedder with Counter-Rotating Clipped Tine Arms",
        mpd_path=MODEL_DIR / "models" / "impl_kreiselheuer.mpd",
        hero_img="img/hero/impl_kreiselheuer_work.png",
        bom_stem="impl_kreiselheuer",
        steps=(
            StepSpec(
                "tedder_s01",
                "Quick-Hitch 3-Point Headstock & Twin 15L Main Booms",
                "Assemble the Red 7L lower/upper headstock bars with three 15100 quick-hitch couplers, vertical side posts, boom braces, twin 15L Red main booms, and the Yellow 9L top warning cap.",
                (("impl_tedder_frame", 0, 49),),
                218.0, 24.0,
            ),
            StepSpec(
                "tedder_s02",
                "Yellow Guards, Caster Gauge Wheels & PTO Bevel Gearbox",
                "Pin the vertical rotor bearings, outboard Yellow 7L safety guards, rear caster gauge wheels (61254 matte rubber), PTO U-joint shaft with Yellow 62462 sleeve, and transverse 12T bevel shaft.",
                (("impl_tedder_frame", 49, 75), ("impl_tedder_pto", None, None), ("impl_tedder_cross_shaft", None, None)),
                142.0, 24.0,
            ),
            StepSpec(
                "tedder_s03",
                "Twin Counter-Rotating 4-Arm Hay Rotors (45° Phased)",
                "Assemble both spinning rotors with 12T driven bevels, Yellow 4185 hub pulleys, Red 4032 plates, four 61252 clipped Red 4L tine arms each, and silver spring hay forks—phased 45° apart so tines interleave smoothly.",
                (("impl_tedder_rotor_left", None, None), ("impl_tedder_rotor_right", None, None)),
                220.0, 24.0,
            ),
        ),
    ),
    BookSpec(
        book_id="kartoffelroder",
        book_num=3,
        title="Kartoffelroder (Schleuderradroder)",
        subtitle="PTO-Driven Vintage Red & Silver Spinner Potato Digger with Curved Share & Barred Fangkorb",
        mpd_path=MODEL_DIR / "models" / "impl_kartoffelroder.mpd",
        hero_img="img/hero/impl_kartoffelroder_work.png",
        bom_stem="impl_kartoffelroder",
        steps=(
            StepSpec(
                "roder_s01",
                "Quick-Hitch Headstock & Twin Red Gearbox Spines",
                "Build the Red 3-point headstock with three 15100 quick-hitch couplers, twin 7L Red upper & lower gearbox spines at X=±40, vertical tie posts, and pinned 3L shaft bearing plates.",
                (("impl_roder_frame", 0, 54),),
                140.0, 24.0,
            ),
            StepSpec(
                "roder_s02",
                "Digging Share (Rodeschar), Fangkorb Screen & Depth Wheel",
                "Pin the 5L DBG digging share shank & 3700 curved steel share beneath the spine, mount the right-side barred Fangkorb catch screen on its drop hanger, and pin the left depth gauge wheel.",
                (("impl_roder_frame", 54, 82),),
                138.0, 22.0,
            ),
            StepSpec(
                "roder_s03",
                "PTO 16T Step-Down Drive & 8-Spoked Radial Spinner Wheel",
                "Install the PTO U-joint shaft with Yellow 62462 sleeve and upper 16T gear, then mesh the lower 16T gear carrying the Yellow hub and 8-spoked Red/Silver radial flinging wheel with tangential Flat Silver claws.",
                (("impl_roder_pto", None, None), ("impl_roder_spinner", None, None)),
                218.0, 22.0,
            ),
        ),
    ),
    BookSpec(
        book_id="drehpflug",
        book_num=4,
        title="Zweischar-Volldrehpflug (Reversible Plow)",
        subtitle="Lemken Blue & Silver 2-Furrow Reversible Moldboard Plow with Rigid 22.5° Spine & 180° Turnover",
        mpd_path=MODEL_DIR / "models" / "impl_drehpflug.mpd",
        hero_img="img/hero/impl_drehpflug_work.png",
        bom_stem="impl_drehpflug",
        steps=(
            StepSpec(
                "plow_s01",
                "Lemken Blue Headstock & Turnover Bearing Housing",
                "Build the Lemken Blue 3-point headstock with three 15100 quick-hitch couplers, vertical struts, turnover side rails, rear DBG bearing bar, and Red manual release lever.",
                (("impl_plow_headstock", None, None),),
                220.0, 24.0,
            ),
            StepSpec(
                "plow_s02",
                "Rigid 22.5° Spine, Mirror Moldboards, Disc Coulter & Wheel",
                "Insert the 4L turnover pivot axle with Red retainer bush and rigid Blue 32016 (22.5°) angle connector, attach the 13L diagonal spine, pin both unbroken 9L vertical shanks with mirror-symmetric lower (41747) & upper (41748) curved steel moldboards, add the spinning disc coulter and rear depth wheel.",
                (("impl_plow_body", None, None),),
                222.0, 22.0,
            ),
        ),
    ),
    BookSpec(
        book_id="kipper",
        book_num=5,
        title="Einachs-Kipper (Tipping Wooden Trailer)",
        subtitle="Fendt Green Undercarriage, Ackerschiene Drawbar, 12×16 Striped Wooden Bed, Hydraulic Ram & Firewood",
        mpd_path=MODEL_DIR / "models" / "impl_kipper.mpd",
        hero_img="img/hero/impl_kipper_haul.png",
        bom_stem="impl_kipper",
        steps=(
            StepSpec(
                "kipper_s01",
                "Ackerschiene Drawbar, Green Undercarriage & Hydraulic Ram",
                "Assemble the perforated Ackerschiene drawbar with 15100 tractor couplers, Red hitch ring, Green tongue & stepped spreader tie, twin 15L Green chassis rails, pinned crossbeams, parking jack, anchored hydraulic cylinder + chrome ram, rear hinge axle, and taillights.",
                (("impl_kipper_chassis", None, None), ("impl_kipper_ram", None, None)),
                222.0, 26.0,
            ),
            StepSpec(
                "kipper_s02",
                "Matching Bright-Red Trailer Wheels & 3895 Tipping Floor",
                "Slide the 12L main axle through the Green drop hangers with bright Red 56145 rims & 70695 matte rubber tires, slip both 3895 (1×12 DBG) Technic brick rails onto the rear hinge axle, and snap on all six 4×8 Reddish Brown floor planks.",
                (("impl_kipper_wheels", None, None), ("impl_kipper_bed", 0, 10)),
                222.0, 24.0,
            ),
            StepSpec(
                "kipper_s03",
                "3-Plank Slatted Wooden Sideboards, Iron Straps & Headboard",
                "Build the staggered Medium Nougat & Tan wooden sideboards incorporating six outward-facing Tan 87087 side-stud bricks, click on all six Black vertical 1×3 iron stake straps, cap the rails in Reddish Brown tiles with Black 2540 rear tailgate hinge bars, and build the interlocked front headboard.",
                (("impl_kipper_bed", 10, 54),),
                220.0, 24.0,
            ),
            StepSpec(
                "kipper_s04",
                "Swinging Rear Wooden Tailgate & 7 Axle-Cored Firewood Logs",
                "Assemble the wooden rear tailgate with twin Black 61252 top hinge clips so it hangs freely when tipping, thread seven continuous firewood logs onto 10L Black core axles (3737), and stack the pyramid cleanly inside the trailer bed.",
                (("impl_kipper_tailgate", None, None), ("impl_kipper_bed", 54, 124)),
                220.0, 24.0,
            ),
        ),
    ),
)


def main() -> None:
    render_instruction_books(
        BOOKS,
        docs_dir=ROOT / "docs" / "fendt_dieselross",
        project_title="Classic 1950s Fendt Dieselross F24 — LEGO Technic & System Collection",
        res="960x720",
        samples=32,
    )


if __name__ == "__main__":
    main()
