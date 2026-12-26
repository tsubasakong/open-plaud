#!/usr/bin/env python3
"""
VoxCard Rev B — Production-Grade KiCad 10 ECAD Generator (Main 4-Layer PCB + VoxDock 2-Layer PCB)

Rev B Routing & Signal-Integrity Upgrades (incorporating quantitative rules from
`staystrongluo-eng/lceda-layout-skill` v0.6.0):
  - Analytical Octilinear Clean-Trunk Router + Direction-Aware Anti-Staircase Fallback:
      * RT-11  : Strictly 0° / 45° / 90° / 135° segments; zero 90° or acute bends
      * RT-11B : All 45° corner chamfers strictly <= 3.0 mm (sweet-spot 2.15–2.60 mm)
      * RT-25  : Consecutive bend vertices spaced >= 2.0 mm (zero grid staircase jitter)
      * RT-26  : Zero < 0.50 mm sliver micro-segments
      * RT-31  : Continuous per-layer polyline bends <= 4
      * RT-33  : Passive R/C/L body centers blocked on F.Cu against foreign traces
      * RT-34  : Zero dangling dead-end stubs
  - L18 Return-Path Ground Stitching: every signal layer-transition via automatically
    receives a companion GND stitching via within <= 0.92 mm (min drill-to-drill >= 0.50 mm).
  - RF-01 2.4 GHz Protection: single-layer F.Cu 50-ohm RF feedline (0 vias) + grounded
    RF boundary via fence (<= 2.0 mm pitch) flanking the copper-free ANT1 keepout corner.
  - 100% mechanical datum parity with Build123d MCAD Rev A/B enclosure assemblies.
"""

from __future__ import annotations

import csv
import heapq
import json
import math
import re
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

ROOT = Path("/Users/frankhe/open-ai-recorder/ecad")


def uid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"voxcard-revb-v3-{seed}"))


def write_kicad_pro(path: Path, is_4layer: bool = True) -> None:
    pro = {
        "board": {
            "3dviewports": [],
            "design_settings": {
                "defaults": {
                    "board_outline_line_width": 0.12,
                    "copper_line_width": 0.2,
                    "copper_text_italic": False,
                    "copper_text_size_h": 1.0,
                    "copper_text_size_v": 1.0,
                    "copper_text_thickness": 0.18,
                    "silk_line_width": 0.12,
                    "silk_text_size_h": 0.85,
                    "silk_text_size_v": 0.85,
                    "silk_text_thickness": 0.14,
                },
                "rules": {
                    "min_clearance": 0.127 if is_4layer else 0.15,
                    "min_copper_edge_clearance": 0.30,
                    "min_hole_clearance": 0.20,
                    "min_hole_to_hole": 0.25,
                    "min_silk_clearance": 0.12,
                    "min_through_hole_diameter": 0.20,
                    "min_track_width": 0.127 if is_4layer else 0.15,
                    "min_via_annular_width": 0.10,
                    "min_via_diameter": 0.40,
                    "solder_mask_clearance": 0.04,
                    "solder_mask_min_width": 0.08,
                },
            },
            "layer_presets": [],
        },
        "meta": {"filename": path.name, "version": 1},
        "net_settings": {
            "classes": [
                {
                    "clearance": 0.127 if is_4layer else 0.15,
                    "name": "Default",
                    "track_width": 0.15 if is_4layer else 0.22,
                    "via_diameter": 0.45,
                    "via_drill": 0.20,
                },
                {
                    "clearance": 0.15,
                    "name": "POWER",
                    "track_width": 0.35,
                    "via_diameter": 0.50,
                    "via_drill": 0.25,
                },
            ],
            "meta": {"version": 3},
        },
        "schematic": {"legacy_lib_dir": "", "meta": {"version": 1}},
    }
    path.write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")


# ==============================================================================
# Exact Segment Geometry Helpers for Continuous Collision-Free Routing
# ==============================================================================
def _seg_seg_dist(ax: float, ay: float, bx: float, by: float, cx: float, cy: float, dx: float, dy: float) -> float:
    """Exact Euclidean distance between two 2D line segments AB and CD."""
    def cross(ux: float, uy: float, vx: float, vy: float) -> float:
        return ux * vy - uy * vx

    def on_seg(px: float, py: float, qx: float, qy: float, rx: float, ry: float) -> bool:
        return (
            min(px, rx) - 1e-9 <= qx <= max(px, rx) + 1e-9
            and min(py, ry) - 1e-9 <= qy <= max(py, ry) + 1e-9
        )

    # Check intersection first
    d1 = cross(dx - cx, dy - cy, ax - cx, ay - cy)
    d2 = cross(dx - cx, dy - cy, bx - cx, by - cy)
    d3 = cross(bx - ax, by - ay, cx - ax, cy - ay)
    d4 = cross(bx - ax, by - ay, dx - ax, dy - ay)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return 0.0
    if abs(d1) < 1e-9 and on_seg(cx, cy, ax, ay, dx, dy):
        return 0.0
    if abs(d2) < 1e-9 and on_seg(cx, cy, bx, by, dx, dy):
        return 0.0
    if abs(d3) < 1e-9 and on_seg(ax, ay, cx, cy, bx, by):
        return 0.0
    if abs(d4) < 1e-9 and on_seg(ax, ay, dx, dy, bx, by):
        return 0.0

    def pt_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
        vx, vy = x2 - x1, y2 - y1
        l2 = vx * vx + vy * vy
        if l2 < 1e-12:
            return math.hypot(px - x1, py - y1)
        t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / l2))
        return math.hypot(px - (x1 + t * vx), py - (y1 + t * vy))

    return min(
        pt_seg(ax, ay, cx, cy, dx, dy),
        pt_seg(bx, by, cx, cy, dx, dy),
        pt_seg(cx, cy, ax, ay, bx, by),
        pt_seg(dx, dy, ax, ay, bx, by),
    )


def _seg_rect_dist(x1: float, y1: float, x2: float, y2: float, rx0: float, ry0: float, rx1: float, ry1: float) -> float:
    """Exact minimum distance from segment (x1,y1)-(x2,y2) to axis-aligned box [rx0,rx1]x[ry0,ry1]."""
    # If either endpoint is inside rect -> 0
    if (rx0 <= x1 <= rx1 and ry0 <= y1 <= ry1) or (rx0 <= x2 <= rx1 and ry0 <= y2 <= ry1):
        return 0.0
    return min(
        _seg_seg_dist(x1, y1, x2, y2, rx0, ry0, rx1, ry0),
        _seg_seg_dist(x1, y1, x2, y2, rx1, ry0, rx1, ry1),
        _seg_seg_dist(x1, y1, x2, y2, rx1, ry1, rx0, ry1),
        _seg_seg_dist(x1, y1, x2, y2, rx0, ry1, rx0, ry0),
    )


def _pt_seg_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    vx, vy = x2 - x1, y2 - y1
    l2 = vx * vx + vy * vy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / l2))
    return math.hypot(px - (x1 + t * vx), py - (y1 + t * vy))


def _is_clean_polyline(pts: List[Tuple[float, float]]) -> bool:
    """Validate RT-11, RT-11B, RT-25, RT-26, RT-31 on a candidate polyline BEFORE committing."""
    if len(pts) < 2:
        return False
    segs = []
    for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 0.50 - 1e-4:
            return False  # RT-26
        ang = math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0
        if not any(abs(ang - t) <= 0.8 for t in (0.0, 45.0, 90.0, 135.0, 180.0)):
            return False  # RT-11 angle
        is_diag = abs(ang - 45.0) <= 0.8 or abs(ang - 135.0) <= 0.8
        if is_diag and L > 2.98:
            return False  # RT-11B
        segs.append((x1, y1, x2, y2, L))

    bends: List[Tuple[float, float]] = []
    for i in range(len(segs) - 1):
        s1, s2 = segs[i], segs[i + 1]
        v1 = (s1[2] - s1[0], s1[3] - s1[1])
        v2 = (s2[2] - s2[0], s2[3] - s2[1])
        c = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (s1[4] * s2[4])))
        tang = math.degrees(math.acos(c))
        if tang >= 88.5:
            return False  # RT-11 90/acute bend
        if tang > 1.0:
            bends.append((s1[2], s1[3]))

    if len(bends) > 4:
        return False  # RT-31
    for b1, b2 in zip(bends[:-1], bends[1:]):
        if math.hypot(b2[0] - b1[0], b2[1] - b1[1]) < 2.00 + 1e-3:
            return False  # RT-25
    return True


def _generate_clean_polylines(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    extra_xs: Tuple[float, ...] = (),
    extra_ys: Tuple[float, ...] = (),
    fast: bool = False,
) -> List[List[Tuple[float, float]]]:
    """
    Generate candidate 0/1/2/3/4-bend octilinear polylines connecting exact (x1,y1)->(x2,y2)
    that STRICTLY satisfy RT-11, RT-11B (diag <= 2.98mm), RT-25 (bend spacing >= 2.0mm),
    RT-26 (all segs >= 0.50mm), and RT-31 (bends <= 4).
    """
    cands: List[List[Tuple[float, float]]] = []
    dx, dy = x2 - x1, y2 - y1
    adx, ady = abs(dx), abs(dy)
    sx = 1.0 if dx >= 0 else -1.0
    sy = 1.0 if dy >= 0 else -1.0

    # 1. Straight 0-bend (H, V, or short 45°)
    p0 = [(x1, y1), (x2, y2)]
    if _is_clean_polyline(p0):
        cands.append(p0)

    # 2. 1-Bend Octilinear (45° then H/V, or H/V then 45°) — zero consecutive bends!
    d = min(adx, ady)
    if 0.36 <= d <= 2.08:
        for p in [
            [(x1, y1), (x1 + sx * d, y1 + sy * d), (x2, y2)],
            [(x1, y1), (x2 - sx * d, y2 - sy * d), (x2, y2)],
        ]:
            if _is_clean_polyline(p):
                cands.append(p)

    # 3. 2-Bend Chamfered L-Trunk (chamfer leg c in [1.45, 2.05] -> L45 in [2.05, 2.90] mm!)
    for c in ((1.50, 1.90) if fast else (1.50, 1.75, 2.00)):
        if adx >= c + 0.52 and ady >= c + 0.52:
            p_hv = [(x1, y1), (x2 - sx * c, y1), (x2, y1 + sy * c), (x2, y2)]
            if _is_clean_polyline(p_hv):
                cands.append(p_hv)
            p_vh = [(x1, y1), (x1, y2 - sy * c), (x1 + sx * c, y2), (x2, y2)]
            if _is_clean_polyline(p_vh):
                cands.append(p_vh)

    # 4. 2-Bend, 3-Bend, and 4-Bend Clean Corridor Detours (both relative offsets and board highways!)
    c = 1.50
    offs = (0.90, -0.90, 1.65, -1.65, 2.8, -2.8) if fast else (
        0.60, -0.60, 0.90, -0.90, 1.25, -1.25, 1.65, -1.65, 2.00, -2.00,
        2.6, -2.6, 3.6, -3.6, 5.0, -5.0, 7.0, -7.0, 9.5, -9.5,
    )
    ym_set = set()
    for off in offs:
        ym_set.add(round(y1 + off, 3))
        ym_set.add(round(y2 + off, 3))
    if not fast:
        for y_hw in extra_ys:
            ym_set.add(round(y_hw, 3))

    for ym in ym_set:
        d1 = abs(ym - y1)
        d2 = abs(y2 - ym)
        s1y = 1.0 if ym > y1 else -1.0
        s2y = 1.0 if y2 > ym else -1.0
        entries = []
        if d1 < 1e-4:
            entries.append(([(x1, y1)], x1))
        elif 0.40 <= d1 <= 2.05:
            entries.append(([(x1, y1), (x1 + sx * d1, ym)], x1 + sx * d1))
        elif d1 >= 2.05:
            entries.append(([(x1, y1), (x1, ym - s1y * c), (x1 + sx * c, ym)], x1 + sx * c))
        exits = []
        if d2 < 1e-4:
            exits.append(([(x2, y2)], x2))
        elif 0.40 <= d2 <= 2.05:
            exits.append(([(x2 - sx * d2, ym), (x2, y2)], x2 - sx * d2))
        elif d2 >= 2.05:
            exits.append(([(x2 - sx * c, ym), (x2, ym + s2y * c), (x2, y2)], x2 - sx * c))
        for e_pts, ex_a in entries:
            for x_pts, ex_b in exits:
                if (ex_b - ex_a) * sx >= 2.02:
                    p = e_pts + x_pts
                    if _is_clean_polyline(p):
                        cands.append(p)

    xm_set = set()
    for off in offs:
        xm_set.add(round(x1 + off, 3))
        xm_set.add(round(x2 + off, 3))
    if not fast:
        for x_hw in extra_xs:
            xm_set.add(round(x_hw, 3))

    for xm in xm_set:
        d1 = abs(xm - x1)
        d2 = abs(x2 - xm)
        s1x = 1.0 if xm > x1 else -1.0
        s2x = 1.0 if x2 > xm else -1.0
        entries = []
        if d1 < 1e-4:
            entries.append(([(x1, y1)], y1))
        elif 0.40 <= d1 <= 2.05:
            entries.append(([(x1, y1), (xm, y1 + sy * d1)], y1 + sy * d1))
        elif d1 >= 2.05:
            entries.append(([(x1, y1), (xm - s1x * c, y1), (xm, y1 + sy * c)], y1 + sy * c))
        exits = []
        if d2 < 1e-4:
            exits.append(([(x2, y2)], y2))
        elif 0.40 <= d2 <= 2.05:
            exits.append(([(xm, y2 - sy * d2), (x2, y2)], y2 - sy * d2))
        elif d2 >= 2.05:
            exits.append(([(xm, y2 - sy * c), (xm + s2x * c, y2), (x2, y2)], y2 - sy * c))
        for e_pts, ey_a in entries:
            for x_pts, ey_b in exits:
                if (ey_b - ey_a) * sy >= 2.02:
                    p = e_pts + x_pts
                    if _is_clean_polyline(p):
                        cands.append(p)

    def score_poly(pts: List[Tuple[float, float]]) -> float:
        L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts[:-1], pts[1:]))
        return L + 0.8 * (len(pts) - 2)

    cands.sort(key=score_poly)
    return cands


