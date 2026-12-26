"""Collects land patterns for both boards: stock KiCad ones where they match the maker's drawing,
drawn-here ones where they do not."""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Dict, List

from .sexp import dump, kid, parse
from .symbols import KICAD_SHARE

STOCK_MAIN: Dict[str, str] = {
    "Nordic_AQFN-94-1EP_7x7mm_P0.4mm": "Package_DFN_QFN", "QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm": "Package_DFN_QFN",
    "WSON-8-1EP_8x6mm_P1.27mm_EP3.4x4.3mm": "Package_SON", "Texas_X2SON-4_1x1mm_P0.65mm": "Package_SON",
    "LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y": "Package_LGA", "MSOP-10_3x3mm_P0.5mm": "Package_SO", "SOT-666": "Package_TO_SOT_SMD",
    "Crystal_SMD_2016-4Pin_2.0x1.6mm": "Crystal", "Crystal_SMD_2012-2Pin_2.0x1.2mm": "Crystal", "L_Murata_DFE201610P": "Inductor_SMD",
    "L_0603_1608Metric": "Inductor_SMD", "L_0402_1005Metric": "Inductor_SMD", "C_0603_1608Metric": "Capacitor_SMD",
    "C_0402_1005Metric": "Capacitor_SMD", "C_0201_0603Metric": "Capacitor_SMD", "R_0402_1005Metric": "Resistor_SMD",
    "D_SOD-882": "Diode_SMD", "LED_Kingbright_APHBM2012_2x1.25mm": "LED_SMD", "SW_SPST_EVQP7A": "Button_Switch_SMD",
    "SW_SPDT_Shouhan_MSK12C02": "Button_Switch_SMD", "Tag-Connect_TC2030-IDC-NL_2x03_P1.27mm_Vertical": "Connector",
    "Fiducial_1mm_Mask2mm": "Fiducial", "TestPoint_Pad_D1.0mm": "TestPoint",
}
STOCK_DOCK: Dict[str, str] = {
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": "Connector_USB", "SOT-23-6": "Package_TO_SOT_SMD", "D_SMB": "Diode_SMD",
    "C_0603_1608Metric": "Capacitor_SMD", "R_0603_1608Metric": "Resistor_SMD", "LED_0603_1608Metric": "LED_SMD",
    "Fiducial_1mm_Mask2mm": "Fiducial", "TestPoint_Pad_D1.5mm": "TestPoint",
}


def _pad(num: str, kind: str, shape: str, x: float, y: float, w: float, h: float, layers: str, drill: float = 0.0, extra: str = "") -> str:
    d = f" (drill {drill:g})" if drill else ""
    return f'  (pad "{num}" {kind} {shape} (at {x:g} {y:g}) (size {w:g} {h:g}){d} (layers {layers}){extra})'


def _rect(layer: str, x0: float, y0: float, x1: float, y1: float, w: float) -> str:
    return f'  (fp_rect (start {x0:g} {y0:g}) (end {x1:g} {y1:g}) (stroke (width {w:g}) (type solid)) (fill none) (layer "{layer}"))'


def _circle(layer: str, r: float, w: float) -> str:
    return f'  (fp_circle (center 0 0) (end {r:g} 0) (stroke (width {w:g}) (type solid)) (fill none) (layer "{layer}"))'


def _disc(layer: str, r: float) -> str:
    return f'  (fp_circle (center 0 0) (end {r:g} 0) (stroke (width 0) (type solid)) (fill yes) (layer "{layer}"))'


def _line(layer: str, x0: float, y0: float, x1: float, y1: float, w: float) -> str:
    return f'  (fp_line (start {x0:g} {y0:g}) (end {x1:g} {y1:g}) (stroke (width {w:g}) (type solid)) (layer "{layer}"))'


def _fp(name: str, descr: str, body: List[str], attr: str = "smd", layer: str = "F.Cu", extra: str = "", model: str = "", ref_y: float = -2.5) -> str:
    side = layer[0]
    mdl = f'\n  (model "{model}" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0)))' if model else ""
    fnt = "(effects (font (size 0.8 0.8) (thickness 0.12))" + (" (justify mirror))" if side == "B" else ")")
    return (f'(footprint "{name}"\n  (version 20240108)\n  (generator "voxcard_revd")\n  (layer "{layer}")\n  (descr "{descr}")\n'
            f'  (property "Reference" "REF**" (at 0 {ref_y:g} 0) (layer "{side}.SilkS") {fnt})\n'
            f'  (property "Value" "{name}" (at 0 {-ref_y:g} 0) (layer "{side}.Fab") {fnt})\n'
            f'  (attr {attr})\n{extra}' + "\n".join(body) + mdl + "\n)\n")


