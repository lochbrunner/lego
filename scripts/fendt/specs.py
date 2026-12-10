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
X_REAR_WHEEL = 140.0   # Inner tire wall at ±85, outer wall at ±195 (156 mm track)

# Front wheels: Option B — slim tall 32019 Tyre 62.4 x 20 (R = 78.3 LDU, W = 50 LDU) on bright Red 86652 Rim
Z_FRONT_AXLE = -400.0  # Wheelbase = 400 LDU = 20 studs = 160 mm
Y_FRONT_AXLE = -78.0   # Exact 1-plate (8 LDU) step up for R=78.3 LDU tire -> dead-level stance on Y = 0.0!
X_KINGPIN = 100.0      # Left/Right steering kingpins at ±100 LDU
X_FRONT_WHEEL = 148.0  # Rim origin (32019/86652 Z-center = -9.5 -> tire centered at ±138.5, inner ±113.5, outer ±163.5!)

# --- Open Green Cast-Iron Chassis Frame ---
X_FRAME_RAIL = 40.0    # Twin main Green rails at X = ±40 (3-stud inner channel [-30, +30])
Y_RAIL_LOW = -134.0    # Aligned to rear axle & 64179 differential frame
Y_RAIL_HIGH = -154.0   # 1 stud (20 LDU) above lower rail

# --- Drivetrain, PTO & 2-Cylinder Engine ---
Y_DRIVESHAFT = -134.0  # Longitudinal driveshaft along X = 0
Y_CRANK = -174.0       # 40 LDU (2 studs) above driveshaft -> 16T-to-16T spur step-up
Z_ENGINE_GEAR = -180.0
Z_CYL_1 = -240.0
Z_CYL_2 = -280.0
Y_CYL_TOP = -240.0

# --- Exposed Left-Side Drag-Link Steering ("Lenkstange", matching reference photo!) ---
# Steering wheel -> slanted column -> compact bevel box at (0, -174, -140) ->
# Left-side Pitman arm pivoting at (-60, -154, -160), bottom ball joint at (-68, -114, -160) ->
# Exposed 13L Green side drag-link (240 LDU!) running straight forward along X = -68
# to Left Front Knuckle inward horn tip at (-68, -110, -400) ->
# Rear Green tie-rod at Z = -360 linking Left & Right front steering knuckles!
Z_STEER_BOX = -140.0
Y_STEER_BOX = -194.0
STEER_COL_PITCH_DEG = 26.0  # More upright classic tractor column reaching high to the driver!

X_PITMAN = -60.0
Y_PITMAN = -154.0
Z_PITMAN = -140.0           # Aligned with steering gearbox at Z=-140 -> exact 12-stud (240 LDU) 13L drag-link to Z=-380!
PITMAN_ARM_LEN = 40.0       # 2 studs (40 LDU) -> ±30 deg swing gives ±20 LDU drag-link stroke!

X_DRAGLINK = -80.0          # Clean adjacent Technic plane (1 stud outboard of Pitman X=-60, 1 stud inboard of kingpin horn X=-100!)
Y_DRAGLINK_REAR = -114.0    # Bottom hole of 3L Pitman arm (Y_PITMAN + 40 = -114!)
Y_DRAGLINK_FRONT = -118.0   # Left knuckle rearward steering horn at Z=-380, X=-100 (nearly horizontal — clean real-pin geometry!)
Z_STEER_TIEROD = -360.0     # Rear tie-rod 2 studs behind front axle

# --- Right-Side Reciprocating Mähbalken (Sickle-Bar Mower) ---
Z_MOWER = -200.0            # Mounted cleanly between front tire (-322) and rear tire (-134)!
X_MOWER_HINGE = 80.0        # Clean stud grid (1 stud outboard of X=+60 drop arm -> pinned directly via 2780!)
Y_MOWER_HINGE = -34.0       # Clean stud grid (5 studs = 100 LDU below Y_RAIL_LOW = -134 -> exact 7L drop arm hole!)

# --- Open Rear 3-Point Hitch ("Kraftheber") ---
Z_HITCH_TOWER = 80.0
Y_ROCKSHAFT = -194.0
Z_ROCKSHAFT = 80.0
Y_WORM = -234.0
Y_LOWER_PIVOT = -114.0
Y_TOP_PIVOT = -154.0
