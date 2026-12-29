"""Main board: placement and the routes that must not be left to an auto-router.

Coordinates are millimetres from the board's top-left corner, X right, Y down.
`U(u, v)` is measured from the processor's centre, `P(a, b)` from the power chip's centre in the
orientation Nordic draws it, so both blocks can be compared with Nordic's reference layouts.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import List, Tuple

from . import board as K
from .board import B, F, IN1, IN2, IN3, IN4, Netlist, Pcb
from .rules import BOARD_T, RF_W

W, H = 37.0, 48.0
V18, V30, GND = "VDD_1V8", "VDD_3V0", "GND"
U1 = (22.0, 11.0)
U2 = (10.5, 30.5)
RF_X = 29.0                     # the 50 ohm line runs up the board at this X
ANT = (31.65, 1.20)             # antenna centre
ANT_CLEAR = (29.65, 0.0, 33.65, 6.0)
MAGNETS = ((7.75, 45.25), (27.75, 45.25))   # notch centres for the 5 mm magnets
CONTACTS = (17.75, 45.25)
PILLARS = ((2.4, 2.4), (15.5, 2.4), (2.4, 45.5), (34.5, 45.5))
NOTCH_R = 2.8


def U(u: float, v: float) -> Tuple[float, float]:
    return U1[0] + u, U1[1] + v


def P(a: float, b: float) -> Tuple[float, float]:
    return U2[0] - a, U2[1] - b          # the power chip sits rotated by 180 degrees


def outline() -> List[Tuple[float, float, float]]:
    pts: List[Tuple[float, float, float]] = [(0, 0, 2.0), (W, 0, 2.0), (W, H, 2.0)]
    for cx, cy in reversed(MAGNETS):
        pts += [(cx + NOTCH_R, H, 0.5), (cx + NOTCH_R, cy - NOTCH_R, NOTCH_R - 0.001), (cx - NOTCH_R, cy - NOTCH_R, NOTCH_R - 0.001), (cx - NOTCH_R, H, 0.5)]
    pts.append((0, H, 2.0))
    return pts


def build(path: Path, pretty: Path, netlist: Netlist) -> Pcb:
    p = Pcb(path, pretty, "VoxCard", netlist, outline(), True, BOARD_T)
    place(p)
    radio(p)
    processor(p)
    power(p)
    usb(p)
    die_pad_vias(p)
    labels(p)
    return p


def labels(p: Pcb) -> None:
    for txt, x, y in (("B+", 4.40, 27.95), ("T", 4.00, 26.0), ("B-", 5.30, 24.0), ("M+", 4.30, 22.00), ("M-", 2.50, 18.80)):
        p.silk(txt, x, y, 0.7)
    p.silk("VoxCard Rev D", 26.6, 38.0, 1.0)
    p.silk("MIC L", 3.6, 5.5, 0.8, 90)
    p.silk("MIC R", 3.6, 39.3, 0.8, 90)
    p.silk("REC", 32.95, 18.6, 0.8, 90)
    p.silk("MODE", 34.0, 20.95, 0.8)
    p.silk("VoxCard Rev D", 27.0, 30.0, 1.2, bottom=True)
    p.silk("Open hardware voice recorder", 21.0, 33.0, 1.0, bottom=True)
    for i, txt in enumerate(("5V", "D-", "D+", "G")):
        p.silk(txt, *[(CONTACTS[0] - 3.81 + 2.54 * i), 47.0], size=0.8, bottom=True)
    for i, txt in enumerate(("SYS", "1V8", "3V0", "MIC", "BAT", "GND")):
        p.silk(txt, 20.6 + 2.4 * i, 40.6, 0.8, bottom=True)


def place(p: Pcb) -> None:
    put = p.put
    put("U1", *U1)
    # Row next to the chip, near pad towards it. The two converter inputs (B8, A19) come first in line.
    for ref, u in (("C17", -3.08), ("C11", -2.07), ("C12", -1.06), ("C13", -0.05), ("C10", 0.96), ("C15", 2.72)):
        put(ref, *U(u, -4.95), 90)
    put("C14", *U(1.815, -4.64), 90)
    put("L5", *U(-0.85, -6.70), 0)
    put("L4", *U(2.25, -6.70), 0)
    put("C18", *U(-4.36, -5.35), 90)
    put("R5", *U(-6.16, -4.575), 0)
    put("Y1", *U(5.15, -4.75), 90)
    put("C16", *U(4.78, -2.53), 0)
    put("C27", *U(4.12, -1.32), 90, via_ok=False)
    put("L6", *U(5.46, -1.00), 0)
    put("C28", *U(6.97, -0.52), 270)
    put("C29", RF_X - 0.48, 4.20, 180)
    put("R10", RF_X, 2.72, 90)
    put("C30", RF_X - 0.48, 1.24, 180)
    put("ANT1", *ANT, via_ok=False)
    put("Y2", *U(-6.40, -0.40), 270)
    put("C19", *U(-4.75, -2.50), 180)
    put("C20", *U(-4.75, 1.70), 180)
    put("C21", *U(-7.00, 2.60), 180)
    put("C22", *U(-2.20, 4.75), 270)
    put("C23", *U(-0.40, 4.75), 270)
    put("C24", *U(1.80, 4.75), 270)
    put("C25", *U(5.60, 0.70), 0)
    put("C26", *U(5.60, 1.75), 0)
    put("R13", *U(-6.20, 4.00), 0)

    put("U2", *U2, 180)
    put("C3", *P(-4.40, -1.75), 270)
    put("C4", *P(-4.40, 1.25), 90)
    put("C1", *P(-3.75, -4.00), 0)
    put("L1", *P(-6.55, -2.475), 270)
    put("L2", *P(-6.90, 1.25), 0)
    put("C2", *P(-6.00, 3.50), 180)
    put("NT1", 13.85, 33.00, 270, via_ok=False)
    put("NT2", 13.85, 28.40, 90, via_ok=False)
    put("C8", 5.90, 33.05, 180)
    put("C6", 5.90, 32.00, 180)
    put("C5", 5.45, 30.65, 180)
    put("C7", 5.90, 29.00, 180)
    put("R1", 5.90, 27.55, 180)
    put("C9", *P(-0.60, 4.20), 90)
    put("R3", *P(0.35, 4.20), 270)
    put("R4", *P(1.30, 4.20), 270)
    put("R2", *P(2.25, 4.20), 90)

    put("J2", 2.50, 24.00, 180, via_ok=False)
    put("U7", 7.20, 20.30, 180)
    put("C41", 5.40, 22.90, 0)
    put("C40", 9.30, 22.90, 180)
    put("R14", 9.00, 17.60, 0)

    put("MK1", 7.00, 5.50, 0)
    put("C36", 10.10, 5.50, 90)
    put("U5", 12.60, 8.40, 0)
    put("C34", 10.10, 8.10, 180)
    put("C35", 14.00, 6.40, 0)
    put("R8", 12.60, 10.20, 0)
    put("MK2", 7.00, 39.30, 0)
    put("C37", 10.10, 39.30, 90)
    # The vibration sensor sits between two pillars, where neither the lid nor the board gives way, and over the outer edge of the steel ring.
    put("U6", 10.80, 2.10, 180)
    put("C38", 7.75, 1.22, 180)
    put("R18", 7.75, 2.25, 180)
    put("U9", 11.85, 4.95, 0)
    put("C39", 13.60, 4.95, 90)
    put("R16", 15.20, 8.00, 180)
    put("R17", 8.20, 36.40, 180)

    put("U3", 25.00, 26.60, 0)
    put("C31", 30.40, 24.30, 0)
    put("R9", 30.40, 28.60, 0)
    put("R12", 30.40, 29.75, 0)
    put("U4", 25.00, 34.00, 0)
    put("C32", 30.40, 32.00, 0)
    put("C33", 30.40, 33.20, 0)
    put("R11", 30.40, 35.30, 0)

    put("SW1", 35.40, 16.50, 90)
    put("D2", 32.30, 13.40, 180)
    put("D1", 31.20, 17.00, 0)
    put("SW2", 35.25, 26.00, 90)
    put("R7", 31.20, 22.00, 0)
    put("D3", 31.20, 25.60, 0)
    put("R6", 31.20, 27.05, 0)

    put("J3", 26.00, 19.30, 0, via_ok=False)
    put("R15", 26.00, 22.20, 0)
    put("J1", *CONTACTS, 0, via_ok=False)
    put("U8", 17.75, 41.30, 270)
    for i, x in enumerate((20.6, 23.0, 25.4, 27.8, 30.2, 32.6)):
        put(f"TP{i + 1}", x, 39.4, 0, bottom=True)
    for i, (x, y) in enumerate(((20.5, 1.9), (34.6, 38.4), (2.6, 34.6))):
        put(f"FID{i + 1}", x, y)
    for i, (x, y) in enumerate(PILLARS):
        put(f"H{i + 1}", x, y)


def radio(p: Pcb) -> None:
    """Antenna path: chip pin -> 0.7 pF shunt and 2.2 nH series at the chip -> 50 ohm line -> tuning pads -> antenna.
    Nothing else on the top layer has its width RF_W: board makers pick out the line they have to adjust by its width."""
    p.keepout((F, IN1, IN2, IN3, IN4, B), [(29.65, -1), (33.65, -1), (33.65, 6), (29.65, 6)], False, True, True, "Antenna clearance: no copper, no vias")
    p.keepout((F, IN1, IN2, IN3, IN4, B), [(30.80, -1), (32.50, -1), (32.50, 6), (30.80, 6)], True, True, True, "Antenna clearance: no tracks")
    a = "RF_ANT"
    p.track(a, [U(3.2, -1.0), U(4.975, -1.0)], RF_W)
    # Harmonic trap: the capacitor's ground goes to pin J31 and the die pad only, never straight to the plane.
    p.track(GND, [U(4.12, -1.64), U(3.80, -1.64), U(3.56, -1.40), U(2.75, -1.40)], 0.15)
    p.keepout((F,), [U(3.36, -1.98), U(4.45, -1.98), U(4.45, -1.28), U(3.36, -1.28)], False, True, True, "Keep C27 off the ground pour")
    r = "RF_50R"
    x = RF_X - U1[0]
    p.track(r, [U(5.945, -1.0), U(x - 0.25, -1.0), U(x, -1.25), (RF_X, 3.23)], RF_W)
    f = "ANT_FEED"
    p.track(f, [(RF_X, 2.21), (RF_X, 1.24)], RF_W)
    p.track(f, [(RF_X, 1.85), (29.90, 1.85)], RF_W)
    # Antenna ground pads, out to the pour on both sides.
    p.track(GND, [(29.90, 0.55), (28.10, 0.55)], 0.40)
    p.track(GND, [(33.40, 0.55), (34.60, 0.55)], 0.50)
    p.track(GND, [(33.40, 1.85), (34.60, 1.85)], 0.50)
    for vx, vy in ((28.55, 0.52), (27.55, 0.62), (34.25, 0.60), (34.25, 1.25), (34.25, 1.90), (34.90, 0.90)):
        p.via(GND, vx, vy)
    y = 2.7
    while y <= 5.9:
        p.via(GND, 34.05, y)
        y += 0.8
    for i in range(5):
        p.via(GND, 30.05 + 0.8 * i, 6.40)
    for vy in (8.0, 8.8):
        p.via(GND, RF_X - 0.55, vy)
    for vy in (7.2, 8.0, 8.8):
        p.via(GND, RF_X + 0.55, vy)
    for vx in (5.0, 5.9):
        p.via(GND, *U(vx, -0.22))

    p.track("XC2", [U(2.8, -2.8), U(2.66, -2.98), U(2.66, -3.35), U(3.00, -3.69), U(3.35, -3.85), U(3.55, -4.05), U(3.55, -4.95), U(4.05, -5.45), U(4.60, -5.45)], 0.10)
    p.track("XC1", [U(3.2, -2.6), U(3.40, -2.6), U(3.95, -3.15), U(5.35, -3.15), U(5.70, -3.50), U(5.70, -4.05)], 0.10)


def processor(p: Pcb) -> None:
    t = p.track
    t("DECUSB", [U(-2.0, -2.8), U(-1.95, -2.95), U(-1.95, -3.45), U(-2.45, -3.95), U(-3.08, -4.20), U(-3.08, -4.47)], 0.10)
    t(V18, [U(-1.6, -2.8), U(-1.6, -3.45), U(-2.07, -3.92), U(-2.07, -4.47)], 0.15)
    t("DCCD", [U(-1.2, -2.8), U(-1.2, -3.45), U(-1.565, -3.815), U(-1.565, -6.40), U(-1.64, -6.70)], 0.15)
    t("DECA", [U(-0.6, -3.2), U(-0.6, -3.45), U(-1.06, -3.91), U(-1.06, -4.47)], 0.13)
    t("DECD", [U(-0.2, -3.2), U(-0.2, -3.45), U(-0.05, -3.60), U(-0.05, -4.47)], 0.13)
    t("DECD", [U(-0.05, -4.47), U(-0.30, -4.50), U(-0.555, -4.755), U(-0.555, -6.20), U(-0.06, -6.70)], 0.13)
    t(V18, [U(0.6, -3.2), U(0.6, -3.45), U(0.96, -3.81), U(0.96, -4.47)], 0.15)
    t("DCC", [U(1.0, -3.2), U(1.0, -3.45), U(1.44, -3.89), U(1.44, -6.40), U(1.46, -6.70)], 0.15)
    t("DECN", [U(1.4, -3.2), U(1.4, -3.45), U(1.815, -3.865), U(1.815, -4.32)], 0.13)
    t("DECR", [U(2.2, -3.2), U(2.21, -3.40), U(2.21, -5.90), U(3.04, -6.70)], 0.17)
    t("DECR", [U(2.28, -4.47), U(2.72, -4.47)], 0.25)
    t("DECR", [U(3.2, -1.8), U(3.40, -1.80), U(3.95, -2.35), U(4.30, -2.53)], 0.13)
    p.via("DECR", *U(2.72, -4.47))
    p.via("DECR", *U(4.30, -2.53))
    t("DECR", [U(2.72, -4.47), U(4.30, -2.89), U(4.30, -2.53)], 0.25, IN2)
    t("NRF_VBUS", [U(-2.2, -3.2), U(-2.2, -3.36), U(-2.55, -3.71), U(-3.75, -3.71), U(-4.36, -4.32), U(-4.36, -4.575), U(-5.65, -4.575)], 0.15)
    t("XL1", [U(-3.2, -0.6), U(-4.4, -0.6), U(-4.9, -1.1), U(-6.4, -1.1)], 0.10)
    t("XL2", [U(-3.2, -0.2), U(-4.4, -0.2), U(-4.9, 0.3), U(-6.4, 0.3)], 0.10)
    # These two supply pins reach the plane at their capacitor, which leaves room below for the USB pair.
    t(V18, [U(-3.2, -2.6), U(-4.27, -2.50)], 0.13)
    t(V18, [U(-3.2, -2.2), U(-3.9, -2.45), U(-4.27, -2.50)], 0.13)
    p.no_plane_via |= {("U1", "C1"), ("U1", "E1"), ("U1", "J31")}
    t(V18, [U(-3.2, 0.2), U(-3.6, 0.6), U(-3.9, 1.35), U(-4.27, 1.70)], 0.13)
    for i in range(5):
        for j in range(5):
            p.via(GND, *U(0.2 - 2.1 + 1.05 * i, -2.0 + 1.0 * j))
    for num in ("1", "5"):
        x, y = p.pad("J3", num)
        net = p.pad_net("J3", num)
        t(net, [(x, y), (x, y + 1.0)], 0.25)
        p.via(net, x, y + 1.0)


def power(p: Pcb) -> None:
    """Follows Nordic's QFN32 layout: both input capacitors straddle the switch-node tracks right at the
    supply pin, and each buck's ground returns to its own pin before it meets the ground plane once."""
    t = p.track
    t("BUCK1_SW", [P(-2.45, -0.75), P(-2.85, -0.75), P(-3.85, -1.75), P(-6.55, -1.75)], 0.22)
    t("BUCK2_SW", [P(-2.45, 0.25), P(-2.85, 0.25), P(-3.85, 1.25), P(-6.175, 1.25)], 0.22)
    t("VSYS", [P(-2.45, -0.25), P(-4.40, -0.25)], 0.25)
    t("VSYS", [P(-4.40, -0.975), P(-4.40, 0.475)], 0.80)
    for a in (-4.0, -4.4, -4.8):
        p.via("VSYS", *P(a, -0.25))
    p.zone("VSYS", (F,), [P(-3.6, -0.55), P(-3.95, -1.05), P(-4.95, -1.05), P(-4.95, 0.55), P(-3.95, 0.55), P(-3.6, 0.05)], 20, 0.12, name="Buck supply")
    # Buck supply to the VSYS pin and its capacitor, under the chip on the bottom layer.
    t("VSYS", [P(-4.8, -0.25), (6.80, 30.75), (6.225, 30.88)], 0.50, B)
    p.zone("VSYS", (B,), [(15.70, 30.15), (5.70, 30.15), (5.70, 31.20), (15.70, 31.20)], 20, 0.15, name="System supply")
    t("VSYS", [P(2.45, 0.25), (7.30, 30.25), (6.90, 30.50), (6.225, 30.65)], 0.25)
    for y in (30.42, 30.88):
        p.via("VSYS", 6.225, y)
    # First buck: output, local ground, single tie to the plane.
    t("PVSS1", [P(-2.45, -1.25), P(-2.88, -1.25), P(-3.35, -1.85), P(-3.35, -2.35)], 0.17)
    t("PVSS1", [P(-3.35, -2.35), P(-4.40, -2.525), P(-4.525, -4.00)], 0.40)
    p.zone("PVSS1", (F,), [P(-2.95, -1.55), P(-3.65, -2.20), P(-5.25, -2.20), P(-5.25, -4.55), P(-3.80, -4.55), P(-3.80, -3.20), P(-2.95, -3.20)], 21, 0.12, name="Buck 1 local ground")
    t(V18, [P(-2.45, -1.75), P(-2.72, -1.80), P(-2.72, -3.50), P(-2.975, -4.00)], 0.13)
    t(V18, [P(-6.55, -3.20), P(-6.55, -5.10), P(-2.975, -5.10), P(-2.975, -4.00)], 0.60)
    p.zone(V18, (F,), [P(-2.20, -3.45), P(-3.60, -3.45), P(-3.60, -4.75), P(-5.45, -4.75), P(-5.45, -2.85), P(-7.50, -2.85), P(-7.50, -5.60), P(-2.20, -5.60)], 19, 0.12, name="1.8 V output")
    for i in range(6):
        p.via(V18, *P(-2.70 - 0.85 * i, -5.20))
    # Second buck.
    t("PVSS2", [P(-2.45, 0.75), P(-2.88, 0.75), P(-3.35, 1.35), P(-3.35, 1.95)], 0.17)
    t("PVSS2", [P(-3.35, 1.95), P(-4.40, 2.025), P(-5.225, 3.50)], 0.40)
    p.zone("PVSS2", (F,), [P(-2.95, 1.05), P(-3.65, 1.70), P(-5.30, 1.70), P(-5.90, 2.75), P(-5.90, 4.15), P(-4.40, 4.15), P(-3.80, 2.95), P(-2.95, 2.75)], 21, 0.12, name="Buck 2 local ground")
    t(V30, [P(-7.625, 1.25), P(-7.625, 2.60), P(-6.775, 3.50)], 0.60)
    p.zone(V30, (F,), [P(-7.25, 0.35), P(-8.15, 0.35), P(-8.15, 4.20), P(-6.20, 4.20), P(-6.20, 2.75), P(-7.25, 2.40)], 19, 0.12, name="3.0 V output")
    for y in (26.70, 27.20, 27.70):      # on to the inner layer
        p.via(V30, 17.75, y)
    t(V30, [(17.75, 26.70), (17.75, 27.70)], 0.40, IN2)
    for x, y in ((13.65, 33.35), (14.05, 33.35), (13.65, 28.05), (14.05, 28.05)):
        p.via(GND, x, y)
    # Spare load-switch pins to ground through the die pad.
    for a in (-1.25, -0.75, -0.25, 0.25):
        t(GND, [P(a, -2.45), P(a, -1.60)], 0.20)
    for i in range(3):
        for b in (-1.35, 0.55, 1.35):
            p.via(GND, *P(-1.2 + 1.2 * i, b))
    # Bus input, battery and settings on the quiet side.
    t("VBUS_5V", [P(2.45, -0.25), (7.55, 30.75), (7.10, 31.20), (6.90, 31.60), (6.38, 32.00)], 0.25)
    for x, y in ((6.38, 32.00), (6.38, 31.53), (6.90, 31.60)):
        p.via("VBUS_5V", x, y)
    t("VBUS_5V", [(6.38, 32.00), (6.38, 31.53), (6.90, 31.60)], 0.25)
    t("VBUSOUT", [P(2.45, -0.75), (7.60, 31.25), (7.42, 31.43), (7.42, 32.45), (6.82, 33.05), (6.38, 33.05)], 0.15)
    t("VBAT", [P(2.45, 0.75), (7.65, 29.75)], 0.25)
    t("VBAT", [(7.65, 29.75), (7.45, 29.67), (4.90, 29.67), (3.30, 28.30), (2.50, 28.00)], 0.35)
    t("VBAT", [(6.38, 29.67), (6.38, 29.00)], 0.40)
    p.via("VBUSOUT", 7.42, 31.43)        # ready-made layer change for the auto-router
    t("NTC_BAT", [P(2.45, 1.25), (7.55, 29.25), (6.60, 28.30), (4.50, 28.30), (4.05, 27.85), (4.05, 26.65), (3.40, 26.00), (2.50, 26.00)], 0.12)
    t("VSET1", [P(2.45, 1.75), (7.65, 28.75), (7.25, 28.35), (7.25, 27.95), (6.85, 27.55), (6.41, 27.55)], 0.12)
    x, y = p.pad("J2", "3")
    t(GND, [(x, y), (x + 1.55, y)], 0.80)
    for dy in (-0.45, 0.0, 0.45):
        p.via(GND, x + 1.55, y + dy)