SMD = '"F.Cu" "F.Paste" "F.Mask"'


def custom_main() -> Dict[str, str]:
    out: Dict[str, str] = {}
    # Johanson 2450AT18D0100001E, datasheet Rev 5.0 "recommended mounting": four 1.0 x 0.6 mm pads. The board edge is at -Y.
    pads = [_pad("1", "smd", "rect", -1.5, 0.65, 1.0, 0.6, SMD), _pad("4", "smd", "rect", -1.5, -0.65, 1.0, 0.6, SMD),
            _pad("3", "smd", "rect", 1.5, -0.65, 1.0, 0.6, SMD), _pad("2", "smd", "rect", 1.5, 0.65, 1.0, 0.6, SMD)]
    out["Johanson_2450AT18D0100_4pad"] = _fp(
        "Johanson_2450AT18D0100_4pad", "Johanson 2450AT18D0100001E chip antenna. Pin 1 (feed) is the inner left pad; the board edge is at the top. Needs 4 x 6 mm without copper on every layer.",
        pads + [_rect("F.Fab", -1.6, -0.8, 1.6, 0.8, 0.1), _rect("F.CrtYd", -2.15, -1.1, 2.15, 1.1, 0.05), _circle("F.Fab", 0.12, 0.1),
                _line("F.SilkS", -0.8, -1.0, 0.8, -1.0, 0.12)],
        model="${KICAD10_3DMODEL_DIR}/RF_Antenna.3dshapes/Johanson_2450AT18x100.step")
    # ST DS12698 figure 12, unchanged from Rev C where it was checked against the drawing.
    m = [_pad("1", "smd", "rect", 0.425, 0.675, 0.4, 0.95, SMD), _pad("2", "smd", "rect", 0.425, -0.675, 0.4, 0.95, SMD),
         _pad("3", "smd", "rect", -0.425, -0.675, 0.4, 0.95, SMD), _pad("4", "smd", "rect", -0.425, 0.675, 0.4, 0.95, SMD),
         _pad("5", "smd", "rect", 0, -1.725, 1.3, 0.35, SMD), _pad("5", "smd", "rect", 0, 1.725, 1.3, 0.35, SMD),
         _pad("5", "smd", "rect", -1.225, 0, 0.35, 2.3, SMD), _pad("5", "smd", "rect", 1.225, 0, 0.35, 2.3, SMD)]
    out["ST_HCLGA-4_3.0x4.0mm_MP34DT06J"] = _fp(
        "ST_HCLGA-4_3.0x4.0mm_MP34DT06J", "ST MP34DT06J microphone, HCLGA-4 3x4 mm, ST DS12698 figure 12", m + [_rect("F.Fab", -1.5, -2, 1.5, 2, 0.1),
        _rect("F.CrtYd", -1.75, -2.25, 1.75, 2.25, 0.05), _line("F.SilkS", -1.62, -2.12, -0.9, -2.12, 0.12), _line("F.SilkS", -1.62, -2.12, -1.62, -1.4, 0.12)], ref_y=-3)
    b = [_pad(str(i + 1), "smd", "circle", -3.81 + 2.54 * i, 0, 1.5, 1.5, '"B.Cu" "B.Mask"') for i in range(4)]
    out["POGO_Target_4P_2.54mm_Bottom"] = _fp("POGO_Target_4P_2.54mm_Bottom", "Four 1.5 mm dock contact pads on the underside, hard gold, no solder paste, no vias inside the pads",
                                              b + [_rect("B.CrtYd", -5.1, -1.2, 5.1, 1.2, 0.05)], attr="exclude_from_pos_files exclude_from_bom", layer="B.Cu", ref_y=-2)
    w = [_pad(str(i + 1), "smd", "roundrect", 0, -4 + 2 * i, 1.8, 1.2, '"F.Cu" "F.Mask"', extra=" (roundrect_rratio 0.2)") for i in range(5)]
    out["PAD_5P_2.0mm"] = _fp("PAD_5P_2.0mm", "Five wire pads: battery plus, thermistor, battery minus, motor plus, motor minus", w + [_rect("F.CrtYd", -1.15, -4.85, 1.15, 4.85, 0.05)],
                              attr="exclude_from_pos_files exclude_from_bom", ref_y=-5.6)
    out["MountingHole_2.5mm_Pillar"] = _fp("MountingHole_2.5mm_Pillar", "2.5 mm unplated hole for a 2.2 mm case pillar. The bare copper ring underneath rests on the pillar's shoulder and grounds the metal case.",
                                [_pad("", "np_thru_hole", "circle", 0, 0, 2.5, 2.5, '"*.Cu" "*.Mask"', 2.5), _disc("B.Mask", 1.75),
                                _circle("F.CrtYd", 1.80, 0.05), _circle("B.CrtYd", 1.80, 0.05)], attr="exclude_from_pos_files exclude_from_bom")
    out["NetTie-2_SMD_Pad0.4mm"] = _fp("NetTie-2_SMD_Pad0.4mm", "Joins a buck's local ground (pad 1) to the ground plane (pad 2) at one point",
                                       [_pad("1", "smd", "rect", -0.15, 0, 0.3, 0.7, '"F.Cu"'), _pad("2", "smd", "rect", 0.275, 0, 0.55, 0.7, '"F.Cu"')],
                                       attr="exclude_from_pos_files exclude_from_bom allow_missing_courtyard", extra='  (net_tie_pad_groups "1,2")\n', ref_y=-1)
    return out


