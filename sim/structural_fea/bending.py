#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["build123d==0.15.0", "matplotlib"]
# ///
"""How much force the Rev D card stands. Three load cases on the aluminium and plastic case, solved by CalculiX.

    uv run sim/structural_fea/bending.py

  1  bent over two bars 75 mm apart, 100 N in the middle (the usual three-point bending test)
  2  a thumb pressing 50 N on a 10 mm spot of the lid, card lying on a table: over the middle of the battery, and over
     the vibration sensor
  3  the dock's four spring pins pushing the board up, with and without the silicone support pad

The lid is held by six screws, and between them it can slide on the walls but not lift or sink. How much that sliding
matters is unknown until a card is built, so cases 1 and 2 are run both ways: free to slide, and as if glued.
Battery, circuit board and foam are left out of cases 1 and 2, so the real card is a little stiffer. The lid's shallow
hollows are left out too. The one over the vibration sensor is so small that it adds about 0.001 mm.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import card_grid as g  # noqa: E402

c = g.c
# Stiffness in N/mm2 and sideways contraction: 6061-T6; polycarbonate with 20 % glass; 6-layer FR-4; 45 Shore A silicone.
STIFF = {g.ALU: (68900.0, 0.33), g.PLASTIC: (6000.0, 0.36), g.BOARD: (22000.0, 0.18), g.RUBBER: (1.8, 0.45)}
YIELD = {"aluminium": 276.0, "plastic": 90.0}                # N/mm2; plain PC/ABS would only stand about 50
Z = [0, 0.25, 0.5, 0.6, 0.7, 1.1, 1.5, 1.75, 2.4, 2.5, 2.8, 2.9, 3.15, 3.4]
CORNERS = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))


class Mesh:
    def __init__(self, step: float, mats: Tuple[int, ...], slide: bool, extra_x=(), extra_y=()):
        mx, my = g.marks_xy()
        self.x, self.y, self.z = g.lines(mx + list(extra_x), step), g.lines(my + list(extra_y), step), g.lines(Z, 0.5)
        m = g.paint(self.x, self.y, self.z)
        self.m = np.where(np.isin(m, mats), m, 0)
        nx, ny, nz = m.shape
        I, J, L = np.nonzero(self.m)
        self.cells = (I, J, L)
        self.mat = self.m[I, J, L]
        num = lambda i, j, k: 1 + i + (nx + 1) * (j + (ny + 1) * k)
        self.con = np.stack([num(I + a, J + b, L + d) for a, b, d in CORNERS], -1)
        i, j, k = np.meshgrid(np.arange(nx + 1), np.arange(ny + 1), np.arange(nz + 1), indexing="ij")
        self.xyz = np.zeros((num(nx, ny, nz) + 1, 3))
        self.xyz[num(i, j, k)] = np.stack([self.x[i], self.y[j], self.z[k]], -1)
        self.pairs: List[Tuple[int, int]] = []
        if slide:                                            # separate the lid from the walls everywhere but at the screws
            top = int(np.argmin(abs(self.z - c.TRAY_TOP)))
            above = L >= top
            nodes = num(i[:, :, top], j[:, :, top], top)
            near_screw = np.zeros(nodes.shape, bool)
            for px, py in g.screws():
                near_screw |= np.hypot(self.x[i[:, :, top]] - px, self.y[j[:, :, top]] - py) < 2.0
            both = np.intersect1d(np.unique(self.con[above]), np.unique(self.con[~above]))
            both = np.setdiff1d(both, nodes[near_screw])
            twin = {int(n): len(self.xyz) + q for q, n in enumerate(both)}
            self.xyz = np.vstack([self.xyz, self.xyz[both]])
            up = self.con[above]
            self.con[above] = np.vectorize(lambda n: twin.get(int(n), n))(up)
            self.pairs = [(int(n), t) for n, t in twin.items()]
        self.used = np.unique(self.con)

    def pick(self, cond: np.ndarray) -> np.ndarray:
        return self.used[cond[self.used]]

    def solve(self, hold: List[Tuple[np.ndarray, int, int]], push: Tuple[np.ndarray, float]) -> Tuple[np.ndarray, np.ndarray]:
        """hold: (nodes, first direction, last direction) kept still; push: (nodes, total force up). Returns movement and stress."""
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "card.inp"
            with f.open("w") as o:
                o.write("*NODE\n")
                np.savetxt(o, np.column_stack([self.used, self.xyz[self.used]]), fmt="%d,%.5f,%.5f,%.5f")
                for mat in np.unique(self.mat):
                    s = self.mat == mat
                    o.write(f"*ELEMENT, TYPE=C3D8I, ELSET=E{mat}\n")
                    np.savetxt(o, np.column_stack([np.nonzero(s)[0] + 1, self.con[s]]), fmt="%d", delimiter=",")
                    o.write(f"*MATERIAL, NAME=M{mat}\n*ELASTIC\n{STIFF[mat][0]},{STIFF[mat][1]}\n*SOLID SECTION, ELSET=E{mat}, MATERIAL=M{mat}\n")
                held = {int(n) for nodes, a, b in hold for n in nodes if a <= 3 <= b}
                for a, b in self.pairs:
                    if a not in held:
                        o.write(f"*EQUATION\n2\n{b},3,1.,{a},3,-1.\n")
                o.write("*STEP\n*STATIC\n*BOUNDARY\n")
                for nodes, a, b in hold:
                    o.write("".join(f"{n},{a},{b}\n" for n in nodes))
                nodes, total = push
                o.write("*CLOAD\n" + "".join(f"{n},3,{total / len(nodes):.8f}\n" for n in nodes))
                o.write("*NODE FILE\nU\n*EL FILE\nS\n*END STEP\n")
            r = subprocess.run(["ccx", "-i", "card"], cwd=td, capture_output=True, text=True)
            frd = f.with_suffix(".frd")
            if not frd.exists() or "DISP" not in (text := frd.read_text()):
                raise SystemExit("CalculiX failed:\n" + r.stdout[-1500:])
        u, s = np.zeros((len(self.xyz), 3)), np.zeros((len(self.xyz), 6))
        what = ""
        for l in text.splitlines():
            if l.startswith(" -4"):
                what = l[5:13].strip()
            elif l.startswith(" -3"):
                what = ""
            elif l.startswith(" -1") and what in ("DISP", "STRESS"):
                n, v = int(l[3:13]), [float(l[13 + 12 * q:25 + 12 * q]) for q in range(6 if what == "STRESS" else 3)]
                (u if what == "DISP" else s)[n] = v
        xx, yy, zz, xy, yz, zx = s.T
        return u, np.sqrt(0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) + 3 * (xy ** 2 + yz ** 2 + zx ** 2))

    def peak(self, stress: np.ndarray, mat: int, away: np.ndarray) -> float:
        """Stress that 99.9 % of the material stays under, away from loads and supports. The last 0.1 % sits on sharp inner
        corners and on the edge of the model's rigid screw joints, where a finer mesh only gives a higher number."""
        n = np.unique(self.con[self.mat == mat])
        n = n[away[n]]
        return float(np.percentile(stress[n], 99.9)) if len(n) else 0.0


