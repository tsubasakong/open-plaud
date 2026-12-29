#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["build123d==0.15.0", "scipy"]
# ///
"""Measures the assembled card and dock: collisions, clearances, and whether the dock's pins really reach the card.

    uv run mcad/fit_check.py --json docs/rev_d_fit_check.json

Exits with status 1 if anything collides or a clearance is too small. Every part on the boards is modelled at the
tallest its maker allows, so a pass means the worst part still fits. Each test is then repeated on a model with one
fault planted in it (a part made taller, a hole filled in, the dock pins shifted), and must notice it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, Dict, List, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / "ecad")]
import board_data  # noqa: E402
from revd import provenance  # noqa: E402

TOUCH = 1e-3                                                 # mm3, numerical noise where faces touch


class Result:
    def __init__(self) -> None:
        self.problems: List[str] = []
        self.measured: Dict[str, object] = {}

    def need(self, name: str, value: float, least: float) -> None:
        self.measured[name] = round(value, 3)
        if value < least - 1e-6:
            self.problems.append(f"{name}: {value:.3f} mm, needs at least {least:.2f}")


def overlap(a, b) -> float:
    p, q = a.bounding_box(), b.bounding_box()
    for lo1, hi1, lo2, hi2 in ((p.min.X, p.max.X, q.min.X, q.max.X), (p.min.Y, p.max.Y, q.min.Y, q.max.Y), (p.min.Z, p.max.Z, q.min.Z, q.max.Z)):
        if min(hi1, hi2) - max(lo1, lo2) < 1e-4:
            return 0.0
    r = a & b
    if r is None:
        return 0.0
    return sum(s.volume for s in r.solids())


def collisions(group: List, other: List = None) -> List[str]:
    pairs = [(a, b) for a in group for b in other] if other is not None else [(a, b) for i, a in enumerate(group) for b in group[i + 1:]]
    out = []
    for a, b in pairs:
        v = overlap(a, b)
        if v > TOUCH:
            out.append(f"{a.label} and {b.label} overlap by {v:.3f} mm3")
    return out


def rod(x: float, y: float, z0: float, z1: float, d: float, label: str):
    from build123d import Align, Cylinder, Location
    r = Location((x, y, z0)) * Cylinder(d / 2, z1 - z0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    r.label = label
    return r


# =================================================================================================
# The tests
# =================================================================================================
def nothing_collides(c, d, r: Result) -> None:
    r.problems += [f"card: {x}" for x in collisions(c.all_solids)] + [f"dock: {x}" for x in collisions(d.all_dock_solids)]


def clearances(c, d, r: Result) -> None:
    s = {x.label: x for x in c.all_solids}
    lids = [s["Top_Lid_Al6061"], s["Lid_Corner_Plastic"]]
    worst = min(((min(l.distance_to(p) for l in lids), p.label) for p in c.ic_solids), key=lambda t: t[0])
    r.measured["tightest part"] = worst[1]
    r.need("lid to tallest part", worst[0], 0.04)
    r.need("switch SW1 to lid", min(l.distance_to(s["SW1_EVQP7J01P"]) for l in lids), 0.04)
    r.need("switch SW2 to lid", min(l.distance_to(s["SW2_MSK12C02"]) for l in lids), 0.04)
    r.need("sealed vibration sensor to lid", min(l.distance_to(s["Sensor_Vent_Seal"]) for l in lids), 0.10)      # a lid that rattles on the sensor would be recorded
    r.need("antenna to plastic corner", s["Lid_Corner_Plastic"].distance_to(s["ANT1_2450AT18D0100"]), 0.10)
    r.need("antenna to nearest metal case part", min(s[k].distance_to(s["ANT1_2450AT18D0100"]) for k in ("Bottom_Tray_Al6061", "Top_Lid_Al6061")), 5.0)
    r.need("board to the plastic corner below and beside it", s["Main_PCB_6L_FR4"].distance_to(s["Tray_Corner_Plastic"]), 0.09)
    r.need("battery room to swell", c.TRAY_TOP - c.LID_PAD - (c.FLOOR + c.BAT_T), 0.20)
    r.need("vibration motor to lid", min(l.distance_to(s["Vibration_Motor"]) for l in lids), 0.05)
    r.need("button gap before it presses", s["Record_Button"].distance_to(s["SW1_EVQP7J01P"]), 0.05)


THICKER = 0.10                                               # board makers' usual tolerance on boards under 1 mm


def thick_board(c, d, r: Result) -> None:
    """A board at the thick end of its tolerance lifts every part towards the lid."""
    from build123d import Location
    s = {x.label: x for x in c.all_solids}
    lids = [s["Top_Lid_Al6061"], s["Lid_Corner_Plastic"]]
    lifted = []
    for x in [*c.ic_solids, s["Sensor_Vent_Seal"]]:
        y = x.moved(Location((0, 0, THICKER)))
        y.label = x.label
        lifted.append(y)
    r.problems += [f"board {THICKER:.2f} mm thicker: {x}" for x in collisions(lifted, lids)]
    r.need(f"lid to tallest part, board {THICKER:.2f} mm thicker", min(l.distance_to(x) for l in lids for x in lifted), 0.0)


def washers_hold(c, d, r: Result) -> None:
    """The washers clamp the board between the lid and the pillars' shoulders. They have to be squeezed on every board the maker may
    deliver, but not to less than half their height. That takes two sheets to cut them from, see WASHER_SHEETS."""
    s = {x.label: x for x in c.all_solids}
    room = [s["Top_Lid_Al6061"].distance_to(s["Main_PCB_6L_FR4"] & rod(x, y, 0.0, c.CARD_THK, 3.5, "")) for x, y in c.PILLARS]
    first, second = c.WASHER_SHEETS
    cases = [(sheet, gap - change) for gap in (min(room), max(room)) for sheet, change in ((first, 0.0), (first, THICKER), (second, 0.0), (second, -THICKER))]
    r.measured["room for the washers, board as ordered"] = round(min(room), 3)
    r.need("washers squeezed, least on any allowed board", min(sheet - gap for sheet, gap in cases), 0.04)
    r.need("washers keep more than 45 % of their height, spare", min(gap - 0.45 * sheet for sheet, gap in cases), 0.0)


def paths_open(c, d, r: Result) -> None:
    """A rod through each sound hole and each contact hole must touch nothing on the way in."""
    for i, (x, y) in enumerate(c.MIC_PORTS, 1):
        r.problems += [f"card: {x2}" for x2 in collisions([rod(x, y, c.PCB_Z1 + 1.11, c.PCB_Z1 + 6.0, 0.5, f"sound path {i}")], c.all_solids)]
    for i, (x, y) in enumerate(c.CONTACTS, 1):
        r.problems += [f"card: {x2}" for x2 in collisions([rod(x, y, -1.0, c.PCB_Z0 - 0.005, d.PIN_TIP_D + 0.5, f"contact path {i}")], c.all_solids)]


def sound_seals(c, d, r: Result) -> None:
    """Even the thinnest microphone has to squeeze its seal by a quarter. The microphone's maker wants 1.0 to 1.5 mm of hole
    in the case and at least 1.0 mm in the seal. Printed holes come out up to 0.2 mm too small."""
    r.need("microphone seal squeezed by the thinnest microphone", c.GASKET_T - (c.HEADROOM - c.MIC_LEAST), 0.25 * c.GASKET_T)
    r.need("hole in the microphone seal", c.GASKET_ID, 1.0)
    r.need("sound hole in the lid", c.MIC_HOLE_D, 1.2)
    r.need("sound hole in the lid, below the largest allowed", 1.5 - c.MIC_HOLE_D, 0.0)


def docked_fit(c, d, r: Result) -> None:
    pins = [d.spring_pin(i, d.PIN_TRAVEL) for i in range(4)]
    r.problems += [f"docked: {x}" for x in collisions([x for x in d.all_dock_solids if not x.label.startswith("Spring_Pin")] + pins, c.all_solids)]


def pins_reach(c, d, r: Result) -> None:
    for i, (x, y) in enumerate(d.PINS):
        cx, cy = c.CONTACTS[i]
        off = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
        r.measured[f"pin {i + 1} sideways error"] = round(off, 3)
        if off > 0.05:
            r.problems.append(f"pin {i + 1} misses its contact by {off:.2f} mm")
    travel = d.PCB_TOP + d.PIN_H - c.PCB_Z0
    spread = d.PIN_TOL + 0.15 + 0.10                         # pin height, printed boss, card recess
    r.measured["pin travel when docked"] = round(travel, 3)
    r.need("pin travel, worst short case", travel - spread, 0.25)
    r.need("spare pin travel, worst long case", d.PIN_MAX_TRAVEL - travel - spread, 0.05)
    usb = next(x for x in d.dock_parts if x.label == "USB_C_Receptacle").bounding_box()
    r.measured["USB port set back from the outside"] = round(usb.min.Y - d.Y0, 2)
    if not 0.0 <= usb.min.Y - d.Y0 <= 0.8:
        r.problems.append("USB port is not close enough to the outside wall for a plug to seat")


def magnets_hold(c, d, r: Result) -> None:
    import numpy as np
    from scipy.special import j1
    for (x, y), (u, v) in zip(c.MAGNETS, d.MAGNETS):
        if abs(x - u) + abs(y - v) > 0.05:
            r.problems.append(f"magnets at {x:.1f},{y:.1f} and {u:.1f},{v:.1f} do not face each other")
    k = np.linspace(1e-3, 60 / (c.MAGNET_D / 2), 40001)       # pull of two facing discs, uniformly magnetised, on one axis
    rad = c.MAGNET_D / 2
    gap = c.FLOOR + d.SKIN + 0.10                            # floor, dock skin, glue and seating
    f = j1(k * rad) ** 2 / k * np.exp(-k * gap) * (1 - np.exp(-k * c.MAGNET_T)) * (1 - np.exp(-k * d.MAGNET_T))
    pull = 2 * float(np.pi * 1.45 ** 2 * (rad * 1e-3) ** 2 / (4e-7 * np.pi) * np.trapezoid(f, k))
    push = 4 * d.PIN_FORCE
    r.measured.update({"magnet pull, N": round(pull, 2), "pin push, N": round(push, 2), "gap between magnets": round(gap, 2)})
    if pull < 2.0 * push:
        r.problems.append(f"magnets pull {pull:.1f} N, less than twice the pins' {push:.1f} N")


def weight(c, d, r: Result) -> None:
    rho = {"Bottom_Tray": 2.70, "Top_Lid": 2.70, "Tray_Corner": 1.2, "Lid_Corner": 1.2, "MagSafe": 7.7, "LiPo": 2.0, "Vibration": 5.5, "Dock_Magnet": 7.5, "Main_PCB": 2.0, "Screw": 7.8}
    r.measured["card weight, g (case, battery, bare board)"] = round(sum(x.volume * next((v for k, v in rho.items() if x.label.startswith(k)), 0.0) for x in c.all_solids) / 1000, 1)


TESTS: List[Callable] = [nothing_collides, clearances, thick_board, washers_hold, paths_open, sound_seals, docked_fit, pins_reach, magnets_hold, weight]


# =================================================================================================
# Planted faults
# =================================================================================================
def _copy(m, **changes) -> SimpleNamespace:
    return SimpleNamespace(**{**{k: v for k, v in vars(m).items() if not k.startswith("__")}, **changes})


def _replace(m, label: str, new) -> List:
    new.label = label
    return [new if x.label == label else x for x in m.all_solids]


def faults(c, d) -> List[Tuple[str, Callable, SimpleNamespace, SimpleNamespace]]:
    from build123d import Box, Location
    s = {x.label: x for x in c.all_solids}
    sw1 = s["SW1_EVQP7J01P"].moved(Location((0, 0, 0.10)))
    sw1.label = "SW1_EVQP7J01P"
    low = _copy(c, all_solids=_replace(c, "Top_Lid_Al6061", s["Top_Lid_Al6061"].moved(Location((0, 0, -0.05)))))
    tall = _copy(c, all_solids=_replace(c, "SW1_EVQP7J01P", sw1), ic_solids=[sw1 if x.label == sw1.label else x for x in c.ic_solids])
    x0, y0, x1, y1 = c.VIB.box
    sponge = _copy(c, all_solids=_replace(c, "Vibration_Motor", rod(c.MOTOR_X, c.MOTOR_Y, c.FLOOR, c.FLOOR + 2.55, c.MOTOR_D, "")))
    plug = Location(((x0 + x1) / 2, (y0 + y1) / 2, c.TRAY_TOP + c.HOLLOW / 2)) * Box(x1 - x0 + 0.6, y1 - y0 + 0.6, c.HOLLOW)
    flat = _copy(c, all_solids=_replace(c, "Top_Lid_Al6061", s["Top_Lid_Al6061"] + plug))
    x4, y4 = c.CONTACTS[3]
    blind = _copy(c, all_solids=_replace(c, "Contact_Bezel", s["Contact_Bezel"] + rod(x4, y4, 0.21, c.PCB_Z0, 3.0, "")))
    gasket = s["Mic_Gasket_1"].moved(Location((c.P["MK1"].x - c.MIC_PORTS[0][0], c.P["MK1"].y - c.MIC_PORTS[0][1], 0)))
    centred = _copy(c, all_solids=_replace(c, "Mic_Gasket_1", gasket))
    wide = _copy(c, all_solids=_replace(c, "Main_PCB_6L_FR4", s["Main_PCB_6L_FR4"].moved(Location((0.3, 0, 0)))))
    shifted = _copy(d, PINS=[(x + 2.54, y) for x, y in d.PINS])
    short = _copy(d, PIN_H=d.PIN_H - 1.0)
    far = _copy(d, SKIN=2.0)
    return [("record switch 0.10 mm taller", clearances, tall, d), ("lid without the hollow over the vibration sensor", clearances, flat, d), ("lid 0.05 mm low on a thick board, the clearance before this test existed", thick_board, low, d), ("contact hole that does not go through, as in Rev C", paths_open, blind, d),
            ("sealing ring centred on the microphone instead of its port, as in Rev C", paths_open, centred, d), ("board 0.3 mm too far right", nothing_collides, wide, d),
            ("the first Rev D's motor, 2.55 mm thick with its sponge and tape", clearances, sponge, d),
            ("the first Rev D's microphone seals, foam of 0.5 mm in a gap of up to 0.5 mm", sound_seals, _copy(c, GASKET_T=0.5), d),
            ("washers from 0.3 mm sheet only, as before the standard layer stack: loose on the thinnest board", washers_hold, _copy(c, WASHER_SHEETS=(0.30, 0.30)), d),
            ("washers from 0.5 mm sheet, crushed on the thickest board", washers_hold, _copy(c, WASHER_SHEETS=(0.50, 0.50)), d),
            ("dock pins one position over", pins_reach, c, shifted), ("dock pins 1.0 mm short, as in Rev C", pins_reach, c, short), ("dock magnets 1.7 mm deeper", magnets_hold, c, far)]


def run() -> Dict:
    import voxcard_assembly as c
    import voxdock_assembly as d
    r = Result()
    for t in TESTS:
        t(c, d, r)
    planted = []
    for story, test, c2, d2 in faults(c, d):
        q = Result()
        test(c2, d2, q)
        planted.append({"fault": story, "caught": bool(q.problems), "message": q.problems[0] if q.problems else ""})
    return {"revision": "D", "made_from": provenance.made_from(board_data.DOCK_FILES + ("mcad/fit_check.py",)), "problems": r.problems, "measured": r.measured, "planted_faults": planted}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    res = run()
    for name, v in res["measured"].items():
        print(f"{name:44s} {v}")
    missed = [f for f in res["planted_faults"] if not f["caught"]]
    print(f"{len(res['problems'])} problems; {len(res['planted_faults']) - len(missed)} of {len(res['planted_faults'])} planted faults caught")
    for p in res["problems"] + [f"NOT CAUGHT: {f['fault']}" for f in missed]:
        print("  " + p)
    if a.json:
        a.json.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    sys.exit(1 if res["problems"] or missed else 0)
