"""Board construction helpers on top of KiCad's pcbnew. Run with KiCad's bundled Python.

Nets always come from the netlist KiCad exported out of the schematic, never from this code.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import pcbnew

from . import rules
from .sexp import kid, kids, parse

Pt = Tuple[float, float]
F, IN1, IN2, IN3, IN4, B = pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.In3_Cu, pcbnew.In4_Cu, pcbnew.B_Cu


def mm(v: float) -> int:
    return int(round(v * 1e6))


def vec(x: float, y: float) -> pcbnew.VECTOR2I:
    return pcbnew.VECTOR2I(mm(x), mm(y))


def rounded_outline(points: Sequence[Tuple[float, float, float]]) -> List[tuple]:
    """Closed polygon with a corner radius per vertex -> [("line", a, b) | ("arc", a, mid, b)]."""
    n = len(points)
    cut = []
    for i, (x, y, r) in enumerate(points):
        px, py, _ = points[i - 1]
        nx, ny, _ = points[(i + 1) % n]
        a = (px - x, py - y)
        b = (nx - x, ny - y)
        la, lb = math.hypot(*a), math.hypot(*b)
        ua, ub = (a[0] / la, a[1] / la), (b[0] / lb, b[1] / lb)
        if r <= 0:
            cut.append(((x, y), None, (x, y)))
            continue
        half = math.acos(max(-1, min(1, ua[0] * ub[0] + ua[1] * ub[1]))) / 2
        d = r / math.tan(half)
        p1, p2 = (x + ua[0] * d, y + ua[1] * d), (x + ub[0] * d, y + ub[1] * d)
        bis = (ua[0] + ub[0], ua[1] + ub[1])
        lbis = math.hypot(*bis)
        k = r / math.sin(half) - r
        cut.append((p1, (x + bis[0] / lbis * k, y + bis[1] / lbis * k), p2))
    segs: List[tuple] = []
    for i, (p1, mid, p2) in enumerate(cut):
        if mid is not None:
            segs.append(("arc", p1, mid, p2))
        q = cut[(i + 1) % n][0]
        if math.dist(p2, q) > 1e-4:
            segs.append(("line", p2, q))
    return segs


def seed_text(six_layer: bool, thickness: float) -> str:
    inner = '(1 "In1.Cu" power) (2 "In2.Cu" signal) (3 "In3.Cu" power) (4 "In4.Cu" power) ' if six_layer else ""
    layers = ('(layers (0 "F.Cu" signal) ' + inner + '(31 "B.Cu" signal) (32 "B.Adhes" user "B.Adhesive") (33 "F.Adhes" user "F.Adhesive") (34 "B.Paste" user) (35 "F.Paste" user) '
              '(36 "B.SilkS" user "B.Silkscreen") (37 "F.SilkS" user "F.Silkscreen") (38 "B.Mask" user) (39 "F.Mask" user) (40 "Dwgs.User" user "User.Drawings") '
              '(41 "Cmts.User" user "User.Comments") (44 "Edge.Cuts" user) (45 "Margin" user) (46 "B.CrtYd" user "B.Courtyard") (47 "F.CrtYd" user "F.Courtyard") (48 "B.Fab" user) (49 "F.Fab" user))')
    cu = lambda n, t: f'(layer "{n}" (type "copper") (thickness {t}))'
    di = lambda n, k, t, m="FR4": f'(layer "dielectric {n}" (type "{k}") (thickness {t}) (material "{m}") (epsilon_r 4.4) (loss_tangent 0.02))'
    top = '(layer "F.SilkS" (type "Top Silk Screen")) (layer "F.Paste" (type "Top Solder Paste")) (layer "F.Mask" (type "Top Solder Mask") (thickness 0.01)) '
    bot = ' (layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01)) (layer "B.Paste" (type "Bottom Solder Paste")) (layer "B.SilkS" (type "Bottom Silk Screen")) (copper_finish "ENIG")'
    if six_layer:
        mid = " ".join([cu("F.Cu", 0.035), di(1, "prepreg", 0.10), cu("In1.Cu", 0.0175), di(2, "core", 0.14), cu("In2.Cu", 0.0175), di(3, "prepreg", 0.14),
                        cu("In3.Cu", 0.0175), di(4, "core", 0.14), cu("In4.Cu", 0.0175), di(5, "prepreg", 0.10), cu("B.Cu", 0.035)])
    else:
        mid = " ".join([cu("F.Cu", 0.035), di(1, "core", round(thickness - 0.09, 3)), cu("B.Cu", 0.035)])
    return (f'(kicad_pcb (version 20240108) (generator "voxcard_revd") (generator_version "10.0") (general (thickness {thickness})) (paper "A4") {layers} '
            f'(setup (stackup {top}{mid}{bot}) (pad_to_mask_clearance 0.035) (allow_soldermask_bridges_in_footprints no)) (net 0 ""))\n')


class Netlist:
    def __init__(self, path: Path):
        tree = parse(path.read_text(encoding="utf-8"))
        self.comps: Dict[str, dict] = {}
        for c in kids(kid(tree, "components"), "comp"):
            props = {str(kid(p, "name")[1]): (str(kid(p, "value")[1]) if kid(p, "value") else "") for p in kids(c, "property")}
            fields = kid(c, "fields")
            for f in kids(fields, "field") if fields else []:
                props[str(kid(f, "name")[1])] = str(f[2]) if len(f) > 2 and not isinstance(f[2], list) else ""
            fp = kid(c, "footprint")
            self.comps[str(kid(c, "ref")[1])] = {"value": str(kid(c, "value")[1]), "footprint": str(fp[1]) if fp else "", "uuid": str(kid(c, "tstamps")[1]), "props": props}
        self.pin_net: Dict[Tuple[str, str], str] = {}
        for n in kids(kid(tree, "nets"), "net"):
            for node in kids(n, "node"):
                self.pin_net[(str(kid(node, "ref")[1]), str(kid(node, "pin")[1]))] = str(kid(n, "name")[1])


class Pcb:
    def __init__(self, path: Path, pretty: Path, nick: str, netlist: Netlist, outline: Sequence[Tuple[float, float, float]], six_layer: bool, thickness: float):
        self.path, self.pretty, self.nick, self.nl = path, pretty, nick, netlist
        path.write_text(seed_text(six_layer, thickness), encoding="utf-8")
        rules.write_project(path.with_suffix(".kicad_pro"), "main" if six_layer else "dock")   # must exist before the board loads
        self.six = six_layer
        self.b = pcbnew.LoadBoard(str(path))
        self.outline_pts = outline
        self.nets: Dict[str, pcbnew.NETINFO_ITEM] = {}
        self.fps: Dict[str, pcbnew.FOOTPRINT] = {}
        self.no_plane_via: Set[Tuple[str, str]] = set()
        for seg in rounded_outline(outline):
            s = pcbnew.PCB_SHAPE(self.b)
            s.SetLayer(pcbnew.Edge_Cuts)
            s.SetWidth(mm(0.05))
            if seg[0] == "line":
                s.SetShape(pcbnew.SHAPE_T_SEGMENT)
                s.SetStart(vec(*seg[1]))
                s.SetEnd(vec(*seg[2]))
            else:
                s.SetShape(pcbnew.SHAPE_T_ARC)
                s.SetArcGeometry(vec(*seg[1]), vec(*seg[2]), vec(*seg[3]))
            self.b.Add(s)

    # ---- nets and parts --------------------------------------------------------------------------
    def net(self, name: str) -> pcbnew.NETINFO_ITEM:
        if name not in self.nets:
            n = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(n)
            self.nets[name] = n
        return self.nets[name]

    def put(self, ref: str, x: float, y: float, rot: float = 0.0, bottom: bool = False, via_ok: bool = True) -> pcbnew.FOOTPRINT:
        c = self.nl.comps[ref]
        name = c["footprint"].split(":", 1)[1]
        fp = pcbnew.FootprintLoad(str(self.pretty), name)
        if fp is None:
            raise RuntimeError(f"{ref}: footprint {name} missing")
        fp.SetFPID(pcbnew.LIB_ID(self.nick, name))
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        fp.SetPosition(vec(x, y))
        fp.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        self.b.Add(fp)
        if bottom:
            fp.Flip(vec(x, y), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(rot)
        for key in ("Datasheet", "Description", "Manufacturer", "MPN", "MaxHeight", "Note"):
            val = c["props"].get(key)
            if val is not None:
                fp.SetField(key, val)
                fld = fp.GetField(key)
                fld.SetVisible(False)
                fld.SetLayer(pcbnew.B_Fab if fp.IsFlipped() or fp.GetLayer() == B else pcbnew.F_Fab)
        flags = {k.lower() for k in c["props"]}
        fp.SetExcludedFromBOM("exclude_from_bom" in flags)
        fp.SetDNP("dnp" in flags)
        r = fp.Reference()
        r.SetTextSize(vec(0.5, 0.5))
        r.SetTextThickness(mm(0.08))
        r.SetLayer(pcbnew.B_Fab if fp.GetLayer() == B else pcbnew.F_Fab)
        # In the middle of the part. A large pad there carries its own number, so then the name goes above that.
        under = max((p.GetBoundingBox().GetHeight() for p in fp.Pads() if p.HitTest(fp.GetPosition())), default=0)
        r.SetPosition(fp.GetPosition() - vec(0, 0.36 * under / mm(1) if under > mm(2) else 0))
        fp.Value().SetVisible(False)
        for pad in fp.Pads():
            num = str(pad.GetNumber())
            if num and (ref, num) in self.nl.pin_net:
                pad.SetNet(self.net(self.nl.pin_net[(ref, num)]))
            if not via_ok:
                self.no_plane_via.add((ref, num))
        self.fps[ref] = fp
        return fp

    def silk(self, text: str, x: float, y: float, size: float = 0.8, rot: float = 0, bottom: bool = False) -> None:
        t = pcbnew.PCB_TEXT(self.b)
        t.SetText(text)
        t.SetPosition(vec(x, y))
        t.SetLayer(pcbnew.B_SilkS if bottom else pcbnew.F_SilkS)
        t.SetTextSize(vec(size, size))
        t.SetTextThickness(mm(max(0.1, size * 0.15)))
        t.SetTextAngleDegrees(rot)
        t.SetMirrored(bottom)
        self.b.Add(t)

    def pad(self, ref: str, num: str, nth: int = 0) -> Pt:
        ps = [p for p in self.fps[ref].Pads() if str(p.GetNumber()) == num]
        p = ps[nth].GetPosition()
        return p.x / 1e6, p.y / 1e6

    def pad_net(self, ref: str, num: str) -> str:
        return self.nl.pin_net[(ref, num)]

    # ---- copper ----------------------------------------------------------------------------------
    def track(self, net: str, pts: Sequence[Pt], w: float, layer: int = F, locked: bool = True) -> None:
        for a, b in zip(pts, pts[1:]):
            if math.dist(a, b) < 1e-6:
                continue
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(vec(*a))
            t.SetEnd(vec(*b))
            t.SetWidth(mm(w))
            t.SetLayer(layer)
            t.SetNet(self.net(net))
            t.SetLocked(locked)
            self.b.Add(t)

    def via(self, net: str, x: float, y: float, d: float = 0.30, h: float = 0.15, locked: bool = True) -> pcbnew.PCB_VIA:
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(vec(x, y))
        v.SetWidth(mm(d))
        v.SetDrill(mm(h))
        v.SetLayerPair(F, B)
        v.SetNet(self.net(net))
        v.SetLocked(locked)
        self.b.Add(v)
        return v

    def zone(self, net: str, layers: Iterable[int], poly: Sequence[Pt], prio: int = 0, clearance: float = 0.15, min_w: float = 0.12, solid: bool = True, name: str = "") -> pcbnew.ZONE:
        z = pcbnew.ZONE(self.b)
        ls = pcbnew.LSET()
        for ly in layers:
            ls.AddLayer(ly)
        z.SetLayerSet(ls)
        z.SetNet(self.net(net))
        z.SetLocalClearance(mm(clearance))
        z.SetMinThickness(mm(min_w))
        z.SetAssignedPriority(prio)
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.15))
        z.SetThermalReliefSpokeWidth(mm(0.2))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        if name:
            z.SetZoneName(name)
        o = z.Outline()
        o.NewOutline()
        for x, y in poly:
            o.Append(mm(x), mm(y))
        self.b.Add(z)
        return z

    def keepout(self, layers: Iterable[int], poly: Sequence[Pt], tracks: bool, vias: bool, pour: bool, name: str) -> pcbnew.ZONE:
        """True means that item is NOT allowed inside."""
        z = pcbnew.ZONE(self.b)
        ls = pcbnew.LSET()
        for ly in layers:
            ls.AddLayer(ly)
        z.SetLayerSet(ls)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(tracks)
        z.SetDoNotAllowVias(vias)
        z.SetDoNotAllowZoneFills(pour)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        z.SetZoneName(name)
        o = z.Outline()
        o.NewOutline()
        for x, y in poly:
            o.Append(mm(x), mm(y))
        self.b.Add(z)
        return z

    def fill(self) -> None:
        pcbnew.ZONE_FILLER(self.b).Fill(self.b.Zones())

    def save(self) -> None:
        self.b.Save(str(self.path))

    # ---- clearance queries --------------------------------------------------------------------------
    def _items(self) -> List[object]:
        out: List[object] = list(self.b.GetTracks())
        for fp in self.b.GetFootprints():
            out.extend(fp.Pads())
        return out

    def via_fits(self, net: str, x: float, y: float, d: float = 0.30, gap: float = 0.13, hole_gap: float = 0.25, h: float = 0.15, same_net_pads_ok: bool = True,
                 items: Optional[List[object]] = None) -> bool:
        r = d / 2
        circ = {}
        for it in items if items is not None else self._items():
            bb = it.GetBoundingBox()
            cx, cy = x * 1e6, y * 1e6
            reach = (r + 0.4) * 1e6
            if bb.GetRight() < cx - reach or bb.GetLeft() > cx + reach or bb.GetBottom() < cy - reach or bb.GetTop() > cy + reach:
                continue
            same = it.GetNetname() == net
            if isinstance(it, pcbnew.PCB_VIA):
                p = it.GetPosition()
                dist = math.hypot(p.x / 1e6 - x, p.y / 1e6 - y)
                if dist - (it.GetDrillValue() / 1e6 + h) / 2 < hole_gap:
                    return False
                if not same and dist - r - it.GetWidth(F) / 2e6 < gap:
                    return False
                continue
            if isinstance(it, pcbnew.PAD) and it.GetDrillSizeX() > 0:
                p = it.GetPosition()
                if math.hypot(p.x / 1e6 - x, p.y / 1e6 - y) - it.GetDrillSizeX() / 2e6 - r < 0.25:
                    return False
            if same and same_net_pads_ok:
                continue
            for ly in (F, IN2, B) if self.six else (F, B):
                if not it.IsOnLayer(ly):
                    continue
                if ly not in circ:
                    circ[ly] = pcbnew.SHAPE_CIRCLE(vec(x, y), mm(r))
                if it.GetEffectiveShape(ly).Collide(circ[ly], mm(gap)):
                    return False
        return True

    def spots_beside(self, nets: Iterable[str], reach: float, start: float) -> Iterable[List[Pt]]:
        """For every via of these nets: points around it, nearest first, where a ground via would shorten the return path."""
        for it in [i for i in self._items() if isinstance(i, pcbnew.PCB_VIA) and i.GetNetname() in set(nets)]:
            x, y = it.GetPosition().x / 1e6, it.GetPosition().y / 1e6
            rings = [start + 0.05 * k for k in range(int((reach - start) / 0.05) + 1)]
            yield [(x + r * math.cos(math.radians(a)), y + r * math.sin(math.radians(a))) for r in rings for a in range(0, 360, 15)]

    def inside(self, x: float, y: float, margin: float) -> bool:
        poly = pcbnew.SHAPE_POLY_SET()
        if not self.b.GetBoardPolygonOutlines(poly, True):
            raise RuntimeError("board outline is not closed")
        if not poly.Contains(vec(x, y)):
            return False
        return not poly.Outline(0).PointOnEdge(vec(x, y), mm(margin))


def _poly(item: object, layer: int, grow: float) -> List[List[Pt]]:
    s = pcbnew.SHAPE_POLY_SET()
    item.TransformShapeToPolygon(s, layer, mm(grow), mm(0.002), pcbnew.ERROR_OUTSIDE)
    out = []
    for i in range(s.OutlineCount()):
        o = s.Outline(i)
        out.append([(round(o.CPoint(k).x / 1e6, 4), round(o.CPoint(k).y / 1e6, 4)) for k in range(o.PointCount())])
    return out


def _shrunk(pcb: "Pcb", by: float) -> List[Pt]:
    s = pcbnew.SHAPE_POLY_SET()
    if not pcb.b.GetBoardPolygonOutlines(s, True):
        raise RuntimeError("board outline is not closed")
    s.Deflate(mm(by), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.005))
    o = s.Outline(0)
    return [(o.CPoint(k).x / 1e6, o.CPoint(k).y / 1e6) for k in range(o.PointCount())]


def routing_problem(pcb: "Pcb", classes: List[dict], net_class: Dict[str, int], planes: Set[str], keepouts: Sequence[tuple], clearance: float, via: float, drill: float,
                    edge: float, hole_gap: float, npth_gap: float, size: Pt, grid: float = 0.05, via_cost: float = 1.2) -> dict:
    """Everything the auto-router needs. `keepouts`: (name, copper layers, (x0, y0, x1, y1), tracks blocked, vias blocked)."""
    layers = [F, IN2, B] if pcb.six else [F, B]
    ids: Dict[str, int] = {}
    nid = lambda name: ids.setdefault(name, len(ids) + 1)
    eps = 0.004
    tb: List[List[List]] = [[[] for _ in layers] for _ in classes]
    vb: List[List] = []
    by_net: Dict[str, List[Tuple[object, List[int]]]] = {}
    items = pcb._items()
    for it in items:
        net = it.GetNetname()
        real = bool(net) and not net.startswith("unconnected-")
        i = nid(net) if real else -2
        on = [k for k, ly in enumerate(layers) if it.IsOnLayer(ly)]
        hole = it.GetDrillSizeX() / 1e6 if isinstance(it, pcbnew.PAD) else (it.GetDrillValue() / 1e6 if isinstance(it, pcbnew.PCB_VIA) else 0.0)
        npth = isinstance(it, pcbnew.PAD) and it.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH
        gap = max(clearance, npth_gap) if npth else clearance
        for k in on:
            for c, cl in enumerate(classes):
                tb[c][k] += [[i, q] for q in _poly(it, layers[k], cl["width"] / 2 + gap + eps)]
            vb += [[i, q] for q in _poly(it, layers[k], via / 2 + gap + eps)]
        if hole:
            pos, r = it.GetPosition(), hole / 2 + hole_gap + drill / 2 + eps
            vb.append([-2, [(pos.x / 1e6 + r * math.cos(a * math.pi / 16), pos.y / 1e6 + r * math.sin(a * math.pi / 16)) for a in range(32)]])
        if real and net not in planes:
            by_net.setdefault(net, []).append((it, on))
    for z in pcb.b.Zones():
        if z.GetIsRuleArea():
            for k, ly in enumerate(layers):
                if not z.IsOnLayer(ly):
                    continue
                o = z.Outline().Outline(0)
                pts = [(o.CPoint(n).x / 1e6, o.CPoint(n).y / 1e6) for n in range(o.PointCount())]
                if z.GetDoNotAllowTracks():
                    for c in range(len(classes)):
                        tb[c][k].append([-2, pts])
                if z.GetDoNotAllowVias():
                    vb.append([-2, pts])
        else:                                           # leave room for hand-drawn local pours
            for k, ly in enumerate(layers):
                if z.IsOnLayer(ly):
                    for grow, dest in [(cl["width"] / 2 + 0.13, tb[c][k]) for c, cl in enumerate(classes)] + [(via / 2 + 0.13, vb)]:
                        s = pcbnew.SHAPE_POLY_SET(z.Outline())
                        s.Inflate(mm(grow), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, mm(0.005))
                        o = s.Outline(0)
                        dest.append([nid(z.GetNetname()), [(o.CPoint(n).x / 1e6, o.CPoint(n).y / 1e6) for n in range(o.PointCount())]])
    for name, lys, (x0, y0, x1, y1), no_track, no_via in keepouts:
        box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for k, ly in enumerate(layers):
            if ly in lys and no_track:
                for c in range(len(classes)):
                    tb[c][k].append([-2, box])
        if no_via:
            vb.append([-2, box])
    nets: Dict[str, dict] = {}
    for net, its in by_net.items():
        group = list(range(len(its)))

        def root(a: int) -> int:
            while group[a] != a:
                a = group[a]
            return a

        for a in range(len(its)):
            for b in range(a):
                for k in set(its[a][1]) & set(its[b][1]):
                    if its[a][0].GetEffectiveShape(layers[k]).Collide(its[b][0].GetEffectiveShape(layers[k]), 0):
                        group[root(a)] = root(b)
                        break
        islands: Dict[int, List] = {}
        for a, (it, on) in enumerate(its):
            # Tracks end exactly on via centres and small pads; bigger pads may be entered anywhere.
            c = it.GetPosition()
            small = isinstance(it, pcbnew.PAD) and min(it.GetSizeX(), it.GetSizeY()) < mm(0.45)
            mid = [c.x / 1e6, c.y / 1e6] if isinstance(it, pcbnew.PCB_VIA) or small else None
            for k in on:
                islands.setdefault(root(a), []).extend([k, q, mid] for q in _poly(it, layers[k], -0.02 if isinstance(it, pcbnew.PAD) else 0.0))
        if len(islands) > 1:
            nets[net] = {"id": nid(net), "cls": net_class.get(net, 0), "islands": list(islands.values())}
    return {"grid": grid, "nx": int(round(size[0] / grid)) + 1, "ny": int(round(size[1] / grid)) + 1, "layers": [pcb.b.GetLayerName(l) for l in layers], "classes": classes,
            "clearance": clearance, "via": via, "drill": drill, "via_cost": via_cost, "track_blocks": tb, "via_blocks": vb,
            "track_area": [_shrunk(pcb, edge + cl["width"] / 2 + eps) for cl in classes], "via_area": _shrunk(pcb, edge + via / 2 + eps), "nets": nets}


def autoroute(pcb: "Pcb", problem: dict, work: Path) -> str:
    """Runs autoroute.py through uv (it needs numpy and numba, which KiCad's Python lacks) and draws the answer."""
    src, dst = work / "route_problem.json", work / "route_solution.json"
    src.write_text(json.dumps(problem), encoding="utf-8")
    dst.unlink(missing_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    r = subprocess.run(["uv", "run", "--quiet", "--no-project", "--python", "3.12", "--with", "numpy", "--with", "numba", "python", str(Path(__file__).with_name("autoroute.py")), str(src), str(dst)],
                       capture_output=True, text=True, env=env)
    if not dst.exists():
        raise RuntimeError(f"auto-router failed ({r.returncode}): {r.stdout[-800:]} {r.stderr[-1500:]}")
    sol = json.loads(dst.read_text(encoding="utf-8"))
    layers = [F, IN2, B] if pcb.six else [F, B]
    for net, k, x0, y0, x1, y1, w in sol["tracks"]:
        pcb.track(net, [(x0, y0), (x1, y1)], w, layers[k], locked=False)
    for net, x, y in sol["vias"]:
        pcb.via(net, x, y, problem["via"], problem["drill"], locked=False)
    return r.stdout
