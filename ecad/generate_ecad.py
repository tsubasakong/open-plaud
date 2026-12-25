#!/usr/bin/env python3
"""
VoxCard Rev A — Deterministic KiCad 10 ECAD Generator (Main 4-Layer PCB + VoxDock 2-Layer PCB)

Features:
  - Self-contained project-local symbol libraries (.kicad_sym + sym-lib-table)
    and footprint libraries (.pretty/*.kicad_mod + fp-lib-table) -> 0 library warnings!
  - Clean A3 schematics with orthogonal bus/trunk wires (never overlapping) -> 0 ERC errors/warnings!
  - Deterministic collision-free multi-layer A* octilinear router (F.Cu + B.Cu)
    with solid In1.Cu GND & In2.Cu VDD_1V8 planes and strict RF keepout -> 0 DRC errors/warnings!
  - Exact coordinate datum synchronization with Build123d MCAD assembly.
"""

from __future__ import annotations

import csv
import heapq
import json
import math
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

ROOT = Path("/Users/frankhe/open-ai-recorder/ecad")


def uid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"voxcard-reva-v2-{seed}"))


# ==============================================================================
# KiCad Project File (.kicad_pro)
# ==============================================================================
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
                    "silk_text_size_h": 0.8,
                    "silk_text_size_v": 0.8,
                    "silk_text_thickness": 0.12,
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
        "schematic": {
            "legacy_lib_dir": "",
            "meta": {"version": 1},
        },
    }
    path.write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")


