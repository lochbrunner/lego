"""Master geometric specifications and shared coordinate datums for the
v2 Authentic Open-Frame 1:11.1 Scale Classic 1950s Fendt Dieselross F24 + Mähbalken.

Coordinate convention (LDraw LDU; 1 LDU = 0.4 mm, 1 stud = 20 LDU, 1 plate = 8 LDU):
    X = 0   : Tractor centerline (+X = driver's right / Mähbalken side, -X = driver's left / drag-link & exhaust side)
    Y = 0   : Ground plane (-Y = UP, +Y = down)
    Z = 0   : Rear axle centerline (-Z = FRONT / nose, +Z = REAR / 3-point hitch)
"""

from __future__ import annotations

# --- Master Wheel & Ground Geometry ---
Y_GROUND = 0.0

# Rear wheels: 23798 Tyre 107 x 44 Tractor (R = 133.9 LDU, W = 110 LDU) on bright Red 15038 Rim
Z_REAR_AXLE = 0.0
Y_REAR_AXLE = -134.0
X_REAR_WHEEL = 152.0   # Inner tire wall at ±97 (8 LDU clear of X=±80 trumpets & fender stays!), outer at ±207

# Front wheels: Option B — slim tall 32019 Tyre 62.4 x 20 (R = 78.3 LDU, W = 50 LDU) on bright Red 86652 Rim
Z_FRONT_AXLE = -400.0  # Wheelbase = 400 LDU = 20 studs = 160 mm
Y_FRONT_AXLE = -74.0   # Exact 3-stud (60 LDU) Technic grid below Y_RAIL_LOW=-134 (pure Technic bolster; wheel hub at local -4 -> Y=-78.0!)
X_KINGPIN = 120.0      # Widened steering kingpins at ±120 LDU -> 20+ LDU extra wheel-to-frame lock clearance!
X_FRONT_WHEEL = 170.0  # Real 3L outboard stub hub (zero kingpin-vs-stub clash, 13+ LDU clear of tie-rod & drag-link!)

# --- Open Green Cast-Iron Chassis Frame ---
X_FRAME_RAIL = 40.0    # Twin main Green rails at X = ±40 (3-stud inner channel [-30, +30])
Y_RAIL_LOW = -134.0    # Aligned to rear axle & 64179 differential frame
Y_RAIL_HIGH = -154.0   # 1 stud (20 LDU) above lower rail

# --- Drivetrain, PTO & 2-Cylinder Engine ---
Y_DRIVESHAFT = -134.0  # Longitudinal driveshaft along X = 0
Y_CRANK = -174.0       # 40 LDU (2 studs) above driveshaft -> 16T-to-16T spur step-up
Z_ENGINE_GEAR = -180.0
Z_CYL_1 = -250.0       # Centered cleanly between Z=-220 rear bearing 15100 & Z=-320 front bearing (zero throw clash!)
Z_CYL_2 = -290.0
Y_CYL_TOP = -240.0

# --- Exposed Left-Side Towball Drag-Link Steering ("Lenkstange") ---
# Steering wheel -> slanted column -> 61903 U-joint at (0, -204, -140) -> vertical 12T bevel at (0, -170, -140) ->
# Axle-locked 3L Green Pitman arm (6632) at X = -53, bottom 2736 towball at (-70, -114, -140) ->
# Exposed Green drag-link with real 31794 towball sockets at BOTH ends (260 LDU ball-to-ball!) ->
# Left front knuckle lateral inward 3L Green horn (6632, X=-120..-80) with vertical 2736 towball at (-80, -114, -400) ->
# Exact 1:1 40-LDU lever ratio at both ends (Pitman rotates -steer_deg -> exact front/rear stroke match!)
Z_STEER_BOX = -140.0
Y_STEER_BOX = -223.0        # Lower 62520 U-joint yoke sits 1 LDU clear above 3709 stud tops (Y=-192) and 5 LDU above deck (Y=-188)!
STEER_COL_PITCH_DEG = 30.466  # Exact atan2(30, 51) slope passing dead-center through upper 87082 dashboard bearing at (0, -274, -110)!

X_PITMAN = -62.0            # 6632 thin Green 3L arm 9 LDU clear outside X=-40 rail, 2736 collar flush at X=-67, ball at -79!
Y_PITMAN = -154.0
Z_PITMAN = -140.0
PITMAN_ARM_LEN = 40.0       # 2 studs (40 LDU) matching 40-LDU inward front steering horn (exact 1:1!)

X_DRAGLINK_REAR = -79.0     # Rear 2736 towball center on Pitman arm (nearly dead-parallel with -80 front ball!)
X_DRAGLINK_FRONT = -80.0    # Front 2736 towball center on lateral inward left knuckle horn (10 LDU clear outboard of frame!)
Y_DRAGLINK = -114.0         # Dead-level front and rear (0.0 LDU height mismatch!)
Z_STEER_TIEROD = -360.0     # Rear tie-rod 2 studs behind front axle

# --- Right-Side Reciprocating Mähbalken (Sickle-Bar Mower) + Driving-Ring Clutch ---
Z_MOWER = -200.0            # Mounted cleanly between front tire (-322) and rear tire (-134)!
X_MOWER_HINGE = 80.0        # Clean stud grid (1 stud outboard of X=+60 drop arm -> pinned directly via 2780!)
Y_MOWER_HINGE = -34.0       # Clean stud grid (5 studs = 100 LDU below Y_RAIL_LOW = -134 -> exact 7L drop arm hole!)
Y_MOWER_DRIVE = -94.0       # Exact 40 LDU (2-stud) 16T:16T step-down below Y_DRIVESHAFT = -134!
Z_MOWER_CLUTCH_GEAR = -180.0  # 18946 Red 16T clutch gear meshing directly under existing Z=-180 94925 gear!
Z_MOWER_RING = -140.0       # 18948 White 3L driving ring connector + 18947 DBG driving ring + 6641 Red shift lever!

# --- Open Rear 3-Point Hitch ("Kraftheber") ---
Z_HITCH_TOWER = 80.0
Z_TOP_PIVOT = 120.0         # 2 studs behind Z=80 3648b gear & 2 studs above PTO -> 100% clear across -12°..+32°!
Y_ROCKSHAFT = -194.0
Z_ROCKSHAFT = 80.0
Y_WORM = -234.0
Y_LOWER_PIVOT = -114.0
Y_TOP_PIVOT = -174.0        # Authentic Category-1 high top-link mount (40 LDU above PTO -> zero PTO clash when lifted!)
