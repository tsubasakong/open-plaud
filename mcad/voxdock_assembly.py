#!/usr/bin/env python3
"""
VoxDock Rev A — Companion Magnetic USB-C Charging & Data Offload Dock (Build123d / OpenCASCADE)

Dimensions: 58.00 x 22.00 x 9.50 mm CNC 6061-T6 aluminum base + TPU elastomer cradle
Synchronized with ecad/voxdock/voxdock.kicad_pcb (50.00 x 16.00 x 1.60 mm 2-layer PCB):
  - 2x M2 mounting posts at KiCad X = 4.0, 46.0 -> Global X = -21.0, +21.0
  - USB-C 2.0 cutout on -X end matching J1 (KiCad X = 11.0 -> Global X = -14.0)
  - 4x Spring-loaded gold pogo pins at 2.54mm pitch matching VoxCard J1 bezel
  - 2x Keyed N52 alignment magnets (Dia 4.0 x 2.0 mm) mating VoxCard N52 magnets
"""

from build123d import *

# Named Parametric Variables
DOCK_LEN = 58.00
DOCK_WID = 22.00
DOCK_HGT = 9.50
DOCK_R = 3.20
WALL = 2.00
BASE_FLOOR = 1.60

PCB_LEN = 50.00
PCB_WID = 16.00
PCB_THK = 1.60
PCB_Z0 = 2.60
PCB_Z1 = PCB_Z0 + PCB_THK  # 4.20 mm

TOP_COVER_Z0 = 7.50
TOP_COVER_H = DOCK_HGT - TOP_COVER_Z0  # 2.00 mm


def rounded_prism(w: float, h: float, z0: float, z1: float, r: float, cx: float = 0.0, cy: float = 0.0) -> Solid:
    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(z0)):
            with Locations((cx, cy)):
                RectangleRounded(w, h, r)
        extrude(amount=z1 - z0)
    return bp.part.solid()


# 1. CNC 6061-T6 Aluminum Lower Housing (Z = 0.00 .. 7.50 mm)
with BuildPart() as base_bp:
    with BuildSketch(Plane.XY):
        RectangleRounded(DOCK_LEN, DOCK_WID, DOCK_R)
    extrude(amount=TOP_COVER_Z0)

    bottom_edges = base_bp.edges().filter_by(lambda e: abs(e.center().Z) < 0.05)
    chamfer(bottom_edges, length=0.45)

    # Internal PCB pocket (52.0 x 17.6 mm, Z = 1.60 .. 7.50 mm)
    with BuildSketch(Plane.XY.offset(BASE_FLOOR)):
        RectangleRounded(DOCK_LEN - 2 * WALL, DOCK_WID - 2 * WALL, 2.00)
    extrude(amount=TOP_COVER_Z0 - BASE_FLOOR + 0.1, mode=Mode.SUBTRACT)

    # 2x M2 PCB Standoff Bosses at X = -21.0, +21.0 (Z = 1.60 .. 2.60 mm)
    for mx in (-21.0, 21.0):
        with Locations((mx, 0.0, (BASE_FLOOR + PCB_Z0) / 2.0)):
            Cylinder(radius=2.20, height=PCB_Z0 - BASE_FLOOR, mode=Mode.ADD)
        with Locations((mx, 0.0, (BASE_FLOOR + PCB_Z0) / 2.0)):
            Cylinder(radius=1.05, height=PCB_Z0 - BASE_FLOOR + 0.2, mode=Mode.SUBTRACT)

    # USB-C Receptacle Cutout on -X end wall (9.2 x 3.6 mm oval/rect centered at Z = 5.6 mm)
    with BuildSketch(Plane.YZ.offset(-DOCK_LEN / 2 - 0.1)):
        with Locations((0.0, PCB_Z1 + 1.40)):
            RectangleRounded(9.20, 3.60, 1.40)
    extrude(amount=WALL + 1.5, mode=Mode.SUBTRACT)

dock_base = base_bp.part.solid()
dock_base.label = "VoxDock_Base_Al6061"
dock_base.color = Color(0.56, 0.58, 0.62)