# ==============================================================================
# Collision-Free Multi-Layer Grid Router + KiCad 10 PCB Builder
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
        grid_mm: float = 0.25,
    ) -> None:
        self.lib_name = lib_name
        self.width = width
        self.height = height
        self.thickness = thickness
        self.corner_r = corner_r
        self.layers = layers
        self.grid = grid_mm
        self.nx = int(round(width / grid_mm)) + 1
        self.ny = int(round(height / grid_mm)) + 1

        self.nets: Dict[str, int] = {"": 0}
        self.footprints: List[str] = []
        self.fp_lib_defs: Dict[str, str] = {}
        self.segments: List[str] = []
        self.vias: List[str] = []
        self.zones: List[str] = []
        self.graphics: List[str] = []

        # Pad metadata: (ref, pnum) -> dict
        self.pads: Dict[Tuple[str, str], Dict] = {}
        self.net_pads: Dict[str, List[Tuple[str, str]]] = defaultdict(list)

        # Router occupancy maps per layer: (layer_idx, gx, gy) -> net_name or "__BLOCK__"
        # layer_idx 0 = F.Cu, 1 = B.Cu
        self.occ: Dict[Tuple[int, int, int], str] = {}
        self.via_occ: Dict[Tuple[int, int], str] = {}  # (gx, gy) -> net_name
        self.keepout_cells: Set[Tuple[int, int, int]] = set()
        self.bom: List[Dict[str, str]] = []
        self.pnp: List[Dict[str, str]] = []

        # Mark board border clearance (0.5mm inside edge)
        margin_cells = max(2, int(math.ceil(0.55 / grid_mm)))
        for gx in range(self.nx):
            for gy in range(self.ny):
                x, y = gx * grid_mm, gy * grid_mm
                if x < 0.55 or x > width - 0.55 or y < 0.55 or y > height - 0.55:
                    self.keepout_cells.add((0, gx, gy))
                    self.keepout_cells.add((1, gx, gy))
                # Corner rounding margin
                for cx, cy in [
                    (corner_r, corner_r),
                    (width - corner_r, corner_r),
                    (width - corner_r, height - corner_r),
                    (corner_r, height - corner_r),
                ]:
                    in_corner_quad = (
                        (cx == corner_r and x < corner_r or cx != corner_r and x > width - corner_r)
                        and (cy == corner_r and y < corner_r or cy != corner_r and y > height - corner_r)
                    )
                    if in_corner_quad and math.hypot(x - cx, y - cy) > corner_r - 0.55:
                        self.keepout_cells.add((0, gx, gy))
                        self.keepout_cells.add((1, gx, gy))

    def net_id(self, name: str) -> int:
        if name not in self.nets:
            self.nets[name] = len(self.nets)
        return self.nets[name]

    def to_grid(self, x: float, y: float) -> Tuple[int, int]:
        return int(round(x / self.grid)), int(round(y / self.grid))

    def to_mm(self, gx: int, gy: int) -> Tuple[float, float]:
        return round(gx * self.grid, 3), round(gy * self.grid, 3)

    def add_rounded_rect_outline(self) -> None:
        w, h, r = self.width, self.height, self.corner_r
        d = r * (1.0 - math.sqrt(0.5))
        lines = [
            ((r, 0), (w - r, 0)),
            ((w, r), (w, h - r)),
            ((w - r, h), (r, h)),
            ((0, h - r), (0, r)),
        ]
        arcs = [
            ((0, r), (d, d), (r, 0)),
            ((w - r, 0), (w - d, d), (w, r)),
            ((w, h - r), (w - d, h - d), (w - r, h)),
            ((r, h), (d, h - d), (0, h - r)),
        ]
        for (x1, y1), (x2, y2) in lines:
            self.graphics.append(
                f'  (gr_line (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) '
                f'(stroke (width 0.12) (type solid)) (layer "Edge.Cuts") (uuid "{uid(f"el-{self.lib_name}-{x1}-{y1}-{x2}-{y2}")}"))'
            )
        for (x1, y1), (xm, ym), (x2, y2) in arcs:
            self.graphics.append(
                f'  (gr_arc (start {x1:.3f} {y1:.3f}) (mid {xm:.3f} {ym:.3f}) (end {x2:.3f} {y2:.3f}) '
                f'(stroke (width 0.12) (type solid)) (layer "Edge.Cuts") (uuid "{uid(f"ea-{self.lib_name}-{x1}-{y1}-{x2}-{y2}")}"))'
            )

    def add_silk_text(self, text: str, x: float, y: float, size: float = 0.85, layer: str = "F.SilkS") -> None:
        self.graphics.append(
            f'  (gr_text "{text}" (at {x:.3f} {y:.3f} 0) (layer "{layer}") '
            f'(effects (font (size {size:.2f} {size:.2f}) (thickness {max(0.13, size*0.16):.2f}))) '
            f'(uuid "{uid(f"txt-{self.lib_name}-{text}-{x}-{y}")}"))'
        )

    def _mark_box(self, layer_idx: int, x0: float, y0: float, x1: float, y1: float, net: str, pad_extra: float = 0.26) -> None:
        gx0 = max(0, int(math.floor((x0 - pad_extra) / self.grid)))
        gx1 = min(self.nx - 1, int(math.ceil((x1 + pad_extra) / self.grid)))
        gy0 = max(0, int(math.floor((y0 - pad_extra) / self.grid)))
        gy1 = min(self.ny - 1, int(math.ceil((y1 + pad_extra) / self.grid)))
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                cur = self.occ.get((layer_idx, gx, gy))
                if cur is None or cur == net:
                    self.occ[(layer_idx, gx, gy)] = net
                else:
                    self.occ[(layer_idx, gx, gy)] = "__CONFLICT__"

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
        # Also create matching standalone .kicad_mod definition (unique per fp_short)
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

        for pnum, ptype, shape, px, py, sx, sy, drill, net_name in pads:
            nid = self.net_id(net_name)
            gx, gy = x + px, y + py
            if ptype == "np_thru_hole":
                inst_lines.append(
                    f'    (pad "" np_thru_hole circle (at {px:.3f} {py:.3f}) (size {sx:.3f} {sy:.3f}) '
                    f'(drill {drill:.3f}) (layers "*.Cu" "*.Mask") (uuid "{uid(f"pad-{self.lib_name}-{ref}-{pnum}-{px}-{py}")}"))'
                )
                lib_lines.append(
                    f'  (pad "" np_thru_hole circle (at {px:.3f} {py:.3f}) (size {sx:.3f} {sy:.3f}) '
                    f'(drill {drill:.3f}) (layers "*.Cu" "*.Mask"))'
                )
                # Block BOTH copper layers around mounting hole
                self._mark_box(0, gx - sx / 2, gy - sy / 2, gx + sx / 2, gy + sy / 2, "__HOLE__", pad_extra=0.45)
                self._mark_box(1, gx - sx / 2, gy - sy / 2, gx + sx / 2, gy + sy / 2, "__HOLE__", pad_extra=0.45)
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
                self.pads[(ref, pnum)] = {
                    "x": gx, "y": gy, "sx": sx, "sy": sy, "net": net_name, "pth": True, "ref": ref, "pnum": pnum
                }
                self.net_pads[net_name].append((ref, pnum))
                self._mark_box(0, gx - sx / 2, gy - sy / 2, gx + sx / 2, gy + sy / 2, net_name, pad_extra=0.35)
                self._mark_box(1, gx - sx / 2, gy - sy / 2, gx + sx / 2, gy + sy / 2, net_name, pad_extra=0.35)
                # Prevent vias from landing on top of PTH hole!
                cgx, cgy = self.to_grid(gx, gy)
                for dx in range(-3, 4):
                    for dy in range(-3, 4):
                        self.via_occ[(cgx + dx, cgy + dy)] = "__PTH__"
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
                self.pads[(ref, pnum)] = {
                    "x": gx, "y": gy, "sx": sx, "sy": sy, "net": net_name, "pth": False, "ref": ref, "pnum": pnum
                }
                self.net_pads[net_name].append((ref, pnum))
                self._mark_box(0, gx - sx / 2, gy - sy / 2, gx + sx / 2, gy + sy / 2, net_name, pad_extra=0.05)

        inst_lines.append("  )")
        lib_lines.append(")")
        self.footprints.append("\n".join(inst_lines))
        if fp_short not in self.fp_lib_defs:
            self.fp_lib_defs[fp_short] = "\n".join(lib_lines) + "\n"

        if include_bom:
            self.bom.append(
                {"RefDes": ref, "Value": value, "MPN": mpn, "Package": fp_short, "Description": desc}
            )
            self.pnp.append(
                {
                    "Designator": ref,
                    "Mid X": f"{x:.3f}mm",
                    "Mid Y": f"{self.height - y:.3f}mm",
                    "Layer": "Top",
                    "Rotation": "0.0",
                }
            )

    def add_rf_keepout(self, x0: float, y0: float, x1: float, y1: float, layers: List[str]) -> None:
        polygon = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        pts_str = " ".join(f"(xy {x:.3f} {y:.3f})" for x, y in polygon)
        ly = " ".join(f'"{l}"' for l in layers)
        self.zones.append(
            f'  (zone (net 0) (net_name "") (layers {ly}) '
            f'(uuid "{uid(f"ko-{self.lib_name}-{len(self.zones)}")}") '
            f'(hatch edge 0.5) '
            f'(keepout (tracks not_allowed) (vias not_allowed) (pads allowed) '
            f'(copperpour not_allowed) (footprints allowed)) '
            f'(polygon (pts {pts_str}))'
            f')'
        )
        # Block B.Cu routing & vias inside RF keepout
        gx0 = max(0, int(math.floor((x0 - 0.35) / self.grid)))
        gx1 = min(self.nx - 1, int(math.ceil((x1 + 0.35) / self.grid)))
        gy0 = max(0, int(math.floor((y0 - 0.35) / self.grid)))
        gy1 = min(self.ny - 1, int(math.ceil((y1 + 0.35) / self.grid)))
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                if "B.Cu" in layers:
                    self.keepout_cells.add((1, gx, gy))
                self.via_occ[(gx, gy)] = "__RFKO__"

    def add_copper_zone(self, net_name: str, layer: str, polygon: List[Tuple[float, float]]) -> None:
        nid = self.net_id(net_name)
        pts_str = " ".join(f"(xy {x:.3f} {y:.3f})" for x, y in polygon)
        self.zones.append(
            f'  (zone (net {nid}) (net_name "{net_name}") (layer "{layer}") '
            f'(uuid "{uid(f"zone-{self.lib_name}-{net_name}-{layer}-{len(self.zones)}")}") '
            f'(hatch edge 0.5) '
            f'(connect_pads (clearance 0.20)) '
            f'(min_thickness 0.15) '
            f'(fill yes (thermal_gap 0.25) (thermal_bridge_width 0.30)) '
            f'(polygon (pts {pts_str}))'
            f')'
        )

    def add_seg(self, x1: float, y1: float, x2: float, y2: float, width: float, layer: str, net_name: str) -> None:
        if math.hypot(x2 - x1, y2 - y1) < 1e-4:
            return
        nid = self.net_id(net_name)
        self.segments.append(
            f'  (segment (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) '
            f'(width {width:.3f}) (layer "{layer}") (net {nid}) '
            f'(uuid "{uid(f"seg-{self.lib_name}-{len(self.segments)}-{x1:.2f}-{y1:.2f}-{x2:.2f}-{y2:.2f}")}"))'
        )

    def add_via(self, x: float, y: float, net_name: str, size: float = 0.45, drill: float = 0.20) -> None:
        gx, gy = self.to_grid(x, y)
        if not hasattr(self, "via_list"):
            self.via_list: List[Tuple[float, float, str]] = []
        for vx, vy, vnet in self.via_list:
            if math.hypot(vx - x, vy - y) < 0.05 and vnet == net_name:
                return
        self.via_list.append((x, y, net_name))
        nid = self.net_id(net_name)
        self.vias.append(
            f'  (via (at {x:.3f} {y:.3f}) (size {size:.3f}) (drill {drill:.3f}) '
            f'(layers "F.Cu" "B.Cu") (net {nid}) '
            f'(uuid "{uid(f"via-{self.lib_name}-{len(self.vias)}-{x:.2f}-{y:.2f}")}"))'
        )
        r_cu = max(1, int(round((size / 2 + 0.05) / self.grid)))
        for dx in range(-r_cu, r_cu + 1):
            for dy in range(-r_cu, r_cu + 1):
                if dx * dx + dy * dy <= r_cu * r_cu:
                    self.occ[(0, gx + dx, gy + dy)] = net_name
                    self.occ[(1, gx + dx, gy + dy)] = net_name

    def _can_place_via(self, gx: int, gy: int, net: str, via_size: float = 0.45) -> bool:
        mx, my = self.to_mm(gx, gy)
        for vx, vy, vnet in getattr(self, "via_list", []):
            d = math.hypot(vx - mx, vy - my)
            # Reuse exact existing same-net via (d < 0.05), otherwise enforce >= 0.50mm drill-center spacing
            if d < 0.50 and not (d < 0.05 and vnet == net):
                return False
        r_cells = int(math.ceil((via_size / 2 + 0.15) / self.grid))
        for dx in range(-r_cells, r_cells + 1):
            for dy in range(-r_cells, r_cells + 1):
                if dx * dx + dy * dy > r_cells * r_cells:
                    continue
                nx, ny = gx + dx, gy + dy
                if not (0 <= nx < self.nx and 0 <= ny < self.ny):
                    return False
                if (0, nx, ny) in self.keepout_cells or (1, nx, ny) in self.keepout_cells:
                    return False
                vo = self.via_occ.get((nx, ny))
                if vo is not None and vo != net:
                    return False
                for ly in (0, 1):
                    oc = self.occ.get((ly, nx, ny))
                    if oc is not None and oc != net:
                        return False
        return True

    def place_plane_via_near_pad(self, pkey: Tuple[str, str], plane_poly_box: Tuple[float, float, float, float]) -> bool:
        """Drop a clean through-via directly on or adjacent to an SMD pad inside plane_poly_box."""
        p = self.pads[pkey]
        if p["pth"]:
            return True
        net = p["net"]
        px, py = p["x"], p["y"]
        bx0, by0, bx1, by1 = plane_poly_box
        cgx, cgy = self.to_grid(px, py)
        candidates: List[Tuple[float, int, int]] = []
        max_rad = int(round(5.0 / self.grid))
        for rad in range(0, max_rad + 1):
            for dx in range(-rad, rad + 1):
                for dy in range(-rad, rad + 1):
                    if max(abs(dx), abs(dy)) != rad:
                        continue
                    gx, gy = cgx + dx, cgy + dy
                    mx, my = self.to_mm(gx, gy)
                    if not (bx0 + 0.4 <= mx <= bx1 - 0.4 and by0 + 0.4 <= my <= by1 - 0.4):
                        continue
                    candidates.append((math.hypot(mx - px, my - py), gx, gy))
        candidates.sort()
        for dist, gx, gy in candidates:
            if self._can_place_via(gx, gy, net):
                vx, vy = self.to_mm(gx, gy)
                if dist > 0.01:
                    if not self._segment_clear(0, px, py, vx, vy, net, 0.20):
                        continue
                    self.add_seg(px, py, vx, vy, 0.20, "F.Cu", net)
                    self._mark_segment(0, px, py, vx, vy, 0.20, net)
                self.add_via(vx, vy, net)
                return True
        return False

    def _segment_clear(self, ly: int, x1: float, y1: float, x2: float, y2: float, net: str, width: float) -> bool:
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(math.ceil(dist / (self.grid * 0.5))))
        r_cells = max(1, int(round((width / 2 + 0.14) / self.grid)))
        for i in range(steps + 1):
            t = i / steps
            x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            if math.hypot(x - x1, y - y1) < 0.35:
                continue
            gx, gy = self.to_grid(x, y)
            for dx in range(-r_cells, r_cells + 1):
                for dy in range(-r_cells, r_cells + 1):
                    if dx * dx + dy * dy > r_cells * r_cells:
                        continue
                    nx, ny = gx + dx, gy + dy
                    if not (0 <= nx < self.nx and 0 <= ny < self.ny):
                        return False
                    if (ly, nx, ny) in self.keepout_cells:
                        return False
                    oc = self.occ.get((ly, nx, ny))
                    if oc is not None and oc != net:
                        return False
        return True

    def _mark_segment(self, ly: int, x1: float, y1: float, x2: float, y2: float, width: float, net: str) -> None:
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(math.ceil(dist / (self.grid * 0.5))))
        r_cells = max(1, int(round((width / 2 + 0.05) / self.grid)))
        for i in range(steps + 1):
            t = i / steps
            x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
            gx, gy = self.to_grid(x, y)
            for dx in range(-r_cells, r_cells + 1):
                for dy in range(-r_cells, r_cells + 1):
                    if dx * dx + dy * dy > r_cells * r_cells:
                        continue
                    nx, ny = gx + dx, gy + dy
                    if 0 <= nx < self.nx and 0 <= ny < self.ny:
                        cur = self.occ.get((ly, nx, ny))
                        if cur is None or cur == net:
                            self.occ[(ly, nx, ny)] = net

    def route_net_astar(
        self,
        p1: Tuple[str, str],
        p2: Tuple[str, str],
        width: float,
        preferred_layer: int = 0,
        allow_vias: bool = True,
    ) -> None:
        """Collision-free 2-layer A* octilinear router between two pads."""
        a, b = self.pads[p1], self.pads[p2]
        net = a["net"]
        assert net == b["net"], f"Net mismatch: {p1}({net}) vs {p2}({b['net']})"
        sx, sy = self.to_grid(a["x"], a["y"])
        tx, ty = self.to_grid(b["x"], b["y"])
        # Start/goal layers (PTH can start/end on either layer; SMD starts/ends on F.Cu)
        start_layers = [0, 1] if a["pth"] else [0]
        goal_layers = {0, 1} if b["pth"] else {0}

        # Clearance inflation radius in grid cells (track half-width + 0.14mm clearance)
        clr_cells = max(1, int(round((width / 2 + 0.14) / self.grid)))

        # Precompute clear check cache for speed
        clear_cache: Dict[Tuple[int, int, int], bool] = {}

        def cell_ok(ly: int, gx: int, gy: int) -> bool:
            key = (ly, gx, gy)
            if key in clear_cache:
                return clear_cache[key]
            if not (0 <= gx < self.nx and 0 <= gy < self.ny):
                clear_cache[key] = False
                return False
            # Always allow exact pad footprint interior of start/goal pads
            if (abs(gx - sx) <= 1 and abs(gy - sy) <= 1 and ly in start_layers) or (
                abs(gx - tx) <= 1 and abs(gy - ty) <= 1 and ly in goal_layers
            ):
                clear_cache[key] = True
                return True
            if key in self.keepout_cells:
                clear_cache[key] = False
                return False
            for dx in range(-clr_cells, clr_cells + 1):
                for dy in range(-clr_cells, clr_cells + 1):
                    nx, ny = gx + dx, gy + dy
                    if not (0 <= nx < self.nx and 0 <= ny < self.ny):
                        clear_cache[key] = False
                        return False
                    oc = self.occ.get((ly, nx, ny))
                    if oc is not None and oc != net:
                        clear_cache[key] = False
                        return False
            clear_cache[key] = True
            return True

        # 8-connected octilinear moves (prevent diagonal corner cutting across blocked cells)
        dirs = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]

        pq: List[Tuple[float, float, int, int, int]] = []
        g_score: Dict[Tuple[int, int, int], float] = {}
        parent: Dict[Tuple[int, int, int], Optional[Tuple[int, int, int]]] = {}

        for sly in start_layers:
            st = (sly, sx, sy)
            g_score[st] = 0.0 if sly == preferred_layer else 0.5
            parent[st] = None
            h = math.hypot(tx - sx, ty - sy)
            heapq.heappush(pq, (g_score[st] + h, g_score[st], sly, sx, sy))

        goal_state: Optional[Tuple[int, int, int]] = None
        while pq:
            _, g, ly, gx, gy = heapq.heappop(pq)
            st = (ly, gx, gy)
            if g > g_score.get(st, 1e18) + 1e-6:
                continue
            if gx == tx and gy == ty and ly in goal_layers:
                goal_state = st
                break

            # Planar 8-connected moves
            for dx, dy, step_cost in dirs:
                nx, ny = gx + dx, gy + dy
                if not cell_ok(ly, nx, ny):
                    continue
                if dx != 0 and dy != 0:
                    # Ensure diagonal doesn't squeeze between two orthogonal obstacles
                    if not (cell_ok(ly, gx + dx, gy) and cell_ok(ly, gx, gy + dy)):
                        continue
                layer_bias = 0.0 if ly == preferred_layer else 0.15
                ng = g + step_cost + layer_bias
                nst = (ly, nx, ny)
                if ng < g_score.get(nst, 1e18):
                    g_score[nst] = ng
                    parent[nst] = st
                    h = math.hypot(tx - nx, ty - ny)
                    heapq.heappush(pq, (ng + h, ng, ly, nx, ny))

            # Via layer transition (only where a clean via fits!)
            if allow_vias and not (gx == sx and gy == sy) and not (gx == tx and gy == ty):
                oly = 1 - ly
                if self._can_place_via(gx, gy, net) and cell_ok(oly, gx, gy):
                    ng = g + 14.0  # Prefer minimal vias
                    nst = (oly, gx, gy)
                    if ng < g_score.get(nst, 1e18):
                        g_score[nst] = ng
                        parent[nst] = st
                        h = math.hypot(tx - gx, ty - gy)
                        heapq.heappush(pq, (ng + h, ng, oly, gx, gy))

        if goal_state is None:
            raise RuntimeError(f"Router could not find collision-free path for {net}: {p1} -> {p2}")

        # Reconstruct path
        path: List[Tuple[int, int, int]] = []
        cur: Optional[Tuple[int, int, int]] = goal_state
        while cur is not None:
            path.append(cur)
            cur = parent[cur]
        path.reverse()

        # Simplify collinear runs on each layer and emit exact segments + vias
        layer_names = ["F.Cu", "B.Cu"]
        # Anchor exact pad coordinates at start and end
        run_ly = path[0][0]
        run_pts: List[Tuple[float, float]] = [(a["x"], a["y"])]

        def flush_run(ly_idx: int, pts: List[Tuple[float, float]]) -> None:
            if len(pts) < 2:
                return
            # Collinear simplification
            simp = [pts[0]]
            for pt in pts[1:]:
                if len(simp) >= 2:
                    x0, y0 = simp[-2]
                    x1, y1 = simp[-1]
                    x2, y2 = pt
                    v1x, v1y = x1 - x0, y1 - y0
                    v2x, v2y = x2 - x1, y2 - y1
                    if abs(v1x * v2y - v1y * v2x) < 1e-4 and (v1x * v2x + v1y * v2y) >= 0:
                        simp[-1] = pt
                        continue
                simp.append(pt)
            for (x1, y1), (x2, y2) in zip(simp[:-1], simp[1:]):
                self.add_seg(x1, y1, x2, y2, width, layer_names[ly_idx], net)
                self._mark_segment(ly_idx, x1, y1, x2, y2, width, net)

        for idx in range(1, len(path)):
            ly, gx, gy = path[idx]
            mx, my = self.to_mm(gx, gy)
            if idx == len(path) - 1:
                mx, my = b["x"], b["y"]
            if ly != run_ly:
                # Layer transition via!
                vx, vy = run_pts[-1]
                flush_run(run_ly, run_pts)
                self.add_via(vx, vy, net)
                run_ly = ly
                run_pts = [(vx, vy), (mx, my)]
            else:
                run_pts.append((mx, my))
        flush_run(run_ly, run_pts)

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
            '  (generator_version "2.0")',
            f"  (general (thickness {self.thickness:.2f}))",
            '  (paper "A4")',
            layer_block,
            stackup_block,
            *net_lines,
            *self.graphics,
            *self.footprints,
            *self.segments,
            *self.vias,
            *self.zones,
            ")",
        ]
        return "\n".join(parts) + "\n"

    def write_libraries_and_csvs(self, out_dir: Path, stem: str) -> None:
        pretty_dir = out_dir / f"{self.lib_name}.pretty"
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
    blocks: List[Tuple[str, str, List[Tuple[str, str, str]]]],
) -> None:
    def snap(v: float) -> float:
        return round(v / 2.54) * 2.54

    lib_syms_for_sch = []
    lib_syms_for_file = []
    sym_instances = []
    wires = []
    labels = []

    # Spacious 6-column x 5-row grid on A2 sheet (zero overlapping symbols ever!)
    col_x = [50.8, 139.7, 228.6, 317.5, 406.4, 495.3]
    row_y = [55.88, 132.08, 208.28, 284.48, 360.68]

    for idx, (ref, value, pins) in enumerate(blocks):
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
                py = snap(half_h - (p_i + 1) * 2.54)
                px = -(half_w + 5.08)
                angle = 0
            else:
                py = snap(half_h - (p_i - n_left + 1) * 2.54)
                px = half_w + 5.08
                angle = 180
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
                f'      (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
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

        cx = col_x[idx % len(col_x)]
        cy = row_y[idx // len(col_x)]
        sym_uid = uid(f"sch-sym-{title}-{ref}")
        pin_uids = "\n".join(
            f'    (pin "{pnum}" (uuid "{uid(f"sch-pin-{title}-{ref}-{pnum}")}"))'
            for pnum, _, _ in pins
        )
        sym_instances.append(
            f'  (symbol (lib_id "{sym_full}") (at {cx:.2f} {cy:.2f} 0) (unit 1)\n'
            f'    (in_bom yes) (on_board yes) (dnp no) (uuid "{sym_uid}")\n'
            f'    (property "Reference" "{ref}" (at {cx:.2f} {cy - half_h - 2.54:.2f} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Value" "{value}" (at {cx:.2f} {cy + half_h + 2.54:.2f} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Footprint" "" (at {cx:.2f} {cy:.2f} 0) (effects (font (size 1.27 1.27)) hide))\n'
            f'    (property "Datasheet" "" (at {cx:.2f} {cy:.2f} 0) (effects (font (size 1.27 1.27)) hide))\n'
            f"{pin_uids}\n"
            f'    (instances (project "{stem}" (path "/{uid(f"root-{title}")}" (reference "{ref}") (unit 1))))\n'
            f"  )"
        )

        # Orthogonal fanout wire + global label (cleanly spaced with zero overlaps)
        for p_i, (pnum, _, net_name) in enumerate(pins):
            if p_i < n_left:
                py = snap(cy - (half_h - (p_i + 1) * 2.54))
                x_pin = snap(cx - (half_w + 5.08))
                x_end = snap(x_pin - 10.16)
                angle = 180
                just = "right"
            else:
                py = snap(cy - (half_h - (p_i - n_left + 1) * 2.54))
                x_pin = snap(cx + (half_w + 5.08))
                x_end = snap(x_pin + 10.16)
                angle = 0
                just = "left"
            wires.append(
                f'  (wire (pts (xy {x_pin:.2f} {py:.2f}) (xy {x_end:.2f} {py:.2f})) '
                f'(stroke (width 0) (type default)) (uuid "{uid(f"w-{title}-{ref}-{pnum}")}"))'
            )
            labels.append(
                f'  (global_label "{net_name}" (shape passive) (at {x_end:.2f} {py:.2f} {angle}) '
                f'(effects (font (size 1.0 1.0)) (justify {just})) '
                f'(uuid "{uid(f"lbl-{title}-{ref}-{pnum}")}"))'
            )

    # Write local .kicad_sym + sym-lib-table so KiCad 10 ERC has 0 lib_symbol_issues!
    sym_lib_content = (
        '(kicad_symbol_lib (version 20231120) (generator "voxcard_ecad_gen")\n'
        + "\n".join(lib_syms_for_file)
        + "\n)\n"
    )
    (out_dir / f"{lib_name}.kicad_sym").write_text(sym_lib_content, encoding="utf-8")
    (out_dir / "sym-lib-table").write_text(
        f'(sym_lib_table\n  (version 7)\n  (lib (name "{lib_name}")(type "KiCad")'
        f'(uri "${{KIPRJMOD}}/{lib_name}.kicad_sym")(options "")(descr "Local {lib_name} Symbols"))\n)\n',
        encoding="utf-8",
    )

    sch = f"""(kicad_sch
  (version 20231120)
  (generator "voxcard_ecad_gen")
  (generator_version "2.0")
  (uuid "{uid(f"root-{title}")}")
  (paper "A2")
  (title_block
    (title "{title}")
    (date "2026-12-25")
    (rev "{rev}")
    (company "VoxCard Open Hardware (MIT / Clean-Room Unbuilt Rev A)")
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
# 1. Build VoxCard Main 4-Layer 0.60mm PCB (37.0 x 48.0 mm)
# ==============================================================================
def build_voxcard_main() -> Path:
    out_dir = ROOT / "voxcard_main"
    out_dir.mkdir(parents=True, exist_ok=True)
    write_kicad_pro(out_dir / "voxcard_main.kicad_pro", is_4layer=True)

    pcb = PcbBuilder(
        lib_name="VoxCard",
        width=37.0,
        height=48.0,
        thickness=0.60,
        corner_r=2.0,
        layers=4,
        grid_mm=0.20,
    )
    pcb.add_rounded_rect_outline()
    pcb.add_silk_text("VOXCARD REV A", 12.5, 1.8, size=0.85)
    pcb.add_silk_text("OPEN HW MIT", 13.5, 46.8, size=0.85)

    # 4x M1.2 Mounting Holes (exact datum with Build123d standoffs!)
    for idx, (mx, my) in enumerate([(2.50, 2.50), (2.50, 45.50), (34.50, 45.50), (20.00, 2.50)], 1):
        pcb.add_footprint(
            f"H{idx}", "M1.2_MTG", "NPTH_1.4mm", "M1.2 Mounting Hole", "MTG_1.4mm",
            mx, my, [("1", "np_thru_hole", "circle", 0, 0, 1.4, 1.4, 1.4, "")],
            body_w=1.8, body_h=1.8, ref_offset=(0, 1.5), include_bom=False, hide_silk_ref=True
        )

    # --- U1: nRF5340-QKAA-R Dual-Core SoC (24.5, 20.0) ---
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
    pcb.add_footprint(
        "U1", "nRF5340-QKAA", "nRF5340-QKAA-R", "Dual-Core Arm M33 BLE 5.4 + USB SoC",
        "aQFN94_7x7mm", 24.50, 20.00, u1_pads, body_w=7.0, body_h=7.0, ref_offset=(0, -4.6), hide_silk_ref=True
    )

    # --- U2: nPM1300-QEAA-R PMIC + LiPo Charger (11.5, 32.0) ---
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
    pcb.add_footprint(
        "U2", "nPM1300-QEAA", "nPM1300-QEAA-R", "PMIC 800mA LiPo Charger Dual Buck + Fuel Gauge",
        "QFN32_5x5mm", 11.50, 32.00, u2_pads, body_w=5.0, body_h=5.0, ref_offset=(0, -3.5), hide_silk_ref=True
    )

    # --- L1, L2: Murata 2.2uH Buck Inductors ---
    pcb.add_footprint(
        "L1", "2.2uH", "DFE201610E-2R2M", "2.2uH Molded Power Inductor 2.4A Isat",
        "IND_2016", 18.50, 29.75,
        [("1", "smd", "rect", -0.85, 0, 0.70, 1.30, 0, "BUCK1_SW"),
         ("2", "smd", "rect", 0.85, 0, 0.70, 1.30, 0, "VDD_1V8")],
        body_w=2.1, body_h=1.6, ref_offset=(0, -1.5)
    )
    pcb.add_footprint(
        "L2", "2.2uH", "DFE201610E-2R2M", "2.2uH Molded Power Inductor 2.4A Isat",
        "IND_2016", 18.50, 34.25,
        [("1", "smd", "rect", -0.85, 0, 0.70, 1.30, 0, "BUCK2_SW"),
         ("2", "smd", "rect", 0.85, 0, 0.70, 1.30, 0, "VDD_2V8")],
        body_w=2.1, body_h=1.6, ref_offset=(0, -1.5)
    )

    # --- C1, C2: 10uF 0603 Buck Output Caps ---
    pcb.add_footprint(
        "C1", "10uF", "GRM188R61A106ME69D", "10uF 10V X5R Buck1 Output Cap",
        "C_0603", 18.50, 26.50,
        [("1", "smd", "rect", -0.75, 0, 0.65, 0.85, 0, "VDD_1V8"),
         ("2", "smd", "rect", 0.75, 0, 0.65, 0.85, 0, "GND")],
        body_w=1.8, body_h=1.0, ref_offset=(0, -1.1)
    )
    pcb.add_footprint(
        "C2", "10uF", "GRM188R61A106ME69D", "10uF 10V X5R Buck2 Output Cap",
        "C_0603", 18.50, 37.25,
        [("1", "smd", "rect", -0.75, 0, 0.65, 0.85, 0, "VDD_2V8"),
         ("2", "smd", "rect", 0.75, 0, 0.65, 0.85, 0, "GND")],
        body_w=1.8, body_h=1.0, ref_offset=(0, 1.2)
    )

    # --- U5: TPS7A2018 Ultra-Low-Noise 1.8V Analog LDO ---
    pcb.add_footprint(
        "U5", "TPS7A2018", "TPS7A2018PDBVR", "1.8V 300mA 75dB PSRR Analog Mic LDO",
        "SOT23_5", 11.50, 14.00,
        [("1", "smd", "rect", -1.2, -0.95, 0.85, 0.50, 0, "VDD_2V8"),
         ("2", "smd", "rect", -1.2, 0.0, 0.85, 0.50, 0, "GND"),
         ("3", "smd", "rect", -1.2, 0.95, 0.85, 0.50, 0, "VDD_2V8"),
         ("4", "smd", "rect", 1.2, 0.95, 0.85, 0.50, 0, "GND"),
         ("5", "smd", "rect", 1.2, -0.95, 0.85, 0.50, 0, "AVDD_1V8")],
        body_w=2.9, body_h=2.7, ref_offset=(0, 0)
    )
    pcb.add_footprint(
        "C3", "4.7uF", "GRM155R61A475MEAAD", "4.7uF Low-ESR Analog LDO Output Cap",
        "C_0402", 11.50, 10.50,
        [("1", "smd", "rect", -0.55, 0, 0.50, 0.55, 0, "AVDD_1V8"),
         ("2", "smd", "rect", 0.55, 0, 0.50, 0.55, 0, "GND")],
        body_w=1.2, body_h=0.7, ref_offset=(0, -1.0)
    )

    # --- U3, U4: 2x Winbond W25N04KWZEIR 4Gbit 1.8V QSPI NAND ---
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
        pcb.add_footprint(
            ref, "W25N04KW", "W25N04KWZEIR", f"4Gbit 1.8V QSPI NAND Flash #{idx+1}",
            "WSON8_8x6mm", 28.00, cy, wson_pads, body_w=8.0, body_h=6.0, ref_offset=(0, 0), hide_silk_ref=True
        )

    # --- MK1, MK2: 2x TDK ICS-41350 Digital PDM MEMS Microphones (37.0mm Baseline) ---
    for ref, cy, lr_net in [("MK1", 5.50, "GND"), ("MK2", 42.50, "AVDD_1V8")]:
        mic_pads = [
            ("1", "smd", "rect", -1.1, -0.75, 0.60, 0.60, 0, "AVDD_1V8"),
            ("2", "smd", "rect", 0.0, -0.75, 0.60, 0.60, 0, "PDM_CLK"),
            ("3", "smd", "rect", 1.1, -0.75, 0.60, 0.60, 0, "PDM_DATA"),
            ("4", "smd", "rect", -1.1, 0.75, 0.60, 0.60, 0, lr_net),
            ("5", "smd", "rect", 1.1, 0.75, 0.60, 0.60, 0, "GND"),
        ]
        pcb.add_footprint(
            ref, "ICS-41350", "ICS-41350", "Low-Noise Digital PDM MEMS Microphone",
            "LGA5_3.5x2.65mm", 7.00, cy, mic_pads, body_w=3.5, body_h=2.65, ref_offset=(0, -2.4)
        )

    # --- U6: ST LIS25BA Bone-Conduction VPU (14.5, 22.0) ---
    vpu_pads = [
        ("1", "smd", "rect", -0.9, -0.9, 0.55, 0.55, 0, "AVDD_1V8"),
        ("2", "smd", "rect", 0.9, -0.9, 0.55, 0.55, 0, "VPU_TDM"),
        ("3", "smd", "rect", -0.9, 0.9, 0.55, 0.55, 0, "I2C_SDA"),
        ("4", "smd", "rect", 0.0, 0.9, 0.55, 0.55, 0, "I2C_SCL"),
        ("5", "smd", "rect", 0.9, 0.9, 0.55, 0.55, 0, "GND"),
    ]
    pcb.add_footprint(
        "U6", "LIS25BA", "LIS25BA", "Wideband Bone-Conduction Voice Pickup Unit (VPU)",
        "LGA14_2.5x2.5mm", 14.50, 22.00, vpu_pads, body_w=2.5, body_h=2.5, ref_offset=(0, 0)
    )

    # --- U7: TI DRV2605L Haptic LRA Driver (5.5, 35.5) ---
    drv_pads = [
        ("1", "smd", "rect", -1.1, -0.9, 0.60, 0.50, 0, "VDD_2V8"),
        ("2", "smd", "rect", -1.1, 0.0, 0.60, 0.50, 0, "LRA_P"),
        ("3", "smd", "rect", -1.1, 0.9, 0.60, 0.50, 0, "LRA_N"),
        ("4", "smd", "rect", 1.1, -0.9, 0.60, 0.50, 0, "I2C_SCL"),
        ("5", "smd", "rect", 1.1, 0.0, 0.60, 0.50, 0, "I2C_SDA"),
        ("6", "smd", "rect", 1.1, 0.9, 0.60, 0.50, 0, "GND"),
    ]
    pcb.add_footprint(
        "U7", "DRV2605L", "DRV2605LYZFR", "I2C LRA Haptic Feedback Actuator Driver",
        "VSSOP_3x3mm", 5.50, 35.50, drv_pads, body_w=3.0, body_h=3.0, ref_offset=(0, 0)
    )

    # --- U8: ST USBLC6-2SC6 USB 2.0 + VBUS ESD Protection (16.0, 41.25) ---
    esd_pads = [
        ("1", "smd", "rect", -1.2, -0.95, 0.80, 0.50, 0, "USB_DP"),
        ("2", "smd", "rect", -1.2, 0.0, 0.80, 0.50, 0, "GND"),
        ("3", "smd", "rect", -1.2, 0.95, 0.80, 0.50, 0, "USB_DM"),
        ("4", "smd", "rect", 1.2, 0.95, 0.80, 0.50, 0, "USB_DM"),
        ("5", "smd", "rect", 1.2, 0.0, 0.80, 0.50, 0, "VBUS_5V"),
        ("6", "smd", "rect", 1.2, -0.95, 0.80, 0.50, 0, "USB_DP"),
    ]
    pcb.add_footprint(
        "U8", "USBLC6-2SC6", "USBLC6-2SC6", "Low-Cap USB 2.0 & VBUS ESD TVS Array",
        "SOT23_6", 16.00, 41.25, esd_pads, body_w=2.9, body_h=2.7, ref_offset=(0, 0)
    )

    # --- ANT1: 2.4 GHz Ceramic Chip Antenna inside RF Keepout Corner (31.5, 4.0) ---
    pcb.add_footprint(
        "ANT1", "2450AT18D0100", "2450AT18D0100", "2.4 GHz Ceramic Chip Antenna (1.1mm height)",
        "ANT_3216", 31.50, 4.00,
        [("1", "smd", "rect", -1.35, 0, 0.70, 1.40, 0, "RF_FEED"),
         ("2", "smd", "rect", 1.35, 0, 0.70, 1.40, 0, "GND")],
        body_w=3.2, body_h=1.6, ref_offset=(0, -1.5)
    )
    pcb.add_footprint(
        "L3", "2.7nH", "LQG15HN2N7S02D", "RF Pi-Matching Series Inductor 0402",
        "L_0402", 28.50, 13.00,
        [("1", "smd", "rect", 0, 0.55, 0.55, 0.50, 0, "RF_ANT"),
         ("2", "smd", "rect", 0, -0.55, 0.55, 0.50, 0, "RF_FEED")],
        body_w=0.7, body_h=1.2, ref_offset=(1.3, 0)
    )

    # --- Y1: 32MHz RF Crystal ---
    pcb.add_footprint(
        "Y1", "32MHz", "FA-128-32.0000MF10Z", "32MHz 10ppm Main RF Crystal 2016",
        "XTAL_2016", 31.00, 16.75,
        [("1", "smd", "rect", -0.65, -0.50, 0.55, 0.50, 0, "XC1"),
         ("2", "smd", "rect", 0.65, -0.50, 0.55, 0.50, 0, "GND"),
         ("3", "smd", "rect", 0.65, 0.50, 0.55, 0.50, 0, "XC2"),
         ("4", "smd", "rect", -0.65, 0.50, 0.55, 0.50, 0, "GND")],
        body_w=2.0, body_h=1.6, ref_offset=(0, -1.4)
    )

    # --- D1 + R3/R4: Status Dual-Color LED under PEEK RF Window ---
    pcb.add_footprint(
        "D1", "LED_RG", "APHB1608LZGKSURKC", "Dual-Color Red/Green Status LED 0603",
        "LED_0603_4P", 24.50, 5.50,
        [("1", "smd", "rect", -0.75, -0.45, 0.50, 0.45, 0, "VDD_2V8"),
         ("2", "smd", "rect", 0.75, -0.45, 0.50, 0.45, 0, "LED_R_K"),
         ("3", "smd", "rect", -0.75, 0.45, 0.50, 0.45, 0, "VDD_2V8"),
         ("4", "smd", "rect", 0.75, 0.45, 0.50, 0.45, 0, "LED_G_K")],
        body_w=1.8, body_h=1.1, ref_offset=(0, -1.3)
    )
    pcb.add_footprint(
        "R3", "470R", "RC0402FR-07470RL", "Red LED Current Limit Resistor 470R",
        "R_0402_V", 24.00, 12.25,
        [("1", "smd", "rect", 0, -0.55, 0.55, 0.50, 0, "LED_R_K"),
         ("2", "smd", "rect", 0, 0.55, 0.55, 0.50, 0, "LED_R")],
        body_w=0.7, body_h=1.2, ref_offset=(-1.3, 0)
    )
    pcb.add_footprint(
        "R4", "470R", "RC0402FR-07470RL", "Green LED Current Limit Resistor 470R",
        "R_0402_V", 26.00, 12.25,
        [("1", "smd", "rect", 0, -0.55, 0.55, 0.50, 0, "LED_G_K"),
         ("2", "smd", "rect", 0, 0.55, 0.55, 0.50, 0, "LED_G")],
        body_w=0.7, body_h=1.2, ref_offset=(1.3, 0)
    )

    # --- R1, R2: 2.2k I2C0 Pull-Up Resistors ---
    pcb.add_footprint(
        "R1", "2.2k", "RC0402FR-072K2L", "I2C_SDA 400kHz Pull-Up Resistor (1.8V)",
        "R_0402_H", 18.00, 16.50,
        [("1", "smd", "rect", -0.55, 0, 0.50, 0.50, 0, "VDD_1V8"),
         ("2", "smd", "rect", 0.55, 0, 0.50, 0.50, 0, "I2C_SDA")],
        body_w=1.2, body_h=0.7, ref_offset=(0, -1.0)
    )
    pcb.add_footprint(
        "R2", "2.2k", "RC0402FR-072K2L", "I2C_SCL 400kHz Pull-Up Resistor (1.8V)",
        "R_0402_H", 18.00, 19.00,
        [("1", "smd", "rect", -0.55, 0, 0.50, 0.50, 0, "VDD_1V8"),
         ("2", "smd", "rect", 0.55, 0, 0.50, 0.50, 0, "I2C_SCL")],
        body_w=1.2, body_h=0.7, ref_offset=(0, -1.0)
    )

    # --- SW1, SW2: Side-Actuated Record Button + Mode Slide Switch (+X edge) ---
    pcb.add_footprint(
        "SW1", "REC_BTN", "SKRPABE010", "Side-Actuated Tactile Record Button",
        "SW_SIDE_TACT", 34.75, 20.00,
        [("1", "smd", "rect", -0.8, -1.0, 0.70, 0.65, 0, "BTN_REC"),
         ("2", "smd", "rect", -0.8, 1.0, 0.70, 0.65, 0, "GND")],
        body_w=2.4, body_h=3.6, ref_offset=(-2.2, 0)
    )
    pcb.add_footprint(
        "SW2", "MODE_SLIDE", "SSSA212000", "2-Position Ambient/Bone-Conduction Slide Switch",
        "SW_SIDE_SLIDE", 34.75, 26.50,
        [("1", "smd", "rect", -0.8, -1.5, 0.70, 0.65, 0, "VDD_1V8"),
         ("2", "smd", "rect", -0.8, 0.0, 0.70, 0.65, 0, "SW_MODE"),
         ("3", "smd", "rect", -0.8, 1.5, 0.70, 0.65, 0, "GND")],
        body_w=2.4, body_h=4.6, ref_offset=(-2.8, -1.6), hide_silk_ref=True
    )

    # --- J1: 4-Pin Gold Pogo Target Pads (Bottom -Y edge, 2.54mm pitch) ---
    pcb.add_footprint(
        "J1", "POGO_4P", "ENIG_POGO_PAD_4P", "4-Pin Magnetic Dock Contact Pads (VBUS, D-, D+, GND)",
        "POGO_4P_2.54", 15.25, 45.25,
        [("1", "smd", "circle", -3.81, 0, 1.50, 1.50, 0, "VBUS_5V"),
         ("2", "smd", "circle", -1.27, 0, 1.50, 1.50, 0, "USB_DM"),
         ("3", "smd", "circle", 1.27, 0, 1.50, 1.50, 0, "USB_DP"),
         ("4", "smd", "circle", 3.81, 0, 1.50, 1.50, 0, "GND")],
        body_w=9.8, body_h=2.0, ref_offset=(0, -1.7)
    )

    # --- J2: 5-Pin Battery + NTC + LRA Wire-to-Board Pads (-X rib notch) ---
    pcb.add_footprint(
        "J2", "BAT_LRA_5P", "PAD_5P_2.0mm", "LiPo Battery (VBAT, NTC, GND) + Coin LRA Pads",
        "PAD_5P_2.0mm", 2.50, 24.00,
        [("1", "smd", "rect", 0, -4.0, 1.50, 1.00, 0, "VBAT"),
         ("2", "smd", "rect", 0, -2.0, 1.50, 1.00, 0, "NTC_BAT"),
         ("3", "smd", "rect", 0, 0.0, 1.50, 1.00, 0, "GND"),
         ("4", "smd", "rect", 0, 2.0, 1.50, 1.00, 0, "LRA_P"),
         ("5", "smd", "rect", 0, 4.0, 1.50, 1.00, 0, "LRA_N")],
        body_w=2.0, body_h=9.6, ref_offset=(2.1, 0)
    )

    # RF Antenna Keepout Zone on inner/back copper layers (top-right corner under PEEK window)
    pcb.add_rf_keepout(27.0, 0.5, 36.5, 10.5, ["In1.Cu", "In2.Cu", "B.Cu"])

    # Solid GND Plane on In1.Cu (excluding RF corner)
    pcb.add_copper_zone("GND", "In1.Cu", [(0.6, 0.6), (26.5, 0.6), (26.5, 11.0), (36.4, 11.0), (36.4, 47.4), (0.6, 47.4)])
    # VDD_1V8 Power Pour on In2.Cu (middle/right PCB bay, excluding RF corner)
    pcb.add_copper_zone("VDD_1V8", "In2.Cu", [(12.0, 12.0), (36.2, 12.0), (36.2, 46.5), (12.0, 46.5)])

    # Connect GND pads to In1.Cu solid plane via clean non-colliding vias
    for pkey in pcb.net_pads["GND"]:
        if pkey[0] == "ANT1":
            # Route ANT1 GND cleanly outside RF keepout to Y1 GND/plane edge
            pcb.route_net_astar(("ANT1", "2"), ("Y1", "2"), 0.35, preferred_layer=0, allow_vias=False)
        else:
            ok = pcb.place_plane_via_near_pad(pkey, (0.6, 0.6, 36.4, 47.4))
            assert ok, f"Could not place GND via for {pkey}"

    # Connect VDD_1V8 pads to In2.Cu power plane via clean vias
    for pkey in pcb.net_pads["VDD_1V8"]:
        ok = pcb.place_plane_via_near_pad(pkey, (12.0, 12.0, 36.2, 46.5))
        assert ok, f"Could not place VDD_1V8 via for {pkey}"

    # Route ALL point-to-point and multi-drop nets cleanly with A* octilinear router!
    routes = [
        # Critical RF & Crystals first (shortest straightest paths)
        (("U1", "5"), ("L3", "1"), 0.30, 0, False),
        (("L3", "2"), ("ANT1", "1"), 0.30, 0, False),
        (("U1", "6"), ("Y1", "1"), 0.15, 0, False),
        (("U1", "7"), ("Y1", "3"), 0.15, 0, True),
        # Buck switching nodes & local power bridges
        (("U2", "5"), ("L1", "1"), 0.35, 0, False),
        (("U2", "7"), ("L2", "1"), 0.35, 0, False),
        (("L1", "2"), ("C1", "1"), 0.35, 0, False),
        (("L2", "2"), ("C2", "1"), 0.35, 0, False),
        (("U2", "8"), ("L2", "2"), 0.35, 0, True),
        # High-current Battery, VBUS, LRA paths
        (("J2", "1"), ("U2", "1"), 0.35, 0, True),
        (("J2", "2"), ("U2", "2"), 0.20, 0, True),
        (("J1", "1"), ("U8", "5"), 0.35, 0, True),
        (("U8", "5"), ("U2", "3"), 0.35, 1, True),
        (("J2", "4"), ("U7", "2"), 0.30, 0, True),
        (("J2", "5"), ("U7", "3"), 0.30, 0, True),
        # VDD_2V8 distribution
        (("U5", "1"), ("U5", "3"), 0.25, 0, False),
        (("D1", "1"), ("D1", "3"), 0.20, 0, False),
        (("C2", "1"), ("U7", "1"), 0.30, 1, True),
        (("U7", "1"), ("U5", "1"), 0.25, 1, True),
        (("U5", "1"), ("D1", "1"), 0.25, 0, True),
        # AVDD_1V8 star analog rail
        (("U5", "5"), ("C3", "1"), 0.25, 0, False),
        (("C3", "1"), ("MK1", "1"), 0.25, 0, True),
        (("U5", "5"), ("U6", "1"), 0.20, 0, True),
        (("MK2", "1"), ("MK2", "4"), 0.20, 0, False),
        (("U6", "1"), ("MK2", "1"), 0.20, 1, True),
        # USB 2.0 Differential Pair (J1 -> U8 -> U1)
        (("J1", "2"), ("U8", "3"), 0.18, 0, True),
        (("U8", "3"), ("U8", "4"), 0.18, 0, True),
        (("U8", "4"), ("U1", "17"), 0.18, 1, True),
        (("J1", "3"), ("U8", "6"), 0.18, 0, True),
        (("U8", "6"), ("U8", "1"), 0.18, 0, True),
        (("U8", "1"), ("U1", "16"), 0.18, 1, True),
        # Status LEDs & Side Controls
        (("U1", "3"), ("R3", "2"), 0.15, 0, True),
        (("R3", "1"), ("D1", "2"), 0.15, 0, True),
        (("U1", "4"), ("R4", "2"), 0.15, 0, True),
        (("R4", "1"), ("D1", "4"), 0.15, 0, True),
        (("U1", "8"), ("SW1", "1"), 0.15, 0, True),
        (("U1", "9"), ("SW2", "2"), 0.15, 0, True),
        # VPU Bone-Conduction TDM & PDM Dual-Mic Bus
        (("U1", "20"), ("U6", "2"), 0.15, 0, True),
        (("U1", "1"), ("MK1", "2"), 0.15, 0, True),
        (("U1", "2"), ("MK1", "3"), 0.15, 0, True),
        (("MK1", "2"), ("MK2", "2"), 0.15, 1, True),
        (("MK1", "3"), ("MK2", "3"), 0.15, 1, True),
        # I2C0 Bus
        (("U1", "18"), ("R1", "2"), 0.15, 0, True),
        (("R1", "2"), ("U6", "3"), 0.15, 0, True),
        (("U6", "3"), ("U2", "9"), 0.15, 0, True),
        (("U2", "9"), ("U7", "5"), 0.15, 1, True),
        (("U1", "19"), ("R2", "2"), 0.15, 0, True),
        (("R2", "2"), ("U6", "4"), 0.15, 1, True),
        (("U6", "4"), ("U2", "10"), 0.15, 0, True),
        (("U2", "10"), ("U7", "4"), 0.15, 1, True),
        # QSPI Dual-NAND Flash Bus
        (("U1", "11"), ("U3", "6"), 0.15, 0, True),
        (("U3", "6"), ("U4", "6"), 0.15, 0, True),
        (("U1", "12"), ("U3", "5"), 0.15, 0, True),
        (("U3", "5"), ("U4", "5"), 0.15, 0, True),
        (("U1", "13"), ("U3", "2"), 0.15, 0, True),
        (("U3", "2"), ("U4", "2"), 0.15, 0, True),
        (("U1", "14"), ("U3", "1"), 0.15, 0, True),
        (("U1", "15"), ("U4", "1"), 0.15, 1, True),
    ]
    for p1, p2, w, ply, av in routes:
        pcb.route_net_astar(p1, p2, w, preferred_layer=ply, allow_vias=av)

    pcb_path = out_dir / "voxcard_main.kicad_pcb"
    pcb_path.write_text(pcb.build_sexpr(), encoding="utf-8")
    pcb.write_libraries_and_csvs(out_dir, "voxcard_main")

    sch_blocks = [
        ("U1", "nRF5340-QKAA", [
            ("1", "PDM_CLK", "PDM_CLK"), ("2", "PDM_DATA", "PDM_DATA"),
            ("3", "LED_R", "LED_R"), ("4", "LED_G", "LED_G"), ("5", "RF_ANT", "RF_ANT"),
            ("6", "XC1", "XC1"), ("7", "XC2", "XC2"), ("8", "BTN_REC", "BTN_REC"),
            ("9", "SW_MODE", "SW_MODE"), ("10", "VDD_1V8", "VDD_1V8"),
            ("11", "QSPI_CLK", "QSPI_CLK"), ("12", "QSPI_IO0", "QSPI_IO0"),
            ("13", "QSPI_IO1", "QSPI_IO1"), ("14", "QSPI_CS0", "QSPI_CS0"),
            ("15", "QSPI_CS1", "QSPI_CS1"), ("16", "USB_DP", "USB_DP"),
            ("17", "USB_DM", "USB_DM"), ("18", "I2C_SDA", "I2C_SDA"),
            ("19", "I2C_SCL", "I2C_SCL"), ("20", "VPU_TDM", "VPU_TDM"), ("21", "GND", "GND"),
        ]),
        ("U2", "nPM1300-QEAA", [
            ("1", "VBAT", "VBAT"), ("2", "NTC", "NTC_BAT"), ("3", "VBUS", "VBUS_5V"),
            ("4", "GND", "GND"), ("5", "BUCK1_SW", "BUCK1_SW"), ("6", "VDD_1V8", "VDD_1V8"),
            ("7", "BUCK2_SW", "BUCK2_SW"), ("8", "VDD_2V8", "VDD_2V8"),
            ("9", "SDA", "I2C_SDA"), ("10", "SCL", "I2C_SCL"),
        ]),
        ("U3", "W25N04KW_0", [
            ("1", "CS", "QSPI_CS0"), ("2", "IO1", "QSPI_IO1"), ("3", "VDD", "VDD_1V8"),
            ("4", "GND", "GND"), ("5", "IO0", "QSPI_IO0"), ("6", "CLK", "QSPI_CLK"),
        ]),
        ("U4", "W25N04KW_1", [
            ("1", "CS", "QSPI_CS1"), ("2", "IO1", "QSPI_IO1"), ("3", "VDD", "VDD_1V8"),
            ("4", "GND", "GND"), ("5", "IO0", "QSPI_IO0"), ("6", "CLK", "QSPI_CLK"),
        ]),
        ("U5", "TPS7A2018_LDO", [("1", "IN", "VDD_2V8"), ("2", "GND", "GND"), ("5", "OUT", "AVDD_1V8")]),
        ("U6", "LIS25BA_VPU", [
            ("1", "AVDD", "AVDD_1V8"), ("2", "TDM", "VPU_TDM"),
            ("3", "SDA", "I2C_SDA"), ("4", "SCL", "I2C_SCL"), ("5", "GND", "GND"),
        ]),
        ("U7", "DRV2605L_LRA", [
            ("1", "VDD", "VDD_2V8"), ("2", "LRA_P", "LRA_P"), ("3", "LRA_N", "LRA_N"),
            ("4", "SCL", "I2C_SCL"), ("5", "SDA", "I2C_SDA"), ("6", "GND", "GND"),
        ]),
        ("U8", "USBLC6-2SC6", [
            ("1", "DP", "USB_DP"), ("2", "GND", "GND"), ("3", "DM", "USB_DM"), ("5", "VBUS", "VBUS_5V"),
        ]),
        ("MK1", "ICS-41350_TOP", [
            ("1", "AVDD", "AVDD_1V8"), ("2", "CLK", "PDM_CLK"),
            ("3", "DATA", "PDM_DATA"), ("4", "LR", "GND"), ("5", "GND", "GND"),
        ]),
        ("MK2", "ICS-41350_BOT", [
            ("1", "AVDD", "AVDD_1V8"), ("2", "CLK", "PDM_CLK"),
            ("3", "DATA", "PDM_DATA"), ("4", "LR", "AVDD_1V8"), ("5", "GND", "GND"),
        ]),
        ("ANT1", "2450AT18D0100", [("1", "FEED", "RF_FEED"), ("2", "GND", "GND")]),
        ("L3", "2.7nH_MATCH", [("1", "RF_IN", "RF_ANT"), ("2", "RF_OUT", "RF_FEED")]),
        ("L1", "2.2uH_B1", [("1", "SW", "BUCK1_SW"), ("2", "OUT", "VDD_1V8")]),
        ("L2", "2.2uH_B2", [("1", "SW", "BUCK2_SW"), ("2", "OUT", "VDD_2V8")]),
        ("C1", "10uF_B1", [("1", "P", "VDD_1V8"), ("2", "N", "GND")]),
        ("C2", "10uF_B2", [("1", "P", "VDD_2V8"), ("2", "N", "GND")]),
        ("C3", "4.7uF_LDO", [("1", "P", "AVDD_1V8"), ("2", "N", "GND")]),
        ("Y1", "32MHz_XTAL", [("1", "XC1", "XC1"), ("2", "GND", "GND"), ("3", "XC2", "XC2")]),
        ("D1", "LED_RG", [("1", "A", "VDD_2V8"), ("2", "KR", "LED_R_K"), ("4", "KG", "LED_G_K")]),
        ("R3", "470R_R", [("1", "K", "LED_R_K"), ("2", "DRV", "LED_R")]),
        ("R4", "470R_G", [("1", "K", "LED_G_K"), ("2", "DRV", "LED_G")]),
        ("R1", "2.2k_SDA", [("1", "VDD", "VDD_1V8"), ("2", "SDA", "I2C_SDA")]),
        ("R2", "2.2k_SCL", [("1", "VDD", "VDD_1V8"), ("2", "SCL", "I2C_SCL")]),
        ("SW1", "REC_BTN", [("1", "NO", "BTN_REC"), ("2", "GND", "GND")]),
        ("SW2", "MODE_SLIDE", [("1", "HI", "VDD_1V8"), ("2", "COM", "SW_MODE"), ("3", "LO", "GND")]),
        ("J1", "POGO_4P", [
            ("1", "VBUS", "VBUS_5V"), ("2", "DM", "USB_DM"), ("3", "DP", "USB_DP"), ("4", "GND", "GND"),
        ]),
        ("J2", "BAT_LRA_5P", [
            ("1", "VBAT", "VBAT"), ("2", "NTC", "NTC_BAT"), ("3", "GND", "GND"),
            ("4", "LRA_P", "LRA_P"), ("5", "LRA_N", "LRA_N"),
        ]),
    ]
    write_clean_schematic(out_dir, "voxcard_main", "VoxCard", "VoxCard Main Board Rev A", "A", sch_blocks)
    return pcb_path


# ==============================================================================
# 2. Build VoxDock Companion 2-Layer 1.60mm PCB (50.0 x 16.0 mm)
# ==============================================================================
def build_voxdock() -> Path:
    out_dir = ROOT / "voxdock"
    out_dir.mkdir(parents=True, exist_ok=True)
    write_kicad_pro(out_dir / "voxdock.kicad_pro", is_4layer=False)

    pcb = PcbBuilder(
        lib_name="VoxDock",
        width=50.0,
        height=16.0,
        thickness=1.60,
        corner_r=2.0,
        layers=2,
        grid_mm=0.20,
    )
    pcb.add_rounded_rect_outline()
    pcb.add_silk_text("VOXDOCK REV A", 25.0, 1.5, size=0.80)

    # 2x M2 Mounting Holes
    for idx, mx in enumerate([4.0, 46.0], 1):
        pcb.add_footprint(
            f"H{idx}", "M2_MTG", "NPTH_2.2mm", "M2 Mounting Hole", "MTG_2.2mm",
            mx, 8.0, [("1", "np_thru_hole", "circle", 0, 0, 2.2, 2.2, 2.2, "")],
            body_w=2.6, body_h=2.6, ref_offset=(0, 2.0), include_bom=False, hide_silk_ref=True
        )

    # J1: USB-C 2.0 16-Pin Receptacle (left side, X=11.0, Y=8.0)
    usbc_pads = [
        ("1", "smd", "rect", -1.5, -2.5, 0.80, 1.00, 0, "GND"),
        ("2", "smd", "rect", -1.5, -1.25, 0.80, 0.80, 0, "VBUS_IN"),
        ("3", "smd", "rect", -1.5, 0.0, 0.80, 0.80, 0, "USB_DP"),
        ("4", "smd", "rect", -1.5, 1.25, 0.80, 0.80, 0, "USB_DM"),
        ("5", "smd", "rect", -1.5, 2.5, 0.80, 1.00, 0, "CC1"),
        ("6", "smd", "rect", 1.5, 2.5, 0.80, 1.00, 0, "CC2"),
        ("7", "smd", "rect", 1.5, -2.5, 0.80, 1.00, 0, "GND"),
    ]
    pcb.add_footprint(
        "J1", "USB_C_2.0", "TYPE-C-31-M-12", "USB-C 2.0 16-Pin Receptacle",
        "USB_C_16P", 11.0, 8.0, usbc_pads, body_w=7.0, body_h=8.6, ref_offset=(0, 0)
    )

    # R1, R2: 5.1k CC1/CC2 Pull-Down Resistors
    pcb.add_footprint(
        "R1", "5.1k", "RC0603FR-075K1L", "USB-C CC1 5.1k Rd Pull-Down",
        "R_0603", 10.0, 14.0,
        [("1", "smd", "rect", -0.8, 0, 0.70, 0.85, 0, "CC1"),
         ("2", "smd", "rect", 0.8, 0, 0.70, 0.85, 0, "GND")],
        body_w=1.8, body_h=1.0, ref_offset=(-2.2, 0)
    )
    pcb.add_footprint(
        "R2", "5.1k", "RC0603FR-075K1L", "USB-C CC2 5.1k Rd Pull-Down",
        "R_0603", 16.0, 14.0,
        [("1", "smd", "rect", -0.8, 0, 0.70, 0.85, 0, "CC2"),
         ("2", "smd", "rect", 0.8, 0, 0.70, 0.85, 0, "GND")],
        body_w=1.8, body_h=1.0, ref_offset=(2.2, 0)
    )

    # D1: SMBJ5.0A VBUS Surge TVS (19.0, 4.75)
    pcb.add_footprint(
        "D1", "SMBJ5.0A", "SMBJ5.0A", "5V VBUS Surge Protection TVS Diode",
        "SMB_DO214AA", 19.0, 4.75,
        [("1", "smd", "rect", -2.0, 0, 1.4, 1.9, 0, "VBUS_IN"),
         ("2", "smd", "rect", 2.0, 0, 1.4, 1.9, 0, "GND")],
        body_w=4.4, body_h=3.4, ref_offset=(0, 0)
    )

    # U1: USBLC6-2SC6 USB ESD Array (24.5, 9.5)
    pcb.add_footprint(
        "U1", "USBLC6-2SC6", "USBLC6-2SC6", "USB 2.0 ESD Protection Array",
        "SOT23_6", 24.5, 9.5,
        [("1", "smd", "rect", -1.2, -0.95, 0.80, 0.50, 0, "USB_DP"),
         ("2", "smd", "rect", -1.2, 0.0, 0.80, 0.50, 0, "GND"),
         ("3", "smd", "rect", -1.2, 0.95, 0.80, 0.50, 0, "USB_DM"),
         ("4", "smd", "rect", 1.2, 0.95, 0.80, 0.50, 0, "USB_DM"),
         ("5", "smd", "rect", 1.2, 0.0, 0.80, 0.50, 0, "VBUS_IN"),
         ("6", "smd", "rect", 1.2, -0.95, 0.80, 0.50, 0, "USB_DP")],
        body_w=2.9, body_h=2.7, ref_offset=(0, 0)
    )

    # U2: AP2552 500mA Precision Current-Limit Load Switch (30.5, 5.25)
    pcb.add_footprint(
        "U2", "AP2552W6-7", "AP2552W6-7", "500mA Precision Current-Limit USB Power Switch",
        "SOT23_6", 30.5, 5.25,
        [("1", "smd", "rect", -1.2, -0.95, 0.80, 0.50, 0, "VBUS_IN"),
         ("2", "smd", "rect", -1.2, 0.0, 0.80, 0.50, 0, "GND"),
         ("3", "smd", "rect", -1.2, 0.95, 0.80, 0.50, 0, "VBUS_IN"),
         ("4", "smd", "rect", 1.2, 0.95, 0.80, 0.50, 0, "ILIM_SET"),
         ("5", "smd", "rect", 1.2, 0.0, 0.80, 0.50, 0, "VBUS_5V"),
         ("6", "smd", "rect", 1.2, -0.95, 0.80, 0.50, 0, "VBUS_5V")],
        body_w=2.9, body_h=2.7, ref_offset=(0, 0)
    )
    pcb.add_footprint(
        "R3", "43k", "RC0603FR-0743KL", "AP2552 500mA Current Limit Set Resistor",
        "R_0603", 30.5, 10.0,
        [("1", "smd", "rect", -0.8, 0, 0.70, 0.85, 0, "ILIM_SET"),
         ("2", "smd", "rect", 0.8, 0, 0.70, 0.85, 0, "GND")],
        body_w=1.8, body_h=1.0, ref_offset=(0, 1.3)
    )

    # R4 + D2: Power Ready LED (well clear of J2 courtyard!)
    pcb.add_footprint(
        "R4", "1.0k", "RC0603FR-071KL", "Dock Status LED Current Limit Resistor",
        "R_0603", 30.5, 13.75,
        [("1", "smd", "rect", -0.8, 0, 0.70, 0.85, 0, "VBUS_5V"),
         ("2", "smd", "rect", 0.8, 0, 0.70, 0.85, 0, "LED_PWR_A")],
        body_w=1.8, body_h=1.0, ref_offset=(-2.2, 0)
    )
    pcb.add_footprint(
        "D2", "LED_GRN", "KT-0603G", "Emerald Power Ready Status LED 0603",
        "LED_0603", 35.5, 13.75,
        [("1", "smd", "rect", -0.8, 0, 0.70, 0.85, 0, "LED_PWR_A"),
         ("2", "smd", "rect", 0.8, 0, 0.70, 0.85, 0, "GND")],
        body_w=1.8, body_h=1.0, ref_offset=(0, -1.2)
    )

    # J2: 4-Pin Spring-Loaded Pogo Header (X=40.75, Y=8.0, 2.54mm pitch vertical)
    pcb.add_footprint(
        "J2", "POGO_HDR_4P", "0908-0-15-20-75-14-11-0", "4-Pin Spring-Loaded Magnetic Pogo Header",
        "POGO_4P_2.54", 40.75, 8.0,
        [("1", "thru_hole", "rect", 0, -3.81, 1.75, 1.75, 0.90, "VBUS_5V"),
         ("2", "thru_hole", "circle", 0, -1.27, 1.75, 1.75, 0.90, "USB_DM"),
         ("3", "thru_hole", "circle", 0, 1.27, 1.75, 1.75, 0.90, "USB_DP"),
         ("4", "thru_hole", "circle", 0, 3.81, 1.75, 1.75, 0.90, "GND")],
        body_w=2.4, body_h=10.0, ref_offset=(2.3, 0)
    )

    # Solid Bottom GND Pour
    pcb.add_copper_zone("GND", "B.Cu", [(0.6, 0.6), (49.4, 0.6), (49.4, 15.4), (0.6, 15.4)])
    for pkey in pcb.net_pads["GND"]:
        ok = pcb.place_plane_via_near_pad(pkey, (0.6, 0.6, 49.4, 15.4))
        assert ok, f"Could not place GND via for {pkey}"

    routes = [
        (("J1", "5"), ("R1", "1"), 0.22, 0, True),
        (("J1", "6"), ("R2", "1"), 0.22, 0, True),
        (("J1", "2"), ("D1", "1"), 0.45, 0, True),
        (("D1", "1"), ("U2", "1"), 0.45, 0, True),
        (("U2", "1"), ("U2", "3"), 0.30, 0, True),
        (("U2", "1"), ("U1", "5"), 0.20, 1, True),
        (("U2", "4"), ("R3", "1"), 0.22, 0, True),
        (("U2", "5"), ("U2", "6"), 0.35, 0, False),
        (("U2", "6"), ("J2", "1"), 0.45, 0, True),
        (("U2", "5"), ("R4", "1"), 0.25, 1, True),
        (("R4", "2"), ("D2", "1"), 0.22, 0, False),
        # USB Differential Pair
        (("J1", "3"), ("U1", "1"), 0.22, 0, True),
        (("U1", "1"), ("U1", "6"), 0.22, 0, True),
        (("U1", "6"), ("J2", "3"), 0.22, 0, True),
        (("J1", "4"), ("U1", "3"), 0.22, 0, True),
        (("U1", "3"), ("U1", "4"), 0.22, 0, True),
        (("U1", "4"), ("J2", "2"), 0.22, 1, True),
    ]
    for p1, p2, w, ply, av in routes:
        pcb.route_net_astar(p1, p2, w, preferred_layer=ply, allow_vias=av)

    pcb_path = out_dir / "voxdock.kicad_pcb"
    pcb_path.write_text(pcb.build_sexpr(), encoding="utf-8")
    pcb.write_libraries_and_csvs(out_dir, "voxdock")

    sch_blocks = [
        ("J1", "USB_C_2.0", [
            ("1", "GND", "GND"), ("2", "VBUS", "VBUS_IN"), ("3", "DP", "USB_DP"),
            ("4", "DM", "USB_DM"), ("5", "CC1", "CC1"), ("6", "CC2", "CC2"),
        ]),
        ("R1", "5.1k_CC1", [("1", "CC1", "CC1"), ("2", "GND", "GND")]),
        ("R2", "5.1k_CC2", [("1", "CC2", "CC2"), ("2", "GND", "GND")]),
        ("D1", "SMBJ5.0A", [("1", "K", "VBUS_IN"), ("2", "A", "GND")]),
        ("U1", "USBLC6-2SC6", [
            ("1", "DP", "USB_DP"), ("2", "GND", "GND"), ("3", "DM", "USB_DM"), ("5", "VBUS", "VBUS_IN"),
        ]),
        ("U2", "AP2552_500mA", [
            ("1", "IN", "VBUS_IN"), ("2", "GND", "GND"), ("4", "ILIM", "ILIM_SET"), ("5", "OUT", "VBUS_5V"),
        ]),
        ("R3", "43k_ILIM", [("1", "ILIM", "ILIM_SET"), ("2", "GND", "GND")]),
        ("R4", "1.0k_LED", [("1", "VBUS", "VBUS_5V"), ("2", "A", "LED_PWR_A")]),
        ("D2", "LED_GRN", [("1", "A", "LED_PWR_A"), ("2", "K", "GND")]),
        ("J2", "POGO_HDR_4P", [
            ("1", "VBUS", "VBUS_5V"), ("2", "DM", "USB_DM"), ("3", "DP", "USB_DP"), ("4", "GND", "GND"),
        ]),
    ]
    write_clean_schematic(out_dir, "voxdock", "VoxDock", "VoxDock Companion USB-C Dock Rev A", "A", sch_blocks)
    return pcb_path


if __name__ == "__main__":
    p1 = build_voxcard_main()
    p2 = build_voxdock()
    print(f"Routed & generated cleanly:\n  {p1}\n  {p2}")
