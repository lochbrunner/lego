"""Master geometric specifications and shared coordinate datums for the
1:11.1 Scale Classic 1950s Fendt Dieselross F24/F28.

Coordinate convention (LDraw LDU; 1 LDU = 0.4 mm, 1 stud = 20 LDU, 1 plate = 8 LDU):
    X = 0   : Tractor centerline (+X = right, -X = left)
    Y = 0   : Ground plane (-Y = UP, +Y = down)
    Z = 0   : Rear axle centerline (-Z = FRONT / nose, +Z = REAR / hitch)
"""

from __future__ import annotations

# --- Master Wheel & Ground Geometry ---
Y_GROUND = 0.0

# Rear wheels: 23798 Tyre 107 x 44 Tractor (R = 133.9 LDU, W = 110 LDU) on Red 15038 Rim
Z_REAR_AXLE = 0.0
Y_REAR_AXLE = -134.0
X_REAR_WHEEL = 140.0  # Inner tire wall at ±85, outer wall at ±195 (156 mm track width)

# Front wheels: 70695 Tyre 56 x 26 Tractor (R = 69.8 LDU, W = 64 LDU) on Red 56145 Rim
Z_FRONT_AXLE = -400.0  # Wheelbase = 400 LDU = 20 studs = 160 mm (1:11.1 of 1820 mm)
Y_FRONT_AXLE = -70.0   # Exactly 64 LDU (8 plates) lower than rear axle -> dead-level stance!
X_KINGPIN = 100.0      # Left/Right steering kingpins at ±100 LDU (±5 studs)
X_FRONT_WHEEL = 144.0  # Inner tire wall at ±112 (clears kingpin & steering arm!), outer at ±176

# --- Chassis Frame Backbone ---
X_FRAME_RAIL = 40.0    # Twin main rails at X = ±40 (outer width 5 studs: [-50, +50], inner channel [-30, +30])
Y_RAIL_LOW = -134.0    # Aligned to rear axle & 64179 differential frame
Y_RAIL_HIGH = -154.0   # 1 stud (20 LDU) above lower rail
Y_RAIL_TOP = -164.0    # Top face of upper Technic rail (System plates mount cleanly from here up!)

# --- Drivetrain, PTO & 2-Cylinder Engine ---
Y_DRIVESHAFT = -134.0  # Runs along X = 0, Y = -134
Z_PTO_TIP = 110.0      # Spinning rear PTO shaft extends behind rear frame (Z = +60..+110)

Y_CRANK = -174.0       # Exactly 40 LDU (2 studs) above Y_DRIVESHAFT -> 16T-to-16T spur gear mesh!
Z_ENGINE_GEAR = -180.0 # Step-up 16T gear pair Z coordinate
Z_CYL_1 = -240.0       # Rear cylinder center
Z_CYL_2 = -280.0       # Front cylinder center (2 studs ahead of cyl 1)
Y_CYL_BOTTOM = -192.0  # 2850b bottom (2850b height = 48 -> top at Y = -240, TDC piston flush at -240!)
Y_CYL_TOP = -240.0

# --- Front Steering Mechanism ---
Z_STEER_RACK = -360.0  # 2 studs behind kingpins (steering arm length = 40 LDU)
Y_STEER_PINION = -114.0 # 10928 8T gear cleanly 1 stud below lower rail, meshes with 3743 rack!
Z_STEER_UJOINT = -150.0
Y_STEER_UJOINT = -194.0
# Steering column rises from dashboard (-140, -194) back toward driver
STEER_COL_PITCH_DEG = 34.0

# --- Rear 3-Point Hitch ("Kraftheber") ---
Z_HITCH_TOWER = 80.0   # Rear hitch tower plane (2 studs behind rear axle 64179 cross-rail)
Y_ROCKSHAFT = -194.0   # Upper rockshaft centerline (3 studs above rear axle)
Z_ROCKSHAFT = 80.0     # Rockshaft Z (24T gear centered at X=+20, Z=80, Y=-194)
Y_WORM = -234.0        # Short worm gear 27938 exactly 40 LDU (2 studs) above 24T gear!
Y_LOWER_PIVOT = -114.0 # Lower hitch draft arm pivot (1 stud below rear axle)
Y_TOP_PIVOT = -154.0   # Upper top-link pivot (1 stud above rear axle / PTO, clear of 24T gear!)
Z_HITCH_END = 200.0    # Implement attachment points at Z = +200

# --- Hood & Bodywork Envelope ---
# Hood spans X in [-60, +60] (6 studs wide = 48 mm, exact 1:11.1 of 530 mm Dieselross hood!)
Z_DASHBOARD = -120.0   # Rear bulkhead / hood hinge line
Z_HOOD_FRONT = -420.0  # Rounded radiator nose front face
Y_HOOD_BASE = -176.0   # Lower edge of green hood (sits cleanly above dark cast-iron engine block!)
Y_HOOD_CROWN = -296.0  # Top crown of rounded green bonnet (~118 mm above ground, real ~1360 mm / 11.1 = 122 mm!)