def bend(step: float, slide: bool, keep: Dict) -> Dict:
    m = Mesh(step, (g.ALU, g.PLASTIC), slide, extra_x=(-37.5, 0.0, 37.5))
    X, Y, H = m.xyz.T
    on = lambda x0: m.pick((abs(X - x0) < 0.01) & (H < 1e-6))
    mid = m.pick((abs(X) < 0.01) & (H > c.CARD_THK - 1e-6))
    u, s = m.solve([(on(-37.5), 3, 3), (on(37.5), 3, 3), (on(-37.5)[:1], 1, 2), (on(37.5)[:1], 2, 2)], (mid, -100.0))
    away = (abs(abs(X) - 37.5) > 3) & (abs(X) > 3)
    al, pl = m.peak(s, g.ALU, away), m.peak(s, g.PLASTIC, away)
    keep["mesh"] = (m, u)
    return {"bends, mm": round(float(-u[mid, 2].mean()), 2), "stress in aluminium, N/mm2": round(al), "stress in plastic, N/mm2": round(pl, 1), "stays elastic up to, N": round(100 * min(YIELD["aluminium"] / al, YIELD["plastic"] / max(pl, 1e-9)))}


THUMB = {"battery": (c.BAT_X, c.BAT_Y, c.TRAY_TOP - c.LID_PAD - c.FLOOR - c.BAT_T), "vibration sensor": (c.VIB.x, c.VIB.y, c.HEADROOM + c.HOLLOW - c.VIB.height - c.SEAL_T)}


def thumb(step: float, slide: bool, on: str) -> Dict:
    x, y, room = THUMB[on]
    m = Mesh(step, (g.ALU, g.PLASTIC), slide, extra_x=[x] if on != "battery" else (), extra_y=[y] if on != "battery" else ())
    X, Y, H = m.xyz.T
    spot = m.pick((np.hypot(X - x, Y - y) < 5.0) & (H > c.CARD_THK - 1e-6))
    u, s = m.solve([(m.pick(H < 1e-6), 1, 3)], (spot, -50.0))
    under = m.pick((np.hypot(X - x, Y - y) < 1.5) & (H > 2.5))
    down = float(-u[under, 2].min())
    al = m.peak(s, g.ALU, H > 2.5)
    return {"lid moves down, mm": round(down, 3), f"room above the {on}, mm": round(room, 2), f"touches the {on} at, N": round(50 * room / down), "stress in lid, N/mm2": round(al)}


