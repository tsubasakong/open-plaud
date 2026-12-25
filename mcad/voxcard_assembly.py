#!/usr/bin/env python3
"""
VoxCard Rev C (Proto-1 Build-Ready) — Parametric Multi-Body 3D Mechanical Assembly (Build123d / OpenCASCADE)

Unified Global Coordinate Datum:
  - Origin (0, 0, 0) at bottom-center outer face of VoxCard enclosure
  - X in [-42.80, +42.80] (85.60 mm ISO/IEC 7810 ID-1 length)
  - Y in [-27.00, +27.00] (54.00 mm ISO/IEC 7810 ID-1 width)
  - Z in [  0.00,  +3.40] ( 3.40 mm ultra-slim thickness)

Rev C Proto-1 Mechanical Fixes synchronized 1:1 with ecad/voxcard_main/voxcard_main.kicad_pcb (6L 0.80mm POFV):
  1. Dual-sided PEEK RF Windows (Top + Bottom RF_Window_PEEK_Bot directly beneath ANT1 -> zero Al Faraday shielding)
  2. Upgraded 6-Layer 0.80 mm FR-4 PCB stackup (Z = 0.90 .. 1.70 mm) with 0.40 mm standoffs & VPU coupler
  3. Top-Port ST MP34DT06J MEMS footprints (3.0 x 4.0 x 1.00 mm) + 0.20 mm EPDM acoustic rings + U7 DRV2605L MSOP-10
  4. Anti-fallout T-flange retained CNC side controls (Record_Button_Al & Mode_Slider_Al trapped behind +X wall)
  5. 4-point CNC shear registration tabs & pockets locking Top_Lid_Al6061 to Bottom_Tray_Al6061 in X/Y
  6. Exact 0.00 mm Card-on-Dock mating alignment for B.Cu J1 pogo targets & keyed N52 magnets
"""

from build123d import *

# ==============================================================================
# Named Parametric Variables (Zero Magic Literals)
# ==============================================================================
CARD_LEN = 85.60
CARD_WID = 54.00
CARD_THK = 3.40
CARD_CORNER_R = 3.20
WALL_THK = 1.80
FLOOR_THK = 0.50
LID_THK = 0.50
TRAY_TOP_Z = CARD_THK - LID_THK  # 2.90 mm

# Internal Bays & Thermal Partition Rib
RIB_X0 = 1.20
RIB_X1 = 2.70
RIB_NOTCH_Y = 9.00
RIB_NOTCH_Z0 = 0.90
RIB_NOTCH_Z1 = 2.50

# Main 6-Layer 0.80 mm POFV PCB (exact match to KiCad voxcard_main.kicad_pcb: 37.0 x 48.0 x 0.80 mm)
PCB_LEN = 37.00
PCB_WID = 48.00
PCB_THK = 0.80
PCB_CORNER_R = 2.00
PCB_X0 = 3.25   # KiCad X=0 -> Global X=+3.25
PCB_Y0 = 24.00  # KiCad Y=0 -> Global Y=+24.00 (KiCad +Y goes toward Global -Y)
PCB_CX = PCB_X0 + PCB_LEN / 2.0  # +21.75 mm
PCB_CY = 0.00
PCB_Z0 = 0.90
PCB_Z1 = PCB_Z0 + PCB_THK  # 1.70 mm


def kicad_to_global(kx: float, ky: float) -> tuple[float, float]:
    return (PCB_X0 + kx, PCB_Y0 - ky)


# Exact shared coordinates from ecad/generate_rev_c.py
MTG_HOLES_GLOBAL = [
    kicad_to_global(2.50, 2.50),
    kicad_to_global(2.50, 45.50),
    kicad_to_global(34.50, 45.50),
    kicad_to_global(20.00, 2.50),
]
MK1_XY = kicad_to_global(7.00, 5.50)    # (+10.25, +18.50)
MK2_XY = kicad_to_global(7.00, 42.50)   # (+10.25, -18.50)
U1_XY = kicad_to_global(24.50, 20.00)   # (+27.75, +4.00)
U2_XY = kicad_to_global(11.50, 32.00)   # (+14.75, -8.00)
U3_XY = kicad_to_global(28.00, 32.50)   # (+31.25, -8.50)
U4_XY = kicad_to_global(28.00, 40.50)   # (+31.25, -16.50)
U6_XY = kicad_to_global(14.50, 22.00)   # (+17.75, +2.00)
U7_XY = kicad_to_global(5.80, 37.80)    # (+9.05, -13.80)
ANT1_XY = kicad_to_global(31.50, 4.00)  # (+34.75, +20.00)
D1_XY = kicad_to_global(24.50, 5.50)    # (+27.75, +18.50)
SW1_XY = kicad_to_global(34.75, 20.00)  # (+38.00, +4.00)
SW2_XY = kicad_to_global(34.75, 26.50)  # (+38.00, -2.50)
J1_XY = kicad_to_global(15.25, 45.25)   # (+18.50, -21.25)