# ==============================================================================
# Exact Continuous-Geometry Multi-Layer KiCad 10 PCB Builder
# ==============================================================================
class PcbBuilder:
    def __init__(
        self,
        lib_name: str,
        width: float,
        height: float,
        thickness: float,
        corner_r: float = 2.0,
        layers: int = 4,
    ) -> None:
        self.lib_name = lib_name
        self.width = width
        self.height = height
        self.thickness = thickness
        self.corner_r = corner_r
        self.layers = layers
        self.min_clr = 0.145 if layers == 4 else 0.165  # Conservative margin over KiCad DRC

        self.nets: Dict[str, int] = {"": 0}
        self.footprints: List[str] = []
        self.fp_lib_defs: Dict[str, str] = {}
        self.segments_sexpr: List[str] = []
        self.vias_sexpr: List[str] = []
        self.zones_sexpr: List[str] = []
        self.graphics_sexpr: List[str] = []

        # Exact continuous geometry tables for zero-violation collision checking!
        self.pads: Dict[Tuple[str, str], Dict] = {}
        self.net_pads: Dict[str, List[Tuple[str, str]]] = defaultdict(list)
        # Pad rectangles per layer: (rx0, ry0, rx1, ry1, net, ref)
        self.pad_rects: Dict[str, List[Tuple[float, float, float, float, str, str]]] = {"F.Cu": [], "B.Cu": []}
        # Passive body keepout zones for RT-33: (cx, cy, allowed_nets_set)
        self.passive_centers: List[Tuple[float, float, Set[str]]] = []
        # Committed segments per layer: (x1, y1, x2, y2, width, net)
        self.seg_objs: Dict[str, List[Tuple[float, float, float, float, float, str]]] = {"F.Cu": [], "B.Cu": []}
        # Committed vias & drills: (x, y, size, drill, net)
        self.via_objs: List[Tuple[float, float, float, float, str]] = []
        self.holes: List[Tuple[float, float, float, str]] = []  # (x, y, drill, net)
        # Keepout boxes per layer: (x0, y0, x1, y1)
        self.keepout_boxes: Dict[str, List[Tuple[float, float, float, float]]] = {"F.Cu": [], "B.Cu": [], "VIA": []}

        self.bom: List[Dict[str, str]] = []
        self.pnp: List[Dict[str, str]] = []
        self.sch_components: List[Tuple[str, str, str, List[Tuple[str, str, str]]]] = []

    def net_id(self, name: str) -> int:
        if name not in self.nets:
            self.nets[name] = len(self.nets)
        return self.nets[name]

    def add_rounded_rect_outline(self) -> None:
        w, h, r = self.width, self.height, self.corner_r
        d = r * (1.0 - math.sqrt(0.5))
        lines = [((r, 0), (w - r, 0)), ((w, r), (w, h - r)), ((w - r, h), (r, h)), ((0, h - r), (0, r))]
        arcs = [
            ((0, r), (d, d), (r, 0)),
            ((w - r, 0), (w - d, d), (w, r)),
            ((w, h - r), (w - d, h - d), (w - r, h)),
            ((r, h), (d, h - d), (0, h - r)),
        ]
        for (x1, y1), (x2, y2) in lines:
            self.graphics_sexpr.append(
                f'  (gr_line (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) '
                f'(stroke (width 0.12) (type solid)) (layer "Edge.Cuts") (uuid "{uid(f"el-{self.lib_name}-{x1}-{y1}-{x2}-{y2}")}"))'
            )
        for (x1, y1), (xm, ym), (x2, y2) in arcs:
            self.graphics_sexpr.append(
                f'  (gr_arc (start {x1:.3f} {y1:.3f}) (mid {xm:.3f} {ym:.3f}) (end {x2:.3f} {y2:.3f}) '
                f'(stroke (width 0.12) (type solid)) (layer "Edge.Cuts") (uuid "{uid(f"ea-{self.lib_name}-{x1}-{y1}-{x2}-{y2}")}"))'
            )

    def add_silk_text(self, text: str, x: float, y: float, size: float = 0.85, layer: str = "F.SilkS") -> None:
        self.graphics_sexpr.append(
            f'  (gr_text "{text}" (at {x:.3f} {y:.3f} 0) (layer "{layer}") '
            f'(effects (font (size {size:.2f} {size:.2f}) (thickness {max(0.14, size*0.16):.2f}))) '
            f'(uuid "{uid(f"txt-{self.lib_name}-{text}-{x}-{y}")}"))'
        )

    def add_footprint(
        self,
        ref: str,
        value: str,
        mpn: str,
        desc: str,
        fp_short: str,
        x: float,
        y: float,
        pads: List[Tuple[str, str, str, float, float, float, float, float, str]],
        body_w: float = 2.0,
        body_h: float = 2.0,
        ref_offset: Tuple[float, float] = (0.0, -2.0),
        include_bom: bool = True,
        hide_silk_ref: bool = False,
    ) -> None:
        fp_full = f"{self.lib_name}:{fp_short}"
        lib_lines = [
            f'(footprint "{fp_short}" (version 20240108) (generator "voxcard_ecad_gen") (layer "F.Cu")',
            f'  (property "Reference" "REF**" (at 0 {-body_h/2 - 0.9:.3f} 0) (layer "F.SilkS") '
            f'(effects (font (size 0.85 0.85) (thickness 0.14))))',
            f'  (property "Value" "{fp_short}" (at 0 {body_h/2 + 0.9:.3f} 0) (layer "F.Fab") '
            f'(effects (font (size 0.80 0.80) (thickness 0.13))))',
            f'  (fp_rect (start {-body_w/2:.3f} {-body_h/2:.3f}) (end {body_w/2:.3f} {body_h/2:.3f}) '
            f'(stroke (width 0.10) (type solid)) (fill none) (layer "F.Fab"))',
        ]
        cw, ch = body_w / 2 + 0.10, body_h / 2 + 0.10
        lib_lines.append(
            f'  (fp_rect (start {-cw:.3f} {-ch:.3f}) (end {cw:.3f} {ch:.3f}) '
            f'(stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))'
        )

        ref_layer = "F.Fab" if hide_silk_ref else "F.SilkS"
        inst_lines = [
            f'  (footprint "{fp_full}" (layer "F.Cu") (at {x:.3f} {y:.3f} 0) (uuid "{uid(f"fp-{self.lib_name}-{ref}")}")',
            f'    (property "Reference" "{ref}" (at {ref_offset[0]:.3f} {ref_offset[1]:.3f} 0) (layer "{ref_layer}") '
            f'(effects (font (size 0.85 0.85) (thickness 0.14))) (uuid "{uid(f"ref-{self.lib_name}-{ref}")}"))',
            f'    (property "Value" "{value}" (at 0 {body_h/2 + 0.9:.3f} 0) (layer "F.Fab") '
            f'(effects (font (size 0.80 0.80) (thickness 0.13))) (uuid "{uid(f"val-{self.lib_name}-{ref}")}"))',
            f'    (fp_rect (start {-body_w/2:.3f} {-body_h/2:.3f}) (end {body_w/2:.3f} {body_h/2:.3f}) '
            f'(stroke (width 0.10) (type solid)) (fill none) (layer "F.Fab") (uuid "{uid(f"fab-{self.lib_name}-{ref}")}"))',
            f'    (fp_rect (start {-cw:.3f} {-ch:.3f}) (end {cw:.3f} {ch:.3f}) '
            f'(stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") (uuid "{uid(f"cty-{self.lib_name}-{ref}")}"))',
        ]

        comp_nets: Set[str] = set()
        for pnum, ptype, shape, px, py, sx, sy, drill, net_name in pads:
            nid = self.net_id(net_name)
            gx, gy = round(x + px, 4), round(y + py, 4)
            if net_name:
                comp_nets.add(net_name)
            if ptype == "np_thru_hole":
                inst_lines.append(
                    f'    (pad "" np_thru_hole circle (at {px:.3f} {py:.3f}) (size {sx:.3f} {sy:.3f}) '
                    f'(drill {drill:.3f}) (layers "*.Cu" "*.Mask") (uuid "{uid(f"pad-{self.lib_name}-{ref}-{pnum}-{px}-{py}")}"))'
                )
                lib_lines.append(
                    f'  (pad "" np_thru_hole circle (at {px:.3f} {py:.3f}) (size {sx:.3f} {sy:.3f}) '
                    f'(drill {drill:.3f}) (layers "*.Cu" "*.Mask"))'
                )
                self.holes.append((gx, gy, drill, "__NPTH__"))
                self.pad_rects["F.Cu"].append((gx - sx / 2 - 0.15, gy - sy / 2 - 0.15, gx + sx / 2 + 0.15, gy + sy / 2 + 0.15, "__NPTH__", ref))
                self.pad_rects["B.Cu"].append((gx - sx / 2 - 0.15, gy - sy / 2 - 0.15, gx + sx / 2 + 0.15, gy + sy / 2 + 0.15, "__NPTH__", ref))
            elif ptype == "thru_hole":
                inst_lines.append(
                    f'    (pad "{pnum}" thru_hole {shape} (at {px:.3f} {py:.3f}) (size {sx:.3f} {sy:.3f}) '
                    f'(drill {drill:.3f}) (layers "*.Cu" "*.Mask") (net {nid} "{net_name}") '
                    f'(uuid "{uid(f"pad-{self.lib_name}-{ref}-{pnum}-{px}-{py}")}"))'
                )
                lib_lines.append(
                    f'  (pad "{pnum}" thru_hole {shape} (at {px:.3f} {py:.3f}) (size {sx:.3f} {sy:.3f}) '
                    f'(drill {drill:.3f}) (layers "*.Cu" "*.Mask"))'
                )
                self.pads[(ref, pnum)] = {"x": gx, "y": gy, "sx": sx, "sy": sy, "net": net_name, "pth": True, "ref": ref, "pnum": pnum}
                self.net_pads[net_name].append((ref, pnum))
                self.holes.append((gx, gy, drill, net_name))
                self.pad_rects["F.Cu"].append((gx - sx / 2, gy - sy / 2, gx + sx / 2, gy + sy / 2, net_name, ref))
                self.pad_rects["B.Cu"].append((gx - sx / 2, gy - sy / 2, gx + sx / 2, gy + sy / 2, net_name, ref))
            else:
                inst_lines.append(
                    f'    (pad "{pnum}" smd {shape} (at {px:.3f} {py:.3f}) (size {sx:.3f} {sy:.3f}) '
                    f'(layers "F.Cu" "F.Paste" "F.Mask") (net {nid} "{net_name}") '
                    f'(uuid "{uid(f"pad-{self.lib_name}-{ref}-{pnum}-{px}-{py}")}"))'
                )
                lib_lines.append(
                    f'  (pad "{pnum}" smd {shape} (at {px:.3f} {py:.3f}) (size {sx:.3f} {sy:.3f}) '
                    f'(layers "F.Cu" "F.Paste" "F.Mask"))'
                )
                self.pads[(ref, pnum)] = {"x": gx, "y": gy, "sx": sx, "sy": sy, "net": net_name, "pth": False, "ref": ref, "pnum": pnum}
                self.net_pads[net_name].append((ref, pnum))
                self.pad_rects["F.Cu"].append((gx - sx / 2, gy - sy / 2, gx + sx / 2, gy + sy / 2, net_name, ref))

        if not include_bom:
            inst_lines.append("    (attr board_only exclude_from_bom)")
            lib_lines.append("  (attr board_only exclude_from_bom)")

        if re.match(r"^(R|C|L)\d+$", ref) and len(pads) == 2:
            self.passive_centers.append((x, y, comp_nets))

        inst_lines.append("  )")
        lib_lines.append(")")
        self.footprints.append("\n".join(inst_lines))
        if fp_short not in self.fp_lib_defs:
            self.fp_lib_defs[fp_short] = "\n".join(lib_lines) + "\n"

        if include_bom:
            self.bom.append({"RefDes": ref, "Value": value, "MPN": mpn, "Package": fp_short, "Description": desc})
            self.pnp.append({"Designator": ref, "Mid X": f"{x:.3f}mm", "Mid Y": f"{self.height - y:.3f}mm", "Layer": "Top", "Rotation": "0.0"})
            sch_pins = [(pnum, net_name if net_name else "NC", net_name) for pnum, _, _, _, _, _, _, _, net_name in pads]
            self.sch_components.append((ref, value, fp_full, sch_pins))

    def add_rf_keepout(self, x0: float, y0: float, x1: float, y1: float, layers: List[str]) -> None:
        polygon = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        pts_str = " ".join(f"(xy {x:.3f} {y:.3f})" for x, y in polygon)
        ly = " ".join(f'"{l}"' for l in layers)
        self.zones_sexpr.append(
            f'  (zone (net 0) (net_name "") (layers {ly}) '
            f'(uuid "{uid(f"ko-{self.lib_name}-{len(self.zones_sexpr)}")}") '
            f'(hatch edge 0.5) '
            f'(keepout (tracks not_allowed) (vias not_allowed) (pads allowed) '
            f'(copperpour not_allowed) (footprints allowed)) '
            f'(polygon (pts {pts_str}))'
            f')'
        )
        if "B.Cu" in layers:
            self.keepout_boxes["B.Cu"].append((x0, y0, x1, y1))
        self.keepout_boxes["VIA"].append((x0 - 0.15, y0 - 0.15, x1 + 0.15, y1 + 0.15))

    def add_copper_zone(self, net_name: str, layer: str, polygon: List[Tuple[float, float]]) -> None:
        nid = self.net_id(net_name)
        pts_str = " ".join(f"(xy {x:.3f} {y:.3f})" for x, y in polygon)
        self.zones_sexpr.append(
            f'  (zone (net {nid}) (net_name "{net_name}") (layer "{layer}") '
            f'(uuid "{uid(f"zone-{self.lib_name}-{net_name}-{layer}-{len(self.zones_sexpr)}")}") '
            f'(hatch edge 0.5) '
            f'(connect_pads (clearance 0.20)) '
            f'(min_thickness 0.15) '
            f'(fill yes (thermal_gap 0.25) (thermal_bridge_width 0.30)) '
            f'(polygon (pts {pts_str}))'
            f')'
        )

    def _inside_board(self, x: float, y: float, margin: float = 0.45) -> bool:
        if x < margin or x > self.width - margin or y < margin or y > self.height - margin:
            return False
        r = self.corner_r
        for cx, cy in [(r, r), (self.width - r, r), (self.width - r, self.height - r), (r, self.height - r)]:
            in_q = (cx == r and x < r or cx != r and x > self.width - r) and (cy == r and y < r or cy != r and y > self.height - r)
            if in_q and math.hypot(x - cx, y - cy) > r - margin:
                return False
        return True

    def segment_is_clear(self, layer: str, x1: float, y1: float, x2: float, y2: float, width: float, net: str) -> bool:
        if not (self._inside_board(x1, y1, 0.40 + width / 2) and self._inside_board(x2, y2, 0.40 + width / 2)):
            return False
        hw = width * 0.5
        sminx, smaxx = (x1, x2) if x1 < x2 else (x2, x1)
        sminy, smaxy = (y1, y2) if y1 < y2 else (y2, y1)
        # Keepout boxes
        thr_ko = hw + 0.15
        for kx0, ky0, kx1, ky1 in self.keepout_boxes[layer]:
            if smaxx + thr_ko < kx0 or sminx - thr_ko > kx1 or smaxy + thr_ko < ky0 or sminy - thr_ko > ky1:
                continue
            if _seg_rect_dist(x1, y1, x2, y2, kx0, ky0, kx1, ky1) < thr_ko:
                return False
        # Foreign pads on this layer
        thr_pad = hw + self.min_clr
        for rx0, ry0, rx1, ry1, pnet, _ in self.pad_rects[layer]:
            if pnet == net:
                continue
            if smaxx + thr_pad < rx0 or sminx - thr_pad > rx1 or smaxy + thr_pad < ry0 or sminy - thr_pad > ry1:
                continue
            if _seg_rect_dist(x1, y1, x2, y2, rx0, ry0, rx1, ry1) < thr_pad:
                return False
        # RT-33 passive body center keepout on F.Cu
        if layer == "F.Cu":
            for pcx, pcy, pnets in self.passive_centers:
                if net in pnets:
                    continue
                if pcx < sminx - 0.40 or pcx > smaxx + 0.40 or pcy < sminy - 0.40 or pcy > smaxy + 0.40:
                    continue
                if _pt_seg_dist(pcx, pcy, x1, y1, x2, y2) <= 0.40:
                    return False
        # Foreign vias (through-hole on both layers)
        for vx, vy, vsz, _, vnet in self.via_objs:
            if vnet == net:
                continue
            thr_v = hw + vsz * 0.5 + self.min_clr
            if vx < sminx - thr_v or vx > smaxx + thr_v or vy < sminy - thr_v or vy > smaxy + thr_v:
                continue
            if _pt_seg_dist(vx, vy, x1, y1, x2, y2) < thr_v:
                return False
        # Foreign tracks on same layer
        for sx1, sy1, sx2, sy2, sw, snet in self.seg_objs[layer]:
            if snet == net:
                continue
            thr_s = hw + sw * 0.5 + self.min_clr
            ox0, ox1 = (sx1, sx2) if sx1 < sx2 else (sx2, sx1)
            if smaxx + thr_s < ox0 or sminx - thr_s > ox1:
                continue
            oy0, oy1 = (sy1, sy2) if sy1 < sy2 else (sy2, sy1)
            if smaxy + thr_s < oy0 or sminy - thr_s > oy1:
                continue
            if _seg_seg_dist(x1, y1, x2, y2, sx1, sy1, sx2, sy2) < thr_s:
                return False
        return True

    def polyline_is_clear(self, layer: str, pts: List[Tuple[float, float]], width: float, net: str) -> bool:
        for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
            if not self.segment_is_clear(layer, x1, y1, x2, y2, width, net):
                return False
        return True

    def via_is_clear(self, x: float, y: float, net: str, size: float = 0.45, drill: float = 0.20) -> bool:
        if not self._inside_board(x, y, 0.55):
            return False
        vr = size * 0.5
        for kx0, ky0, kx1, ky1 in self.keepout_boxes["VIA"]:
            if kx0 - vr <= x <= kx1 + vr and ky0 - vr <= y <= ky1 + vr:
                return False
        # Drill-to-drill spacing against existing vias & PTH/NPTH holes (>= 0.28mm edge-to-edge!)
        for vx, vy, vsz, vdr, vnet in self.via_objs:
            dx, dy = abs(x - vx), abs(y - vy)
            min_cc = max((drill + vdr) * 0.5 + 0.28, (size + vsz) * 0.5 + (0.05 if vnet == net else self.min_clr))
            if dx > min_cc or dy > min_cc:
                continue
            d = math.hypot(dx, dy)
            if d < 0.02 and vnet == net:
                return True  # Reuse exact same-net via
            if d < min_cc:
                return False
        for hx, hy, hdr, hnet in self.holes:
            thr_h = (drill + hdr) * 0.5 + 0.30
            if abs(x - hx) > thr_h or abs(y - hy) > thr_h:
                continue
            if math.hypot(x - hx, y - hy) < thr_h:
                return False
        # Copper clearance against foreign pads and tracks on BOTH F.Cu & B.Cu
        thr_p = vr + self.min_clr
        for ly in ("F.Cu", "B.Cu"):
            for rx0, ry0, rx1, ry1, pnet, _ in self.pad_rects[ly]:
                if pnet == net:
                    continue
                if x < rx0 - thr_p or x > rx1 + thr_p or y < ry0 - thr_p or y > ry1 + thr_p:
                    continue
                dx = max(rx0 - x, 0.0, x - rx1)
                dy = max(ry0 - y, 0.0, y - ry1)
                if math.hypot(dx, dy) < thr_p:
                    return False
            for sx1, sy1, sx2, sy2, sw, snet in self.seg_objs[ly]:
                if snet == net:
                    continue
                thr_s = vr + sw * 0.5 + self.min_clr
                ox0, ox1 = (sx1, sx2) if sx1 < sx2 else (sx2, sx1)
                if x < ox0 - thr_s or x > ox1 + thr_s:
                    continue
                oy0, oy1 = (sy1, sy2) if sy1 < sy2 else (sy2, sy1)
                if y < oy0 - thr_s or y > oy1 + thr_s:
                    continue
                if _pt_seg_dist(x, y, sx1, sy1, sx2, sy2) < thr_s:
                    return False
        return True

    def commit_segment(self, layer: str, x1: float, y1: float, x2: float, y2: float, width: float, net: str) -> None:
        if math.hypot(x2 - x1, y2 - y1) < 1e-4:
            return
        nid = self.net_id(net)
        self.seg_objs[layer].append((x1, y1, x2, y2, width, net))
        self.segments_sexpr.append(
            f'  (segment (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) '
            f'(width {width:.3f}) (layer "{layer}") (net {nid}) '
            f'(uuid "{uid(f"seg-{self.lib_name}-{len(self.segments_sexpr)}-{x1:.3f}-{y1:.3f}-{x2:.3f}-{y2:.3f}")}"))'
        )

    def commit_polyline(self, layer: str, pts: List[Tuple[float, float]], width: float, net: str) -> None:
        for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
            self.commit_segment(layer, x1, y1, x2, y2, width, net)

    def commit_via(self, x: float, y: float, net: str, size: float = 0.45, drill: float = 0.20) -> None:
        for vx, vy, _, _, vnet in self.via_objs:
            if math.hypot(vx - x, vy - y) < 0.03 and vnet == net:
                return
        nid = self.net_id(net)
        self.via_objs.append((x, y, size, drill, net))
        self.vias_sexpr.append(
            f'  (via (at {x:.3f} {y:.3f}) (size {size:.3f}) (drill {drill:.3f}) '
            f'(layers "F.Cu" "B.Cu") (net {nid}) '
            f'(uuid "{uid(f"via-{self.lib_name}-{len(self.vias_sexpr)}-{x:.3f}-{y:.3f}")}"))'
        )

    def find_return_gnd_via_xy(
        self,
        vx: float,
        vy: float,
        gnd_box: Tuple[float, float, float, float],
        extra_vias: Tuple[Tuple[float, float], ...] = (),
        extra_segs: Tuple[Tuple[str, float, float, float, float, float], ...] = (),
    ) -> Optional[Tuple[float, float]]:
        """Return existing or new valid GND via coords within <= 0.96 mm of (vx, vy) (L18)."""
        for gx, gy, _, _, gnet in self.via_objs:
            if gnet == "GND" and math.hypot(gx - vx, gy - vy) <= 0.96:
                return (gx, gy)
        bx0, by0, bx1, by1 = gnd_box
        min_cc = max(0.20 + 0.28, 0.45 + self.min_clr)
        for rad in (0.65, 0.72, 0.80, 0.88, 0.94):
            for deg in range(0, 360, 15):
                a = math.radians(deg)
                gx = round(vx + rad * math.cos(a), 3)
                gy = round(vy + rad * math.sin(a), 3)
                if not (bx0 + 0.35 <= gx <= bx1 - 0.35 and by0 + 0.35 <= gy <= by1 - 0.35):
                    continue
                if not self.via_is_clear(gx, gy, "GND"):
                    continue
                # Must also clear the newly proposed signal vias and segments!
                ok = True
                for evx, evy in extra_vias:
                    if math.hypot(gx - evx, gy - evy) < min_cc:
                        ok = False
                        break
                if not ok:
                    continue
                for _, sx1, sy1, sx2, sy2, sw in extra_segs:
                    if _pt_seg_dist(gx, gy, sx1, sy1, sx2, sy2) < 0.225 + sw * 0.5 + self.min_clr:
                        ok = False
                        break
                if ok:
                    return (gx, gy)
        return None

    def place_return_gnd_via(self, vx: float, vy: float, gnd_box: Tuple[float, float, float, float]) -> bool:
        """L18 Rule: Commit a companion GND stitching via within <= 0.96 mm of a signal transition via."""
        pt = self.find_return_gnd_via_xy(vx, vy, gnd_box)
        if pt is None:
            return False
        self.commit_via(pt[0], pt[1], "GND")
        return True

    def place_plane_via_near_pad(self, pkey: Tuple[str, str], plane_box: Tuple[float, float, float, float]) -> bool:
        """Drop a clean through-via directly on the pad or along an exact 0°/45°/90° ray >= 0.55 mm."""
        p = self.pads[pkey]
        if p["pth"]:
            return True
        net = p["net"]
        px, py = p["x"], p["y"]
        bx0, by0, bx1, by1 = plane_box

        # Try exact pad center first (0 segments!)
        if bx0 + 0.35 <= px <= bx1 - 0.35 and by0 + 0.35 <= py <= by1 - 0.35:
            if self.via_is_clear(px, py, net):
                self.commit_via(px, py, net)
                return True

        # Otherwise radiate strictly along 8 octilinear directions (0/45/90/135/...) with dist >= 0.55 mm
        unit_dirs = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
        cands = []
        for step in [0.60, 0.75, 0.90, 1.10, 1.35, 1.65, 2.00, 2.40, 2.80]:
            for dx, dy in unit_dirs:
                L = step * math.hypot(dx, dy)
                if L < 0.55 or (dx != 0 and dy != 0 and L > 2.90):
                    continue
                vx, vy = round(px + dx * step, 3), round(py + dy * step, 3)
                if bx0 + 0.35 <= vx <= bx1 - 0.35 and by0 + 0.35 <= vy <= by1 - 0.35:
                    cands.append((L, vx, vy))
        cands.sort()
        for L, vx, vy in cands:
            if self.via_is_clear(vx, vy, net) and self.segment_is_clear("F.Cu", px, py, vx, vy, 0.20, net):
                self.commit_segment("F.Cu", px, py, vx, vy, 0.20, net)
                self.commit_via(vx, vy, net)
                return True
        return False

    def route_clean(
        self,
        p1: Tuple[str, str],
        p2: Tuple[str, str],
        width: float,
        preferred_layer: str = "F.Cu",
        allow_vias: bool = True,
        gnd_box: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        """
        Production-Grade Continuous Octilinear Router:
          1. Tries analytical 0..4-bend clean polylines on preferred layer (100% RT-11/11B/25/26/31 clean).
          2. Tries 1-via or 2-via layer-change trunks (e.g. F.Cu short octilinear escape -> B.Cu clean trunk -> F.Cu)
             with automatic L18 companion GND stitching vias (<= 0.94 mm)!
        """
        a, b = self.pads[p1], self.pads[p2]
        net = a["net"]
        assert net == b["net"], f"Net mismatch: {p1}({net}) != {p2}({b['net']})"
        x1, y1, x2, y2 = a["x"], a["y"], b["x"], b["y"]
        power_nets = {"GND", "VDD_1V8", "VDD_2V8", "AVDD_1V8", "VBAT", "VBUS_5V", "VBUS_IN"}
        is_sig = net not in power_nets

        x_hw = tuple(round(self.width * f, 2) for f in (0.14, 0.24, 0.38, 0.50, 0.62, 0.76, 0.88))
        y_hw = tuple(round(self.height * f, 2) for f in (0.16, 0.28, 0.42, 0.55, 0.72, 0.86))

        # 1. Try single-layer clean polylines on preferred layer first (if both pads access that layer)
        can_f = True
        can_b = a["pth"] and b["pth"]
        if preferred_layer == "F.Cu" and can_f:
            for poly in _generate_clean_polylines(x1, y1, x2, y2, x_hw, y_hw):
                if self.polyline_is_clear("F.Cu", poly, width, net):
                    self.commit_polyline("F.Cu", poly, width, net)
                    return
        elif preferred_layer == "B.Cu" and can_b:
            for poly in _generate_clean_polylines(x1, y1, x2, y2, x_hw, y_hw):
                if self.polyline_is_clear("B.Cu", poly, width, net):
                    self.commit_polyline("B.Cu", poly, width, net)
                    return

        if not allow_vias:
            raise RuntimeError(f"Single-layer clean route failed for {net}: {p1} -> {p2}")

        # 2. Try clean layer-transition trunks: F.Cu -> Via1 -> B.Cu -> Via2 -> F.Cu
        def escape_vias(p: Dict) -> List[Tuple[float, float, Optional[Tuple[float, float]]]]:
            px, py = p["x"], p["y"]
            if p["pth"]:
                return [(px, py, None)]
            res: List[Tuple[float, float, Optional[Tuple[float, float]]]] = []
            seen = set()
            # Reuse existing same-net vias sitting directly on this pad or cleanly reachable!
            for vx, vy, _, _, vnet in self.via_objs:
                if vnet == net and math.hypot(vx - px, vy - py) < 0.05:
                    res.append((vx, vy, None))
                    seen.add((round(vx, 3), round(vy, 3)))
            if (round(px, 3), round(py, 3)) not in seen and self.via_is_clear(px, py, net):
                if (not is_sig) or (gnd_box is None) or (self.find_return_gnd_via_xy(px, py, gnd_box, ((px, py),)) is not None):
                    res.append((px, py, None))
                    seen.add((round(px, 3), round(py, 3)))
            unit_dirs = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
            for step in (0.65, 0.90, 1.25, 1.65, 2.10, 2.60, 3.40, 4.40, 5.60):
                for dx, dy in unit_dirs:
                    L = step * math.hypot(dx, dy)
                    if L < 0.55 or (dx != 0 and dy != 0 and L > 2.90):
                        continue
                    vx, vy = round(px + dx * step, 3), round(py + dy * step, 3)
                    if (vx, vy) in seen:
                        continue
                    if self.via_is_clear(vx, vy, net) and self.segment_is_clear("F.Cu", px, py, vx, vy, width, net):
                        if (not is_sig) or (gnd_box is None) or (self.find_return_gnd_via_xy(vx, vy, gnd_box, ((vx, vy),)) is not None):
                            res.append((vx, vy, (px, py)))
                            seen.add((vx, vy))
            return res

        esc_a = escape_vias(a)
        esc_b = escape_vias(b)

        def check_l18_pair(v1x, v1y, stub1, v2x, v2y, stub2, bpoly) -> bool:
            if not is_sig or gnd_box is None:
                return True
            new_vias = []
            if not a["pth"]:
                new_vias.append((v1x, v1y))
            if not b["pth"]:
                new_vias.append((v2x, v2y))
            new_segs = []
            if stub1 is not None:
                new_segs.append(("F.Cu", stub1[0], stub1[1], v1x, v1y, width))
            if stub2 is not None:
                new_segs.append(("F.Cu", v2x, v2y, stub2[0], stub2[1], width))
            for q1, q2 in zip(bpoly[:-1], bpoly[1:]):
                new_segs.append(("B.Cu", q1[0], q1[1], q2[0], q2[1], width))
            for nvx, nvy in new_vias:
                if self.find_return_gnd_via_xy(nvx, nvy, gnd_box, tuple(new_vias), tuple(new_segs)) is None:
                    return False
            return True

        best = None
        dense_x_hw = tuple(round(v, 2) for v in [i * 1.0 + 0.5 for i in range(1, int(self.width) - 1)])
        dense_y_hw = tuple(round(v, 2) for v in [i * 1.5 + 1.0 for i in range(1, int(self.height / 1.5) - 1)])
        for fast_mode, lim, xh, yh in (
            (True, 12, x_hw, y_hw),
            (False, 12, x_hw, y_hw),
            (False, len(esc_a), dense_x_hw, dense_y_hw),
        ):
            for v1x, v1y, stub1 in esc_a[:lim]:
                for v2x, v2y, stub2 in esc_b[:lim]:
                    if math.hypot(v2x - v1x, v2y - v1y) < 0.55:
                        continue
                    if stub1 and stub2 and _seg_seg_dist(stub1[0], stub1[1], v1x, v1y, stub2[0], stub2[1], v2x, v2y) < width + 0.05:
                        continue
                    for bpoly in _generate_clean_polylines(v1x, v1y, v2x, v2y, xh, yh, fast=fast_mode):
                        if not self.polyline_is_clear("B.Cu", bpoly, width, net):
                            continue
                        if not check_l18_pair(v1x, v1y, stub1, v2x, v2y, stub2, bpoly):
                            continue
                        cost = (
                            sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(bpoly[:-1], bpoly[1:]))
                            + (0.0 if stub1 is None else math.hypot(v1x - x1, v1y - y1))
                            + (0.0 if stub2 is None else math.hypot(v2x - x2, v2y - y2))
                        )
                        if best is None or cost < best[0]:
                            best = (cost, v1x, v1y, stub1, v2x, v2y, stub2, bpoly)
                            break
                if best is not None and best[0] < math.hypot(x2 - x1, y2 - y1) * 1.45:
                    break
            if best is not None:
                break

        if best is not None:
            _, v1x, v1y, stub1, v2x, v2y, stub2, bpoly = best
            if stub1 is not None:
                self.commit_segment("F.Cu", stub1[0], stub1[1], v1x, v1y, width, net)
            if not a["pth"]:
                self.commit_via(v1x, v1y, net)
            self.commit_polyline("B.Cu", bpoly, width, net)
            if not b["pth"]:
                self.commit_via(v2x, v2y, net)
            if stub2 is not None:
                self.commit_segment("F.Cu", v2x, v2y, stub2[0], stub2[1], width, net)
            if is_sig and gnd_box:
                if not a["pth"]:
                    ok1 = self.place_return_gnd_via(v1x, v1y, gnd_box)
                    assert ok1, f"L18 return GND via failed at {(v1x, v1y)} for {net}"
                if not b["pth"]:
                    ok2 = self.place_return_gnd_via(v2x, v2y, gnd_box)
                    assert ok2, f"L18 return GND via failed at {(v2x, v2y)} for {net}"
            return

        # 2.5 Fallback to clean single-layer F.Cu if preferred_layer was B.Cu!
        if preferred_layer == "B.Cu" and can_f:
            for poly in _generate_clean_polylines(x1, y1, x2, y2, x_hw, y_hw):
                if self.polyline_is_clear("F.Cu", poly, width, net):
                    self.commit_polyline("F.Cu", poly, width, net)
                    return

        # 3. Try symmetric single-via cross-layer relay (A(F)->M->B(B) OR A(B)->M->B(F))
        mx_list = [round(v, 2) for v in (x1, x2, (x1 + x2) / 2, x1 + 2.5, x1 - 2.5, x2 + 2.5, x2 - 2.5, *x_hw)]
        my_list = [round(v, 2) for v in (y1, y2, (y1 + y2) / 2, y1 + 2.5, y1 - 2.5, y2 + 2.5, y2 - 2.5, *y_hw)]
        for direction in (0, 1):
            for mx in mx_list:
                for my in my_list:
                    if not self.via_is_clear(mx, my, net):
                        continue
                    if math.hypot(mx - x1, my - y1) < 0.65 or math.hypot(mx - x2, my - y2) < 0.65:
                        continue
                    if direction == 0:
                        p_f = next((p for p in _generate_clean_polylines(x1, y1, mx, my, x_hw, y_hw, fast=True) if self.polyline_is_clear("F.Cu", p, width, net)), None)
                        if p_f is None:
                            continue
                        for v2x, v2y, stub2 in esc_b[:8]:
                            if math.hypot(v2x - mx, v2y - my) < 0.65:
                                continue
                            p_b = next((p for p in _generate_clean_polylines(mx, my, v2x, v2y, x_hw, y_hw, fast=True) if self.polyline_is_clear("B.Cu", p, width, net)), None)
                            if p_b is not None:
                                new_vias = [(mx, my)] + ([] if b["pth"] else [(v2x, v2y)])
                                new_segs = [("F.Cu", q1[0], q1[1], q2[0], q2[1], width) for q1, q2 in zip(p_f[:-1], p_f[1:])]
                                new_segs += [("B.Cu", q1[0], q1[1], q2[0], q2[1], width) for q1, q2 in zip(p_b[:-1], p_b[1:])]
                                if stub2 is not None:
                                    new_segs.append(("F.Cu", v2x, v2y, stub2[0], stub2[1], width))
                                if is_sig and gnd_box:
                                    if any(self.find_return_gnd_via_xy(nvx, nvy, gnd_box, tuple(new_vias), tuple(new_segs)) is None for nvx, nvy in new_vias):
                                        continue
                                self.commit_polyline("F.Cu", p_f, width, net)
                                self.commit_via(mx, my, net)
                                self.commit_polyline("B.Cu", p_b, width, net)
                                if not b["pth"]:
                                    self.commit_via(v2x, v2y, net)
                                if stub2 is not None:
                                    self.commit_segment("F.Cu", v2x, v2y, stub2[0], stub2[1], width, net)
                                if is_sig and gnd_box:
                                    for nvx, nvy in new_vias:
                                        assert self.place_return_gnd_via(nvx, nvy, gnd_box)
                                return
                    else:
                        p_f = next((p for p in _generate_clean_polylines(mx, my, x2, y2, x_hw, y_hw, fast=True) if self.polyline_is_clear("F.Cu", p, width, net)), None)
                        if p_f is None:
                            continue
                        for v1x, v1y, stub1 in esc_a[:8]:
                            if math.hypot(mx - v1x, my - v1y) < 0.65:
                                continue
                            p_b = next((p for p in _generate_clean_polylines(v1x, v1y, mx, my, x_hw, y_hw, fast=True) if self.polyline_is_clear("B.Cu", p, width, net)), None)
                            if p_b is not None:
                                new_vias = [(mx, my)] + ([] if a["pth"] else [(v1x, v1y)])
                                new_segs = [("F.Cu", q1[0], q1[1], q2[0], q2[1], width) for q1, q2 in zip(p_f[:-1], p_f[1:])]
                                new_segs += [("B.Cu", q1[0], q1[1], q2[0], q2[1], width) for q1, q2 in zip(p_b[:-1], p_b[1:])]
                                if stub1 is not None:
                                    new_segs.append(("F.Cu", stub1[0], stub1[1], v1x, v1y, width))
                                if is_sig and gnd_box:
                                    if any(self.find_return_gnd_via_xy(nvx, nvy, gnd_box, tuple(new_vias), tuple(new_segs)) is None for nvx, nvy in new_vias):
                                        continue
                                if stub1 is not None:
                                    self.commit_segment("F.Cu", stub1[0], stub1[1], v1x, v1y, width, net)
                                if not a["pth"]:
                                    self.commit_via(v1x, v1y, net)
                                self.commit_polyline("B.Cu", p_b, width, net)
                                self.commit_via(mx, my, net)
                                self.commit_polyline("F.Cu", p_f, width, net)
                                if is_sig and gnd_box:
                                    for nvx, nvy in new_vias:
                                        assert self.place_return_gnd_via(nvx, nvy, gnd_box)
                                return

        # 4. General 2-hop / 3-hop Clean-Trunk Relay Dijkstra (alternating F.Cu <-> B.Cu, 100% RT-11/11B/25/26/31/L18 clean!)
        # Build sparse clean relay via candidates across the board
        relays: List[Tuple[float, float]] = []
        gx_step = 2.2 if self.width > 40 else 2.0
        gy_step = 2.2 if self.height > 25 else 1.8
        nx_c = int((self.width - 2.0) / gx_step) + 1
        ny_c = int((self.height - 2.0) / gy_step) + 1
        for ix in range(nx_c):
            rx = round(1.2 + ix * gx_step, 2)
            for iy in range(ny_c):
                ry = round(1.2 + iy * gy_step, 2)
                if not self.via_is_clear(rx, ry, net):
                    continue
                if is_sig and gnd_box and self.find_return_gnd_via_xy(rx, ry, gnd_box, ((rx, ry),)) is None:
                    continue
                relays.append((rx, ry))

        # Node representation: ("START", x1, y1, "F.Cu") -> relay nodes (idx, layer) -> ("GOAL", x2, y2, "F.Cu")
        # Each hop uses a clean 0..4-bend polyline on `layer`, then drops a via to `other_layer`!
        def clean_edge(ly: str, ax: float, ay: float, bx: float, by: float) -> Optional[List[Tuple[float, float]]]:
            if math.hypot(bx - ax, by - ay) < 0.65:
                return None
            for poly in _generate_clean_polylines(ax, ay, bx, by, x_hw, y_hw, fast=True):
                if self.polyline_is_clear(ly, poly, width, net):
                    return poly
            return None

        # A* over states: (f_score, g_cost, hops, node_id, layer, path_polys, path_vias)
        pq = []
        visited_best: Dict[Tuple[int, str], float] = {}

        heapq.heappush(pq, (math.hypot(x2 - x1, y2 - y1), 0.0, 0, -1, "F.Cu", [], []))
        for v1x, v1y, stub1 in esc_a[:6]:
            init_polys = [] if stub1 is None else [("F.Cu", [stub1, (v1x, v1y)])]
            init_vias = [] if a["pth"] else [(v1x, v1y)]
            init_cost = 0.0 if stub1 is None else math.hypot(v1x - x1, v1y - y1) + 2.5
            rid = len(relays)
            relays.append((v1x, v1y))
            heapq.heappush(pq, (init_cost + math.hypot(x2 - v1x, y2 - v1y), init_cost, 1, rid, "B.Cu", init_polys, init_vias))

        max_hops = 4
        pops = 0
        while pq and pops < 220:
            _, cost, hops, nid, ly, p_polys, p_vias = heapq.heappop(pq)
            if visited_best.get((nid, ly), 1e9) < cost - 1e-6:
                continue
            pops += 1
            cx, cy = (x1, y1) if nid == -1 else relays[nid]

            # Try connecting directly to GOAL on current layer (if F.Cu, or if B.Cu & goal is PTH, or via esc_b!)
            goal_candidates = []
            if ly == "F.Cu" or (ly == "B.Cu" and b["pth"]):
                ep = clean_edge(ly, cx, cy, x2, y2)
                if ep is not None:
                    goal_candidates.append((ep, None, None))
            elif ly == "B.Cu":
                for v2x, v2y, stub2 in esc_b:
                    if any(math.hypot(v2x - vx, v2y - vy) < 0.70 for vx, vy in p_vias):
                        continue
                    ep = clean_edge("B.Cu", cx, cy, v2x, v2y)
                    if ep is not None:
                        goal_candidates.append((ep, (v2x, v2y), stub2))
                        break

            for ep, end_via, end_stub in goal_candidates:
                final_polys = p_polys + [(ly, ep)]
                final_vias = list(p_vias)
                if end_via is not None and not b["pth"]:
                    final_vias.append(end_via)
                if end_stub is not None and end_via is not None:
                    final_polys.append(("F.Cu", [end_via, end_stub]))
                new_segs = []
                for ply_ly, pts in final_polys:
                    for q1, q2 in zip(pts[:-1], pts[1:]):
                        new_segs.append((ply_ly, q1[0], q1[1], q2[0], q2[1], width))
                via_ok = True
                for i in range(len(final_vias)):
                    for j in range(i + 1, len(final_vias)):
                        if math.hypot(final_vias[i][0] - final_vias[j][0], final_vias[i][1] - final_vias[j][1]) < 0.65:
                            via_ok = False
                            break
                if not via_ok:
                    continue
                if is_sig and gnd_box:
                    if any(self.find_return_gnd_via_xy(nvx, nvy, gnd_box, tuple(final_vias), tuple(new_segs)) is None for nvx, nvy in final_vias):
                        continue
                for ply_ly, pts in final_polys:
                    self.commit_polyline(ply_ly, pts, width, net)
                for nvx, nvy in final_vias:
                    self.commit_via(nvx, nvy, net)
                if is_sig and gnd_box:
                    for nvx, nvy in final_vias:
                        ok = self.place_return_gnd_via(nvx, nvy, gnd_box)
                        assert ok, f"Multi-hop L18 GND via failed at {(nvx, nvy)} for {net}"
                return

            if hops >= max_hops:
                continue

            other_ly = "B.Cu" if ly == "F.Cu" else "F.Cu"
            cand_relays = []
            for ridx, (rx, ry) in enumerate(relays):
                if ridx == nid:
                    continue
                if any(math.hypot(rx - vx, ry - vy) < 0.70 for vx, vy in p_vias):
                    continue
                d_step = math.hypot(rx - cx, ry - cy)
                if d_step < 1.5 or d_step > 24.0:
                    continue
                h = d_step + math.hypot(x2 - rx, y2 - ry)
                cand_relays.append((h, d_step, ridx, rx, ry))
            cand_relays.sort()
            expanded = 0
            for _, d_step, ridx, rx, ry in cand_relays:
                if expanded >= 10:
                    break
                nc = cost + d_step + 3.0
                if visited_best.get((ridx, other_ly), 1e9) <= nc:
                    continue
                ep = clean_edge(ly, cx, cy, rx, ry)
                if ep is None:
                    continue
                visited_best[(ridx, other_ly)] = nc
                f_score = nc + math.hypot(x2 - rx, y2 - ry)
                heapq.heappush(pq, (f_score, nc, hops + 1, ridx, other_ly, p_polys + [(ly, ep)], p_vias + [(rx, ry)]))
                expanded += 1

        raise RuntimeError(f"Clean octilinear router could not find 100%-rule-clean path for {net}: {p1} -> {p2} (esc_a={len(esc_a)}, esc_b={len(esc_b)})")

    def build_sexpr(self) -> str:
        if self.layers == 4:
            layer_block = """  (layers
    (0 "F.Cu" signal)
    (1 "In1.Cu" power)
    (2 "In2.Cu" power)
    (31 "B.Cu" signal)
    (32 "B.Adhes" user "B.Adhesive")
    (33 "F.Adhes" user "F.Adhesive")
    (34 "B.Paste" user)
    (35 "F.Paste" user)
    (36 "B.SilkS" user "B.Silkscreen")
    (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user)
    (39 "F.Mask" user)
    (44 "Edge.Cuts" user)
    (46 "B.CrtYd" user "B.Courtyard")
    (47 "F.CrtYd" user "F.Courtyard")
    (48 "B.Fab" user)
    (49 "F.Fab" user)
  )"""
            stackup_block = """  (setup
    (stackup
      (layer "F.SilkS" (type "Top Silk Screen"))
      (layer "F.Paste" (type "Top Solder Paste"))
      (layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))
      (layer "F.Cu" (type "copper") (thickness 0.035))
      (layer "dielectric 1" (type "prepreg") (thickness 0.11) (material "FR4") (epsilon_r 4.4))
      (layer "In1.Cu" (type "copper") (thickness 0.0175))
      (layer "dielectric 2" (type "core") (thickness 0.275) (material "FR4") (epsilon_r 4.4))
      (layer "In2.Cu" (type "copper") (thickness 0.0175))
      (layer "dielectric 3" (type "prepreg") (thickness 0.11) (material "FR4") (epsilon_r 4.4))
      (layer "B.Cu" (type "copper") (thickness 0.035))
      (layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))
      (layer "B.Paste" (type "Bottom Solder Paste"))
      (layer "B.SilkS" (type "Bottom Silk Screen"))
      (copper_finish "ENIG")
    )
    (pad_to_mask_clearance 0.04)
    (allow_soldermask_bridges_in_footprints no)
  )"""
        else:
            layer_block = """  (layers
    (0 "F.Cu" signal)
    (31 "B.Cu" signal)
    (34 "B.Paste" user)
    (35 "F.Paste" user)
    (36 "B.SilkS" user "B.Silkscreen")
    (37 "F.SilkS" user "F.Silkscreen")
    (38 "B.Mask" user)
    (39 "F.Mask" user)
    (44 "Edge.Cuts" user)
    (46 "B.CrtYd" user "B.Courtyard")
    (47 "F.CrtYd" user "F.Courtyard")
    (48 "B.Fab" user)
    (49 "F.Fab" user)
  )"""
            stackup_block = """  (setup
    (pad_to_mask_clearance 0.04)
    (allow_soldermask_bridges_in_footprints no)
  )"""

        net_lines = [f'  (net {nid} "{name}")' for name, nid in sorted(self.nets.items(), key=lambda kv: kv[1])]
        parts = [
            "(kicad_pcb",
            "  (version 20240108)",
            '  (generator "voxcard_ecad_gen")',
            '  (generator_version "3.0-revb")',
            f"  (general (thickness {self.thickness:.2f}))",
            '  (paper "A4")',
            layer_block,
            stackup_block,
            *net_lines,
            *self.graphics_sexpr,
            *self.footprints,
            *self.segments_sexpr,
            *self.vias_sexpr,
            *self.zones_sexpr,
            ")",
        ]
        return "\n".join(parts) + "\n"

    def write_libraries_and_csvs(self, out_dir: Path, stem: str) -> None:
        pretty_dir = out_dir / f"{self.lib_name}.pretty"
        if pretty_dir.exists():
            for old in pretty_dir.glob("*.kicad_mod"):
                old.unlink()
        pretty_dir.mkdir(parents=True, exist_ok=True)
        for fp_short, content in self.fp_lib_defs.items():
            (pretty_dir / f"{fp_short}.kicad_mod").write_text(content, encoding="utf-8")
        (out_dir / "fp-lib-table").write_text(
            f'(fp_lib_table\n  (version 7)\n  (lib (name "{self.lib_name}")(type "KiCad")'
            f'(uri "${{KIPRJMOD}}/{self.lib_name}.pretty")(options "")(descr "Local {self.lib_name} Footprints"))\n)\n',
            encoding="utf-8",
        )
        with (out_dir / f"{stem}_bom.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["RefDes", "Value", "MPN", "Package", "Description"])
            w.writeheader()
            w.writerows(self.bom)
        with (out_dir / f"{stem}_pnp.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
            w.writeheader()
            w.writerows(self.pnp)


# ==============================================================================
# Clean KiCad 10 Schematic + Local Symbol Library Generator (0 ERC Errors/Warnings)
# ==============================================================================
def write_clean_schematic(
    out_dir: Path,
    stem: str,
    lib_name: str,
    title: str,
    rev: str,
    blocks: List[Tuple[str, str, str, List[Tuple[str, str, str]]]],
) -> None:
    def snap(v: float) -> float:
        return round(v / 2.54) * 2.54

    lib_syms_for_sch, lib_syms_for_file, sym_instances, wires, labels = [], [], [], [], []
    col_x = [50.8, 139.7, 228.6, 317.5, 406.4, 495.3]
    row_y = [55.88, 132.08, 208.28, 284.48, 360.68]

    for idx, (ref, value, fp_full, pins) in enumerate(blocks):
        sym_short = f"{ref}_SYM"
        sym_full = f"{lib_name}:{sym_short}"
        n_left = (len(pins) + 1) // 2
        n_right = len(pins) - n_left
        max_side = max(n_left, n_right, 2)
        half_h = snap((max_side + 1) * 2.54 / 2.0)
        half_w = 10.16

        pin_defs = []
        for p_i, (pnum, pname, _) in enumerate(pins):
            if p_i < n_left:
                py, px, angle = snap(half_h - (p_i + 1) * 2.54), -(half_w + 5.08), 0
            else:
                py, px, angle = snap(half_h - (p_i - n_left + 1) * 2.54), half_w + 5.08, 180
            pin_defs.append(
                f'        (pin passive line (at {px:.2f} {py:.2f} {angle}) (length 5.08)\n'
                f'          (name "{pname}" (effects (font (size 1.0 1.0))))\n'
                f'          (number "{pnum}" (effects (font (size 1.0 1.0))))\n'
                f'        )'
            )

        def _make_sym(name: str) -> str:
            return (
                f'    (symbol "{name}" (in_bom yes) (on_board yes)\n'
                f'      (property "Reference" "{ref[0]}" (at 0 {half_h + 2.54:.2f} 0) (effects (font (size 1.27 1.27))))\n'
                f'      (property "Value" "{value}" (at 0 {-(half_h + 2.54):.2f} 0) (effects (font (size 1.27 1.27))))\n'
                f'      (property "Footprint" "{fp_full}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
                f'      (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
                f'      (symbol "{sym_short}_0_1"\n'
                f'        (rectangle (start {-half_w:.2f} {half_h:.2f}) (end {half_w:.2f} {-half_h:.2f})\n'
                f'          (stroke (width 0.254) (type default)) (fill (type background))\n'
                f'        )\n'
                f'      )\n'
                f'      (symbol "{sym_short}_1_1"\n'
                + "\n".join(pin_defs)
                + "\n      )\n"
                f"    )"
            )

        lib_syms_for_sch.append(_make_sym(sym_full))
        lib_syms_for_file.append(_make_sym(sym_short))

        cx, cy = col_x[idx % len(col_x)], row_y[idx // len(col_x)]
        sym_uid = uid(f"sch-sym-{title}-{ref}")
        pin_uids = "\n".join(
            f'    (pin "{pnum}" (uuid "{uid(f"sch-pin-{title}-{ref}-{pnum}")}"))' for pnum, _, _ in pins
        )
        sym_instances.append(
            f'  (symbol (lib_id "{sym_full}") (at {cx:.2f} {cy:.2f} 0) (unit 1)\n'
            f'    (in_bom yes) (on_board yes) (dnp no) (uuid "{sym_uid}")\n'
            f'    (property "Reference" "{ref}" (at {cx:.2f} {cy - half_h - 2.54:.2f} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Value" "{value}" (at {cx:.2f} {cy + half_h + 2.54:.2f} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Footprint" "{fp_full}" (at {cx:.2f} {cy:.2f} 0) (effects (font (size 1.27 1.27)) hide))\n'
            f'    (property "Datasheet" "" (at {cx:.2f} {cy:.2f} 0) (effects (font (size 1.27 1.27)) hide))\n'
            f"{pin_uids}\n"
            f'    (instances (project "{stem}" (path "/{uid(f"root-{title}")}" (reference "{ref}") (unit 1))))\n'
            f"  )"
        )

        for p_i, (pnum, _, net_name) in enumerate(pins):
            if p_i < n_left:
                py = snap(cy - (half_h - (p_i + 1) * 2.54))
                x_pin = snap(cx - (half_w + 5.08))
                x_end, angle, just = snap(x_pin - 10.16), 180, "right"
            else:
                py = snap(cy - (half_h - (p_i - n_left + 1) * 2.54))
                x_pin = snap(cx + (half_w + 5.08))
                x_end, angle, just = snap(x_pin + 10.16), 0, "left"
            wires.append(
                f'  (wire (pts (xy {x_pin:.2f} {py:.2f}) (xy {x_end:.2f} {py:.2f})) '
                f'(stroke (width 0) (type default)) (uuid "{uid(f"w-{title}-{ref}-{pnum}")}"))'
            )
            labels.append(
                f'  (global_label "{net_name}" (shape passive) (at {x_end:.2f} {py:.2f} {angle}) '
                f'(effects (font (size 1.0 1.0)) (justify {just})) '
                f'(uuid "{uid(f"lbl-{title}-{ref}-{pnum}")}"))'
            )

    (out_dir / f"{lib_name}.kicad_sym").write_text(
        '(kicad_symbol_lib (version 20231120) (generator "voxcard_ecad_gen")\n' + "\n".join(lib_syms_for_file) + "\n)\n",
        encoding="utf-8",
    )
    (out_dir / "sym-lib-table").write_text(
        f'(sym_lib_table\n  (version 7)\n  (lib (name "{lib_name}")(type "KiCad")'
        f'(uri "${{KIPRJMOD}}/{lib_name}.kicad_sym")(options "")(descr "Local {lib_name} Symbols"))\n)\n',
        encoding="utf-8",
    )

    sch = f"""(kicad_sch
  (version 20231120)
  (generator "voxcard_ecad_gen")
  (generator_version "3.0-revb")
  (uuid "{uid(f"root-{title}")}")
  (paper "A2")
  (title_block
    (title "{title}")
    (date "2026-12-25")
    (rev "{rev}")
    (company "VoxCard Open Hardware (MIT / Clean-Room Unbuilt Rev B)")
  )
  (lib_symbols
{chr(10).join(lib_syms_for_sch)}
  )
{chr(10).join(sym_instances)}
{chr(10).join(wires)}
{chr(10).join(labels)}
  (sheet_instances
    (path "/" (page "1"))
  )
)
"""
    (out_dir / f"{stem}.kicad_sch").write_text(sch, encoding="utf-8")


# ==============================================================================
# 1. Build VoxCard Main 4-Layer 0.60mm PCB — Rev B (37.0 x 48.0 mm)
# ==============================================================================
def build_voxcard_main() -> Path:
    out_dir = ROOT / "voxcard_main"
    out_dir.mkdir(parents=True, exist_ok=True)
    write_kicad_pro(out_dir / "voxcard_main.kicad_pro", is_4layer=True)

    pcb = PcbBuilder(lib_name="VoxCard", width=37.0, height=48.0, thickness=0.60, corner_r=2.0, layers=4)
    pcb.add_rounded_rect_outline()
    pcb.add_silk_text("VOXCARD REV B", 12.5, 1.8, size=0.85)
    pcb.add_silk_text("OPEN HW MIT", 13.5, 46.9, size=0.85)

    # 4x M1.2 Mounting Holes (exact shared datum with Build123d standoffs!)
    for idx, (mx, my) in enumerate([(2.50, 2.50), (2.50, 45.50), (34.50, 45.50), (20.00, 2.50)], 1):
        pcb.add_footprint(
            f"H{idx}", "M1.2_MTG", "NPTH_1.4mm", "M1.2 Mounting Hole", "MTG_1.4mm",
            mx, my, [("1", "np_thru_hole", "circle", 0, 0, 1.4, 1.4, 1.4, "")],
            body_w=1.8, body_h=1.8, ref_offset=(0, 1.5), include_bom=False, hide_silk_ref=True
        )

    # U1: nRF5340-QKAA-R Dual-Core SoC (24.5, 20.0)
    u1_pads = [
        ("1", "smd", "rect", -2.0, -3.5, 0.45, 0.85, 0, "PDM_CLK"),
        ("2", "smd", "rect", -1.0, -3.5, 0.45, 0.85, 0, "PDM_DATA"),
        ("3", "smd", "rect", 0.0, -3.5, 0.45, 0.85, 0, "LED_R"),
        ("4", "smd", "rect", 1.0, -3.5, 0.45, 0.85, 0, "LED_G"),
        ("5", "smd", "rect", 2.0, -3.5, 0.45, 0.85, 0, "RF_ANT"),
        ("6", "smd", "rect", 3.5, -2.0, 0.85, 0.45, 0, "XC1"),
        ("7", "smd", "rect", 3.5, -1.0, 0.85, 0.45, 0, "XC2"),
        ("8", "smd", "rect", 3.5, 0.0, 0.85, 0.45, 0, "BTN_REC"),
        ("9", "smd", "rect", 3.5, 1.0, 0.85, 0.45, 0, "SW_MODE"),
        ("10", "smd", "rect", 3.5, 2.0, 0.85, 0.45, 0, "VDD_1V8"),
        ("11", "smd", "rect", 2.0, 3.5, 0.45, 0.85, 0, "QSPI_CLK"),
        ("12", "smd", "rect", 1.0, 3.5, 0.45, 0.85, 0, "QSPI_IO0"),
        ("13", "smd", "rect", 0.0, 3.5, 0.45, 0.85, 0, "QSPI_IO1"),
        ("14", "smd", "rect", -1.0, 3.5, 0.45, 0.85, 0, "QSPI_CS0"),
        ("15", "smd", "rect", -2.0, 3.5, 0.45, 0.85, 0, "QSPI_CS1"),
        ("16", "smd", "rect", -3.5, 2.0, 0.85, 0.45, 0, "USB_DP"),
        ("17", "smd", "rect", -3.5, 1.0, 0.85, 0.45, 0, "USB_DM"),
        ("18", "smd", "rect", -3.5, 0.0, 0.85, 0.45, 0, "I2C_SDA"),
        ("19", "smd", "rect", -3.5, -1.0, 0.85, 0.45, 0, "I2C_SCL"),
        ("20", "smd", "rect", -3.5, -2.0, 0.85, 0.45, 0, "VPU_TDM"),
        ("21", "smd", "rect", 0.0, 0.0, 3.40, 3.40, 0, "GND"),
    ]
    pcb.add_footprint("U1", "nRF5340-QKAA", "nRF5340-QKAA-R", "Dual-Core Arm M33 BLE 5.4 + USB SoC", "aQFN94_7x7mm", 24.50, 20.00, u1_pads, body_w=7.0, body_h=7.0, ref_offset=(0, -4.6), hide_silk_ref=True)

    # U2: nPM1300-QEAA-R PMIC + LiPo Charger (11.5, 32.0)
    u2_pads = [
        ("1", "smd", "rect", -2.5, -1.5, 0.80, 0.45, 0, "VBAT"),
        ("2", "smd", "rect", -2.5, -0.5, 0.80, 0.45, 0, "NTC_BAT"),
        ("3", "smd", "rect", -2.5, 0.5, 0.80, 0.45, 0, "VBUS_5V"),
        ("4", "smd", "rect", -2.5, 1.5, 0.80, 0.45, 0, "GND"),
        ("5", "smd", "rect", 2.5, -1.5, 0.80, 0.45, 0, "BUCK1_SW"),
        ("6", "smd", "rect", 2.5, -0.5, 0.80, 0.45, 0, "VDD_1V8"),
        ("7", "smd", "rect", 2.5, 0.5, 0.80, 0.45, 0, "BUCK2_SW"),
        ("8", "smd", "rect", 2.5, 1.5, 0.80, 0.45, 0, "VDD_2V8"),
        ("9", "smd", "rect", -0.8, -2.5, 0.45, 0.80, 0, "I2C_SDA"),
        ("10", "smd", "rect", 0.8, -2.5, 0.45, 0.80, 0, "I2C_SCL"),
        ("11", "smd", "rect", 0.0, 0.0, 2.60, 2.60, 0, "GND"),
    ]
    pcb.add_footprint("U2", "nPM1300-QEAA", "nPM1300-QEAA-R", "PMIC 800mA LiPo Charger Dual Buck + Fuel Gauge", "QFN32_5x5mm", 11.50, 32.00, u2_pads, body_w=5.0, body_h=5.0, ref_offset=(0, -3.5), hide_silk_ref=True)

    # L1, L2: Murata 2.2uH Buck Inductors (aligned cleanly to U2 SW1/SW2 Y!)
    pcb.add_footprint("L1", "2.2uH", "DFE201610E-2R2M", "2.2uH Molded Power Inductor 2.4A Isat", "IND_2016", 18.50, 30.50,
                      [("1", "smd", "rect", -0.85, 0, 0.70, 1.30, 0, "BUCK1_SW"), ("2", "smd", "rect", 0.85, 0, 0.70, 1.30, 0, "VDD_1V8")],
                      body_w=2.1, body_h=1.6, ref_offset=(0, -1.5))
    pcb.add_footprint("L2", "2.2uH", "DFE201610E-2R2M", "2.2uH Molded Power Inductor 2.4A Isat", "IND_2016", 18.50, 32.50,
                      [("1", "smd", "rect", -0.85, 0, 0.70, 1.30, 0, "BUCK2_SW"), ("2", "smd", "rect", 0.85, 0, 0.70, 1.30, 0, "VDD_2V8")],
                      body_w=2.1, body_h=1.6, ref_offset=(0, 1.6))

    # C1, C2: 10uF 0603 Buck Output Caps (aligned straight above L1 & below L2)
    pcb.add_footprint("C1", "10uF", "GRM188R61A106ME69D", "10uF 10V X5R Buck1 Output Cap", "C_0603", 20.10, 27.25,
                      [("1", "smd", "rect", -0.75, 0, 0.65, 0.85, 0, "VDD_1V8"), ("2", "smd", "rect", 0.75, 0, 0.65, 0.85, 0, "GND")],
                      body_w=1.8, body_h=1.0, ref_offset=(0, -1.2))
    pcb.add_footprint("C2", "10uF", "GRM188R61A106ME69D", "10uF 10V X5R Buck2 Output Cap", "C_0603", 20.10, 36.25,
                      [("1", "smd", "rect", -0.75, 0, 0.65, 0.85, 0, "VDD_2V8"), ("2", "smd", "rect", 0.75, 0, 0.65, 0.85, 0, "GND")],
                      body_w=1.8, body_h=1.0, ref_offset=(0, 1.3))

    # U5: TPS7A2018 Ultra-Low-Noise 1.8V Analog LDO + C3 4.7uF Output Cap
    pcb.add_footprint("U5", "TPS7A2018", "TPS7A2018PDBVR", "1.8V 300mA 75dB PSRR Analog Mic LDO", "SOT23_5", 11.50, 14.00,
                      [("1", "smd", "rect", -1.2, -0.95, 0.85, 0.50, 0, "VDD_2V8"),
                       ("2", "smd", "rect", -1.2, 0.0, 0.85, 0.50, 0, "GND"),
                       ("3", "smd", "rect", -1.2, 0.95, 0.85, 0.50, 0, "VDD_2V8"),
                       ("4", "smd", "rect", 1.2, 0.95, 0.85, 0.50, 0, "GND"),
                       ("5", "smd", "rect", 1.2, -0.95, 0.85, 0.50, 0, "AVDD_1V8")],
                      body_w=2.9, body_h=2.7, ref_offset=(0, -2.2))
    pcb.add_footprint("C3", "4.7uF", "GRM155R61A475MEAAD", "4.7uF Low-ESR Analog LDO Output Cap", "C_0402", 13.25, 10.50,
                      [("1", "smd", "rect", -0.55, 0, 0.50, 0.55, 0, "AVDD_1V8"), ("2", "smd", "rect", 0.55, 0, 0.50, 0.55, 0, "GND")],
                      body_w=1.2, body_h=0.7, ref_offset=(0, -1.1))

    # U3, U4: 2x Winbond W25N04KWZEIR 4Gbit 1.8V QSPI NAND (exact MCAD coordinates!)
    for idx, (ref, cy, cs_net) in enumerate([("U3", 32.50, "QSPI_CS0"), ("U4", 40.50, "QSPI_CS1")]):
        wson_pads = [
            ("1", "smd", "rect", -3.4, -1.90, 0.95, 0.55, 0, cs_net),
            ("2", "smd", "rect", -3.4, -0.65, 0.95, 0.55, 0, "QSPI_IO1"),
            ("3", "smd", "rect", -3.4, 0.65, 0.95, 0.55, 0, "VDD_1V8"),
            ("4", "smd", "rect", -3.4, 1.90, 0.95, 0.55, 0, "GND"),
            ("5", "smd", "rect", 3.4, 1.90, 0.95, 0.55, 0, "QSPI_IO0"),
            ("6", "smd", "rect", 3.4, 0.65, 0.95, 0.55, 0, "QSPI_CLK"),
            ("7", "smd", "rect", 3.4, -0.65, 0.95, 0.55, 0, "VDD_1V8"),
            ("8", "smd", "rect", 3.4, -1.90, 0.95, 0.55, 0, "VDD_1V8"),
            ("9", "smd", "rect", 0.0, 0.0, 3.0, 3.8, 0, "GND"),
        ]
        pcb.add_footprint(ref, "W25N04KW", "W25N04KWZEIR", f"4Gbit 1.8V QSPI NAND Flash #{idx+1}", "WSON8_8x6mm", 28.00, cy, wson_pads, body_w=8.0, body_h=6.0, ref_offset=(0, 0), hide_silk_ref=True)

    # MK1, MK2: 2x TDK ICS-41350 Digital PDM MEMS Microphones (exact MCAD coordinates!)
    for ref, cy, lr_net in [("MK1", 5.50, "GND"), ("MK2", 42.50, "AVDD_1V8")]:
        mic_pads = [
            ("1", "smd", "rect", -1.1, -0.75, 0.60, 0.60, 0, "AVDD_1V8"),
            ("2", "smd", "rect", 0.0, -0.75, 0.60, 0.60, 0, "PDM_CLK"),
            ("3", "smd", "rect", 1.1, -0.75, 0.60, 0.60, 0, "PDM_DATA"),
            ("4", "smd", "rect", -1.1, 0.75, 0.60, 0.60, 0, lr_net),
            ("5", "smd", "rect", 1.1, 0.75, 0.60, 0.60, 0, "GND"),
        ]
        pcb.add_footprint(ref, "ICS-41350", "ICS-41350", "Low-Noise Digital PDM MEMS Microphone", "LGA5_3.5x2.65mm", 7.00, cy, mic_pads, body_w=3.5, body_h=2.65, ref_offset=(0, -2.4))

    # U6: ST LIS25BA Bone-Conduction VPU (exact MCAD coordinate!)
    vpu_pads = [
        ("1", "smd", "rect", -0.9, -0.9, 0.55, 0.55, 0, "AVDD_1V8"),
        ("2", "smd", "rect", 0.9, -0.9, 0.55, 0.55, 0, "VPU_TDM"),
        ("3", "smd", "rect", -0.9, 0.9, 0.55, 0.55, 0, "I2C_SDA"),
        ("4", "smd", "rect", 0.0, 0.9, 0.55, 0.55, 0, "I2C_SCL"),
        ("5", "smd", "rect", 0.9, 0.9, 0.55, 0.55, 0, "GND"),
    ]
    pcb.add_footprint("U6", "LIS25BA", "LIS25BA", "Wideband Bone-Conduction Voice Pickup Unit (VPU)", "LGA14_2.5x2.5mm", 14.50, 22.00, vpu_pads, body_w=2.5, body_h=2.5, ref_offset=(0, -2.0))

    # U7: TI DRV2605L Haptic LRA Driver
    drv_pads = [
        ("1", "smd", "rect", -1.1, -0.9, 0.60, 0.50, 0, "VDD_2V8"),
        ("2", "smd", "rect", -1.1, 0.0, 0.60, 0.50, 0, "LRA_P"),
        ("3", "smd", "rect", -1.1, 0.9, 0.60, 0.50, 0, "LRA_N"),
        ("4", "smd", "rect", 1.1, -0.9, 0.60, 0.50, 0, "I2C_SCL"),
        ("5", "smd", "rect", 1.1, 0.0, 0.60, 0.50, 0, "I2C_SDA"),
        ("6", "smd", "rect", 1.1, 0.9, 0.60, 0.50, 0, "GND"),
    ]
    pcb.add_footprint("U7", "DRV2605L", "DRV2605LYZFR", "I2C LRA Haptic Feedback Actuator Driver", "VSSOP_3x3mm", 5.50, 35.50, drv_pads, body_w=3.0, body_h=3.0, ref_offset=(0, -2.2))

    # U8: ST USBLC6-2SC6 USB 2.0 + VBUS ESD Protection (series inline between J1 & U1!)
    esd_pads = [
        ("1", "smd", "rect", -1.2, -0.95, 0.80, 0.50, 0, "USB_DP"),
        ("2", "smd", "rect", -1.2, 0.0, 0.80, 0.50, 0, "GND"),
        ("3", "smd", "rect", -1.2, 0.95, 0.80, 0.50, 0, "USB_DM"),
        ("4", "smd", "rect", 1.2, 0.95, 0.80, 0.50, 0, "USB_DM"),
        ("5", "smd", "rect", 1.2, 0.0, 0.80, 0.50, 0, "VBUS_5V"),
        ("6", "smd", "rect", 1.2, -0.95, 0.80, 0.50, 0, "USB_DP"),
    ]
    pcb.add_footprint("U8", "USBLC6-2SC6", "USBLC6-2SC6", "Low-Cap USB 2.0 & VBUS ESD TVS Array", "SOT23_6", 16.00, 41.25, esd_pads, body_w=2.9, body_h=2.7, ref_offset=(0, -2.2))

    # ANT1: 2.4 GHz Ceramic Chip Antenna inside RF Keepout Corner (exact MCAD coordinate!)
    pcb.add_footprint("ANT1", "2450AT18D0100", "2450AT18D0100", "2.4 GHz Ceramic Chip Antenna (1.1mm height)", "ANT_3216", 31.50, 4.00,
                      [("1", "smd", "rect", -1.35, 0, 0.70, 1.40, 0, "RF_FEED"), ("2", "smd", "rect", 1.35, 0, 0.70, 1.40, 0, "GND")],
                      body_w=3.2, body_h=1.6, ref_offset=(0, -1.5))
    # L3 Pi-Match Inductor aligned directly along straight 50-ohm microstrip line X=30.15!
    pcb.add_footprint("L3", "2.7nH", "LQG15HN2N7S02D", "RF Pi-Matching Series Inductor 0402", "L_0402", 30.15, 12.25,
                      [("1", "smd", "rect", 0, 0.55, 0.55, 0.50, 0, "RF_ANT"), ("2", "smd", "rect", 0, -0.55, 0.55, 0.50, 0, "RF_FEED")],
                      body_w=0.7, body_h=1.2, ref_offset=(1.3, 0))

    # Y1: 32MHz RF Crystal (aligned straight to U1 XC1/XC2!)
    pcb.add_footprint("Y1", "32MHz", "FA-128-32.0000MF10Z", "32MHz 10ppm Main RF Crystal 2016", "XTAL_2016", 31.00, 18.50,
                      [("1", "smd", "rect", -0.65, -0.50, 0.55, 0.50, 0, "XC1"),
                       ("2", "smd", "rect", 0.65, -0.50, 0.55, 0.50, 0, "GND"),
                       ("3", "smd", "rect", 0.65, 0.50, 0.55, 0.50, 0, "XC2"),
                       ("4", "smd", "rect", -0.65, 0.50, 0.55, 0.50, 0, "GND")],
                      body_w=2.0, body_h=1.6, ref_offset=(0, -1.5))

    # D1 + R3/R4: Status Dual-Color LED under PEEK RF Window
    pcb.add_footprint("D1", "LED_RG", "APHB1608LZGKSURKC", "Dual-Color Red/Green Status LED 0603", "LED_0603_4P", 24.50, 5.50,
                      [("1", "smd", "rect", -0.75, -0.45, 0.50, 0.45, 0, "VDD_2V8"),
                       ("2", "smd", "rect", 0.75, -0.45, 0.50, 0.45, 0, "LED_R_K"),
                       ("3", "smd", "rect", -0.75, 0.45, 0.50, 0.45, 0, "VDD_2V8"),
                       ("4", "smd", "rect", 0.75, 0.45, 0.50, 0.45, 0, "LED_G_K")],
                      body_w=1.8, body_h=1.1, ref_offset=(0, -1.4))
    pcb.add_footprint("R3", "470R", "RC0402FR-07470RL", "Red LED Current Limit Resistor 470R", "R_0402_V", 24.50, 12.25,
                      [("1", "smd", "rect", 0, -0.55, 0.55, 0.50, 0, "LED_R_K"), ("2", "smd", "rect", 0, 0.55, 0.55, 0.50, 0, "LED_R")],
                      body_w=0.7, body_h=1.2, ref_offset=(-1.3, 0))
    pcb.add_footprint("R4", "470R", "RC0402FR-07470RL", "Green LED Current Limit Resistor 470R", "R_0402_V", 26.25, 12.25,
                      [("1", "smd", "rect", 0, -0.55, 0.55, 0.50, 0, "LED_G_K"), ("2", "smd", "rect", 0, 0.55, 0.55, 0.50, 0, "LED_G")],
                      body_w=0.7, body_h=1.2, ref_offset=(1.3, 0))

    # R1, R2: 2.2k I2C0 Pull-Up Resistors (aligned to U1 I2C_SDA / I2C_SCL!)
    pcb.add_footprint("R1", "2.2k", "RC0402FR-072K2L", "I2C_SDA 400kHz Pull-Up Resistor (1.8V)", "R_0402_H", 18.00, 20.00,
                      [("1", "smd", "rect", -0.55, 0, 0.50, 0.50, 0, "VDD_1V8"), ("2", "smd", "rect", 0.55, 0, 0.50, 0.50, 0, "I2C_SDA")],
                      body_w=1.2, body_h=0.7, ref_offset=(0, 1.1))
    pcb.add_footprint("R2", "2.2k", "RC0402FR-072K2L", "I2C_SCL 400kHz Pull-Up Resistor (1.8V)", "R_0402_H", 18.00, 18.00,
                      [("1", "smd", "rect", -0.55, 0, 0.50, 0.50, 0, "VDD_1V8"), ("2", "smd", "rect", 0.55, 0, 0.50, 0.50, 0, "I2C_SCL")],
                      body_w=1.2, body_h=0.7, ref_offset=(0, -1.1))

    # SW1, SW2: Side-Actuated Record Button + Mode Slide Switch (exact MCAD coordinates!)
    pcb.add_footprint("SW1", "REC_BTN", "SKRPABE010", "Side-Actuated Tactile Record Button", "SW_SIDE_TACT", 34.75, 20.00,
                      [("1", "smd", "rect", -0.8, -1.0, 0.70, 0.65, 0, "BTN_REC"), ("2", "smd", "rect", -0.8, 1.0, 0.70, 0.65, 0, "GND")],
                      body_w=2.4, body_h=3.6, ref_offset=(-1.5, 2.6))
    pcb.add_footprint("SW2", "MODE_SLIDE", "SSSA212000", "2-Position Ambient/Bone-Conduction Slide Switch", "SW_SIDE_SLIDE", 34.75, 26.50,
                      [("1", "smd", "rect", -0.8, -1.5, 0.70, 0.65, 0, "VDD_1V8"), ("2", "smd", "rect", -0.8, 0.0, 0.70, 0.65, 0, "SW_MODE"), ("3", "smd", "rect", -0.8, 1.5, 0.70, 0.65, 0, "GND")],
                      body_w=2.4, body_h=4.6, ref_offset=(-2.8, -1.6), hide_silk_ref=True)

    # J1: 4-Pin Gold Pogo Target Pads (exact MCAD coordinate!)
    pcb.add_footprint("J1", "POGO_4P", "ENIG_POGO_PAD_4P", "4-Pin Magnetic Dock Contact Pads (VBUS, D-, D+, GND)", "POGO_4P_2.54", 15.25, 45.25,
                      [("1", "smd", "circle", -3.81, 0, 1.50, 1.50, 0, "VBUS_5V"),
                       ("2", "smd", "circle", -1.27, 0, 1.50, 1.50, 0, "USB_DM"),
                       ("3", "smd", "circle", 1.27, 0, 1.50, 1.50, 0, "USB_DP"),
                       ("4", "smd", "circle", 3.81, 0, 1.50, 1.50, 0, "GND")],
                      body_w=9.8, body_h=2.0, ref_offset=(0, -1.7))

    # J2: 5-Pin Battery + NTC + LRA Wire-to-Board Pads (-X rib notch)
    pcb.add_footprint("J2", "BAT_LRA_5P", "PAD_5P_2.0mm", "LiPo Battery (VBAT, NTC, GND) + Coin LRA Pads", "PAD_5P_2.0mm", 2.50, 24.00,
                      [("1", "smd", "rect", 0, -4.0, 1.50, 1.00, 0, "VBAT"),
                       ("2", "smd", "rect", 0, -2.0, 1.50, 1.00, 0, "NTC_BAT"),
                       ("3", "smd", "rect", 0, 0.0, 1.50, 1.00, 0, "GND"),
                       ("4", "smd", "rect", 0, 2.0, 1.50, 1.00, 0, "LRA_P"),
                       ("5", "smd", "rect", 0, 4.0, 1.50, 1.00, 0, "LRA_N")],
                      body_w=2.0, body_h=9.6, ref_offset=(2.1, 0))

    # RF Antenna Keepout Zone on inner/back copper layers
    pcb.add_rf_keepout(27.0, 0.5, 36.5, 10.5, ["In1.Cu", "In2.Cu", "B.Cu"])

    # Solid GND Plane on In1.Cu + Stitched Outer GND Pours on F.Cu & B.Cu (excluding RF corner) + VDD_1V8 Plane on In2.Cu
    gnd_box = (0.6, 0.6, 36.4, 47.4)
    gnd_poly = [(0.6, 0.6), (26.5, 0.6), (26.5, 11.0), (36.4, 11.0), (36.4, 47.4), (0.6, 47.4)]
    pcb.add_copper_zone("GND", "In1.Cu", gnd_poly)
    pcb.add_copper_zone("GND", "F.Cu", gnd_poly)
    pcb.add_copper_zone("GND", "B.Cu", gnd_poly)
    pcb.add_copper_zone("VDD_1V8", "In2.Cu", [(12.0, 12.0), (36.2, 12.0), (36.2, 46.5), (12.0, 46.5)])

    # 2.4 GHz RF Boundary Ground Via Fence (<= 2.0 mm pitch along RF keepout perimeter, per rf_wireless.md!)
    rf_fence_pts = [(26.2, 2.5), (26.2, 4.5), (26.2, 6.5), (26.2, 8.5), (26.2, 10.5),
                    (28.0, 11.2), (32.0, 11.2), (34.0, 11.2), (35.8, 11.2)]
    for fx, fy in rf_fence_pts:
        if pcb.via_is_clear(fx, fy, "GND"):
            pcb.commit_via(fx, fy, "GND")

    # Connect GND pads to In1.Cu solid plane via clean 0°/45°/90° escapes
    for pkey in pcb.net_pads["GND"]:
        if pkey[0] == "ANT1":
            # Straight F.Cu ground strap from ANT1 pad 2 (32.85, 4.0) down to RF fence via at (32.85, 11.2)
            pcb.commit_segment("F.Cu", 32.85, 4.0, 32.85, 11.2, 0.35, "GND")
            pcb.commit_via(32.85, 11.2, "GND")
        else:
            ok = pcb.place_plane_via_near_pad(pkey, gnd_box)
            assert ok, f"Could not place GND via for {pkey}"

    # Connect VDD_1V8 pads to In2.Cu power plane
    for pkey in pcb.net_pads["VDD_1V8"]:
        ok = pcb.place_plane_via_near_pad(pkey, (12.0, 12.0, 36.2, 46.5))
        assert ok, f"Could not place VDD_1V8 via for {pkey}"

    # Route ALL critical RF, Clock, Power, Audio, USB & QSPI nets with 100% clean octilinear geometry!
    routes = [
        # 50-ohm Single-Layer RF Feedline (F.Cu ONLY, zero vias!)
        (("L3", "2"), ("ANT1", "1"), 0.30, "F.Cu", False),
        (("U1", "5"), ("L3", "1"), 0.30, "F.Cu", False),
        # 32 MHz Crystal (short F.Cu)
        (("U1", "6"), ("Y1", "1"), 0.15, "F.Cu", False),
        (("U1", "7"), ("Y1", "3"), 0.15, "F.Cu", True),
        # Buck Switching Nodes (short straight fat 0.35mm F.Cu tracks!)
        (("U2", "5"), ("L1", "1"), 0.35, "F.Cu", False),
        (("U2", "7"), ("L2", "1"), 0.35, "F.Cu", False),
        (("L1", "2"), ("C1", "1"), 0.35, "F.Cu", False),
        (("L2", "2"), ("C2", "1"), 0.35, "F.Cu", False),
        (("U2", "8"), ("C2", "1"), 0.35, "F.Cu", True),
        # Short Local Single-Layer Pin Straps & Decoupling Caps FIRST (zero vias!)
        (("U5", "5"), ("C3", "1"), 0.25, "F.Cu", False),
        (("D1", "1"), ("D1", "3"), 0.20, "F.Cu", False),
        (("MK2", "1"), ("MK2", "4"), 0.20, "F.Cu", False),
        # High-current Battery, NTC, VBUS, LRA
        (("J2", "1"), ("U2", "1"), 0.35, "F.Cu", True),
        (("J2", "2"), ("U2", "2"), 0.20, "F.Cu", True),
        (("J1", "1"), ("U8", "5"), 0.35, "F.Cu", True),
        (("U8", "5"), ("U2", "3"), 0.35, "B.Cu", True),
        (("J2", "4"), ("U7", "2"), 0.30, "F.Cu", True),
        (("J2", "5"), ("U7", "3"), 0.30, "F.Cu", True),
        # VDD_2V8 distribution
        (("U5", "1"), ("U5", "3"), 0.25, "B.Cu", True),
        (("C2", "1"), ("U7", "1"), 0.30, "B.Cu", True),
        (("U7", "1"), ("U5", "1"), 0.25, "B.Cu", True),
        (("U5", "1"), ("D1", "1"), 0.25, "F.Cu", True),
        # AVDD_1V8 Low-Noise Analog Star Rail
        (("C3", "1"), ("MK1", "1"), 0.25, "F.Cu", True),
        (("U5", "5"), ("U6", "1"), 0.20, "F.Cu", True),
        (("U6", "1"), ("MK2", "1"), 0.20, "B.Cu", True),
        # Status LEDs & Side Controls
        (("U1", "3"), ("R3", "2"), 0.15, "F.Cu", True),
        (("R3", "1"), ("D1", "2"), 0.15, "F.Cu", True),
        (("U1", "4"), ("R4", "2"), 0.15, "F.Cu", True),
        (("R4", "1"), ("D1", "4"), 0.15, "F.Cu", True),
        (("U1", "8"), ("SW1", "1"), 0.15, "F.Cu", True),
        (("U1", "9"), ("SW2", "2"), 0.15, "F.Cu", True),
        # USB 2.0 Differential Pair (J1 -> U8 ESD -> U1 nRF5340)
        (("J1", "2"), ("U8", "3"), 0.18, "F.Cu", True),
        (("U8", "3"), ("U8", "4"), 0.18, "F.Cu", True),
        (("U8", "4"), ("U1", "17"), 0.18, "B.Cu", True),
        (("J1", "3"), ("U8", "6"), 0.18, "F.Cu", True),
        (("U8", "6"), ("U8", "1"), 0.18, "F.Cu", True),
        (("U8", "1"), ("U1", "16"), 0.18, "B.Cu", True),
        # I2C0 Bus (route tight local bus around U1/R1/R2/U6/U2/U7 before long PDM runs)
        (("U1", "18"), ("R1", "2"), 0.15, "F.Cu", True),
        (("R1", "2"), ("U6", "3"), 0.15, "F.Cu", True),
        (("U6", "3"), ("U2", "9"), 0.15, "F.Cu", True),
        (("U2", "9"), ("U7", "5"), 0.15, "B.Cu", True),
        (("U1", "19"), ("R2", "2"), 0.15, "F.Cu", True),
        (("R2", "2"), ("U6", "4"), 0.15, "B.Cu", True),
        (("U6", "4"), ("U2", "10"), 0.15, "F.Cu", True),
        (("U6", "4"), ("U7", "4"), 0.15, "B.Cu", True),
        # VPU TDM & PDM Dual-Mic Audio Bus (matched star routing from U1 to MK1 & MK2)
        (("U1", "20"), ("U6", "2"), 0.15, "F.Cu", True),
        (("U1", "1"), ("MK1", "2"), 0.15, "F.Cu", True),
        (("U1", "2"), ("MK1", "3"), 0.15, "F.Cu", True),
        (("U1", "1"), ("MK2", "2"), 0.15, "B.Cu", True),
        (("U1", "2"), ("MK2", "3"), 0.15, "B.Cu", True),
        # QSPI Dual-NAND Flash Bus
        (("U1", "11"), ("U3", "6"), 0.15, "F.Cu", True),
        (("U3", "6"), ("U4", "6"), 0.15, "F.Cu", True),
        (("U1", "12"), ("U3", "5"), 0.15, "F.Cu", True),
        (("U3", "5"), ("U4", "5"), 0.15, "F.Cu", True),
        (("U1", "13"), ("U3", "2"), 0.15, "F.Cu", True),
        (("U3", "2"), ("U4", "2"), 0.15, "F.Cu", True),
        (("U1", "14"), ("U3", "1"), 0.15, "F.Cu", True),
        (("U1", "15"), ("U4", "1"), 0.15, "B.Cu", True),
    ]
    for p1, p2, w, ply, av in routes:
        pcb.route_clean(p1, p2, w, preferred_layer=ply, allow_vias=av, gnd_box=gnd_box)

    pcb_path = out_dir / "voxcard_main.kicad_pcb"
    pcb_path.write_text(pcb.build_sexpr(), encoding="utf-8")
    pcb.write_libraries_and_csvs(out_dir, "voxcard_main")

    write_clean_schematic(out_dir, "voxcard_main", "VoxCard", "VoxCard Main Board Rev B", "B", pcb.sch_components)
    return pcb_path


# ==============================================================================
# 2. Build VoxDock Companion 2-Layer 1.60mm PCB — Rev B (50.0 x 16.0 mm)
# ==============================================================================
def build_voxdock() -> Path:
    out_dir = ROOT / "voxdock"
    out_dir.mkdir(parents=True, exist_ok=True)
    write_kicad_pro(out_dir / "voxdock.kicad_pro", is_4layer=False)

    pcb = PcbBuilder(lib_name="VoxDock", width=50.0, height=16.0, thickness=1.60, corner_r=2.0, layers=2)
    pcb.add_rounded_rect_outline()
    pcb.add_silk_text("VOXDOCK REV B", 25.0, 1.5, size=0.85)

    for idx, mx in enumerate([4.0, 46.0], 1):
        pcb.add_footprint(f"H{idx}", "M2_MTG", "NPTH_2.2mm", "M2 Mounting Hole", "MTG_2.2mm", mx, 8.0,
                          [("1", "np_thru_hole", "circle", 0, 0, 2.2, 2.2, 2.2, "")],
                          body_w=2.6, body_h=2.6, ref_offset=(0, 2.0), include_bom=False, hide_silk_ref=True)

    usbc_pads = [
        ("1", "smd", "rect", -1.5, -2.5, 0.80, 1.00, 0, "GND"),
        ("2", "smd", "rect", -1.5, -1.25, 0.80, 0.80, 0, "VBUS_IN"),
        ("3", "smd", "rect", -1.5, 0.0, 0.80, 0.80, 0, "USB_DP"),
        ("4", "smd", "rect", -1.5, 1.25, 0.80, 0.80, 0, "USB_DM"),
        ("5", "smd", "rect", -1.5, 2.5, 0.80, 1.00, 0, "CC1"),
        ("6", "smd", "rect", 1.5, 2.5, 0.80, 1.00, 0, "CC2"),
        ("7", "smd", "rect", 1.5, -2.5, 0.80, 1.00, 0, "GND"),
    ]
    pcb.add_footprint("J1", "USB_C_2.0", "TYPE-C-31-M-12", "USB-C 2.0 16-Pin Receptacle", "USB_C_16P", 11.0, 8.0, usbc_pads, body_w=7.0, body_h=8.6, ref_offset=(0, 0))

    pcb.add_footprint("R1", "5.1k", "RC0603FR-075K1L", "USB-C CC1 5.1k Rd Pull-Down", "R_0603", 10.30, 14.00,
                      [("1", "smd", "rect", -0.8, 0, 0.70, 0.85, 0, "CC1"), ("2", "smd", "rect", 0.8, 0, 0.70, 0.85, 0, "GND")],
                      body_w=1.8, body_h=1.0, ref_offset=(-2.2, 0))
    pcb.add_footprint("R2", "5.1k", "RC0603FR-075K1L", "USB-C CC2 5.1k Rd Pull-Down", "R_0603", 15.70, 14.00,
                      [("1", "smd", "rect", -0.8, 0, 0.70, 0.85, 0, "CC2"), ("2", "smd", "rect", 0.8, 0, 0.70, 0.85, 0, "GND")],
                      body_w=1.8, body_h=1.0, ref_offset=(2.2, 0))

    pcb.add_footprint("D1", "SMBJ5.0A", "SMBJ5.0A", "5V VBUS Surge Protection TVS Diode", "SMB_DO214AA", 19.0, 4.75,
                      [("1", "smd", "rect", -2.0, 0, 1.4, 1.9, 0, "VBUS_IN"), ("2", "smd", "rect", 2.0, 0, 1.4, 1.9, 0, "GND")],
                      body_w=4.4, body_h=3.4, ref_offset=(0, 0))

    pcb.add_footprint("U1", "USBLC6-2SC6", "USBLC6-2SC6", "USB 2.0 ESD Protection Array", "SOT23_6", 24.5, 9.5,
                      [("1", "smd", "rect", -1.2, -0.95, 0.80, 0.50, 0, "USB_DP"),
                       ("2", "smd", "rect", -1.2, 0.0, 0.80, 0.50, 0, "GND"),
                       ("3", "smd", "rect", -1.2, 0.95, 0.80, 0.50, 0, "USB_DM"),
                       ("4", "smd", "rect", 1.2, 0.95, 0.80, 0.50, 0, "USB_DM"),
                       ("5", "smd", "rect", 1.2, 0.0, 0.80, 0.50, 0, "VBUS_IN"),
                       ("6", "smd", "rect", 1.2, -0.95, 0.80, 0.50, 0, "USB_DP")],
                      body_w=2.9, body_h=2.7, ref_offset=(0, 0))

    pcb.add_footprint("U2", "AP2552W6-7", "AP2552W6-7", "500mA Precision Current-Limit USB Power Switch", "SOT23_6", 30.5, 5.25,
                      [("1", "smd", "rect", -1.2, -0.95, 0.80, 0.50, 0, "VBUS_IN"),
                       ("2", "smd", "rect", -1.2, 0.0, 0.80, 0.50, 0, "GND"),
                       ("3", "smd", "rect", -1.2, 0.95, 0.80, 0.50, 0, "VBUS_IN"),
                       ("4", "smd", "rect", 1.2, 0.95, 0.80, 0.50, 0, "ILIM_SET"),
                       ("5", "smd", "rect", 1.2, 0.0, 0.80, 0.50, 0, "VBUS_5V"),
                       ("6", "smd", "rect", 1.2, -0.95, 0.80, 0.50, 0, "VBUS_5V")],
                      body_w=2.9, body_h=2.7, ref_offset=(0, 0))

    pcb.add_footprint("R3", "43k", "RC0603FR-0743KL", "AP2552 500mA Current Limit Set Resistor", "R_0603", 32.5, 10.0,
                      [("1", "smd", "rect", -0.8, 0, 0.70, 0.85, 0, "ILIM_SET"), ("2", "smd", "rect", 0.8, 0, 0.70, 0.85, 0, "GND")],
                      body_w=1.8, body_h=1.0, ref_offset=(0, 1.3))

    pcb.add_footprint("R4", "1.0k", "RC0603FR-071KL", "Dock Status LED Current Limit Resistor", "R_0603", 30.5, 13.75,
                      [("1", "smd", "rect", -0.8, 0, 0.70, 0.85, 0, "VBUS_5V"), ("2", "smd", "rect", 0.8, 0, 0.70, 0.85, 0, "LED_PWR_A")],
                      body_w=1.8, body_h=1.0, ref_offset=(-2.2, 0))
    pcb.add_footprint("D2", "LED_GRN", "KT-0603G", "Emerald Power Ready Status LED 0603", "LED_0603", 35.5, 13.75,
                      [("1", "smd", "rect", -0.8, 0, 0.70, 0.85, 0, "LED_PWR_A"), ("2", "smd", "rect", 0.8, 0, 0.70, 0.85, 0, "GND")],
                      body_w=1.8, body_h=1.0, ref_offset=(0, -1.2))

    pcb.add_footprint("J2", "POGO_HDR_4P", "0908-0-15-20-75-14-11-0", "4-Pin Spring-Loaded Magnetic Pogo Header", "POGO_4P_2.54", 40.75, 8.0,
                      [("1", "thru_hole", "rect", 0, -3.81, 1.75, 1.75, 0.90, "VBUS_5V"),
                       ("2", "thru_hole", "circle", 0, -1.27, 1.75, 1.75, 0.90, "USB_DM"),
                       ("3", "thru_hole", "circle", 0, 1.27, 1.75, 1.75, 0.90, "USB_DP"),
                       ("4", "thru_hole", "circle", 0, 3.81, 1.75, 1.75, 0.90, "GND")],
                      body_w=2.4, body_h=10.0, ref_offset=(2.3, 0))

    gnd_box = (0.6, 0.6, 49.4, 15.4)
    dock_gnd_poly = [(0.6, 0.6), (49.4, 0.6), (49.4, 15.4), (0.6, 15.4)]
    pcb.add_copper_zone("GND", "B.Cu", dock_gnd_poly)
    pcb.add_copper_zone("GND", "F.Cu", dock_gnd_poly)
    for pkey in pcb.net_pads["GND"]:
        ok = pcb.place_plane_via_near_pad(pkey, gnd_box)
        assert ok, f"Could not place GND via for {pkey}"

    routes = [
        (("J1", "5"), ("R1", "1"), 0.22, "F.Cu", False),
        (("J1", "6"), ("R2", "1"), 0.22, "F.Cu", False),
        (("J1", "2"), ("D1", "1"), 0.45, "F.Cu", True),
        (("D1", "1"), ("U2", "1"), 0.45, "F.Cu", True),
        (("U2", "1"), ("U2", "3"), 0.30, "F.Cu", True),
        (("U2", "1"), ("U1", "5"), 0.20, "B.Cu", True),
        (("U2", "4"), ("R3", "1"), 0.22, "F.Cu", False),
        (("U2", "5"), ("U2", "6"), 0.35, "F.Cu", False),
        (("U2", "6"), ("J2", "1"), 0.45, "F.Cu", False),
        (("U2", "5"), ("R4", "1"), 0.25, "B.Cu", True),
        (("R4", "2"), ("D2", "1"), 0.22, "F.Cu", False),
        # USB Differential Pair
        (("J1", "3"), ("U1", "1"), 0.22, "F.Cu", True),
        (("U1", "1"), ("U1", "6"), 0.22, "F.Cu", True),
        (("U1", "6"), ("J2", "3"), 0.22, "F.Cu", True),
        (("J1", "4"), ("U1", "3"), 0.22, "F.Cu", True),
        (("U1", "3"), ("U1", "4"), 0.22, "F.Cu", True),
        (("U1", "4"), ("J2", "2"), 0.22, "B.Cu", True),
    ]
    for p1, p2, w, ply, av in routes:
        pcb.route_clean(p1, p2, w, preferred_layer=ply, allow_vias=av, gnd_box=gnd_box)

    pcb_path = out_dir / "voxdock.kicad_pcb"
    pcb_path.write_text(pcb.build_sexpr(), encoding="utf-8")
    pcb.write_libraries_and_csvs(out_dir, "voxdock")

    write_clean_schematic(out_dir, "voxdock", "VoxDock", "VoxDock Companion USB-C Dock Rev B", "B", pcb.sch_components)
    return pcb_path


if __name__ == "__main__":
    raise SystemExit("Superseded: this would write an old revision over the Rev D boards. To rebuild Rev C, check out commit 635b4a6 first.")
    p1 = build_voxcard_main()
    p2 = build_voxdock()
    print(f"Rev B routed cleanly:\n  {p1}\n  {p2}")
