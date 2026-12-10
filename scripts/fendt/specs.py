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

# Front wheels: 70695 Tyre 56 x 26 Tractor (R = 69.8 LDU, W = 64 LDU) on bright Red 56145 Rim
Z_FRONT_AXLE = -400.0  # Wheelbase = 400 LDU = 20 studs = 160 mm
Y_FRONT_AXLE = -70.0   # Exactly 64 LDU (8 plates) lower than rear axle -> dead-level stance!
X_KINGPIN = 100.0      # Left/Right steering kingpins at ±100 LDU
X_FRONT_WHEEL = 144.0  # Inner tire wall at ±112 (clears kingpin & mini mudguards), outer wall at ±176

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
Z_PITMAN = -160.0
PITMAN_ARM_LEN = 40.0       # 2 studs (40 LDU) -> ±30 deg swing gives ±20 LDU drag-link stroke!

X_DRAGLINK = -78.0          # Exposed clearly outside the Green engine block (X = -50), inside left tires!
Y_DRAGLINK_REAR = -124.0    # Bottom of Pitman arm
Y_DRAGLINK_FRONT = -96.0    # Left steering knuckle inward horn (gentle authentic downward slope!)
Z_STEER_TIEROD = -360.0     # Rear tie-rod 2 studs behind front axle

# --- Right-Side Reciprocating Mähbalken (Sickle-Bar Mower) ---
Z_MOWER = -200.0            # Mounted cleanly between front tire (-330) and rear tire (-134)!
X_MOWER_HINGE = 76.0        # Fold hinge pivot right outside the right frame rail
Y_MOWER_HINGE = -32.0       # Just skimming above ground (Y=0) in working position (0 deg); folds UP 85 deg!

# --- Open Rear 3-Point Hitch ("Kraftheber") ---
Z_HITCH_TOWER = 80.0
Y_ROCKSHAFT = -194.0
Z_ROCKSHAFT = 80.0
Y_WORM = -234.0
Y_LOWER_PIVOT = -114.0
Y_TOP_PIVOT = -154.0
