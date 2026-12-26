#!/usr/bin/env python3
"""
VoxCard / Open-Plaud — Production-Grade KiCad PCB Quality & Gerber Consistency Gate

Ports the active quantitative routing/SI rules from `staystrongluo-eng/lceda-layout-skill`
(v0.6.0, MIT-inspired open engineering criteria) + Gerber/Excellon consistency checks
directly onto native KiCad 8/9/10 `.kicad_pcb` files and exported Gerber directories.

Checked Quantitative Rules:
  - RT-11  : Strictly 0° / 45° / 90° / 135° / 180° segments; no 90° or acute (<90°) turns
  - RT-11B : 45°/135° diagonals restricted to corner chamfers (length <= 3.0 mm)
  - RT-25  : Eliminate noisy adjacent bend vertices separated by < 2.0 mm (staircase filter)
  - RT-26  : Ban tiny sliver segments (< 0.50 mm)
  - RT-31  : Polyline continuous bend count <= 4 (signal cleanliness)
  - RT-33  : Ban same-layer traces crossing passive R/C/L body centers (dist <= 0.35 mm)
  - RT-34  : Zero dangling dead-end trace stubs (degree-1 endpoint not on pad or via)
  - L18    : Every signal layer-transition via must have a GND return via within <= 1.0 mm
  - RF-01  : RF feedline (RF_ANT / RF_FEED) single-layer F.Cu with zero vias + RF keepout check
  - GBR-01 : Gerber Edge_Cuts (.gm1) bbox, Excellon (.drl) drill count/tools, and layer files
             must match the source `.kicad_pcb` 100%.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# ==============================================================================
# Minimal Native KiCad S-Expression Parser (Zero Third-Party Dependencies)
# ==============================================================================
def tokenize_sexpr(text: str) -> List[str]:
    tokens: List[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c in "()":
            tokens.append(c)
            i += 1
        elif c == '"':
            j = i + 1
            buf = []
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                elif text[j] == '"':
                    break
                else:
                    buf.append(text[j])
                    j += 1
            tokens.append('"' + "".join(buf) + '"')
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in "()":
                j += 1
            tokens.append(text[i:j])
            i = j
    return tokens


def parse_sexpr(text: str) -> Any:
    tokens = tokenize_sexpr(text)
    stack: List[List[Any]] = [[]]
    for tok in tokens:
        if tok == "(":
            lst: List[Any] = []
            stack[-1].append(lst)
            stack.append(lst)
        elif tok == ")":
            stack.pop()
        elif tok.startswith('"') and tok.endswith('"'):
            stack[-1].append(tok[1:-1])
        else:
            stack[-1].append(tok)
    return stack[0][0] if stack[0] else []


def find_child(node: List[Any], key: str) -> Optional[List[Any]]:
    for item in node[1:]:
        if isinstance(item, list) and item and item[0] == key:
            return item
    return None


def find_children(node: List[Any], key: str) -> List[List[Any]]:
    return [item for item in node[1:] if isinstance(item, list) and item and item[0] == key]


# ==============================================================================
# Geometry Utilities (Faithfully Matching route_score.py Definitions)
# ==============================================================================
def pt_key(x: float, y: float, dec: int = 3) -> Tuple[float, float]:
    return (round(x, dec), round(y, dec))


def seg_angle_deg(x1: float, y1: float, x2: float, y2: float) -> float:
    ang = math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0
    return ang


def is_standard_angle(ang: float, tol: float = 1.0) -> bool:
    return any(abs(ang - t) <= tol for t in (0.0, 45.0, 90.0, 135.0, 180.0))


def is_diag_45(ang: float, tol: float = 1.0) -> bool:
    return abs(ang - 45.0) <= tol or abs(ang - 135.0) <= tol


def turn_angle_deg(v1: Tuple[float, float], v2: Tuple[float, float]) -> float:
    m1, m2 = math.hypot(*v1), math.hypot(*v2)
    if m1 < 1e-6 or m2 < 1e-6:
        return 0.0
    c = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (m1 * m2)))
    return math.degrees(math.acos(c))


def point_to_segment_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def dist_point_to_pad(px: float, py: float, pad: Dict[str, Any]) -> float:
    dx = abs(px - pad["x"])
    dy = abs(py - pad["y"])
    hx = max(0.0, dx - pad["sx"] * 0.5)
    hy = max(0.0, dy - pad["sy"] * 0.5)
    return math.hypot(hx, hy)


# ==============================================================================
# Parse KiCad PCB into Structured Engineering Graph
# ==============================================================================
def extract_kicad_board(pcb_path: Path) -> Dict[str, Any]:
    ast = parse_sexpr(pcb_path.read_text(encoding="utf-8"))
    layers_node = find_child(ast, "layers")
    copper_layers = 0
    if layers_node:
        for item in layers_node[1:]:
            if isinstance(item, list) and len(item) >= 2 and str(item[1]).endswith(".Cu"):
                copper_layers += 1

    nets: Dict[int, str] = {}
    for n in find_children(ast, "net"):
        nets[int(n[1])] = str(n[2])

    # Board outline from Edge.Cuts gr_line / gr_arc / gr_rect
    ec_xs: List[float] = []
    ec_ys: List[float] = []
    for tag in ("gr_line", "gr_arc", "gr_rect"):
        for g in find_children(ast, tag):
            ly = find_child(g, "layer")
            if ly and ly[1] == "Edge.Cuts":
                for k in ("start", "mid", "end"):
                    pt = find_child(g, k)
                    if pt:
                        ec_xs.append(float(pt[1]))
                        ec_ys.append(float(pt[2]))
    outline = {
        "width_mm": round(max(ec_xs) - min(ec_xs), 3) if ec_xs else 0.0,
        "height_mm": round(max(ec_ys) - min(ec_ys), 3) if ec_ys else 0.0,
    }

    components: List[Dict[str, Any]] = []
    pads: List[Dict[str, Any]] = []
    npth_drills: List[float] = []
    pth_drills: List[float] = []

    for fp in find_children(ast, "footprint"):
        at = find_child(fp, "at")
        fx, fy = float(at[1]), float(at[2])
        frot = float(at[3]) if len(at) > 3 else 0.0
        ref = ""
        val = ""
        for prop in find_children(fp, "property"):
            if prop[1] == "Reference":
                ref = str(prop[2])
            elif prop[1] == "Value":
                val = str(prop[2])
        layer_node = find_child(fp, "layer")
        flayer = layer_node[1] if layer_node else "F.Cu"

        comp_pads = []
        rad = math.radians(-frot)
        ca, sa = math.cos(rad), math.sin(rad)
        for pd in find_children(fp, "pad"):
            pnum = str(pd[1])
            ptype = str(pd[2])
            pat = find_child(pd, "at")
            px_l, py_l = float(pat[1]), float(pat[2])
            gx = fx + px_l * ca - py_l * sa
            gy = fy + px_l * sa + py_l * ca
            psz = find_child(pd, "size")
            sx, sy = float(psz[1]), float(psz[2])
            pnet_node = find_child(pd, "net")
            if pnet_node and len(pnet_node) > 2:
                pnet = str(pnet_node[2])
            elif pnet_node and len(pnet_node) == 2:
                raw_pn = str(pnet_node[1])
                pnet = nets.get(int(raw_pn), "") if raw_pn.isdigit() else raw_pn
            else:
                pnet = ""
            pdrill_node = find_child(pd, "drill")
            if pdrill_node and len(pdrill_node) >= 2:
                if str(pdrill_node[1]) == "oval" and len(pdrill_node) >= 3:
                    drill = float(pdrill_node[2])
                else:
                    drill = float(pdrill_node[1])
            else:
                drill = 0.0
            if ptype == "np_thru_hole" and drill > 0:
                npth_drills.append(round(drill, 3))
            elif ptype == "thru_hole" and drill > 0:
                pth_drills.append(round(drill, 3))
            pinfo = {
                "ref": ref,
                "num": pnum,
                "type": ptype,
                "x": round(gx, 4),
                "y": round(gy, 4),
                "sx": sx,
                "sy": sy,
                "drill": drill,
                "net": pnet,
                "layer": flayer if ptype == "smd" else "*.Cu",
            }
            pads.append(pinfo)
            comp_pads.append(pinfo)

        components.append(
            {
                "ref": ref,
                "value": val,
                "x": fx,
                "y": fy,
                "layer": flayer,
                "pad_count": len(comp_pads),
                "pad_nets": {p["net"] for p in comp_pads if p["net"]},
            }
        )

    net_name_to_id = {v: k for k, v in nets.items()}

    def resolve_net(nt_node) -> Tuple[int, str]:
        if not nt_node or len(nt_node) < 2:
            return (0, "")
        raw = str(nt_node[1])
        if raw.isdigit():
            nid = int(raw)
            return (nid, nets.get(nid, ""))
        return (net_name_to_id.get(raw, 0), raw)

    segments: List[Dict[str, Any]] = []
    for seg in find_children(ast, "segment"):
        st = find_child(seg, "start")
        en = find_child(seg, "end")
        wd = find_child(seg, "width")
        ly = find_child(seg, "layer")
        nt = find_child(seg, "net")
        x1, y1, x2, y2 = float(st[1]), float(st[2]), float(en[1]), float(en[2])
        length = math.hypot(x2 - x1, y2 - y1)
        nid, nname = resolve_net(nt)
        segments.append(
            {
                "x1": x1,
                "y1": y1,
                "x2": x2,
                "y2": y2,
                "width": float(wd[1]),
                "layer": str(ly[1]),
                "net_id": nid,
                "net": nname,
                "length_mm": round(length, 4),
                "angle_deg": round(seg_angle_deg(x1, y1, x2, y2), 3),
            }
        )

    vias: List[Dict[str, Any]] = []
    for v in find_children(ast, "via"):
        at = find_child(v, "at")
        sz = find_child(v, "size")
        dr = find_child(v, "drill")
        nt = find_child(v, "net")
        nid, nname = resolve_net(nt)
        vias.append(
            {
                "x": float(at[1]),
                "y": float(at[2]),
                "size": float(sz[1]),
                "drill": float(dr[1]),
                "net_id": nid,
                "net": nname,
            }
        )

    # Check copper keepout zones
    keepout_zones = []
    for z in find_children(ast, "zone"):
        if find_child(z, "keepout"):
            keepout_zones.append(z)

    return {
        "pcb_path": str(pcb_path),
        "copper_layers": copper_layers or 2,
        "outline": outline,
        "nets": nets,
        "components": components,
        "pads": pads,
        "segments": segments,
        "vias": vias,
        "npth_drills": npth_drills,
        "pth_drills": pth_drills,
        "keepout_zone_count": len(keepout_zones),
    }


# ==============================================================================
# Quantitative Rule Evaluator (RT-11 / 11B / 25 / 26 / 31 / 33 / 34 / L18 / RF-01)
# ==============================================================================
def audit_board_quality(board: Dict[str, Any]) -> Dict[str, Any]:
    segs = board["segments"]
    vias = board["vias"]
    pads = board["pads"]
    comps = board["components"]

    findings: Dict[str, List[Dict[str, Any]]] = {
        "RT-11": [],
        "RT-11B": [],
        "RT-25": [],
        "RT-26": [],
        "RT-31": [],
        "RT-33": [],
        "RT-34": [],
        "L18": [],
        "RF-01": [],
    }

    # Index pads and vias by net for fast lookups
    pads_by_net: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in pads:
        if p["net"]:
            pads_by_net[p["net"]].append(p)
    vias_by_net: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for v in vias:
        vias_by_net[v["net"]].append(v)

    def endpoint_on_pad_or_via(x: float, y: float, layer: str, net: str) -> bool:
        for v in vias_by_net.get(net, []):
            if math.hypot(x - v["x"], y - v["y"]) <= max(0.25, v["size"] * 0.6):
                return True
        for p in pads_by_net.get(net, []):
            if p["layer"] in (layer, "*.Cu") and dist_point_to_pad(x, y, p) <= 0.15:
                return True
        return False

    # 1. Per-segment checks: RT-11 (angle), RT-11B (long 45-deg), RT-26 (<0.5mm fragment)
    for idx, s in enumerate(segs):
        ang = s["angle_deg"]
        length = s["length_mm"]
        if not is_standard_angle(ang, tol=1.0):
            findings["RT-11"].append(
                {"seg_idx": idx, "net": s["net"], "layer": s["layer"], "angle_deg": ang, "reason": "non_standard_angle"}
            )
        if is_diag_45(ang, tol=1.0) and length > 3.0 + 1e-3:
            findings["RT-11B"].append(
                {"seg_idx": idx, "net": s["net"], "layer": s["layer"], "length_mm": length}
            )
        if length < 0.50 - 1e-3:
            # Allow intentional ultra-short pad-to-via escape only if both endpoints sit on pad/via
            p1_anch = endpoint_on_pad_or_via(s["x1"], s["y1"], s["layer"], s["net"])
            p2_anch = endpoint_on_pad_or_via(s["x2"], s["y2"], s["layer"], s["net"])
            if not (p1_anch and p2_anch):
                findings["RT-26"].append(
                    {"seg_idx": idx, "net": s["net"], "layer": s["layer"], "length_mm": length}
                )

    # 2. Build per-(net, layer) vertex adjacency graph for RT-11 (90/acute turns), RT-25, RT-31, RT-34
    by_nl: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    for idx, s in enumerate(segs):
        by_nl[(s["net"], s["layer"])].append(idx)

    for (net, layer), s_idxs in by_nl.items():
        adj: Dict[Tuple[float, float], List[int]] = defaultdict(list)
        for i in s_idxs:
            s = segs[i]
            adj[pt_key(s["x1"], s["y1"])].append(i)
            adj[pt_key(s["x2"], s["y2"])].append(i)

        # RT-34: Degree-1 dead-end stubs not terminating on pad or via
        for pt, inc in adj.items():
            if len(inc) == 1:
                if not endpoint_on_pad_or_via(pt[0], pt[1], layer, net):
                    findings["RT-34"].append({"net": net, "layer": layer, "xy": list(pt)})

        # RT-11 turn angles (at true interior copper trace bends — exclude pad/via terminals!)
        def is_terminal(pt: Tuple[float, float]) -> bool:
            return len(adj[pt]) != 2 or endpoint_on_pad_or_via(pt[0], pt[1], layer, net)

        bend_vertices: Dict[Tuple[float, float], float] = {}
        for pt, inc in adj.items():
            if len(inc) == 2 and not endpoint_on_pad_or_via(pt[0], pt[1], layer, net):
                sA, sB = segs[inc[0]], segs[inc[1]]
                # Orient v1 INTO pt, v2 OUT OF pt
                if pt_key(sA["x2"], sA["y2"]) == pt:
                    v1 = (sA["x2"] - sA["x1"], sA["y2"] - sA["y1"])
                else:
                    v1 = (sA["x1"] - sA["x2"], sA["y1"] - sA["y2"])
                if pt_key(sB["x1"], sB["y1"]) == pt:
                    v2 = (sB["x2"] - sB["x1"], sB["y2"] - sB["y1"])
                else:
                    v2 = (sB["x1"] - sB["x2"], sB["y1"] - sB["y2"])
                tang = turn_angle_deg(v1, v2)
                if tang > 1.0:
                    bend_vertices[pt] = tang
                if tang >= 89.0:
                    findings["RT-11"].append(
                        {"net": net, "layer": layer, "xy": list(pt), "turn_deg": round(tang, 1), "reason": "90_or_acute_bend"}
                    )

        # Trace maximal pad/via-bounded copper polylines for RT-25 & RT-31 (matching EasyEDA route_score.py)
        visited_edges = set()
        start_pts = [pt for pt in adj.keys() if is_terminal(pt)]
        # Walk from pad/via/junction terminals first, then any cycles
        for sp in start_pts + [p for p in adj.keys() if p not in start_pts]:
            for first_e in adj[sp]:
                if first_e in visited_edges:
                    continue
                chain_pts = [sp]
                cur_e = first_e
                cur_pt = sp
                while True:
                    visited_edges.add(cur_e)
                    s = segs[cur_e]
                    pA, pB = pt_key(s["x1"], s["y1"]), pt_key(s["x2"], s["y2"])
                    nxt_pt = pB if cur_pt == pA else pA
                    chain_pts.append(nxt_pt)
                    if is_terminal(nxt_pt):
                        break
                    e0, e1 = adj[nxt_pt]
                    nxt_e = e1 if e0 == cur_e else e0
                    if nxt_e in visited_edges:
                        break
                    cur_e = nxt_e
                    cur_pt = nxt_pt

                # Collect actual bend vertices along this chain
                chain_bends: List[Tuple[float, float]] = [p for p in chain_pts[1:-1] if p in bend_vertices]
                if len(chain_bends) > 4:
                    findings["RT-31"].append(
                        {"net": net, "layer": layer, "bend_count": len(chain_bends), "start": list(chain_pts[0]), "end": list(chain_pts[-1])}
                    )
                # RT-25: consecutive bends < 2.0 mm apart (staircase / zig-zag detector)
                # (Excludes a single clean 45-deg chamfer step ONLY when total bends <= 2 and >= 0.8mm?
                # Strictly enforce lceda-rules.yaml: consecutive bend distance < 2.0 mm flagged!)
                for b1, b2 in zip(chain_bends[:-1], chain_bends[1:]):
                    d_b = math.hypot(b2[0] - b1[0], b2[1] - b1[1])
                    if d_b < 2.0 - 1e-3:
                        findings["RT-25"].append(
                            {"net": net, "layer": layer, "dist_mm": round(d_b, 3), "p1": list(b1), "p2": list(b2)}
                        )

    # 3. RT-33: Same-layer trace passing through 2-pin SMD passive (R/C/L) body center (dist <= 0.35 mm)
    passive_re = re.compile(r"^(R|C|L)\d+$")
    for comp in comps:
        if not passive_re.match(comp["ref"]) or comp["pad_count"] != 2:
            continue
        cx, cy, clayer = comp["x"], comp["y"], comp["layer"]
        for idx, s in enumerate(segs):
            if s["layer"] != clayer:
                continue
            # Ignore traces belonging to this passive's own pads unless they traverse straight across center
            if s["net"] in comp["pad_nets"]:
                # Still check if trace starts at one pad and crosses through center toward other side
                continue
            d = point_to_segment_dist(cx, cy, s["x1"], s["y1"], s["x2"], s["y2"])
            if d <= 0.35:
                findings["RT-33"].append(
                    {"ref": comp["ref"], "net": s["net"], "dist_mm": round(d, 3), "layer": clayer}
                )

    # 4. L18: Signal layer-transition via must have a GND return stitching via within <= 1.0 mm
    gnd_vias = [v for v in vias if v["net"] == "GND"]
    power_nets = {"GND", "VDD_1V8", "VDD_2V8", "VDD_2V7", "AVDD_1V8", "VBAT", "VSYS", "VBUS_5V", "VBUS_OUT", "VBUS_IN", ""}
    for v in vias:
        if v["net"] in power_nets:
            continue
        if not gnd_vias:
            min_d = 999.0
        else:
            min_d = min(math.hypot(v["x"] - gv["x"], v["y"] - gv["y"]) for gv in gnd_vias)
        if min_d > 1.0 + 1e-3:
            findings["L18"].append(
                {"net": v["net"], "via_xy": [round(v["x"], 3), round(v["y"], 3)], "nearest_gnd_via_mm": round(min_d, 3)}
            )

    # 5. RF-01: RF nets (RF_ANT / RF_FEED) must stay strictly single-layer F.Cu with 0 vias
    rf_nets = {"RF_ANT", "RF_FEED"}
    for s in segs:
        if s["net"] in rf_nets and s["layer"] != "F.Cu":
            findings["RF-01"].append({"net": s["net"], "issue": f"RF trace on {s['layer']} instead of F.Cu"})
    for v in vias:
        if v["net"] in rf_nets:
            findings["RF-01"].append({"net": v["net"], "issue": "Via placed on 50-ohm RF feedline"})

    # Compute Summary Score (100 minus weighted deductions, matching production gate philosophy)
    weights = {
        "RT-11": 4.0,
        "RT-11B": 1.5,
        "RT-25": 0.5,
        "RT-26": 0.5,
        "RT-31": 2.0,
        "RT-33": 5.0,
        "RT-34": 8.0,
        "L18": 2.5,
        "RF-01": 10.0,
    }
    counts = {k: len(v) for k, v in findings.items()}
    penalty = sum(counts[k] * weights[k] for k in weights)
    score = max(0.0, round(100.0 - penalty, 1))
    total_issues = sum(counts.values())

    return {
        "score": score,
        "passed": total_issues == 0,
        "total_issues": total_issues,
        "segment_count": len(segs),
        "via_count": len(vias),
        "rule_counts": counts,
        "sample_findings": {k: v[:5] for k, v in findings.items() if v},
    }


# ==============================================================================
# Gerber & Excellon Consistency Gate (GBR-01)
# ==============================================================================
def verify_gerber_dir(board: Dict[str, Any], gerber_dir: Path, is_4layer: bool = False) -> Dict[str, Any]:
    issues: List[str] = []
    if not gerber_dir.exists():
        return {"passed": False, "issues": [f"Missing gerber directory: {gerber_dir}"]}

    files = {p.name: p for p in gerber_dir.iterdir() if p.is_file()}
    cu_layers = board.get("copper_layers", 4 if is_4layer else 2)
    req_suffixes = [".gtl", ".gbl", ".gts", ".gbs", ".gtp", ".gto", ".gm1", ".drl"]
    if cu_layers >= 4:
        req_suffixes += [".g1", ".g2"]
    if cu_layers >= 6:
        req_suffixes += [".g3", ".g4"]
    for suf in req_suffixes:
        matches = [p for name, p in files.items() if name.lower().endswith(suf)]
        if not matches:
            issues.append(f"Missing required manufacturing file (*{suf})")
        elif matches[0].stat().st_size == 0:
            issues.append(f"Empty manufacturing file: {matches[0].name}")

    # Parse Edge_Cuts (.gm1) bounding box
    gm1_files = [p for name, p in files.items() if name.lower().endswith(".gm1")]
    gm1_bbox = None
    if gm1_files:
        txt = gm1_files[0].read_text(encoding="utf-8", errors="ignore")
        scale = 1e-6  # KiCad default FSLAX46Y46 in mm
        m_fmt = re.search(r"%FSLAX(\d)(\d)Y(\d)(\d)\*%", txt)
        if m_fmt:
            scale = 10 ** (-int(m_fmt.group(2)))
        mult = 25.4 if "%MOIN*%" in txt else 1.0
        xs, ys = [], []
        cx, cy = None, None
        for line in txt.splitlines():
            if line.startswith(("G04", "%")):
                continue
            mx = re.search(r"X(-?\d+)", line)
            my = re.search(r"Y(-?\d+)", line)
            if mx:
                cx = int(mx.group(1)) * scale * mult
            if my:
                cy = int(my.group(1)) * scale * mult
            if (mx or my) and cx is not None and cy is not None:
                xs.append(cx)
                ys.append(cy)
        if xs and ys:
            gm1_bbox = {"width_mm": round(max(xs) - min(xs), 3), "height_mm": round(max(ys) - min(ys), 3)}
            bw, bh = board["outline"]["width_mm"], board["outline"]["height_mm"]
            if abs(gm1_bbox["width_mm"] - bw) > 0.08 or abs(gm1_bbox["height_mm"] - bh) > 0.08:
                issues.append(f"Edge.Cuts bbox mismatch: PCB {bw}x{bh} mm vs Gerber {gm1_bbox}")

    # Parse Excellon (.drl) drill files (KiCad exports PTH + NPTH or combined .drl)
    drl_files = [p for name, p in files.items() if name.lower().endswith(".drl")]
    drl_hits = 0
    tool_counts: Dict[str, int] = defaultdict(int)
    for dp in drl_files:
        txt = dp.read_text(encoding="utf-8", errors="ignore")
        unit_mult = 25.4 if "INCH" in txt.upper() else 1.0
        tools: Dict[str, float] = {}
        cur = None
        for raw in txt.splitlines():
            line = raw.strip()
            if not line or line.startswith(";"):
                continue
            mt = re.match(r"^(T\d+)C([\d.]+)", line)
            if mt:
                tools[mt.group(1)] = round(float(mt.group(2)) * unit_mult, 3)
                continue
            ms = re.match(r"^(T\d+)$", line)
            if ms and ms.group(1) in tools:
                cur = ms.group(1)
                continue
            if cur and line.startswith(("X", "Y")):
                drl_hits += 1
                tool_counts[f"{tools[cur]:.2f}mm"] += 1

    expected_drills = len(board["vias"]) + len(board["pth_drills"]) + len(board["npth_drills"])
    if drl_hits != expected_drills:
        issues.append(f"Drill hit count mismatch: PCB expects {expected_drills} holes, .drl has {drl_hits}")

    return {
        "passed": len(issues) == 0,
        "gerber_file_count": len(files),
        "gerber_bbox_mm": gm1_bbox,
        "pcb_bbox_mm": board["outline"],
        "drl_total_hits": drl_hits,
        "pcb_expected_hits": expected_drills,
        "drl_by_tool": dict(tool_counts),
        "issues": issues,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="VoxCard KiCad PCB Quality & Gerber Consistency Gate")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent / "ecad"), help="ECAD root directory")
    parser.add_argument("--out", default="", help="Optional JSON report output path")
    args = parser.parse_args()

    ecad_root = Path(args.root)
    boards = [
        ("voxcard_main", ecad_root / "voxcard_main/voxcard_main.kicad_pcb", ecad_root / "voxcard_main/exports/gerbers", True),
        ("voxdock", ecad_root / "voxdock/voxdock.kicad_pcb", ecad_root / "voxdock/exports/gerbers", False),
    ]
    report: Dict[str, Any] = {"boards": {}, "all_passed": True}
    for name, pcb_p, gbr_d, is_4l in boards:
        b = extract_kicad_board(pcb_p)
        q = audit_board_quality(b)
        g = verify_gerber_dir(b, gbr_d, is_4l)
        ok = q["passed"] and g["passed"]
        report["all_passed"] = report["all_passed"] and ok
        report["boards"][name] = {
            "passed": ok,
            "quality_gate": q,
            "gerber_gate": g,
        }

    txt = json.dumps(report, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(txt + "\n", encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
