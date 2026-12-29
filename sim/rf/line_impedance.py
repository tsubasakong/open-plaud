#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy", "scipy"]
# ///
"""Impedance of the antenna line, from a field solution of its cross-section (finite volumes, quasi-static).

    uv run sim/rf/line_impedance.py

The line's width, copper thickness, board material and the gap to the ground beside it are read from the board file.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
C0 = 2.998e8


def _lines(edges: Sequence[float], fine: float, margin: float) -> np.ndarray:
    e = sorted({round(v, 6) for v in edges})
    x: List[float] = []
    for a, b in zip(e[:-1], e[1:]):
        x += list(np.linspace(a, b, max(2, int(np.ceil((b - a) / fine))), endpoint=False))
    x.append(e[-1])
    for side in (1, -1):
        step, p = fine, x[-1] if side > 0 else x[0]
        while abs(p - (e[-1] if side > 0 else e[0])) < margin:
            step *= 1.18
            p += side * step
            x.append(p) if side > 0 else x.insert(0, p)
    return np.array(x)


def capacitance(width: float, height: float, copper: float, eps: float, gap: Optional[float], mask: float = 0.02, eps_mask: float = 3.5) -> float:
    """Per metre, in units of the vacuum constant. Ground below, and beside the line if `gap` is given."""
    side = [] if gap is None else [(-width / 2 - gap - 1.5, -width / 2 - gap), (width / 2 + gap, width / 2 + gap + 1.5)]
    metal = [(-width / 2, width / 2)] + side
    x = _lines([v for m in metal for v in m], 0.006, max(2.0, 12 * height))
    y = np.unique(np.round(np.concatenate([np.linspace(0, height, 21), np.linspace(height, height + copper, 8), np.linspace(height + copper, height + copper + mask, 5),
                                           height + copper + mask + np.cumsum(0.006 * 1.18 ** np.arange(32))]), 7))
    xc, yc = (x[1:] + x[:-1]) / 2, (y[1:] + y[:-1]) / 2
    e = np.ones((len(xc), len(yc)))
    if eps > 1:
        e[:, yc < height] = eps
        e[:, (yc > height) & (yc < height + mask)] = eps_mask
        for a, b in metal:
            e[np.ix_((xc > a - mask) & (xc < b + mask), (yc > height) & (yc < height + copper + mask))] = eps_mask
    fixed = -np.ones((len(x), len(y)), int)
    fixed[:, 0] = fixed[:, -1] = 0
    fixed[0, :] = fixed[-1, :] = 0
    band = (y >= height - 1e-9) & (y <= height + copper + 1e-9)
    for a, b in side:
        fixed[np.ix_((x >= a - 1e-9) & (x <= b + 1e-9), band)] = 0
    fixed[np.ix_((x >= -width / 2 - 1e-9) & (x <= width / 2 + 1e-9), band)] = 1
    dx, dy = np.diff(x), np.diff(y)
    gx, gy = np.zeros((len(dx), len(y))), np.zeros((len(x), len(dy)))
    gx[:, 1:] += e * dy / 2 / dx[:, None]
    gx[:, :-1] += e * dy / 2 / dx[:, None]
    gy[1:, :] += e * dx[:, None] / 2 / dy
    gy[:-1, :] += e * dx[:, None] / 2 / dy
    n = np.arange(len(x) * len(y)).reshape(len(x), len(y))
    a, b = np.concatenate([n[:-1].ravel(), n[:, :-1].ravel()]), np.concatenate([n[1:].ravel(), n[:, 1:].ravel()])
    w = np.concatenate([gx.ravel(), gy.ravel()])
    A = sp.coo_matrix((np.concatenate([w, w, -w, -w]), (np.concatenate([a, b, a, b]), np.concatenate([a, b, b, a])))).tocsr()
    f = fixed.ravel()
    free = np.where(f < 0)[0]
    v = np.where(f == 1, 1.0, 0.0)
    v[free] = spl.splu(A[free][:, free].tocsc()).solve(-(A[free] @ v))
    return float((A @ v)[f == 1].sum())


def impedance(width: float, height: float, copper: float, eps: float, gap: Optional[float]) -> float:
    return 1 / (C0 * 8.854e-12 * np.sqrt(capacitance(width, height, copper, eps, gap) * capacitance(width, height, copper, 1.0, gap)))


def main() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import check_rev_d
    from revd import provenance
    b = check_rev_d.Layout(ROOT / "ecad/voxcard_main/voxcard_main.kicad_pcb")
    w = next(t.width for t in b.tracks if t.net == "RF_50R")
    h, t, e = b.first_gap, b.copper_t, b.epsilon
    rules = json.loads((ROOT / "ecad/voxcard_main/voxcard_main.kicad_pro").read_text(encoding="utf-8"))
    gap = next(k["clearance"] for k in rules["net_settings"]["classes"] if k["name"] == "RF line")
    jobs: List[Tuple[str, tuple]] = [("test: thin line in air, width twice its height; the Hammerstad-Jensen formula gives 89.0", (0.4, 0.2, 0.001, 1.0, None)), ("as drawn", (w, h, t, e, gap)), ("board material 10 % lower", (w, h, t, 0.9 * e, gap)), ("board material 10 % higher", (w, h, t, 1.1 * e, gap)),
                                     ("insulation 10 % thinner", (w, 0.9 * h, t, e, gap)), ("insulation 10 % thicker", (w, 1.1 * h, t, e, gap)), ("line etched 0.02 mm narrower", (w - 0.02, h, t, e, gap)),
                                     ("line 0.02 mm wider", (w + 0.02, h, t, e, gap)),
                                     ("insulation 10 % thinner and line 0.02 mm wider", (w + 0.02, 0.9 * h, t, e, gap)), ("insulation 10 % thicker and line 0.02 mm narrower", (w - 0.02, 1.1 * h, t, e, gap)),
                                     ("Rev C, 0.19 mm wide on its own 0.10 mm of insulation", (0.19, 0.10, 0.035, 4.4, 0.25))]
    with ProcessPoolExecutor(3) as pool:
        z = list(pool.map(impedance, *zip(*[j[1] for j in jobs])))
    print(f"line {w} mm wide, {h} mm above ground, copper {t} mm, material {e}, ground {gap} mm either side")
    for (name, _), v in zip(jobs, z):
        print(f"  {v:5.1f} ohm  {name}")
    (HERE / "line_impedance.json").write_text(json.dumps({"revision": "D", "made_from": provenance.made_from(("ecad/voxcard_main/voxcard_main.kicad_pcb", "ecad/revd/rules.py", "sim/rf/line_impedance.py")), "line": {"width": w, "height": h, "copper": t, "epsilon": e, "gap": gap}, "ohm": {n: round(v, 1) for (n, _), v in zip(jobs, z)}}, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