def usb(p: Pcb) -> None:
    for net, num, side in (("USB_DM", "2", -1), ("USB_DP", "3", 1)):
        x, y = p.pad("J1", num)
        vx = CONTACTS[0] + side * 0.62
        p.track(net, [(x, y), (x, 44.2), (vx, 43.55)], 0.20, B)
        p.via(net, vx, 43.55)
        far, near = ("4", "3") if net == "USB_DM" else ("6", "1")
        fx, fy = p.pad("U8", far)
        nx, ny = p.pad("U8", near)
        p.track(net, [(vx, 43.55), (vx, 42.9), (fx, fy), (nx, ny)], 0.20)
    # Side by side on the bottom layer, up to via-in-pad at the processor. The order swaps at the last corner.
    lx, rx = 18.15, 18.44
    nx, ny = p.pad("U8", "3")
    p.track("USB_DM", [(nx, ny), (nx, 39.70), (17.45, 39.45)], 0.20)
    p.via("USB_DM", 17.45, 39.45)
    p.track("USB_DM", [(17.45, 39.45), (17.45, 38.60), (lx, 37.85), (lx, 8.45), (18.90, 7.72), (19.45, 7.72), (19.60, 7.87), U(-2.4, -2.8)], 0.13, B)
    p.via("USB_DM", *U(-2.4, -2.8))
    nx, ny = p.pad("U8", "1")
    p.track("USB_DP", [(nx, ny), (nx, 39.70), (18.05, 39.45)], 0.20)
    p.via("USB_DP", 18.05, 39.45)
    p.track("USB_DP", [(18.05, 39.45), (18.05, 38.60), (rx, 38.15), (rx, 9.10), (19.20, 8.40), U(-2.8, -2.8)], 0.13, B)
    p.via("USB_DP", *U(-2.8, -2.8))
    # Dock power: wide track on the bottom from the contact to the charger input.
    x, y = p.pad("J1", "1")
    p.track("VBUS_5V", [(x, y), (x, 43.6), (12.3, 41.95), (12.3, 37.6), (6.90, 32.2), (6.90, 31.60)], 0.60, B)
    p.track("VBUS_5V", [(6.90, 31.60), (6.38, 31.53), (6.38, 32.00)], 0.40, B)
    ex, ey = p.pad("U8", "5")
    p.via("VBUS_5V", ex, 41.55)
    p.track("VBUS_5V", [(ex, ey), (ex, 41.55)], 0.20)
    p.track("VBUS_5V", [(ex, 41.55), (12.3, 41.55)], 0.30, B)
    x, y = p.pad("TP2", "1")
    p.track(V18, [(x, y), (x, y - 0.95)], 0.25, B)
    p.via(V18, x, y - 0.95)
    x, y = p.pad("J1", "4")
    p.track(GND, [(x, y), (x + 1.55, y)], 0.80, B)
    for dy in (-0.5, 0.0, 0.5):
        p.via(GND, x + 1.35, y + dy)


