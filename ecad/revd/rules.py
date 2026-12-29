"""Design rules for both boards, written to KiCad's project file before any check runs.

Nothing is downgraded: every KiCad check keeps its default severity, and the ones KiCad ships switched off are switched on.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

LAYOUT_CHECKS_OFF_BY_DEFAULT = ("missing_courtyard", "track_not_centered_on_via", "tuning_profile_track_geometries", "footprint_filters_mismatch", "footprint_type_mismatch")
SCHEMATIC_CHECKS_OFF_BY_DEFAULT = ("single_global_label", "four_way_junction", "simulation_model_issue", "footprint_filter")

# The card's layers: JLCPCB's own six-layer stack for 0.8 mm boards, the one its calculator marks as "Standard".
# From top to bottom: kind, thickness in mm, dielectric constant. Both read on 29 December 2026: the thicknesses in https://jlcpcb.com/pcb-impedance-calculator,
# the constants (material Nan Ya NP-155F) in https://jlcpcb.com/help/article/user-guide-to-the-jlcpcb-impedance-calculator
STACK = "JLC06081H-2116"
INSULATION = (("prepreg", 0.1164, 4.16), ("core", 0.13, 4.17), ("prepreg", 0.2028, 4.4), ("core", 0.13, 4.17), ("prepreg", 0.1164, 4.16))
COPPER_OUTSIDE, COPPER_INSIDE = 0.035, 0.0152
BOARD_T = 0.83                                               # finished thickness in mm. A delivered board may be 0.10 mm thinner or thicker
RF_W, RF_GAP = 0.18, 0.25                                    # 50 ohm on this stack with ground RF_GAP either side (sim/rf/line_impedance.py)
# Extra room around the 50 ohm line so the ground fill beside it does not pull the impedance down.
NET_CLASSES: Dict[str, Dict[str, tuple]] = {
    "main": {"RF line": ({"clearance": RF_GAP, "track_width": RF_W}, ["RF_50R"]), "Antenna feed": ({"clearance": 0.17, "track_width": RF_W}, ["ANT_FEED"])},
    "dock": {}}


def write_project(path: Path, which: str) -> None:
    if which == "main":
        rules = {"min_clearance": 0.09, "min_connection": 0.09, "min_copper_edge_clearance": 0.25, "min_hole_clearance": 0.15, "min_hole_to_hole": 0.2, "min_microvia_diameter": 0.2, "min_microvia_drill": 0.1,
                 "min_resolved_spokes": 1, "min_silk_clearance": 0.0, "min_text_height": 0.5, "min_text_thickness": 0.08, "min_through_hole_diameter": 0.15, "min_track_width": 0.09,
                 "min_via_annular_width": 0.075, "min_via_diameter": 0.3, "solder_mask_to_copper_clearance": 0.0, "use_height_for_length_calcs": True}
        base = {"clearance": 0.095, "track_width": 0.1, "via_diameter": 0.3, "via_drill": 0.15}
    else:
        rules = {"min_clearance": 0.127, "min_connection": 0.127, "min_copper_edge_clearance": 0.3, "min_hole_clearance": 0.2, "min_hole_to_hole": 0.25, "min_microvia_diameter": 0.2, "min_microvia_drill": 0.1,
                 "min_resolved_spokes": 1, "min_silk_clearance": 0.0, "min_text_height": 0.6, "min_text_thickness": 0.1, "min_through_hole_diameter": 0.3, "min_track_width": 0.15,
                 "min_via_annular_width": 0.13, "min_via_diameter": 0.6, "solder_mask_to_copper_clearance": 0.0, "use_height_for_length_calcs": True}
        base = {"clearance": 0.15, "track_width": 0.2, "via_diameter": 0.6, "via_drill": 0.3}
    classes = [{"name": "Default", **base, "priority": 2147483647}]
    patterns = []
    for i, (name, (over, nets)) in enumerate(NET_CLASSES[which].items()):
        classes.append({"name": name, **base, **over, "priority": i})
        patterns += [{"netclass": name, "pattern": n} for n in nets]
    pro = {"board": {"design_settings": {"defaults": {"solder_mask_clearance": 0.0}, "rules": rules, "rule_severities": {k: "warning" for k in LAYOUT_CHECKS_OFF_BY_DEFAULT}}},
           "erc": {"meta": {"version": 0}, "rule_severities": {k: "warning" for k in SCHEMATIC_CHECKS_OFF_BY_DEFAULT}},
           "meta": {"filename": path.name, "version": 3}, "net_settings": {"classes": classes, "meta": {"version": 4}, "netclass_patterns": patterns}, "schematic": {"meta": {"version": 1}}}
    path.write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")
