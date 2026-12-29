#!/usr/bin/env python3
"""VoxCard Rev D case: every mechanical part of the card, built around the real circuit board.

Coordinates: origin at the centre of the card's back face, X right (85.6 mm), Y up (54 mm), Z towards the front (3.4 mm).
Part positions, holes and heights come from the KiCad board through board_data.py; nothing about the board is retyped here.

What changed from Rev C, and why
  - The antenna corner is plastic on all sides (polycarbonate with 20 % glass). An aluminium wall next to the antenna
    left under 1 % radiated power.
  - The board sits 0.2 mm lower, giving 1.37 mm above it, and the lid is hollowed over the two switches and the vibration sensor.
  - Six M1.2 screws hold the lid, so the battery can be replaced without breaking a glue joint.
  - Pillars pass through the board, locate it and ground the case on bare copper rings.
  - The lid's sound holes sit over the microphones' real ports, 0.97 mm off the package centre.
  - Dock magnets sit either side of the contacts, and the contact holes go right through.
  - A cross rib and a thicker lid protect the battery from a thumb press.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import List, Tuple

from build123d import (Align, Box, BuildPart, BuildSketch, Circle, Color, Compound, Cylinder, Locations, Mode, Plane, Polygon, RectangleRounded, Solid,
                       chamfer, extrude)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import board_data  # noqa: E402

BOARD = board_data.load("main")
P = BOARD.parts

# ---- Overall -----------------------------------------------------------------------------------
CARD_LEN, CARD_WID, CARD_THK, CARD_R = 85.60, 54.00, 3.40, 3.20
WALL, FLOOR, LID = 1.80, 0.50, 0.50
TRAY_TOP = CARD_THK - LID                                   # 2.90, where lid meets tray
IN_X, IN_Y = CARD_LEN / 2 - WALL, CARD_WID / 2 - WALL        # inner faces of the walls: 41.0 and 25.2
RIB_X0, RIB_X1 = 1.20, 2.70                                  # wall between battery and board
WIRE_NOTCH_Y = 6.0                                           # half width of the opening for battery and motor wires
PCB_Z0 = 0.70
PCB_Z1 = PCB_Z0 + BOARD.thickness                            # 1.53, component side
HEADROOM = TRAY_TOP - PCB_Z1                                 # 1.37

# ---- Plastic antenna corner ----------------------------------------------------------------------
RF_X, RF_Y = 26.0, 13.0                                      # everything beyond both lines is plastic
LAP = 2.0                                                    # overlap of the glued joint
LAP_AL, TONGUE = 0.25, 0.35                                  # metal and plastic thickness at the joint
WALL_TONGUE = 0.90                                           # plastic takes the inner half of the wall at the joint

# ---- Screws and pillars --------------------------------------------------------------------------
PILLARS = [(P[f"H{i}"].x, P[f"H{i}"].y) for i in range(1, 5)]
POSTS = [(-39.40, 23.60), (-39.40, -23.60)]                  # two more screws at the battery end
SCREW_SEAT = 2.95                                            # underside of the screw head
SCREW_HEAD_D, SCREW_HEAD_H, SCREW_LEN = 2.35, 0.35, 2.00     # M1.2 x 2 ultra-thin head
PILLAR_D, PILLAR_TOP, SHOULDER_D = 2.20, 2.50, 3.50
TAP_D, TAP_BOTTOM = 0.95, 0.65                               # M1.2 x 0.25 tapping drill
WASHER_T = 0.25                                              # silicone washer between lid and board, fitted height on a board of the ordered thickness
WASHER_SHEETS = (0.30, 0.40)                                 # what it is cut from: the first for boards at least as thick as ordered, the second for thinner ones

# ---- Microphones (Syntiant SPK0641HT4H-1 datasheet Rev D-1, page 7: hole 1.03 mm from the edge at pins 2 and 3) ----
MIC_PORT = 0.97


def _port(ref: str) -> Tuple[float, float]:
    m = P[ref]
    ax = m.pads["2"][0] + m.pads["3"][0] - m.pads["1"][0] - m.pads["4"][0]
    ay = m.pads["2"][1] + m.pads["3"][1] - m.pads["1"][1] - m.pads["4"][1]
    n = math.hypot(ax, ay)
    return m.x + MIC_PORT * ax / n, m.y + MIC_PORT * ay / n


MIC_PORTS = [_port("MK1"), _port("MK2")]
MIC_HOLE_D, GASKET_ID, GASKET_OD = 1.30, 1.20, 2.40          # the maker wants 1.0 to 1.5 mm in the case and at least 1.0 mm in the seal
MIC_LEAST = 0.90                                             # body height 1.00 +/-0.10 mm. The part's own height is the most
GASKET_T = 0.80                                              # soft foam as bought

# ---- Vibration sensor (Goertek SDV01-003 datasheet 1.2, figures 4 and 5) ------------------------------------
VIB = P["U6"]
VENT_X = VIB.x + math.copysign(0.73, VIB.pads["2"][0] - VIB.x)     # the vent hole in its lid, on the side of pads 1 to 3
SEAL_D, SEAL_T = 2.00, 0.07                                  # tape dot that closes the hole after soldering
HOLLOW = 0.25                                                # how deep the lid is hollowed over the tallest parts
HOLLOW_BTN = 0.28                                            # over the record switch, the tallest of all: it must fit on a 0.93 mm board too. Leaves 0.22 mm of metal

# ---- Battery bay ---------------------------------------------------------------------------------
BAT_W, BAT_H, BAT_T = 37.50, 38.00, 2.00                      # largest pack that fits, tape and label included
BAT_X, BAT_Y = -18.65, 5.00
LID_PAD = 0.10                                               # extra lid thickness over the battery
CROSS_RIB = (-15.60, -14.40, -2.00)                          # Y from, Y to, X to
MOTOR_X, MOTOR_Y, MOTOR_D, MOTOR_T = -28.00, -20.40, 8.10, 2.30            # Vybronics VCLP0820B004L, 2.1 +/-0.1 mm, on its own 0.1 mm tape

# ---- Dock contacts, magnets, phone ring --------------------------------------------------------------
CONTACTS = [P["J1"].pads[str(i)] for i in range(1, 5)]
J1_X, J1_Y = P["J1"].x, P["J1"].y
CONTACT_HOLE_D = 1.90                                        # dock plunger is 1.07
MAGNETS = [(J1_X - 10.0, J1_Y), (J1_X + 10.0, J1_Y)]
MAGNET_D, MAGNET_T = 5.00, 2.00
RING_RI, RING_RO, RING_T, RING_GLUE = 23.00, 26.00, 0.20, 0.05
RING_GAP = (-72.0, -44.0)                                    # degrees; open where the magnet and contacts sit

# ---- Side controls ---------------------------------------------------------------------------------
BTN, SLD = P["SW1"], P["SW2"]
CTRL_Z0 = 1.40                                               # bottom of the slots in the wall, below the board's top
BTN_STEM, SLD_STEM = 4.20, 4.00                              # visible lengths along Y
SLIDE_TRAVEL = 1.60
SLD_AT = SLD.y + SLIDE_TRAVEL / 2                            # the slider is drawn at one end of its travel
FLANGE_T = 0.45

AL, AL_LID = Color(0.56, 0.58, 0.62), Color(0.64, 0.66, 0.70)
PLASTIC, DARK = Color(0.14, 0.16, 0.20), Color(0.18, 0.18, 0.20)
CUT = Mode.SUBTRACT
FAR = 60.0


def _slab(x0: float, y0: float, x1: float, y1: float, z0: float, z1: float, mode: Mode = Mode.ADD) -> None:
    with Locations(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)):
        Box(x1 - x0, y1 - y0, z1 - z0, mode=mode)


def _rod(x: float, y: float, d: float, z0: float, z1: float, mode: Mode = Mode.ADD) -> None:
    with Locations((x, y, z0)):
        Cylinder(d / 2, z1 - z0, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=mode)


def _rounded(w: float, h: float, r: float, z0: float, z1: float, cx: float = 0.0, cy: float = 0.0, mode: Mode = Mode.ADD) -> None:
    with BuildSketch(Plane.XY.offset(z0)) as sk:
        with Locations((cx, cy)):
            RectangleRounded(w, h, r)
    extrude(sk.sketch, amount=z1 - z0, mode=mode)            # passed by name: build123d only links sketches made in the same function


def _only(shape, label: str, color: Color) -> Solid:
    """Names a finished part and insists that it came out as a single piece."""
    solids = sorted(shape.solids(), key=lambda s: -s.volume)
    if len(solids) > 1 and solids[1].volume > 1e-4:
        raise ValueError(f"{label}: came out in {len(solids)} pieces, volumes {[round(s.volume, 4) for s in solids[:4]]}")
    solids[0].label, solids[0].color = label, color
    return solids[0]


def _c_ring(z0: float, z1: float, ri: float, ro: float) -> Solid:
    a0, a1 = (math.radians(a) for a in RING_GAP)
    mid = (a0 + a1) / 2
    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(z0)):
            Circle(ro)
            Circle(ri, mode=CUT)
            Polygon((0, 0), (FAR * math.cos(a0), FAR * math.sin(a0)), (1.4 * FAR * math.cos(mid), 1.4 * FAR * math.sin(mid)), (FAR * math.cos(a1), FAR * math.sin(a1)), align=None, mode=CUT)
        extrude(amount=z1 - z0)
    return bp.part.solids()[0]


# =================================================================================================
# Tray and lid, first as if one material, then split at the antenna corner
# =================================================================================================
with BuildPart() as _tray:
    _rounded(CARD_LEN, CARD_WID, CARD_R, 0.0, TRAY_TOP)
    chamfer(_tray.edges().filter_by(lambda e: abs(e.center().Z) < 0.01), length=0.28)
    _rounded(RIB_X0 + IN_X, 2 * IN_Y, 1.5, FLOOR, TRAY_TOP + 0.1, (RIB_X0 - IN_X) / 2, 0.0, CUT)
    _rounded(IN_X - RIB_X1, 2 * IN_Y, 1.5, FLOOR, TRAY_TOP + 0.1, (RIB_X1 + IN_X) / 2, 0.0, CUT)
    _slab(RIB_X0 - 0.1, -WIRE_NOTCH_Y, RIB_X1 + 0.1, WIRE_NOTCH_Y, 0.90, TRAY_TOP + 0.1, CUT)
    _slab(-IN_X - 0.1, CROSS_RIB[0], CROSS_RIB[2], CROSS_RIB[1], FLOOR - 0.1, TRAY_TOP)
    for _x, _y in PILLARS:
        _rod(_x, _y, SHOULDER_D, FLOOR - 0.1, PCB_Z0)
        _rod(_x, _y, PILLAR_D, FLOOR - 0.1, PILLAR_TOP)
    for _x, _y in POSTS:
        _rod(_x, _y, 3.90, PILLAR_TOP, TRAY_TOP + 0.1, CUT)                        # room for the lid's boss
        _rod(_x, _y, 3.20, FLOOR - 0.1, PILLAR_TOP)
    for _x, _y in PILLARS + POSTS:
        _rod(_x, _y, TAP_D, TAP_BOTTOM, PILLAR_TOP + 0.1, CUT)
    _rounded(11.40, 4.00, 1.0, -0.1, FLOOR + 0.1, J1_X, J1_Y, CUT)                 # window for the contact bezel
    # Side controls: a slot through the wall and a wider recess inside it for the flange that keeps each control in.
    for _y, _slot, _recess in ((BTN.y, BTN_STEM + 0.30, BTN_STEM + 2.0), (SLD.y, SLD_STEM + SLIDE_TRAVEL + 0.30, SLD_STEM + 3 * SLIDE_TRAVEL + 1.20)):
        _slab(IN_X - 0.1, _y - _slot / 2, CARD_LEN / 2 + 0.1, _y + _slot / 2, CTRL_Z0, TRAY_TOP + 0.1, CUT)
        _slab(IN_X - 0.1, _y - _recess / 2, IN_X + FLANGE_T + 0.15, _y + _recess / 2, CTRL_Z0, TRAY_TOP + 0.1, CUT)

with BuildPart() as _lid:
    _rounded(CARD_LEN, CARD_WID, CARD_R, TRAY_TOP, CARD_THK)
    chamfer(_lid.edges().filter_by(lambda e: abs(e.center().Z - CARD_THK) < 0.01), length=0.25)
    _slab(BAT_X - BAT_W / 2, BAT_Y - BAT_H / 2, BAT_X + BAT_W / 2, BAT_Y + BAT_H / 2, TRAY_TOP - LID_PAD, TRAY_TOP + 0.1)
    for _x, _y in PILLARS:
        _rod(_x, _y, 3.50, PCB_Z1 + WASHER_T, TRAY_TOP + 0.1)
        _rod(_x, _y, PILLAR_D + 0.20, PCB_Z1 + WASHER_T - 0.1, PILLAR_TOP, CUT)
    for _x, _y in POSTS:
        _rod(_x, _y, 3.50, PILLAR_TOP, TRAY_TOP + 0.1)
    for _x, _y in PILLARS + POSTS:
        _rod(_x, _y, 1.35, PILLAR_TOP - 0.1, CARD_THK + 0.1, CUT)
        _rod(_x, _y, SCREW_HEAD_D + 0.25, SCREW_SEAT, CARD_THK + 0.1, CUT)
    for _x, _y in MIC_PORTS:
        _rod(_x, _y, MIC_HOLE_D, TRAY_TOP - 0.1, CARD_THK + 0.1, CUT)
    _rod(P["D1"].x, P["D1"].y, 1.60, TRAY_TOP - 0.1, CARD_THK + 0.1, CUT)
    for _s, _deep in ((BTN, HOLLOW_BTN), (SLD, HOLLOW)):                            # hollows over the two switches
        _slab(_s.box[0] - 0.3, _s.box[1] - 0.6, IN_X, _s.box[3] + 0.6, TRAY_TOP - 0.1, TRAY_TOP + _deep, CUT)   # deep enough for the tallest switch on a 0.93 mm board
    _slab(VIB.box[0] - 0.3, VIB.box[1] - 0.3, VIB.box[2] + 0.3, VIB.box[3] + 0.3, TRAY_TOP - 0.1, TRAY_TOP + HOLLOW, CUT)   # and over the vibration sensor

_tongue_top = LAP_AL + TONGUE                                # 0.60, just below the board
with BuildPart() as _claim_t:                                # what the plastic takes out of the tray
    _slab(RF_X, RF_Y, FAR, FAR, -0.1, TRAY_TOP + 0.1)
    _slab(RF_X - LAP, RF_Y - LAP, IN_X, IN_Y, LAP_AL, _tongue_top)
    _slab(RF_X - 3.0, IN_Y - 0.01, RF_X + 0.1, IN_Y + WALL_TONGUE, LAP_AL, TRAY_TOP + 0.1)
    _slab(IN_X - 0.01, RF_Y - LAP, IN_X + WALL_TONGUE, RF_Y + 0.1, LAP_AL, TRAY_TOP + 0.1)
with BuildPart() as _tongue_t:                               # the tongue is thicker than the floor it replaces
    _slab(RF_X - LAP, RF_Y - LAP, IN_X, IN_Y, LAP_AL, _tongue_top)
    _slab(RF_X + 0.01, RF_Y + 0.01, FAR, FAR, -0.1, TRAY_TOP + 0.1, CUT)
with BuildPart() as _claim_l:
    _slab(RF_X, RF_Y, FAR, FAR, TRAY_TOP - 0.6, CARD_THK + 0.1)
    _slab(RF_X - LAP, RF_Y - LAP, IN_X, IN_Y, TRAY_TOP - 0.6, CARD_THK - LAP_AL)
with BuildPart() as _tongue_l:                               # reaches 0.10 mm below the lid, over parts no taller than 1.0
    _slab(RF_X - LAP, RF_Y - LAP, IN_X - 0.1, IN_Y - 0.1, CARD_THK - LAP_AL - TONGUE, CARD_THK - LAP_AL)
    _slab(RF_X + 0.01, RF_Y + 0.01, FAR, FAR, TRAY_TOP - 0.6, TRAY_TOP, CUT)

ANT = P["ANT1"]
SNAP = (28.5, 38.0)
with BuildPart() as _lip:                                    # no screw fits at the antenna, so a lip with a snap bead holds that corner
    _slab(SNAP[0], IN_Y - 0.70, SNAP[1], IN_Y - 0.10, 1.90, TRAY_TOP + 0.05)
    _slab(SNAP[0] + 2.0, IN_Y - 0.15, SNAP[1] - 2.0, IN_Y + 0.12, 2.15, 2.40)
with BuildPart() as _groove:
    _slab(SNAP[0] + 1.8, IN_Y - 0.10, SNAP[1] - 1.8, IN_Y + 0.20, 2.10, 2.45)
with BuildPart() as _ant_pocket:
    _slab(ANT.box[0] - 0.4, ANT.box[1] - 0.4, ANT.box[2] + 0.4, ANT.box[3] + 0.4, TRAY_TOP - 0.2, TRAY_TOP + 0.15)

bottom_tray = _only(_tray.part - _claim_t.part - _c_ring(-0.1, RING_T + RING_GLUE, RING_RI - 0.05, RING_RO + 0.05), "Bottom_Tray_Al6061", AL)
tray_corner = _only((_tray.part & _claim_t.part) + _tongue_t.part - _groove.part, "Tray_Corner_Plastic", PLASTIC)
top_lid = _only(_lid.part - _claim_l.part, "Top_Lid_Al6061", AL_LID)
lid_corner = _only((_lid.part & _claim_l.part) + _tongue_l.part + _lip.part - _ant_pocket.part, "Lid_Corner_Plastic", PLASTIC)

# =================================================================================================
# Board and everything on it, each part at the tallest its maker allows
# =================================================================================================
with BuildPart() as _b:
    _x0, _y0, _x1, _y1 = BOARD.outline
    _rounded(_x1 - _x0, _y1 - _y0, 2.0, PCB_Z0, PCB_Z1, (_x0 + _x1) / 2, (_y0 + _y1) / 2)
    for _x, _y in PILLARS:
        _rod(_x, _y, 2.50, PCB_Z0 - 0.1, PCB_Z1 + 0.1, CUT)
    for _x, _y in MAGNETS:
        _rod(_x, _y, 5.60, PCB_Z0 - 0.1, PCB_Z1 + 0.1, CUT)
        _slab(_x - 2.80, _y0 - 1.0, _x + 2.80, _y, PCB_Z0 - 0.1, PCB_Z1 + 0.1, CUT)
main_pcb = _only(_b.part, "Main_PCB_6L_FR4", Color(0.11, 0.36, 0.22))

NAMES = {"U1": "U1_nRF5340", "U2": "U2_nPM1300", "U3": "U3_GD5F8GM8", "U5": "U5_TPS7A20", "U6": "U6_SDV01_003", "U7": "U7_DRV2605L",
         "U8": "U8_USBLC6", "U9": "U9_SN74LVC1G3157", "MK1": "MK1_SPK0641HT4H", "MK2": "MK2_SPK0641HT4H", "ANT1": "ANT1_2450AT18D0100", "D1": "D1_Status_LED", "SW1": "SW1_EVQP7J01P", "SW2": "SW2_MSK12C02"}
LOOK = {"MK": Color(0.76, 0.66, 0.38), "AN": Color(0.86, 0.84, 0.78), "SW": Color(0.72, 0.73, 0.75), "D": Color(0.90, 0.92, 0.88), "L": Color(0.35, 0.35, 0.37),
        "C": Color(0.74, 0.62, 0.48), "Y": Color(0.80, 0.80, 0.78)}


def _body(p: board_data.Placed) -> Solid:
    """The part as a plain block. The two switches get their moving tip as a second, lower block."""
    x0, y0, x1, y1 = p.box
    blocks = [(x0, y0, x1, y1, p.height)]
    if p.ref == "SW1":                                       # knob 1.7 wide, up to 1.25 above the board (Panasonic drawing no. 1)
        blocks = [(x0, y0, p.x + 1.45, y1, p.height), (p.x + 1.45, p.y - 0.85, x1, p.y + 0.85, 1.25)]
    elif p.ref == "SW2":
        blocks = [(x0, y0, p.x + 1.40, y1, p.height), (p.x + 1.40, SLD_AT - 0.65, x1, SLD_AT + 0.65, 1.10)]
    with BuildPart() as b:
        for bx0, by0, bx1, by1, h in blocks:
            _slab(bx0, by0, bx1, by1, PCB_Z1, PCB_Z1 + h)
    return _only(b.part, NAMES.get(p.ref, p.ref), LOOK.get(p.ref[:2], LOOK.get(p.ref[:1], Color(0.15, 0.15, 0.17))))


ic_solids = [_body(p) for p in P.values() if p.top and p.height > 0 and p.ref != "J2"]

# =================================================================================================
# Loose parts
# =================================================================================================


def _part(label: str, color: Color, *steps) -> Solid:
    with BuildPart() as b:
        for step in steps:
            step()
    return _only(b.part, label, color)


battery = _part("LiPo_Battery", Color(0.18, 0.22, 0.28), lambda: _rounded(BAT_W, BAT_H, 1.5, FLOOR, FLOOR + BAT_T, BAT_X, BAT_Y))
battery_foam = _part("Battery_Foam", Color(0.12, 0.12, 0.14), lambda: _rounded(BAT_W - 2, BAT_H - 2, 1.0, FLOOR + BAT_T, TRAY_TOP - LID_PAD, BAT_X, BAT_Y))
motor = _part("Vibration_Motor", Color(0.75, 0.72, 0.65), lambda: _rod(MOTOR_X, MOTOR_Y, MOTOR_D, FLOOR, FLOOR + MOTOR_T))
magsafe_ring = _only(_c_ring(0.0, RING_T, RING_RI, RING_RO), "MagSafe_Steel_Ring", Color(0.28, 0.30, 0.34))
dock_magnets = [_part(f"Dock_Magnet_{t}", Color(0.78, 0.80, 0.84), lambda q=q: _rod(q[0], q[1], MAGNET_D, FLOOR, FLOOR + MAGNET_T)) for t, q in zip("LR", MAGNETS)]


def _bezel() -> None:                                        # a plug in the floor, trapped by an inner flange under the board
    _rounded(11.20, 3.80, 0.9, 0.0, FLOOR, J1_X, J1_Y)
    _rounded(12.60, 5.00, 0.9, FLOOR, PCB_Z0, J1_X, J1_Y)
    for x, y in CONTACTS:
        _rod(x, y, CONTACT_HOLE_D, -0.1, PCB_Z0 + 0.1, CUT)


contact_bezel = _part("Contact_Bezel", PLASTIC, _bezel)
contact_support = _part("Contact_Support_Pad", Color(0.55, 0.56, 0.60),      # stops the dock's spring pins from bowing the board
                        lambda: _slab(J1_X - 5.0, J1_Y - 1.5, J1_X + 5.0, J1_Y + 1.5, PCB_Z1, TRAY_TOP))
PMIC, LED = P["U2"], P["D1"]
thermal_pad = _part("Thermal_Pad", Color(0.30, 0.58, 0.82), lambda: _slab(PMIC.x - 2.4, PMIC.y - 2.4, PMIC.x + 2.4, PMIC.y + 2.4, PCB_Z1 + PMIC.height, TRAY_TOP))
gaskets = [_part(f"Mic_Gasket_{i}", DARK, lambda q=q, i=i: _rod(q[0], q[1], GASKET_OD, PCB_Z1 + P[f"MK{i}"].height, TRAY_TOP),
                 lambda q=q: _rod(q[0], q[1], GASKET_ID, PCB_Z1, TRAY_TOP + 0.1, CUT)) for i, q in enumerate(MIC_PORTS, 1)]
sensor_shim = _part("Sensor_Shim", Color(0.82, 0.36, 0.28), lambda: _slab(*VIB.box, FLOOR, PCB_Z0))      # stiff: carries the phone's vibration from the case into the board
sensor_seal = _part("Sensor_Vent_Seal", Color(0.88, 0.62, 0.20), lambda: _rod(VENT_X, VIB.y, SEAL_D, PCB_Z1 + VIB.height, PCB_Z1 + VIB.height + SEAL_T))
washers = [_part(f"Board_Washer_{i}", Color(0.86, 0.86, 0.84), lambda q=q: _rod(q[0], q[1], 3.50, PCB_Z1, PCB_Z1 + WASHER_T),
                 lambda q=q: _rod(q[0], q[1], 2.60, PCB_Z1 - 0.1, PCB_Z1 + WASHER_T + 0.1, CUT)) for i, q in enumerate(PILLARS, 1)]
screws = [_part(f"Screw_M1.2x2_{i}", Color(0.30, 0.31, 0.33), lambda q=q: _rod(q[0], q[1], SCREW_HEAD_D, SCREW_SEAT, SCREW_SEAT + SCREW_HEAD_H),
                lambda q=q: _rod(q[0], q[1], TAP_D, SCREW_SEAT - SCREW_LEN, SCREW_SEAT)) for i, q in enumerate(PILLARS + POSTS, 1)]  # shank drawn at the thread root
light_pipe = _part("LED_Light_Pipe", Color(0.88, 0.94, 0.96), lambda: _rod(LED.x, LED.y, 1.55, TRAY_TOP - 0.1, CARD_THK),
                   lambda: _rod(LED.x, LED.y, 2.40, PCB_Z1 + LED.height + 0.35, TRAY_TOP))


def _button() -> None:                                       # 0.15 mm proud so a thumb finds it
    _slab(IN_X + FLANGE_T - 0.10, BTN.y - BTN_STEM / 2, CARD_LEN / 2 + 0.15, BTN.y + BTN_STEM / 2, CTRL_Z0 + 0.10, TRAY_TOP - 0.10)
    _slab(BTN.box[2] + 0.10, BTN.y - BTN_STEM / 2 - 0.80, IN_X + FLANGE_T, BTN.y + BTN_STEM / 2 + 0.80, CTRL_Z0 + 0.10, TRAY_TOP - 0.10)


def _slider() -> None:                                       # its flange covers the slot at both ends of the travel; the switch's tip sits in the pocket
    _slab(IN_X + FLANGE_T - 0.05, SLD_AT - SLD_STEM / 2, CARD_LEN / 2 - 0.05, SLD_AT + SLD_STEM / 2, CTRL_Z0 + 0.10, TRAY_TOP - 0.10)
    half = SLD_STEM / 2 + SLIDE_TRAVEL + 0.40
    _slab(IN_X + 0.05, SLD_AT - half, IN_X + FLANGE_T, SLD_AT + half, CTRL_Z0 + 0.10, TRAY_TOP - 0.10)
    _slab(IN_X, SLD_AT - 0.75, SLD.box[2] + 0.20, SLD_AT + 0.75, CTRL_Z0, PCB_Z1 + 1.20, CUT)


record_button = _part("Record_Button", Color(0.84, 0.24, 0.20), _button)
mode_slider = _part("Mode_Slider", Color(0.26, 0.28, 0.32), _slider)

all_solids: List[Solid] = [bottom_tray, tray_corner, top_lid, lid_corner, magsafe_ring, battery, battery_foam, motor, *dock_magnets, main_pcb, *ic_solids, thermal_pad,
                           *gaskets, sensor_shim, sensor_seal, *washers, contact_bezel, contact_support, light_pipe, record_button, mode_slider, *screws]
model = Compound(children=all_solids, label="VoxCard_RevD_Assembly")
result = model

if __name__ == "__main__":
    for s in all_solids:
        b = s.bounding_box()
        print(f"{s.label:24s} Z {b.min.Z:5.2f} .. {b.max.Z:5.2f}   X {b.min.X:6.2f} .. {b.max.X:6.2f}   Y {b.min.Y:6.2f} .. {b.max.Y:6.2f}   {s.volume:9.2f} mm3")