# Top PEEK RF & Status Window in Top Lid (covers ANT1 + D1 completely)
RF_WIN_X0, RF_WIN_X1 = 26.50, 40.50
RF_WIN_Y0, RF_WIN_Y1 = 13.00, 24.80
RF_WIN_CX = (RF_WIN_X0 + RF_WIN_X1) / 2.0
RF_WIN_CY = (RF_WIN_Y0 + RF_WIN_Y1) / 2.0
RF_WIN_W = RF_WIN_X1 - RF_WIN_X0
RF_WIN_H = RF_WIN_Y1 - RF_WIN_Y0

# Bottom PEEK RF Window directly beneath ANT1 (P0 FIX: eliminates bottom Al ground-plane detuning!)
# Clear of MagSafe steel ring (R_out=23.5 -> min dist 33.2 mm), PCB standoffs, and outer wall!
RF_BOT_X0, RF_BOT_X1 = 30.20, 39.80
RF_BOT_Y0, RF_BOT_Y1 = 13.80, 24.40
RF_BOT_CX = (RF_BOT_X0 + RF_BOT_X1) / 2.0  # +35.00
RF_BOT_CY = (RF_BOT_Y0 + RF_BOT_Y1) / 2.0  # +19.10
RF_BOT_W = RF_BOT_X1 - RF_BOT_X0           # 9.60 mm
RF_BOT_H = RF_BOT_Y1 - RF_BOT_Y0           # 10.60 mm

# 4-Point CNC Lid Alignment Shear Tabs (X, Y, W, H) nested into Z = 2.60 .. 2.90 mm pockets
LID_TABS = [
    (1.95, 18.00, 0.70, 4.00),    # Thermal rib North
    (1.95, -18.00, 0.70, 4.00),   # Thermal rib South
    (-41.90, 0.00, 0.70, 5.00),   # Left perimeter wall center
    (-20.00, -26.10, 5.00, 0.70), # Bottom perimeter wall left
]
LID_TAB_DEPTH = 0.30

# Rear Magnetic Coupling Ring (inlaid flush in bottom floor at Z=0.00..0.20 mm)
MAG_RING_RIN = 20.00
MAG_RING_ROUT = 23.50
MAG_RING_THK = 0.20

# Battery 203840 (40.0 x 38.0 x 2.00 mm)
BAT_W, BAT_H, BAT_T = 40.00, 38.00, 2.00
BAT_CX, BAT_CY = -20.00, 5.00

# Pogo Bezel in Bottom Tray
POGO_BEZ_W, POGO_BEZ_H = 11.20, 3.00


def rounded_prism(w: float, h: float, z0: float, z1: float, r: float, cx: float = 0.0, cy: float = 0.0) -> Solid:
    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(z0)):
            with Locations((cx, cy)):
                RectangleRounded(w, h, r)
        extrude(amount=z1 - z0)
    return bp.part.solid()