def plane_vias(p: Pcb) -> List[str]:
    """Drops every ground and 1.8 V pad straight into its plane with a filled, capped via in the pad."""
    missed: List[str] = []
    items = p._items()
    for ref, fp in p.fps.items():
        for pad in fp.Pads():
            num, net = str(pad.GetNumber()), pad.GetNetname()
            if net not in (GND, V18) or not num or (ref, num) in p.no_plane_via or pad.GetDrillSizeX() > 0 or fp.GetLayer() == B:
                continue
            c = pad.GetPosition()
            x, y = c.x / 1e6, c.y / 1e6
            sx, sy = pad.GetSizeX() / 1e6, pad.GetSizeY() / 1e6
            if min(sx, sy) > 1.6:
                continue                      # die pads have their own via pattern
            if any(isinstance(i, K.pcbnew.PCB_VIA) and i.GetNetname() == net and pad.HitTest(i.GetPosition()) for i in items):
                continue
            for dx, dy in ((0, 0), (0.12, 0), (-0.12, 0), (0, 0.12), (0, -0.12), (0.2, 0), (-0.2, 0), (0, 0.2), (0, -0.2)):
                if pad.HitTest(K.vec(x + dx, y + dy)) and p.via_fits(net, x + dx, y + dy, gap=0.098, items=items):
                    items.append(p.via(net, x + dx, y + dy))
                    break
            else:
                missed.append(f"{ref}.{num}")
    return missed


