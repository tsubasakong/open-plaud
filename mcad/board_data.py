"""Reads part positions, holes and heights straight from the KiCad boards, so the case can never drift from them.

Coordinates are the card's: X right, Y up, Z out of the card's back face, origin at the centre of the back face.
The dock is drawn in the same coordinates, with Z = 0 where the back of a docked card rests.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Dict, List, NamedTuple, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ecad"))
from revd import circuits, parts, sexp  # noqa: E402

# The files behind the card's and the dock's shape, for revd/provenance.py.
CARD_FILES = ("ecad/revd/parts.py", "ecad/revd/circuits.py", "ecad/voxcard_main/voxcard_main.kicad_pcb", "mcad/board_data.py", "mcad/voxcard_assembly.py")
DOCK_FILES = CARD_FILES + ("ecad/voxdock/voxdock.kicad_pcb", "mcad/voxdock_assembly.py")


class Placed(NamedTuple):
    ref: str
    part: str                                       # name in ecad/revd/parts.py
    x: float
    y: float
    rot: float
    top: bool
    box: Tuple[float, float, float, float]          # body outline in card coordinates: x0, y0, x1, y1
    height: float                                   # tallest the maker allows, mm
    pads: Dict[str, Tuple[float, float]]            # pad number -> centre
    holes: List[Tuple[float, float, float]]         # x, y, diameter


class Board(NamedTuple):
    parts: Dict[str, Placed]
    outline: Tuple[float, float, float, float]
    thickness: float


def _num(node, i: int) -> float:
    return float(node[i])


def load(which: str) -> Board:
    """which: "main" or "dock"."""
    if which == "main":
        path, circ, db = ROOT / "ecad/voxcard_main/voxcard_main.kicad_pcb", circuits.main(), parts.MAIN

        def glob(x: float, y: float) -> Tuple[float, float]:
            return 3.25 + x, 24.0 - y
    else:
        path, circ, db = ROOT / "ecad/voxdock/voxdock.kicad_pcb", circuits.dock(), parts.DOCK

        def glob(x: float, y: float) -> Tuple[float, float]:
            return x - 10.5, -12.5 - y
    names = {i.ref: i.part for i in circ.items}
    tree = sexp.parse(path.read_text(encoding="utf-8"))
    out: Dict[str, Placed] = {}
    for fp in sexp.kids(tree, "footprint"):
        ref = next(str(p[2]) for p in sexp.kids(fp, "property") if str(p[1]) == "Reference")
        if ref not in names:
            continue
        at = sexp.kid(fp, "at")
        px, py, rot = _num(at, 1), _num(at, 2), (_num(at, 3) if len(at) > 3 else 0.0)
        c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))

        def board(lx: float, ly: float) -> Tuple[float, float]:
            return glob(px + lx * c + ly * s, py - lx * s + ly * c)

        top = str(sexp.kid(fp, "layer")[1]) == "F.Cu"
        fab: List[Tuple[float, float]] = []
        crt: List[Tuple[float, float]] = []
        for g in fp:
            if not (isinstance(g, list) and g and g[0] in ("fp_line", "fp_rect", "fp_poly", "fp_circle", "fp_arc")):
                continue
            layer = str(sexp.kid(g, "layer")[1])
            if not layer.endswith((".Fab", ".CrtYd")):
                continue
            pts: List[Tuple[float, float]] = []
            if g[0] == "fp_circle":
                cx, cy = _num(sexp.kid(g, "center"), 1), _num(sexp.kid(g, "center"), 2)
                r = math.hypot(_num(sexp.kid(g, "end"), 1) - cx, _num(sexp.kid(g, "end"), 2) - cy)
                pts = [(cx - r, cy - r), (cx + r, cy + r), (cx - r, cy + r), (cx + r, cy - r)]
            elif g[0] == "fp_poly":
                pts = [(_num(p, 1), _num(p, 2)) for p in sexp.kids(sexp.kid(g, "pts"), "xy")]
            else:
                a, b = sexp.kid(g, "start"), sexp.kid(g, "end")
                pts = [(_num(a, 1), _num(a, 2)), (_num(b, 1), _num(b, 2))]
                if g[0] == "fp_rect":
                    pts += [(pts[0][0], pts[1][1]), (pts[1][0], pts[0][1])]
            (fab if layer.endswith(".Fab") else crt).extend(pts)
        pads: Dict[str, Tuple[float, float]] = {}
        holes: List[Tuple[float, float, float]] = []
        for p in sexp.kids(fp, "pad"):
            a = sexp.kid(p, "at")
            gx, gy = board(_num(a, 1), _num(a, 2))
            if str(p[1]):
                pads.setdefault(str(p[1]), (gx, gy))
            d = sexp.kid(p, "drill")
            if d is not None:
                holes.append((gx, gy, max(float(v) for v in d[1:] if isinstance(v, str) and v.replace(".", "", 1).isdigit())))
        pts = [board(*q) for q in (fab or crt or [(0.0, 0.0)])]
        gx, gy = glob(px, py)
        box = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        out[ref] = Placed(ref, names[ref], gx, gy, rot, top, box, db[names[ref]].h, pads, holes)
    edge: List[Tuple[float, float]] = []
    for g in tree:
        if isinstance(g, list) and g and g[0] in ("gr_line", "gr_arc") and str(sexp.kid(g, "layer")[1]) == "Edge.Cuts":
            edge += [glob(_num(sexp.kid(g, k), 1), _num(sexp.kid(g, k), 2)) for k in ("start", "end")]
    outline = (min(p[0] for p in edge), min(p[1] for p in edge), max(p[0] for p in edge), max(p[1] for p in edge))
    return Board(out, outline, float(sexp.kid(sexp.kid(tree, "general"), "thickness")[1]))


if __name__ == "__main__":
    for w in ("main", "dock"):
        b = load(w)
        print(w, "outline", [round(v, 2) for v in b.outline], "thickness", b.thickness, len(b.parts), "parts")
        for r in sorted(b.parts.values(), key=lambda r: -r.height)[:14]:
            print(f"  {r.ref:5s} {r.part:12s} at {r.x:7.2f} {r.y:7.2f}  body {[round(v, 2) for v in r.box]}  max height {r.height}")
