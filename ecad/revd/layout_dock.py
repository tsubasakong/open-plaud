"""Dock board: 41 x 17.5 mm, two layers. The USB-C port sits in the middle of the dock's back edge and the
spring pins 21 mm to its right, under the card's contacts.

Board coordinates: x = X + 10.5, y = -12.5 - Y, where X and Y are the case model's axes.
"""
from __future__ import annotations

from pathlib import Path
from typing import List

from . import board as K
from .board import B, F, Netlist, Pcb

W, H = 41.0, 17.5
OFFSET = (-10.5, -12.5)
GND = "GND"
HOLES = ((2.9, 2.7), (38.1, 2.7), (2.9, 14.8), (38.1, 14.8))
PINS = (31.5, 8.75)
USB = (10.5, 14.35)
SIGNAL, POWER = 0, 1
CLASSES = [{"name": "signal", "width": 0.20}, {"name": "power", "width": 0.60}]


def build(path: Path, pretty: Path, netlist: Netlist) -> Pcb:
    p = Pcb(path, pretty, "VoxDock", netlist, [(0, 0, 1.0), (W, 0, 1.0), (W, H, 1.0), (0, H, 1.0)], False, 1.6)
    put = p.put
    put("J1", *USB)
    put("J2", *PINS)
    put("U1", 10.5, 5.6, 90)
    put("U2", 18.0, 8.4)
    put("C1", 14.35, 7.45, 180)
    put("C2", 21.7, 7.45)
    put("R3", 21.7, 9.3)
    put("R5", 17.5, 11.3)
    put("R1", 5.4, 8.1, 180)
    put("R2", 5.4, 6.4, 180)
    put("D1", 19.6, 14.9)
    put("D2", 25.2, 16.3)
    put("R4", 25.2, 14.5)
    put("TP1", 31.4, 14.6)
    put("TP2", 34.4, 14.6)
    for i, (x, y) in enumerate(((6.7, 2.2), (33.9, 2.2), (28.7, 15.7))):
        put(f"FID{i + 1}", x, y)
    for i, (x, y) in enumerate(HOLES):
        put(f"H{i + 1}", x, y)
    p.track(GND, [p.pad("U1", "2"), (10.5, 8.3)], 0.40)      # this pin sits between the two data tracks
    p.via(GND, 10.5, 8.3, 0.60, 0.30)
    p.track(GND, [p.pad("U2", "2"), (18.0, 8.4)], 0.30)
    p.track(GND, [p.pad("U2", "3"), (18.0, 9.35), (18.0, 8.4)], 0.30)
    p.via(GND, 18.0, 8.4, 0.60, 0.30)
    p.silk("VoxDock Rev D", 20.5, 1.6, 1.0)
    for i, txt in enumerate(("5V", "D-", "D+", "G")):
        p.silk(txt, PINS[0] - 3.81 + 2.54 * i, 10.7, 0.8)
    p.silk("5V", 31.4, 12.7, 0.8)
    p.silk("GND", 34.4, 12.7, 0.8)
    p.silk("VoxDock Rev D - 5 V USB-C in", 22.0, 13.0, 1.0, bottom=True)
    return p


def route(p: Pcb, work: Path) -> str:
    keep = [("USB-C shell", (F,), (USB[0] - 4.9, 11.3, USB[0] + 4.9, H), True, True)]
    prob = K.routing_problem(p, CLASSES, {"VBUS_IN": POWER, "VBUS_5V": POWER}, {GND}, keep, clearance=0.155, via=0.60, drill=0.30, edge=0.30, hole_gap=0.25, npth_gap=0.25, size=(W, H), via_cost=3.0)
    return K.autoroute(p, prob, work)


def pour(p: Pcb) -> None:
    m = 0.3
    for ly, nm in ((F, "top"), (B, "bottom")):
        p.zone(GND, (ly,), [(m, m), (W - m, m), (W - m, H - m), (m, H - m)], 0, 0.2, min_w=0.2, solid=False, name=f"Ground fill {nm}")


def stitch(p: Pcb, step: float = 2.4) -> int:
    items, n = p._items(), 0
    marks = [(f.GetPosition().x / 1e6, f.GetPosition().y / 1e6) for r, f in p.fps.items() if r.startswith("FID")]
    for spots in p.spots_beside(("USB_DP", "USB_DM"), 1.5, 0.85):               # a way home for the data lines' return current
        for x, y in spots:
            if p.inside(x, y, 0.7) and all((x - a) ** 2 + (y - b) ** 2 > 1.9 ** 2 for a, b in marks) and p.via_fits(GND, x, y, d=0.6, h=0.3, gap=0.20, hole_gap=0.35, same_net_pads_ok=False, items=items):
                items.append(p.via(GND, x, y, 0.6, 0.3, locked=False))
                n += 1
                break
    y, j = 1.0, 0
    while y < H:
        x = 1.0 + (step / 2 if j % 2 else 0)
        while x < W:
            ok = p.inside(x, y, 0.7) and all((x - a) ** 2 + (y - b) ** 2 > 1.9 ** 2 for a, b in marks)
            if ok and p.via_fits(GND, x, y, d=0.6, h=0.3, gap=0.25, hole_gap=0.5, same_net_pads_ok=False, items=items):
                items.append(p.via(GND, x, y, 0.6, 0.3, locked=False))
                n += 1
            x += step
        y += step * 0.866
        j += 1
    return n