def die_pad_vias(p: Pcb) -> None:
    for ref, dx, dy, nx, ny in (("U3", 0.95, 1.0, 3, 4), ("U4", 0.95, 1.0, 3, 4)):
        cx, cy = p.fps[ref].GetPosition().x / 1e6, p.fps[ref].GetPosition().y / 1e6
        for i in range(nx):
            for j in range(ny):
                p.via(GND, cx + (i - (nx - 1) / 2) * dx, cy + (j - (ny - 1) / 2) * dy)


# Areas the auto-router must leave alone: name, layers, box, tracks blocked, vias blocked.
ROUTER_KEEPOUTS = [
    ("32 MHz crystal and radio supply", (F,), (25.00, 4.00, 28.70, 9.00), True, True),
    ("radio path", (F,), (25.40, 0.0, 30.60, 10.60), True, True),
    ("32 kHz crystal", (F,), (14.70, 9.00, 18.55, 12.05), True, True),
    ("antenna", (F, IN2, B), (28.40, 0.0, 34.50, 6.60), True, True),
    ("buck converters", (F,), (13.35, 26.20, 19.15, 36.20), True, True),
    ("power chip pads", (F,), (7.50, 28.40, 8.60, 32.60), False, True),
    ("programming pads", (F,), (24.20, 18.10, 27.80, 20.50), False, True),
    ("dock contacts", (B,), (12.90, 44.20, 22.60, 46.30), False, True),
    ("test pads", (B,), (20.0, 38.8, 33.2, 40.0), False, True),
    ("under the vibration sensor", (F,), (10.25, 0.50, 11.35, 3.60), True, True),
]
SIGNAL, POWER = 0, 1
CLASSES = [{"name": "signal", "width": 0.10}, {"name": "power", "width": 0.25}]
POWER_NETS = ("VBAT", "VSYS", "VBUS_5V", V30, "AVDD_1V8", "MOTOR_P", "MOTOR_N")


