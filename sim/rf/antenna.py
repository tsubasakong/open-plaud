#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["build123d==0.15.0", "matplotlib", "numba"]
# ///
"""How much of the radio's power leaves the finished card, compared with the antenna maker's own test board.

    uv run sim/rf/antenna.py

The maker (Johanson 2450AT18D0100, datasheet rev 5.0) measured 72 % on a 40 x 20 mm bare board. The same current loop is
placed on that board and in the card. The more power the loop radiates in its surroundings, the smaller the share the
antenna loses as heat; that loss is set so the maker's board comes out at 72 %. The case and battery are perfect metal
here, plastics and board material have their real losses. The numbers rank designs; a finished card still needs
measuring and its matching parts tuning.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
FREQS = (2.36e9, 2.40e9, 2.44e9, 2.48e9, 2.52e9)
MAKER = 0.72
FR4, GLASS_PC, CHIP, SOFT, CERAMIC = (4.2, 0.02), (3.1, 0.007), (4.0, 0.01), (3.0, 0.01), (8.0, 0.002)
CASES = {"maker": "Antenna maker's test board", "board": "Rev D board without a case", "card": "Rev D card", "metal": "Rev D card with a metal corner, as in Rev C"}


def makers_board():
    from fdtd import Sim, axis
    x = np.concatenate([np.linspace(-20, -2, 10), np.linspace(-2, 2, 5)[1:], np.linspace(2, 20, 10)[1:]])
    y = np.concatenate([np.linspace(-10, 4, 8), np.linspace(4, 9.2, 6)[1:], [10.0]])
    s = Sim(axis(x), axis(y), axis([0, 0.3, 0.6, 0.8, 1.1, 1.4, 1.7, 2.0], 80))
    s.insulator(s.cells(-20, 20, -10, 10, 0, 0.8), *FR4)
    s.metal[s.cells(-20, 20, -10, 10, 0, 0.6)] = True
    s.metal[s.cells(-2, 2, 4, 10, 0, 0.6)] = False
    s.insulator(s.cells(-1.6, 1.6, 8.4, 10, 0.8, 2.0), *CERAMIC)
    s.wire((-2, 9.2, 0.6), (-2, 9.2, 0.8), (2, 9.2, 0.8), (2, 9.2, 0.6))
    return s


def card(case: bool, metal_corner: bool):
    import card_grid as g
    from fdtd import Sim, axis
    c, ant = g.c, g.ANT
    x0, x1, y0, y1 = g.CLEAR
    edge_x = lambda a, b, step: list(g.lines([a, b], step))[1:]
    bx0, by0, bx1, by1 = c.BOARD.outline
    x = [-c.CARD_LEN / 2]
    for to, step in ((-c.IN_X, 1.8), (c.RIB_X0, 3.0), (c.RIB_X1, 1.5), (bx0, 0.6), (c.RF_X - c.LAP, 2.6), (c.RF_X, 1.0), (x0, 1.0), (x1, 0.8), (bx1, 0.9), (c.IN_X, 0.8), (c.CARD_LEN / 2, 0.9)):
        x += edge_x(x[-1], to, step)
    y = [-c.CARD_WID / 2]
    for to, step in ((-c.IN_Y, 1.8), (by0, 1.2), (c.RF_Y - c.LAP, 2.6), (c.RF_Y, 1.0), (y0, 1.0), (ant.y, 0.96), (by1, 0.6), (c.IN_Y, 0.6), (c.CARD_WID / 2, 0.9)):
        y += edge_x(y[-1], to, step)
    z = [0, 0.25, c.FLOOR, *np.linspace(c.PCB_Z0, c.PCB_Z1, 4), c.PCB_Z1 + 0.2, 2.1, 2.5, c.TRAY_TOP, 3.15, c.CARD_THK]
    s = Sim(axis(x), axis(y), axis(z, 80))
    m = g.paint(*s.mm, metal_corner=metal_corner)
    if not case:
        m[~np.isin(m, (g.BOARD, g.CHIP, g.CERAMIC))] = g.AIR
    for mat, props in ((g.PLASTIC, GLASS_PC), (g.CHIP, CHIP), (g.FOAM, SOFT), (g.PAD, SOFT), (g.RUBBER, SOFT), (g.CERAMIC, CERAMIC), (g.BOARD, FR4)):
        s.insulator(m == mat, *props)
    s.metal[np.isin(m, (g.ALU, g.BATTERY, g.MAGNET, g.MOTOR, g.SCREW))] = True
    copper = (m == g.BOARD)                                   # six copper layers tied together count as solid metal, except beside the antenna
    clear = np.zeros_like(copper)
    clear[s.cells(x0, x1, y0, y1, c.PCB_Z0, c.PCB_Z1)] = True
    s.metal[copper & ~clear] = True
    top = c.PCB_Z1
    s.wire((x0, ant.y, top), (x0, ant.y, top + 0.2), (x1, ant.y, top + 0.2), (x1, ant.y, top))
    return s


BUILD = {"maker": makers_board, "board": lambda: card(False, False), "card": lambda: card(True, False), "metal": lambda: card(True, True)}


def picture(eff: Dict[str, float], path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(CASES)
    fig, ax = plt.subplots(figsize=(8.0, 2.9), dpi=160)
    vals = [eff[k] * 100 for k in names]
    ax.barh(range(len(names)), vals, height=0.55, color=["#2a78d6" if k == "card" else "#b9c6d6" for k in names])
    for i, v in enumerate(vals):
        ax.text(v + 1.2, i, f"{v:.0f} %" if v >= 1 else "under 1 %", va="center", fontsize=10, color="#1f2933")
    ax.set_yticks(range(len(names)), [CASES[k] for k in names], fontsize=10)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("share of the radio's power that leaves the device, 2.44 GHz")
    ax.set_title("Radiated power, simulated. The maker's board is set to its measured 72 %", fontsize=10.5, loc="left")
    for k in ("top", "right", "left"):
        ax.spines[k].set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.savefig(path, bbox_inches="tight")
    print("wrote", path.name)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--case", choices=list(CASES), help=argparse.SUPPRESS)
    ap.add_argument("--ns", type=float, default=7.0, help="simulated time in nanoseconds")
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()
    if a.case:
        r = BUILD[a.case]().run(a.ns * 1e-9, FREQS)
        print(json.dumps({"radiation": r["radiation"].tolist(), "input": r["input"].real.tolist(), "reactance": r["input"].imag.tolist(), "cells": int(r["cells"])}))
        return
    env = {**os.environ, "NUMBA_NUM_THREADS": "2"}

    def one(k: str) -> dict:
        p = subprocess.run([sys.executable, __file__, "--case", k, "--ns", str(a.ns)], capture_output=True, text=True, env=env)
        if p.returncode:
            raise SystemExit(p.stderr[-1500:])
        return json.loads(p.stdout.strip().splitlines()[-1])
    with ThreadPoolExecutor(3) as pool:
        raw = dict(zip(CASES, pool.map(one, CASES)))
    mid = FREQS.index(2.44e9)
    lost = raw["maker"]["radiation"][mid] * (1 / MAKER - 1)
    eff = {k: v["radiation"][mid] / (v["radiation"][mid] + lost) for k, v in raw.items()}
    for k, v in raw.items():
        r = v["radiation"]
        print(f"{CASES[k]:44s} {100 * eff[k]:5.1f} %   radiation resistance {r[mid]:.3f} ohm by power flow, {v['input'][mid]:.3f} at the source; "
              f"at 2.40 / 2.48 GHz {100 * r[1] / (r[1] + lost):.0f} / {100 * r[3] / (r[3] + lost):.0f} %; {v['cells']} cells")
    if not a.no_write:
        picture(eff, HERE / "antenna_efficiency.png")
        import card_grid as g
        (HERE / "antenna.json").write_text(json.dumps({"revision": "D", "made_from": g.made_from("sim/rf/fdtd.py", "sim/rf/antenna.py"), "simulated ns": a.ns, "share radiated at 2.44 GHz": {CASES[k]: round(e, 4) for k, e in eff.items()}, "GHz": [f / 1e9 for f in FREQS],
                                                       "raw": {CASES[k]: {n: [round(x, 5) for x in q] if isinstance(q, list) else q for n, q in v.items()} for k, v in raw.items()}}, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