# ==============================================================================
# 1. Bottom CNC 6061-T6 Aluminum Unibody Tray (Z = 0.00 .. 2.90 mm)
# ==============================================================================
with BuildPart() as tray_bp:
    with BuildSketch(Plane.XY):
        RectangleRounded(CARD_LEN, CARD_WID, CARD_CORNER_R)
    extrude(amount=TRAY_TOP_Z)

    bottom_edges = tray_bp.edges().filter_by(lambda e: abs(e.center().Z) < 0.05)
    chamfer(bottom_edges, length=0.28)

    # Left Battery + Actuator Cavity (Z = 0.50 .. 2.90 mm)
    left_cav_x0 = -CARD_LEN / 2 + WALL_THK   # -41.00
    left_cav_x1 = RIB_X0                      # +1.20
    left_cav_y0 = -CARD_WID / 2 + WALL_THK   # -25.20
    left_cav_y1 = CARD_WID / 2 - WALL_THK    # +25.20
    with BuildSketch(Plane.XY.offset(FLOOR_THK)):
        with Locations(((left_cav_x0 + left_cav_x1) / 2.0, 0.0)):
            RectangleRounded(left_cav_x1 - left_cav_x0, left_cav_y1 - left_cav_y0, 1.80)
    extrude(amount=TRAY_TOP_Z - FLOOR_THK + 0.1, mode=Mode.SUBTRACT)

    # Right Main 6L PCB Cavity (Z = 0.50 .. 2.90 mm)
    right_cav_x0 = RIB_X1                     # +2.70
    right_cav_x1 = CARD_LEN / 2 - WALL_THK    # +41.00
    with BuildSketch(Plane.XY.offset(FLOOR_THK)):
        with Locations(((right_cav_x0 + right_cav_x1) / 2.0, 0.0)):
            RectangleRounded(right_cav_x1 - right_cav_x0, left_cav_y1 - left_cav_y0, 1.80)
    extrude(amount=TRAY_TOP_Z - FLOOR_THK + 0.1, mode=Mode.SUBTRACT)

    # Cable Pass-Through Notch in Thermal Partition Rib
    with Locations(((RIB_X0 + RIB_X1) / 2.0, 0.0, (RIB_NOTCH_Z0 + RIB_NOTCH_Z1) / 2.0)):
        Box(RIB_X1 - RIB_X0 + 0.4, RIB_NOTCH_Y, RIB_NOTCH_Z1 - RIB_NOTCH_Z0, mode=Mode.SUBTRACT)

    # Integral M1.2 PCB Standoff Bosses (Z = 0.50 .. 0.90 mm for 0.80 mm 6L PCB!)
    for hx, hy in MTG_HOLES_GLOBAL:
        with Locations((hx, hy, (FLOOR_THK + PCB_Z0) / 2.0)):
            Cylinder(radius=1.50, height=PCB_Z0 - FLOOR_THK, mode=Mode.ADD)
        with Locations((hx, hy, (FLOOR_THK + PCB_Z0) / 2.0)):
            Cylinder(radius=0.65, height=PCB_Z0 - FLOOR_THK + 0.2, mode=Mode.SUBTRACT)

    # Rear Inlaid MagSafe Coupling Ring Annular Groove (Z = 0.00 .. 0.20 mm)
    with BuildSketch(Plane.XY):
        Circle(MAG_RING_ROUT)
        Circle(MAG_RING_RIN, mode=Mode.SUBTRACT)
    extrude(amount=MAG_RING_THK, mode=Mode.SUBTRACT)

    # Bottom PEEK RF Antenna Window Aperture directly under ANT1 (P0 FIX: Z = 0.00 .. 0.50 mm!)
    with BuildSketch(Plane.XY):
        with Locations((RF_BOT_CX, RF_BOT_CY)):
            RectangleRounded(RF_BOT_W, RF_BOT_H, 1.50)
    extrude(amount=FLOOR_THK + 0.05, mode=Mode.SUBTRACT)

    # Recessed Pogo Insulator Bezel Cutout in Bottom Floor (Z = 0.00 .. 0.50 mm)
    with BuildSketch(Plane.XY):
        with Locations(J1_XY):
            RectangleRounded(POGO_BEZ_W, POGO_BEZ_H, 0.80)
    extrude(amount=FLOOR_THK + 0.05, mode=Mode.SUBTRACT)

    # 4-Point Precision Lid Shear Alignment Pockets (Z = 2.60 .. 2.90 mm)
    for tx, ty, tw, th in LID_TABS:
        with Locations((tx, ty, TRAY_TOP_Z - LID_TAB_DEPTH / 2.0)):
            Box(tw, th, LID_TAB_DEPTH + 0.05, mode=Mode.SUBTRACT)

    # Side Control Open-Top CNC U-Notch Cutouts on +X Perimeter Wall (Z = 1.65 .. 2.90 mm)
    with Locations((CARD_LEN / 2 - WALL_THK / 2, SW1_XY[1], (1.65 + TRAY_TOP_Z + 0.1) / 2.0)):
        Box(WALL_THK + 0.4, 4.60, (TRAY_TOP_Z + 0.1) - 1.65, mode=Mode.SUBTRACT)
    with Locations((CARD_LEN / 2 - WALL_THK / 2, SW2_XY[1], (1.65 + TRAY_TOP_Z + 0.1) / 2.0)):
        Box(WALL_THK + 0.4, 5.80, (TRAY_TOP_Z + 0.1) - 1.65, mode=Mode.SUBTRACT)

bottom_tray = tray_bp.part.solid()
bottom_tray.label = "Bottom_Tray_Al6061"
bottom_tray.color = Color(0.56, 0.58, 0.62)