def route(p: Pcb, work: Path) -> str:
    problem = K.routing_problem(p, CLASSES, {n: POWER for n in POWER_NETS}, {GND, V18}, ROUTER_KEEPOUTS, clearance=0.095, via=0.30, drill=0.15, edge=0.25, hole_gap=0.20, npth_gap=0.20, size=(W, H))
    return K.autoroute(p, problem, work)


def pour(p: Pcb) -> None:
    """Planes and fills. Inner 1 and 3 are unbroken ground, inner 4 is the 1.8 V plane."""
    m = 0.25
    box = [(m, m), (W - m, m), (W - m, H - m), (m, H - m)]
    p.zone(GND, (IN1,), box, 0, 0.12, name="Ground plane 1")
    p.zone(GND, (IN3,), box, 0, 0.12, name="Ground plane 2")
    p.zone(V18, (IN4,), box, 0, 0.12, name="1.8 V plane")
    for ly, nm in ((F, "top"), (IN2, "inner 2"), (B, "bottom")):
        p.zone(GND, (ly,), box, 0, 0.13 if ly != F else 0.15, name=f"Ground fill {nm}")


FAST = ("NAND_SCK", "NAND_SCK_SRC", "NAND_MOSI", "NAND_MISO", "PDM_CLK", "PDM_CLK_R", "PDM_CLK_CALL", "PDM_DATA", "USB_DP", "USB_DM")