# 2. Elastomer Top Cradle Plate (Z = 7.50 .. 9.50 mm, with pogo pin + LED apertures)
with BuildPart() as cradle_bp:
    with BuildSketch(Plane.XY.offset(TOP_COVER_Z0)):
        RectangleRounded(DOCK_LEN, DOCK_WID, DOCK_R)
    extrude(amount=TOP_COVER_H)

    top_edges = cradle_bp.edges().filter_by(lambda e: abs(e.center().Z - DOCK_HGT) < 0.05)
    chamfer(top_edges, length=0.40)

    # Recessed Card Alignment Cradle Groove on Top (0.60 mm deep -> Z = 8.90 .. 9.50 mm,
    # leaving 0.20 mm elastomer skin protecting magnets from scratching VoxCard aluminum!)
    with BuildSketch(Plane.XY.offset(DOCK_HGT - 0.60)):
        RectangleRounded(DOCK_LEN - 6.0, 10.0, 1.50)
    extrude(amount=0.65, mode=Mode.SUBTRACT)

    # 4x Pogo Pin Pass-Through Bores (aligned to VoxDock J2 at X = +15.75, Y = -3.81..+3.81)
    for dy in (-3.81, -1.27, 1.27, 3.81):
        with Locations((15.75, dy, TOP_COVER_Z0 + TOP_COVER_H / 2.0)):
            Cylinder(radius=0.55, height=TOP_COVER_H + 0.2, mode=Mode.SUBTRACT)

    # 2x Keyed N52 Magnet Blind Pockets (bottom of cradle, Z = 7.50 .. 8.70 mm, roof at Z = 8.70)
    for mx in (-8.0, 3.0):
        with Locations((mx, 0.0, TOP_COVER_Z0 + 0.60)):
            Cylinder(radius=2.00, height=1.20, mode=Mode.SUBTRACT)

dock_cradle = cradle_bp.part.solid()
dock_cradle.label = "VoxDock_Cradle_TPU"
dock_cradle.color = Color(0.16, 0.18, 0.22)

# 3. VoxDock 2-Layer 1.60 mm FR-4 PCB (50.0 x 16.0 x 1.60 mm, Z = 2.60 .. 4.20 mm)
with BuildPart() as dpcb_bp:
    with BuildSketch(Plane.XY.offset(PCB_Z0)):
        RectangleRounded(PCB_LEN, PCB_WID, 2.00)
    extrude(amount=PCB_THK)
    for mx in (-21.0, 21.0):
        with Locations((mx, 0.0, PCB_Z0 + PCB_THK / 2.0)):
            Cylinder(radius=1.10, height=PCB_THK + 0.1, mode=Mode.SUBTRACT)
dock_pcb = dpcb_bp.part.solid()
dock_pcb.label = "VoxDock_PCB_2L_FR4"
dock_pcb.color = Color(0.11, 0.36, 0.22)

# 4. USB-C 2.0 Metal Receptacle Shell (Z = 4.20 .. 7.36 mm, protruding flush to -X cutout)
with BuildPart() as usbc_bp:
    with Locations((-22.0, 0.0, PCB_Z1 + 1.58)):
        Box(8.90, 8.94, 3.16)
usbc_shell = usbc_bp.part.solid()
usbc_shell.label = "USB_C_Receptacle"
usbc_shell.color = Color(0.76, 0.78, 0.80)

# 5-8. Four Gold Spring-Loaded Pogo Pins (seated on PCB Z = 4.20 mm -> rising to Z = 9.40 mm)
pogo_pins = []
for idx, dy in enumerate((-3.81, -1.27, 1.27, 3.81), 1):
    with BuildPart() as pin_bp:
        with Locations((15.75, dy, (PCB_Z1 + DOCK_HGT - 0.10) / 2.0)):
            Cylinder(radius=0.55, height=(DOCK_HGT - 0.10) - PCB_Z1)
    ps = pin_bp.part.solid()
    ps.label = f"Pogo_Pin_{idx}"
    ps.color = Color(0.88, 0.72, 0.26)
    pogo_pins.append(ps)

# 9 & 10. Keyed N52 Alignment Magnets inside Cradle Pockets (Z = 7.50 .. 8.70 mm)
dock_mags = []
for tag, mx in [("N52_Key_L", -8.0), ("N52_Key_R", 3.0)]:
    with BuildPart() as mp:
        with Locations((mx, 0.0, TOP_COVER_Z0 + 0.60)):
            Cylinder(radius=2.00, height=1.20)
    ms = mp.part.solid()
    ms.label = f"VoxDock_Magnet_{tag}"
    ms.color = Color(0.78, 0.80, 0.84)
    dock_mags.append(ms)

all_dock_solids = [
    dock_base,
    dock_cradle,
    dock_pcb,
    usbc_shell,
    *pogo_pins,
    *dock_mags,
]

model = Compound(children=all_dock_solids, label="VoxDock_RevA_Assembly")
result = model