def pins(step: float, pad: bool) -> Dict:
    m = Mesh(step, (g.BOARD, g.RUBBER) if pad else (g.BOARD,), False, extra_x=[q[0] for q in c.CONTACTS], extra_y=[c.J1_Y])
    X, Y, H = m.xyz.T
    if pad:                                                  # only the pad over the contacts belongs here, not the washers
        far = (m.mat == g.RUBBER) & (abs((m.x[m.cells[0]] + m.x[m.cells[0] + 1]) / 2 - c.J1_X) > 6)
        m.mat, m.con = m.mat[~far], m.con[~far]
        m.used = np.unique(m.con)
    hold = [(m.pick((np.hypot(X - px, Y - py) < 1.8) & (abs(H - c.PCB_Z1) < 1e-6)), 1, 3) for px, py in c.PILLARS]
    if pad:
        hold.append((m.pick(H > c.TRAY_TOP - 1e-6), 1, 3))
    at = np.concatenate([m.pick((np.hypot(X - px, Y - py) < 0.6) & (abs(H - c.PCB_Z0) < 1e-6)) for px, py in c.CONTACTS])
    u, s = m.solve(hold, (at, 4 * 0.589))
    return {"board bows up at the contacts, mm": round(float(u[at, 2].max()), 3), "stress in board, N/mm2": round(m.peak(s, g.BOARD, np.ones(len(X), bool)))}


def picture(m: Mesh, u: np.ndarray, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    ramp = LinearSegmentedColormap.from_list("bend", ["#eaf1fb", "#a9c6ec", "#5b93d6", "#2a5fa5", "#12305a"])
    n = m.pick(m.xyz[:, 2] < 1e-6)
    x, y = np.unique(m.xyz[n, 0]), np.unique(m.xyz[n, 1])
    f = np.full((len(x), len(y)), np.nan)
    f[np.searchsorted(x, m.xyz[n, 0]), np.searchsorted(y, m.xyz[n, 1])] = -u[n, 2]
    fig, ax = plt.subplots(figsize=(8.4, 5.4), dpi=160)
    im = ax.pcolormesh(x, y, f.T, cmap=ramp, shading="gouraud")
    for levels, ink in (([0.0, 0.15], "#1d2a3a"), ([0.30, 0.45, 0.60], "white")):           # white lines where the picture is dark
        ax.clabel(ax.contour(x, y, f.T, levels=levels, colors=ink, linewidths=0.7), fmt="%.2f", fontsize=8.5)
    for v, t in ((-37.5, "bar"), (37.5, "bar"), (0.0, "100 N")):
        ax.axvline(v, color="#1d2a3a", lw=1.0, ls="--")
        ax.text(v, 27.8, t, ha="center", fontsize=9, color="#1d2a3a")
    ax.set(aspect="equal", xlabel="mm", ylabel="mm")
    ax.set_title("Bending over two bars 75 mm apart: how far the back of the card moves, mm\nLid free to slide between its screws. Calculated, not measured", fontsize=10, loc="left", pad=16)
    fig.colorbar(im, ax=ax, shrink=0.72, label="mm")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.savefig(path, bbox_inches="tight")
    print("wrote", path.name)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()
    keep: Dict = {}
    jobs = {"bending, lid slides": lambda: bend(1.0, True, keep), "bending, lid as if glued": lambda: bend(1.0, False, {}), "bending, lid slides, coarser mesh": lambda: bend(1.6, True, {}),
            "thumb press, lid slides": lambda: thumb(1.0, True, "battery"), "thumb press, lid as if glued": lambda: thumb(1.0, False, "battery"),
            "thumb press on the vibration sensor, lid slides": lambda: thumb(1.0, True, "vibration sensor"), "thumb press on the vibration sensor, lid as if glued": lambda: thumb(1.0, False, "vibration sensor"), "dock pins, with support pad": lambda: pins(0.8, True), "dock pins, no support pad": lambda: pins(0.8, False)}
    with ThreadPoolExecutor(3) as pool:
        res = dict(zip(jobs, pool.map(lambda f: f(), jobs.values())))
    for k, r in res.items():
        print(f"{k:46s} " + "; ".join(f"{n} {v}" for n, v in r.items()))
    if not a.no_write:
        (HERE / "exports").mkdir(exist_ok=True)
        picture(*keep["mesh"], HERE / "exports/voxcard_static_bending_contour.png")
        (HERE / "exports/results.json").write_text(json.dumps({"revision": "D", "made_from": g.made_from("sim/structural_fea/bending.py"), "yield, N/mm2": YIELD, "results": res}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