def custom_dock() -> Dict[str, str]:
    out: Dict[str, str] = {}
    # Mill-Max 0908: tail 0.43 mm, recommended plated hole 0.508 mm minimum, flange 1.83 mm sitting on the board.
    p = [_pad(str(i + 1), "thru_hole", "circle", -3.81 + 2.54 * i, 0, 1.9, 1.9, '"*.Cu" "*.Mask"', 0.55) for i in range(4)]
    out["MillMax_0908_4P_2.54mm"] = _fp("MillMax_0908_4P_2.54mm", "Four Mill-Max 0908-1 spring pins on 2.54 mm pitch, 0.55 mm finished hole",
                                        p + [_rect("F.CrtYd", -5, -1.2, 5, 1.2, 0.05), _rect("F.Fab", -4.75, -0.92, 4.75, 0.92, 0.1)], attr="through_hole", ref_y=-2)
    out["MountingHole_2.2mm_M2"] = _fp("MountingHole_2.2mm_M2", "2.2 mm unplated hole for an M2 screw", [_pad("", "np_thru_hole", "circle", 0, 0, 2.2, 2.2, '"*.Cu" "*.Mask"', 2.2),
                           _circle("F.CrtYd", 2.2, 0.05), _circle("B.CrtYd", 2.2, 0.05)], attr="exclude_from_pos_files exclude_from_bom")
    return out


def _tight_courtyard(text: str, half: float) -> str:
    """Nordic's stock footprint reserves 4.5 mm around the 7 mm chip, more than Nordic's own layout does."""
    text = re.sub(r'\n\t\(fp_line\n(?:(?!\n\t\)).)*?\(layer "F\.CrtYd"\)(?:(?!\n\t\)).)*\n\t\)', "", text, flags=re.S)
    box = _rect("F.CrtYd", -half, -half, half, half, 0.05).strip()
    return text.rstrip()[:-1] + "\t" + box + "\n)\n"


def _drop_front_silk(text: str, y_max: float) -> str:
    """The USB-C port overhangs the board edge, so its outline must stop short of it."""
    tree = parse(text)
    keep = [n for n in tree if not (isinstance(n, list) and n and n[0] == "fp_line" and kid(n, "layer")[1] == "F.SilkS"
                                    and max(float(kid(n, "start")[2]), float(kid(n, "end")[2])) > y_max)]
    return dump(keep) + "\n"


def write_pretty(path: Path, dock: bool) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    for name, lib in (STOCK_DOCK if dock else STOCK_MAIN).items():
        text = (KICAD_SHARE / "footprints" / f"{lib}.pretty" / f"{name}.kicad_mod").read_text(encoding="utf-8")
        if name.startswith("Nordic_AQFN"):
            text = _tight_courtyard(text, 3.75)
        if name.startswith("USB_C_"):
            text = _drop_front_silk(text, 3.0)
        (path / f"{name}.kicad_mod").write_text(text, encoding="utf-8")
    for name, text in (custom_dock() if dock else custom_main()).items():
        (path / f"{name}.kicad_mod").write_text(text, encoding="utf-8")
