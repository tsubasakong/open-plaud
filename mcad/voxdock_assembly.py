#!/usr/bin/env python3
"""VoxDock Rev D: a cradle shaped to the whole card, with the circuit board hanging underneath.

Drawn in the card's own coordinates: Z = 0 is the cradle floor where a docked card's back rests, so the
docked fit can be checked by simply putting both models in one space. Board data comes from KiCad.

What changed from Rev C, and why
  - The card now sits in a recess of its own size. The old 10 mm groove was narrower than the 54 mm card.
  - The spring pins are modelled at their real 6.99 mm height and compress 0.70 mm, half their travel.
  - One magnet each side of the pins pulls the card down, together with about 8 N; the pins push up with about 2.4 N.
  - The circuit board hangs from the cradle, so the pin height depends on one printed part only.
  - Screws bite into 1.6 mm holes (M2), not 2.1 mm clearance holes.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import List

from build123d import Align, Box, BuildPart, BuildSketch, Color, Compound, Cylinder, Locations, Mode, Plane, RectangleRounded, Solid, chamfer, extrude

sys.path.insert(0, str(Path(__file__).resolve().parent))
import board_data  # noqa: E402

BOARD = board_data.load("dock")
P = BOARD.parts
CARD = board_data.load("main").parts

# ---- Card and recess ---------------------------------------------------------------------------
CARD_LEN, CARD_WID, CARD_R = 85.60, 54.00, 3.20
GAP = 0.20                                                   # clearance around the card
X0, X1, Y0, Y1 = -46.0, 46.0, -31.0, 29.0                    # outside of the dock
RIM = 1.60                                                   # recess depth; the card stands 1.8 mm proud
FLOOR = 2.00
WALL = 2.00

# ---- Spring pins: Mill-Max 0908-1 -----------------------------------------------------------------
PIN_H, PIN_TOL = 6.985, 0.15                                 # tip above the circuit board, uncompressed
PIN_TRAVEL, PIN_MAX_TRAVEL = 0.70, 1.40
PIN_FORCE = 0.59                                             # 60 gram-force at 0.70 mm
PIN_BODY_D, PIN_TIP_D = 1.63, 1.07
CARD_RECESS = 0.70                                           # card contacts sit this far inside the card's back
PCB_TOP = -(PIN_H - PIN_TRAVEL - CARD_RECESS)                # -5.585
PCB_BOT = PCB_TOP - BOARD.thickness                          # -7.185

# ---- Magnets -----------------------------------------------------------------------------------------
PINS = [P["J2"].pads[str(i)] for i in range(1, 5)]
PIN_X = sum(x for x, _ in PINS) / 4
PIN_Y = PINS[0][1]
MAGNETS = [(PIN_X - 10.0, PIN_Y), (PIN_X + 10.0, PIN_Y)]
MAGNET_D, MAGNET_T, SKIN = 5.00, 3.00, 0.30

BASE_Z = -10.20                                              # underside of the dock
BASE_T = 2.00
SCREWS = [(P[f"H{i}"].x, P[f"H{i}"].y) for i in range(1, 5)]
CORNERS = [(-41.0, 24.0), (41.0, 24.0), (-41.0, -26.0), (41.0, -26.0)]
TAP_M2 = 1.60
USB = P["J1"]
USB_Z = PCB_TOP + 1.66                                       # middle of the port
LED = P["D2"]
CUT = Mode.SUBTRACT


def _slab(x0, y0, x1, y1, z0, z1, mode=Mode.ADD) -> None:
    with Locations(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)):
        Box(x1 - x0, y1 - y0, z1 - z0, mode=mode)


def _rod(x, y, d, z0, z1, mode=Mode.ADD) -> None:
    with Locations((x, y, z0)):
        Cylinder(d / 2, z1 - z0, align=(Align.CENTER, Align.CENTER, Align.MIN), mode=mode)


def _rounded(x0, y0, x1, y1, r, z0, z1, mode=Mode.ADD) -> None:
    with BuildSketch(Plane.XY.offset(z0)) as sk:
        with Locations(((x0 + x1) / 2, (y0 + y1) / 2)):
            RectangleRounded(x1 - x0, y1 - y0, r)
    extrude(sk.sketch, amount=z1 - z0, mode=mode)


def _done(b: BuildPart, label: str, color: Color) -> Solid:
    s = b.part.solids()
    if len(s) != 1:
        raise ValueError(f"{label}: expected one piece, got {len(s)}")
    s[0].label, s[0].color = label, color
    return s[0]


_px0, _py0, _px1, _py1 = BOARD.outline
_lx, _ly = CARD_LEN / 2 + GAP, CARD_WID / 2 + GAP

with BuildPart() as _c:
    _rounded(X0, Y0, X1, Y1, 6.0, BASE_Z, RIM)
    chamfer(_c.edges().filter_by(lambda e: abs(e.center().Z - RIM) < 0.01), length=0.6)
    _rounded(-_lx, -_ly, _lx, _ly, CARD_R + GAP, 0.0, RIM + 0.1, CUT)
    _slab(X0 - 0.1, -11.0, X0 + 6.0, 11.0, -1.0, RIM + 0.1, CUT)                         # thumb notch, left end
    _slab(X1 - 6.0, CARD["SW2"].y - 9.0, X1 + 0.1, CARD["SW1"].y + 6.0, -1.0, RIM + 0.1, CUT)  # keeps the rim off the card's button and slider
    _rounded(X0 + WALL, Y0 + WALL, X1 - WALL, Y1 - WALL, 4.0, BASE_Z - 0.1, -FLOOR, CUT)
    for _x, _y in MAGNETS:
        _rod(_x, _y, MAGNET_D + 2.4, -SKIN - MAGNET_T - 0.20, -FLOOR + 0.1)
    for _x, _y in SCREWS:
        _rod(_x, _y, 4.40, PCB_TOP, -FLOOR + 0.1)
    for _x, _y in CORNERS:
        _rod(_x, _y, 6.0, BASE_Z + BASE_T, -FLOOR + 0.1)
        _slab(min(_x, _x / abs(_x) * (X1 - WALL + 0.1)), _y - 1.0, max(_x, _x / abs(_x) * (X1 - WALL + 0.1)), _y + 1.0, BASE_Z + BASE_T, -FLOOR + 0.1)
    # The back wall is thinned where the board and the USB port come through.
    _slab(_px0 - 0.4, _py0 - 0.2, _px1 + 0.4, Y0 + WALL + 0.1, BASE_Z + BASE_T, -FLOOR, CUT)
    _slab(USB.x - 4.70, Y0 - 0.1, USB.x + 4.70, _py0, USB_Z - 1.85, USB_Z + 1.85, CUT)
    _slab(LED.x - 1.5, Y0 - 0.1, LED.x + 1.5, _py0, PCB_TOP + 0.3, PCB_TOP + 2.0, CUT)
    for _x, _y in MAGNETS:
        _rod(_x, _y, MAGNET_D + 0.10, -SKIN - MAGNET_T - 0.30, -SKIN, CUT)
    for _x, _y in SCREWS:
        _rod(_x, _y, TAP_M2, PCB_TOP - 0.1, -1.0, CUT)
    for _x, _y in CORNERS:
        _rod(_x, _y, TAP_M2, BASE_Z + BASE_T - 0.1, -FLOOR, CUT)
    for _x, _y in PINS:
        _rod(_x, _y, 1.95, -FLOOR - 0.1, 0.1, CUT)
dock_cradle = _done(_c, "VoxDock_Cradle", Color(0.16, 0.18, 0.22))

with BuildPart() as _b:
    _rounded(X0 + WALL + 0.2, Y0 + WALL + 0.2, X1 - WALL - 0.2, Y1 - WALL - 0.2, 3.8, BASE_Z, BASE_Z + BASE_T)
    for _x, _y in CORNERS:
        _rod(_x, _y, 2.30, BASE_Z - 0.1, BASE_Z + BASE_T + 0.1, CUT)
        _rod(_x, _y, 4.20, BASE_Z - 0.1, BASE_Z + 1.10, CUT)
dock_base = _done(_b, "VoxDock_Base", Color(0.30, 0.32, 0.36))

with BuildPart() as _b:
    _rounded(_px0, _py0, _px1, _py1, 1.5, PCB_BOT, PCB_TOP)
    for _p in P.values():
        for _x, _y, _d in _p.holes:
            if _p.ref.startswith(("H", "J2")):
                _rod(_x, _y, _d, PCB_BOT - 0.1, PCB_TOP + 0.1, CUT)
dock_pcb = _done(_b, "VoxDock_PCB_2L_FR4", Color(0.11, 0.36, 0.22))

dock_parts: List[Solid] = []
for _p in P.values():
    if _p.height <= 0 or _p.ref in ("J2",):
        continue
    with BuildPart() as _b:
        _slab(_p.box[0], _p.box[1], _p.box[2], _p.box[3], PCB_TOP, PCB_TOP + _p.height)
    dock_parts.append(_done(_b, "USB_C_Receptacle" if _p.ref == "J1" else _p.ref, Color(0.76, 0.78, 0.80) if _p.ref == "J1" else Color(0.18, 0.18, 0.20)))


def spring_pin(i: int, travel: float) -> Solid:
    """travel: how far the plunger is pushed in, mm."""
    x, y = PINS[i]
    with BuildPart() as b:
        _rod(x, y, 1.83, PCB_TOP, PCB_TOP + 0.41)
        _rod(x, y, PIN_BODY_D, PCB_TOP, PCB_TOP + 5.0)
        _rod(x, y, PIN_TIP_D, PCB_TOP, PCB_TOP + PIN_H - travel)
        _rod(x, y, 0.43, PCB_TOP - 1.75, PCB_TOP)
    return _done(b, f"Spring_Pin_{i + 1}", Color(0.88, 0.72, 0.26))


spring_pins = [spring_pin(i, 0.0) for i in range(4)]
dock_magnets = []
for _t, (_x, _y) in zip("LR", MAGNETS):
    with BuildPart() as _b:
        _rod(_x, _y, MAGNET_D, -SKIN - MAGNET_T, -SKIN)
    dock_magnets.append(_done(_b, f"VoxDock_Magnet_{_t}", Color(0.78, 0.80, 0.84)))
dock_screws = []
for _i, (_x, _y) in enumerate(SCREWS + CORNERS, 1):
    _seat = PCB_BOT if _i <= 4 else BASE_Z + 1.10
    with BuildPart() as _b:
        _rod(_x, _y, 3.80 if _i > 4 else 3.60, _seat - (0.90 if _i > 4 else 0.80), _seat)
        _rod(_x, _y, TAP_M2, _seat, _seat + (4.5 if _i <= 4 else 5.0))
    dock_screws.append(_done(_b, f"Screw_M2x5_{_i}", Color(0.30, 0.31, 0.33)))

all_dock_solids = [dock_cradle, dock_base, dock_pcb, *dock_parts, *spring_pins, *dock_magnets, *dock_screws]
model = Compound(children=all_dock_solids, label="VoxDock_RevD_Assembly")
result = model

if __name__ == "__main__":
    for s in all_dock_solids:
        b = s.bounding_box()
        print(f"{s.label:22s} Z {b.min.Z:6.2f} .. {b.max.Z:5.2f}   X {b.min.X:6.2f} .. {b.max.X:6.2f}   Y {b.min.Y:6.2f} .. {b.max.Y:6.2f}   {s.volume:9.2f} mm3")