# ==============================================================================
# 2. Top CNC 6061-T6 Aluminum Lid with 4-Point Shear Registration Tabs (Z = 2.60 .. 3.40 mm)
# ==============================================================================
with BuildPart() as lid_bp:
    with BuildSketch(Plane.XY.offset(TRAY_TOP_Z)):
        RectangleRounded(CARD_LEN, CARD_WID, CARD_CORNER_R)
    extrude(amount=LID_THK)

    top_edges = lid_bp.edges().filter_by(lambda e: abs(e.center().Z - CARD_THK) < 0.05)
    chamfer(top_edges, length=0.25)

    # Integral CNC Shear Alignment Tabs mating into Bottom_Tray_Al6061 pockets
    for tx, ty, tw, th in LID_TABS:
        with Locations((tx, ty, TRAY_TOP_Z - LID_TAB_DEPTH / 2.0)):
            Box(tw, th, LID_TAB_DEPTH, mode=Mode.ADD)

    # Top PEEK RF Antenna & Status Window Aperture
    with BuildSketch(Plane.XY.offset(TRAY_TOP_Z - 0.05)):
        with Locations((RF_WIN_CX, RF_WIN_CY)):
            RectangleRounded(RF_WIN_W, RF_WIN_H, 1.50)
    extrude(amount=LID_THK + 0.10, mode=Mode.SUBTRACT)

    # Dual Top Acoustic Micro-Ports directly above MK1 & MK2 (1.20 mm dia)
    for mx, my in [MK1_XY, MK2_XY]:
        with Locations((mx, my, TRAY_TOP_Z + LID_THK / 2.0)):
            Cylinder(radius=0.60, height=LID_THK + 0.10, mode=Mode.SUBTRACT)

top_lid = lid_bp.part.solid()
top_lid.label = "Top_Lid_Al6061"
top_lid.color = Color(0.64, 0.66, 0.70)

# ==============================================================================
# 3 & 4. Dual-Sided PEEK Dielectric RF Windows (Top + Bottom under ANT1!)
# ==============================================================================
rf_window = rounded_prism(RF_WIN_W, RF_WIN_H, TRAY_TOP_Z, CARD_THK, 1.50, RF_WIN_CX, RF_WIN_CY)
rf_window.label = "RF_Window_PEEK"
rf_window.color = Color(0.14, 0.16, 0.20)

rf_window_bot = rounded_prism(RF_BOT_W, RF_BOT_H, 0.0, FLOOR_THK, 1.50, RF_BOT_CX, RF_BOT_CY)
rf_window_bot.label = "RF_Window_PEEK_Bot"
rf_window_bot.color = Color(0.14, 0.16, 0.20)

# ==============================================================================
# 5. Rear Inlaid MagSafe Ferritic Steel Ring (Z = 0.00 .. 0.20 mm)
# ==============================================================================
with BuildPart() as magring_bp:
    with BuildSketch(Plane.XY):
        Circle(MAG_RING_ROUT)
        Circle(MAG_RING_RIN, mode=Mode.SUBTRACT)
    extrude(amount=MAG_RING_THK)
magsafe_ring = magring_bp.part.solid()
magsafe_ring.label = "MagSafe_Steel_Ring"
magsafe_ring.color = Color(0.28, 0.30, 0.34)

# ==============================================================================
# 6. Ultra-Slim 203840 LiPo Pouch Cell (40x38x2.0 mm, Z = 0.50 .. 2.50 mm)
# ==============================================================================
battery = rounded_prism(BAT_W, BAT_H, FLOOR_THK, FLOOR_THK + BAT_T, 1.50, BAT_CX, BAT_CY)
battery.label = "LiPo_Battery_203840"
battery.color = Color(0.18, 0.22, 0.28)

# ==============================================================================
# 7. PORON Battery Swelling / Retention Cushion (Z = 2.50 .. 2.90 mm)
# ==============================================================================
poron_pad = rounded_prism(BAT_W - 2.0, BAT_H - 2.0, FLOOR_THK + BAT_T, TRAY_TOP_Z, 1.00, BAT_CX, BAT_CY)
poron_pad.label = "Battery_Poron_Pad"
poron_pad.color = Color(0.12, 0.12, 0.14)

# ==============================================================================
# 8. Coin LRA Haptic Actuator (Dia 8.0 x 2.0 mm, Z = 0.50 .. 2.50 mm)
# ==============================================================================
with BuildPart() as lra_bp:
    with Locations((-28.0, -20.0, FLOOR_THK + 1.00)):
        Cylinder(radius=4.00, height=2.00)
