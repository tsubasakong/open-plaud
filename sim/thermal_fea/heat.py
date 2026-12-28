#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["build123d==0.15.0", "matplotlib"]
# ///
"""How warm the card gets while charging. Steady heat flow through every part and air gap of the Rev D card, solved by CalculiX.

    uv run sim/thermal_fea/heat.py

Heat: the power chip's charger is linear, so it burns (5.0 V - battery voltage) x charge current. Worst moment: a nearly
empty 210 mAh cell at 3.0 V taking 1C, 210 mA -> 0.42 W, plus 0.03 W for the rest of the chip and 0.03 W in the processor.
Air: 8 W/m2K on every free face, the low end for still air plus radiation from an anodised case. In the dock the back face
counts as perfectly insulated. Results are temperature rises, so they can be added to any room temperature.
Case: aluminium with a plastic corner. The first cards get a printed one, which spreads hardly any heat, so that is
calculated too, at full charging current and at the 90 mA with which the first cards should start.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Tuple

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import card_grid as g  # noqa: E402

c = g.c
P_CHARGER, P_SLOW, P_CPU = 0.45, 0.21, 0.03                  # W. Charging with 210 mA, with 90 mA; the processor
# Heat conductivity in W/mK: along the card, through the card. Board: 0.115 mm of copper in 0.8 mm; battery: typical pouch cell.
K = {g.AIR: (0.026, 0.026), g.ALU: (167, 167), g.PLASTIC: (0.2, 0.2), g.BOARD: (40, 1.0), g.BATTERY: (25, 1.0), g.FOAM: (0.06, 0.06), g.PAD: (3, 3), g.CHIP: (5, 5),
     g.RUBBER: (0.2, 0.2), g.MAGNET: (9, 9), g.MOTOR: (15, 15), g.CERAMIC: (3, 3)}
Z = [0, 0.25, 0.5, 0.6, 0.7, 1.1, 1.5, 1.75, 2.4, 2.5, 2.8, 2.9, 3.15, 3.4]


def solve(step: float, h: float, docked: bool, charger: float = P_CHARGER, printed: bool = False) -> Dict:
    spread = {**K, g.ALU: K[g.PLASTIC]} if printed else K
    mx, my = g.marks_xy()
    x, y, z = g.lines(mx, step), g.lines(my, step), g.lines(Z, 0.5)
    m = g.paint(x, y, z)
    nx, ny, nz = m.shape
    node = lambda i, j, k: 1 + i + (nx + 1) * (j + (ny + 1) * k)
    I, J, L = np.meshgrid(np.arange(nx), np.arange(ny), np.arange(nz), indexing="ij")
    eid = 1 + I + nx * (J + ny * L)
    con = np.stack([node(I, J, L), node(I + 1, J, L), node(I + 1, J + 1, L), node(I, J + 1, L), node(I, J, L + 1), node(I + 1, J, L + 1), node(I + 1, J + 1, L + 1), node(I, J + 1, L + 1)], -1)
    vol = np.diff(x)[:, None, None] * np.diff(y)[None, :, None] * np.diff(z)[None, None, :]
    xc, yc = (x[1:] + x[:-1]) / 2, (y[1:] + y[:-1]) / 2

    def chip(ref: str) -> np.ndarray:
        a0, b0, a1, b1 = c.P[ref].box
        return (m == g.CHIP) & ((xc > a0) & (xc < a1))[:, None, None] & ((yc > b0) & (yc < b1))[None, :, None]

    heat = [(chip("U2"), charger), (chip("U1"), P_CPU)]
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "card.inp"
        with f.open("w") as o:
            o.write("*NODE, NSET=Nall\n")
            kk, jj, ii = np.meshgrid(np.arange(nz + 1), np.arange(ny + 1), np.arange(nx + 1), indexing="ij")
            np.savetxt(o, np.column_stack([node(ii, jj, kk).ravel(), x[ii].ravel(), y[jj].ravel(), z[kk].ravel()]), fmt="%d,%.5f,%.5f,%.5f")
            for mat in sorted(K):
                s = m == mat
                if not s.any():
                    continue
                o.write(f"*ELEMENT, TYPE=DC3D8, ELSET=E{mat}\n")
                np.savetxt(o, np.column_stack([eid[s], con[s]]), fmt="%d", delimiter=",")
                o.write(f"*MATERIAL, NAME=M{mat}\n*CONDUCTIVITY, TYPE=ORTHO\n{spread[mat][0] / 1000:.6e},{spread[mat][0] / 1000:.6e},{spread[mat][1] / 1000:.6e},293.\n*SOLID SECTION, ELSET=E{mat}, MATERIAL=M{mat}\n")
            o.write("*STEP\n*HEAT TRANSFER, STEADY STATE\n1.,1.\n")
            for s, watt in heat:
                q = watt / float(np.broadcast_to(vol, m.shape)[s].sum())
                o.write("*DFLUX\n" + "".join(f"{e},BF,{q:.6e}\n" for e in eid[s]))
            o.write("*FILM\n")
            faces = [(eid[:, :, -1], 2), (eid[:, 0, :], 3), (eid[-1, :, :], 4), (eid[:, -1, :], 5), (eid[0, :, :], 6)] + ([] if docked else [(eid[:, :, 0], 1)])
            for e, n in faces:
                o.write("".join(f"{v},F{n},0.,{h * 1e-6:.4e}\n" for v in e.ravel()))
            o.write("*NODE PRINT, NSET=Nall\nNT\n*END STEP\n")
        r = subprocess.run(["ccx", "-i", "card"], cwd=td, capture_output=True, text=True)
        dat = f.with_suffix(".dat")
        if not dat.exists() or not dat.stat().st_size:
            raise SystemExit("CalculiX failed:\n" + r.stdout[-1500:])
        rows = np.array([[float(v) for v in l.split()] for l in dat.read_text().splitlines() if len(l.split()) == 2 and l.split()[0].isdigit()])
    T = np.zeros((nx + 1) * (ny + 1) * (nz + 1) + 1)
    T[rows[:, 0].astype(int)] = rows[:, 1]
    T = T[1:].reshape(nz + 1, ny + 1, nx + 1).transpose(2, 1, 0)
    cell = sum(T[a:nx + a, b:ny + b, d:nz + d] for a in (0, 1) for b in (0, 1) for d in (0, 1)) / 8
    # Heat leaving through the faces must equal the heat put in.
    q4 = lambda F: (F[1:, 1:] + F[1:, :-1] + F[:-1, 1:] + F[:-1, :-1]) / 4
    dx, dy, dz = np.diff(x), np.diff(y), np.diff(z)
    out = (q4(T[:, :, -1]) * np.outer(dx, dy)).sum() + sum((q4(T[:, s, :]) * np.outer(dx, dz)).sum() for s in (0, -1)) + sum((q4(T[s, :, :]) * np.outer(dy, dz)).sum() for s in (0, -1))
    out = (out + (0 if docked else (q4(T[:, :, 0]) * np.outer(dx, dy)).sum())) * h * 1e-6
    metal = m[:, :, -1] == g.ALU
    top = q4(T[:, :, -1])
    return {"x": x, "y": y, "T": T, "rise": {"warmest point of the case": round(float(max(top.max(), T[:, :, 0].max())), 1), "case, average of the lid": round(float(top[metal].mean()), 1),
            "battery, warmest": round(float(cell[m == g.BATTERY].max()), 1), "power chip, average": round(float(cell[chip("U2")].mean()), 1)}, "cells": int(m.size), "heat out / heat in": round(float(out / (charger + P_CPU)), 4)}


def picture(r: Dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    ramp = LinearSegmentedColormap.from_list("heat", ["#fdeee2", "#f6b98a", "#e07b39", "#a8481a", "#5c220a"])
    top = r["T"][:, :, -1]
    fig, ax = plt.subplots(figsize=(8.4, 5.4), dpi=160)
    im = ax.pcolormesh(r["x"], r["y"], top.T, cmap=ramp, shading="gouraud")
    for levels, ink in (([6, 8], "#3a2a20"), ([10, 11, 11.5, 12], "white")):               # white lines where the picture is dark
        cs = ax.contour(r["x"], r["y"], top.T, levels=levels, colors=ink, linewidths=0.7)
        ax.clabel(cs, levels=[v for v in levels if v in (8, 11, 11.5)], fmt="+%.1f", fontsize=8.5)
    ax.add_patch(plt.Rectangle((c.RF_X, c.RF_Y), 42.8 - c.RF_X, 27 - c.RF_Y, fill=False, ec="#3a2a20", lw=0.8, ls="--"))
    ax.text(c.RF_X, 27.6, "plastic corner", fontsize=8, color="#2b2420")
    u = c.PMIC
    ax.plot(u.x, u.y, "o", mfc="none", mec="white", ms=14)
    ax.annotate("power chip below", (u.x + 1.2, u.y - 1.4), (u.x + 9, u.y - 12.5), fontsize=8.5, color="white", arrowprops={"arrowstyle": "-", "color": "white", "lw": 0.7})
    ax.set(aspect="equal", xlabel="mm", ylabel="mm")
    ax.set_title(f"Front of the card while charging in the dock: degrees above room temperature\n{P_CHARGER + P_CPU:.2f} W, still air, back insulated by the dock. Calculated, not measured", fontsize=10, loc="left", pad=18)
    fig.colorbar(im, ax=ax, shrink=0.72, label="°C above room")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.savefig(path, bbox_inches="tight")
    print("wrote", path.name)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()
    runs: Dict[str, Tuple] = {"in the dock, still air": (1.0, 8.0, True), "in the dock, coarser mesh": (2.0, 8.0, True), "in the dock, normal room air": (1.0, 12.0, True),
                              "held free in air, still air": (1.0, 8.0, False), "printed case, in the dock, still air": (1.0, 8.0, True, P_CHARGER, True),
                              "printed case, in the dock, still air, 90 mA": (1.0, 8.0, True, P_SLOW, True)}
    with ThreadPoolExecutor(3) as pool:
        res = dict(zip(runs, pool.map(lambda v: solve(*v), runs.values())))
    for k, r in res.items():
        print(f"{k:54s} {r['cells']:6d} cells, heat balance {r['heat out / heat in']:.3f}: " + ", ".join(f"{n} +{v}" for n, v in r["rise"].items()))
        if abs(r["heat out / heat in"] - 1) > 0.01:
            raise SystemExit("heat balance is off by more than 1 %")
    if not a.no_write:
        (HERE / "exports").mkdir(exist_ok=True)
        picture(res["in the dock, still air"], HERE / "exports/voxcard_thermal_contour.png")
        keep = {k: {n: v for n, v in r.items() if n in ("rise", "cells", "heat out / heat in")} for k, r in res.items()}
        (HERE / "exports/results.json").write_text(json.dumps({"revision": "D", "made_from": g.made_from("sim/thermal_fea/heat.py"), "watts": {"power chip": P_CHARGER, "power chip at 90 mA": P_SLOW, "processor": P_CPU}, "degrees above room temperature": keep}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