def stitch(p: Pcb, step: float = 1.6) -> int:
    """Ties the ground fills and planes together: first beside each layer change of a fast line, so that its return current
    can change layer with it, then on a loose grid wherever a via fits with room to spare."""
    items, n = p._items(), 0
    x0, y0, x1, y1 = ANT_CLEAR
    marks = [(f.GetPosition().x / 1e6, f.GetPosition().y / 1e6) for r, f in p.fps.items() if r.startswith("FID")]
    pours = [z for z in p.b.Zones() if not z.GetIsRuleArea() and z.GetNetname() != GND and not z.GetZoneName().startswith("1.8 V plane")]

    def clear(x: float, y: float) -> bool:
        return (not (x0 - 0.2 < x < x1 + 0.2 and y0 - 0.2 < y < y1 + 0.2) and not any(z.Outline().Collide(K.vec(x, y), K.mm(0.30)) for z in pours)
                and all(math.dist((x, y), c) > 1.6 for c in marks) and p.inside(x, y, 0.45)
                and not any(b[0] - 0.2 < x < b[2] + 0.2 and b[1] - 0.2 < y < b[3] + 0.2 for _, _, b, _, no_vias in ROUTER_KEEPOUTS if no_vias))

    for spots in p.spots_beside(FAST, 1.0, 0.45):
        for x, y in spots:
            if clear(x, y) and p.via_fits(GND, x, y, gap=0.10, hole_gap=0.25, same_net_pads_ok=False, items=items):
                items.append(p.via(GND, x, y, locked=False))
                n += 1
                break
    j = 0
    y = 0.9
    while y < H:
        x = 0.9 + (step / 2 if j % 2 else 0)
        while x < W:
            if clear(x, y) and p.via_fits(GND, x, y, gap=0.13, hole_gap=0.35, same_net_pads_ok=False, items=items):
                items.append(p.via(GND, x, y, locked=False))
                n += 1
            x += step
        y += step * 0.866
        j += 1
    return n
