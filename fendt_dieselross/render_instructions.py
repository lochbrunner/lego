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
                (("chassis_frame", 95, None),),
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
                "Mount the twin Technic cylinders (2850b) with Green valve cover, crankshaft throws (2853a) phased 180° apart, yellow pistons & conrods, front flywheel pulley, and 4-blade radiator fan.",
                (("engine_block", None, None), ("engine_crank", None, None), ("engine_conrod_1", None, None), ("engine_piston_1", None, None), ("engine_conrod_2", None, None), ("engine_piston_2", None, None)),
                -38.0, 26.0,
            ),
            StepSpec(
                "tractor_s06",
                "Slim Green Front Axle, Option B Wheels & Mini-Mudguards",
                "Build the pendular 9L Green front axle beam with widened kingpin clevis ears, fit both offset 32039 steering knuckles with axle-locked 6632 arms, Option B slim tall 32019 tires on Red 86652 rims, and curved Green front mini-mudguards.",
                (("front_axle_beam", None, None), ("front_knuckle_left", None, None), ("front_knuckle_right", None, None)),
                -36.0, 22.0,
            ),
            StepSpec(
                "tractor_s07",
                "Towball Drag-Link Steering & Massive Rear Tractor Wheels",
                "Connect the rigid 13L rear tie-rod, axle-locked Green Pitman arm with 2736 towball, exposed Green towball drag-link (31794 socket arms + 9L beam), vertical steering box bevel + U-joint column, and both 107×44 Red-rim rear tractor wheels.",
                (("steering_tierod", None, None), ("steering_pitman", None, None), ("steering_draglink", None, None), ("steering_box_input", None, None), ("steering_uj_spider", None, None), ("steering_column", None, None), ("rear_wheel_left", None, None), ("rear_wheel_right", None, None)),
                -46.0, 22.0,
            ),
            StepSpec(
                "tractor_s08",
                "Self-Locking Worm-Gear Rear 3-Point Hitch",
                "Insert the 27938 1L worm gear with Yellow handwheel into the top box, meshing with the 24T rockshaft gear (3648b) to lift the lower draft arms and Category-1 top link smoothly via twin parallel vertical lift rods.",
                (("hitch_worm_lever", None, None), ("hitch_rockshaft", None, None), ("hitch_lower_arms", None, None), ("hitch_lift_rods", None, None), ("hitch_top_link", None, None)),
                214.0, 22.0,
            ),
            StepSpec(
                "tractor_s09",
                "Mähbalken Clutch Gearbox, Shutoff Lever & Hardwood Pitman",
                "Pin the vertical Green mower drop bracket and dual lower shaft bearings, install the real Technic driving-ring clutch (18946 Red 16T clutch gear + 18948 hub + 18947 driving ring + 6641 Red changeover catch & outboard shutoff lever), eccentric pulley, and double-pinned 7L hardwood Pitman rod.",
                (("mower_mount", None, None), ("mower_clutch_gear", None, None), ("mower_clutch_ring", None, None), ("mower_clutch_lever", None, None), ("mower_eccentric", None, None), ("mower_pitman_rod", None, None)),
                48.0, 22.0,
            ),
            StepSpec(
                "tractor_s10",
                "14-Stud Bright-Red Mähbalken Cutter Bar, Knife & Swath Board",
                "Bridge the Red hinge shoe to the 14-stud bright-Red cutter bar via a Red 3700 Technic brick and 24201 inverted skid shoe, attach all 13 Flat Silver finger guards, nest the reciprocating LBG serrated knife bar, and clip on the Red swath board & guide rod.",
                (("mower_bar_hinged", None, None), ("mower_knife_blade", None, None)),
                44.0, 24.0,
            ),
            StepSpec(
                "tractor_s11",
                "Round Headlights, Left Cylindrical Muffler & Dashboard Cowl",
                "Pin both round bug-eye headlights (with LBG 18674 silver reflector bezels) and the chunky Black left muffler + tall vertical exhaust stack onto the engine cradle, then build the anchored Green cowl via 15573 jumpers with real 3937 bonnet hinge bases, vintage dials, and throttle lever.",
                (("body_static", 0, 52),),
                -42.0, 22.0,
            ),
            StepSpec(
                "tractor_s12",
                "High-Perched Sprung Medium Nougat Bucket Pan Seat",
                "Pin the seat crossbeam bridge across the upper rails via 15573 jumpers, stack the stepped Black leaf-spring stalk, and top it with the sculpted Medium Nougat pan seat & Black backrest edge trim.",
                (("body_static", 52, 75),),
                218.0, 24.0,
            ),
            StepSpec(
                "tractor_s13",
                "Left Hinged Arched Green Rear Fender & Tubular Handrail",
                "Pin the 9L Green fender stay onto the left rear axle trumpet, mount the tiled 4×6 crown, attach front & rear arched wings via 2540/61252 bar-clip hinges, build the tubular Black steel handrail (87994 + 11090), and snap the vintage marker & taillight brackets onto exposed Green wing studs.",
                (("body_static", 75, 124),),
                -132.0, 24.0,
            ),
            StepSpec(
                "tractor_s14",
                "Right Hinged Arched Green Rear Fender & Tubular Handrail",
                "Build and attach the mirror-symmetric right arched clamshell rear fender, tubular Black steel handrail (Kotflügel-Bügel), and stud-mounted front & rear fender lights.",
                (("body_static", 124, None),),
                138.0, 24.0,
            ),
            StepSpec(
                "tractor_s15",
                "Stepped-Side Hinged Green Bonnet Frame & Yellow Stripes",
                "Build the hinged Green bonnet shell with real 3938 hinge top plates, high-cut engine waist sides featuring the bright Yellow Dieselross stripe, deep radiator cheeks, and structural 4×6 top bridge plates.",
                (("hood_hinged", 0, 50),),
                -40.0, 20.0,
            ),
            StepSpec(
                "tractor_s16",
                "Rounded Bonnet Crown & Exact-Pitch White Radiator Grille",
                "Finish the bonnet with smooth curved 15068 green shoulders, tiled crown spine, chrome filler cap on a 15573 jumper, exact 40-LDU SNOT grille backing, Yellow FENDT nose emblem, and tall White vertical radiator slats. Tractor complete!",
                (("hood_hinged", 50, None),),
                -38.0, 18.0,
            ),
        ),
    ),
    BookSpec(
        book_id="kreiselheuer",
        book_num=2,
        title="Kreiselheuer (Rotary Hay Tedder)",
        subtitle="PTO-Driven Twin-Rotor Fahr Red & Yellow Hay Tedder with Wide Gearbox Bay & Counter-Rotating Rotors",
        mpd_path=MODEL_DIR / "models" / "impl_kreiselheuer.mpd",
        hero_img="img/hero/impl_kreiselheuer_work.png",
        bom_stem="impl_kreiselheuer",
        steps=(
            StepSpec(
                "tedder_s01",
                "Quick-Hitch 3-Point Headstock & Wide 4-Stud Gearbox Bay",
                "Assemble the Red 7L lower/upper headstock bars with three 15100 quick-hitch couplers, 5L gearbox side rails, cross-shaft bearing plates, wide-spaced twin 15L Red main booms (62 LDU clear interior), and Yellow 9L top warning cap.",
                (("impl_tedder_frame", 0, 54),),
                218.0, 24.0,
            ),
            StepSpec(
                "tedder_s02",
                "Rotor Bearings, Yellow Guards, Rear Caster Wheels & Articulating Zapfwelle",
                "Hang the 5L vertical rotor bearing beams cleanly below the gear plane, add outboard Yellow 7L safety guards and rear caster gauge wheels (Z=+420, outboard clear), and install the articulating double-U-joint Zapfwelle with Yellow 62462 guard tube & 12L transverse bevel shaft.",
                (("impl_tedder_frame", 54, None), ("impl_tedder_pto_front_uj", None, None), ("impl_tedder_pto_cardan", None, None), ("impl_tedder_pto_rear_uj", None, None), ("impl_tedder_pto", None, None), ("impl_tedder_cross_shaft", None, None)),
                142.0, 24.0,
            ),
            StepSpec(
                "tedder_s03",
                "Twin Counter-Rotating 4-Arm Hay Rotors (45° Phased)",
                "Assemble both spinning rotors with 12T driven bevels, Yellow 4032 axle-mounted hub caps, 4185 hubs, Red 4032 plates, four 61252 clipped Red 3L tine arms each, and silver spring hay forks—phased 45° apart with 34 LDU center clearance.",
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
                "Build the Red 3-point headstock with three 15100 quick-hitch couplers, twin 9L Red upper & lower gearbox spines ending cleanly ahead of the rear spinner, vertical tie posts, and pinned dual shaft bearings.",
                (("impl_roder_frame", 0, 59),),
                140.0, 24.0,
            ),
            StepSpec(
                "roder_s02",
                "2-Pin Digging Share (Rodeschar), Fangkorb Screen & Depth Wheel",
                "Pin the 2-pin locked DBG digging share shank & curved steel share beneath the spine, mount the right-side barred Fangkorb catch screen with seated 3L grill bars, and pin the outboard left depth gauge wheel.",
                (("impl_roder_frame", 59, None),),
                138.0, 22.0,
            ),
            StepSpec(
                "roder_s03",
                "Articulating Zapfwelle, 16T Step-Down Drive & 8-Spoked Radial Spinner",
                "Install the articulating double-U-joint Zapfwelle with Yellow 62462 guard tube and upper 16T gear, then mesh the 10L lower 16T shaft carrying the twin 45°-phased hub plates, Red 3713 retainer bush, and 8 clipped Red radial spokes with silver digging forks cleanly behind the frame.",
                (("impl_roder_pto_front_uj", None, None), ("impl_roder_pto_cardan", None, None), ("impl_roder_pto_rear_uj", None, None), ("impl_roder_pto", None, None), ("impl_roder_spinner", None, None)),
                218.0, 22.0,
            ),
        ),
    ),
    BookSpec(
        book_id="drehpflug",
        book_num=4,
        title="Zweischar-Volldrehpflug (Reversible Plow)",
        subtitle="Lemken Blue & Silver 2-Furrow Reversible Moldboard Plow with Twin-Beam 22.5° Spine & 180° Turnover",
        mpd_path=MODEL_DIR / "models" / "impl_drehpflug.mpd",
        hero_img="img/hero/impl_drehpflug_work.png",
        bom_stem="impl_drehpflug",
        steps=(
            StepSpec(
                "plow_s01",
                "Lemken Blue Dual-Bearing Headstock & Turnover Latch",
                "Build the Lemken Blue 3-point headstock with three 15100 quick-hitch couplers, dual-bearing turnover housing (Z=+220 & +300), and pinned Red manual turnover release lever.",
                (("impl_plow_headstock", None, None),),
                220.0, 24.0,
            ),
            StepSpec(
                "plow_s02",
                "22.5° Twin-Beam Spine, On-Grid Moldboards, Coulter & Wheel",
                "Insert the 7L turnover pivot axle with horizontal 32016 (22.5°) angle connector and 5L diagonal coupling axle carrying twin mirror-symmetric 15L Blue main beams via four 6536 connectors, add 2-pin shanks, 32140 landside soles, on-grid curved moldboards, spinning 4185 disc coulter, and 2-pin depth wheel.",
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
                "Ackerschiene Drawbar, Green Undercarriage, Ram & Rear Bumper",
                "Assemble the Ackerschiene drawbar with 15100 couplers, Red hitch ring, Green tongue locked with twin 5L cross-axles & spreader bar, 15L Green chassis rails, 2-pin dual-bearing axle hangers, open-center hydraulic cylinder cradle + telescoping LBG piston rod, rear hinge axle, and low-slung full-width rear bumper with White license plate & SNOT taillights.",
                (("impl_kipper_chassis", None, None), ("impl_kipper_ram", None, None)),
                222.0, 26.0,
            ),
            StepSpec(
                "kipper_s02",
                "Matching Bright-Red Trailer Wheels & 3895 Tipping Floor",
                "Slide the 12L main axle through the Green drop hangers with bright Red 56145 rims & 70695 matte rubber tires, slip both 3895 (1×12 DBG) Technic brick rails onto the rear hinge axle, bridge with eight DBG 15573 jumpers, and snap on all eight 4×6 Reddish Brown floor planks.",
                (("impl_kipper_wheels", None, None), ("impl_kipper_bed", 0, 20)),
                222.0, 24.0,
            ),
            StepSpec(
                "kipper_s03",
                "3-Plank Slatted Wooden Sideboards, Iron Straps & Headboard",
                "Build the staggered Medium Nougat & Tan wooden sideboards incorporating six outward-facing Tan 87087 side-stud bricks, click on all six Black vertical 1×3 iron stake straps, cap the rails in Reddish Brown tiles with Black 2540 rear tailgate hinge bars, and build the interlocked front headboard.",
                (("impl_kipper_bed", 20, 64),),
                220.0, 24.0,
            ),
            StepSpec(
                "kipper_s04",
                "Swinging Rear Wooden Tailgate & 7 Axle-Cored Firewood Logs",
                "Assemble the wooden rear tailgate with twin Black 61252 top hinge clips so it hangs freely when tipping, thread seven continuous firewood logs onto 10L Black core axles (3737), and stack the pyramid cleanly inside the trailer bed.",
                (("impl_kipper_tailgate", None, None), ("impl_kipper_bed", 64, None)),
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