coin_lra = lra_bp.part.solid()
coin_lra.label = "Coin_LRA_Haptic"
coin_lra.color = Color(0.75, 0.72, 0.65)

# ==============================================================================
# 9 & 10. Keyed N52 Magnetic Dock Alignment Magnets (2x Dia 4.0 x 1.8 mm)
# Exact 0.00 mm X/Y mating with VoxDock N52 magnets when docked!
# ==============================================================================
with BuildPart() as mag_l_bp:
    with Locations((-15.0, -21.25, FLOOR_THK + 0.90)):
        Cylinder(radius=2.00, height=1.80)
dock_mag_l = mag_l_bp.part.solid()
dock_mag_l.label = "Dock_Magnet_N52_L"
dock_mag_l.color = Color(0.78, 0.80, 0.84)

with BuildPart() as mag_r_bp:
    with Locations((-4.0, -21.25, FLOOR_THK + 0.90)):
        Cylinder(radius=2.00, height=1.80)
dock_mag_r = mag_r_bp.part.solid()
dock_mag_r.label = "Dock_Magnet_N52_R"
dock_mag_r.color = Color(0.78, 0.80, 0.84)

# ==============================================================================
# 11. Main 6-Layer 0.80mm FR-4 POFV PCB (Z = 0.90 .. 1.70 mm)
# ==============================================================================
with BuildPart() as pcb_bp:
    with BuildSketch(Plane.XY.offset(PCB_Z0)):
        with Locations((PCB_CX, PCB_CY)):
            RectangleRounded(PCB_LEN, PCB_WID, PCB_CORNER_R)
    extrude(amount=PCB_THK)
    for hx, hy in MTG_HOLES_GLOBAL:
        with Locations((hx, hy, PCB_Z0 + PCB_THK / 2.0)):
            Cylinder(radius=0.70, height=PCB_THK + 0.1, mode=Mode.SUBTRACT)
main_pcb = pcb_bp.part.solid()
main_pcb.label = "Main_PCB_6L_FR4"
main_pcb.color = Color(0.11, 0.36, 0.22)

# ==============================================================================
# 12. Populated Major Real-Footprint ICs & Acoustic/RF Packages Seated on PCB (Z = 1.70 .. <=2.80 mm)
# ==============================================================================
ic_specs = [
    ("U1_nRF5340", U1_XY, 7.0, 7.0, 0.85, Color(0.15, 0.15, 0.17)),
    ("U2_nPM1300", U2_XY, 5.0, 5.0, 0.85, Color(0.18, 0.16, 0.16)),
    ("U3_W25N04KW_0", U3_XY, 8.0, 6.0, 0.80, Color(0.16, 0.17, 0.19)),
    ("U4_W25N04KW_1", U4_XY, 8.0, 6.0, 0.80, Color(0.16, 0.17, 0.19)),
    ("MK1_MP34DT06J", MK1_XY, 3.0, 4.0, 1.00, Color(0.76, 0.66, 0.38)),
    ("MK2_MP34DT06J", MK2_XY, 3.0, 4.0, 1.00, Color(0.76, 0.66, 0.38)),
    ("U6_LIS25BA_VPU", U6_XY, 2.5, 2.5, 0.86, Color(0.32, 0.34, 0.38)),
    ("U7_DRV2605L", U7_XY, 3.0, 3.0, 1.10, Color(0.20, 0.20, 0.22)),
    ("ANT1_2450MHz", ANT1_XY, 3.2, 1.6, 1.10, Color(0.86, 0.84, 0.78)),
]
ic_solids = []
for name, (ix, iy), iw, ih, iz, col in ic_specs:
    with BuildPart() as ic_bp:
        with Locations((ix, iy, PCB_Z1 + iz / 2.0)):
            Box(iw, ih, iz)
    s = ic_bp.part.solid()
    s.label = name
    s.color = col
    ic_solids.append(s)

# ==============================================================================
# 13. Silicone Thermal Interface Pad (TIM) bridging U2 PMIC to Top Lid (Z=2.55..2.90)
# ==============================================================================
with BuildPart() as tim_bp:
    with Locations((U2_XY[0], U2_XY[1], (PCB_Z1 + 0.85 + TRAY_TOP_Z) / 2.0)):
        Box(4.8, 4.8, TRAY_TOP_Z - (PCB_Z1 + 0.85))
tim_pad = tim_bp.part.solid()
tim_pad.label = "PMIC_Thermal_TIM_Pad"
tim_pad.color = Color(0.30, 0.58, 0.82)

# ==============================================================================
# 14 & 15. Acoustic Sealing Gaskets (MK1 & MK2 -> Top Lid, Z=2.70..2.90) + VPU Coupler (Z=0.50..0.90)
# ==============================================================================
gasket_solids = []
for g_idx, (mx, my) in enumerate([MK1_XY, MK2_XY], 1):
    with BuildPart() as g_bp:
        with BuildSketch(Plane.XY.offset(PCB_Z1 + 1.00)):
            with Locations((mx, my)):
                Circle(1.25)
                Circle(0.60, mode=Mode.SUBTRACT)
        extrude(amount=TRAY_TOP_Z - (PCB_Z1 + 1.00))
    gs = g_bp.part.solid()
    gs.label = f"Acoustic_Gasket_MK{g_idx}"
    gs.color = Color(0.18, 0.18, 0.20)
    gasket_solids.append(gs)

with BuildPart() as vpu_pad_bp:
    with Locations((U6_XY[0], U6_XY[1], (FLOOR_THK + PCB_Z0) / 2.0)):
        Box(2.8, 2.8, PCB_Z0 - FLOOR_THK)
vpu_coupler = vpu_pad_bp.part.solid()
vpu_coupler.label = "VPU_Silicone_Acoustic_Coupler"
vpu_coupler.color = Color(0.82, 0.36, 0.28)

# ==============================================================================
# 16. Recessed Insulated 4-Pin Pogo Bezel (Z = 0.00 .. 0.90 mm -> meets B.Cu J1 pads!)
# ==============================================================================
with BuildPart() as pogo_bp:
    with BuildSketch(Plane.XY):
        with Locations(J1_XY):
            RectangleRounded(POGO_BEZ_W, POGO_BEZ_H, 0.80)
    extrude(amount=PCB_Z0)
    for dx in (-3.81, -1.27, 1.27, 3.81):
        with Locations((J1_XY[0] + dx, J1_XY[1], 0.20)):
            Cylinder(radius=0.68, height=0.42, mode=Mode.SUBTRACT)
pogo_bezel = pogo_bp.part.solid()
pogo_bezel.label = "Pogo_Bezel_PEEK"
pogo_bezel.color = Color(0.14, 0.15, 0.18)

# ==============================================================================
# 17 & 18. Anti-Fallout T-Flange Retained CNC Side Controls (P0 FIX!)
# Outer boss sits flush in +X U-notch (X=41.00..42.80); integral inner retention flange
# (X=40.40..41.00) is wider than the U-notch opening so neither control can slide out!
# ==============================================================================
with BuildPart() as btn_bp:
    with Locations((CARD_LEN / 2 - WALL_THK / 2, SW1_XY[1], 1.65 + 0.575)):
        Box(WALL_THK, 4.20, 1.15)
    with Locations((CARD_LEN / 2 - WALL_THK - 0.30, SW1_XY[1], 1.65 + 0.575)):
        Box(0.60, 5.40, 1.15, mode=Mode.ADD)
rec_button = btn_bp.part.solid()
rec_button.label = "Record_Button_Al"
rec_button.color = Color(0.84, 0.24, 0.20)

with BuildPart() as sld_bp:
    with Locations((CARD_LEN / 2 - WALL_THK / 2, SW2_XY[1], 1.65 + 0.575)):
        Box(WALL_THK, 5.40, 1.15)
    with Locations((CARD_LEN / 2 - WALL_THK - 0.30, SW2_XY[1], 1.65 + 0.575)):
        Box(0.60, 6.60, 1.15, mode=Mode.ADD)
mode_slider = sld_bp.part.solid()
mode_slider.label = "Mode_Slider_Al"
mode_slider.color = Color(0.26, 0.28, 0.32)

# Assemble into labeled multi-solid Compound (indices 0 & 1 = outer enclosure shell)
all_solids = [
    bottom_tray,
    top_lid,
    rf_window,
    rf_window_bot,
    magsafe_ring,
    battery,
    poron_pad,
    coin_lra,
    dock_mag_l,
    dock_mag_r,
    main_pcb,
    *ic_solids,
    tim_pad,
    *gasket_solids,
    vpu_coupler,
    pogo_bezel,
    rec_button,
    mode_slider,
]

model = Compound(children=all_solids, label="VoxCard_RevC_Assembly")
result = model
