#!/usr/bin/env python3
"""
VoxCard Rev C — Real Official KiCad 10 Footprint Library Extractor & Datasheet Footprint Builder

Copies verified IPC-7351 / vendor-exact `.kicad_mod` footprints (preserving official
`${KICAD10_3DMODEL_DIR}` 3D STEP models!) from the locally installed KiCad 10 standard library
into project-local `VoxCard.pretty` and `VoxDock.pretty`, and emits datasheet-verified custom
footprints for ST LIS25BA (LGA-14 2.5x2.5, DocID031510 Fig.15), ST MP34DT06J Top-Port MEMS
(HCLGA-4 3x4, DS12698 Fig.12), Alps side controls, and B.Cu bottom-side gold Pogo targets.

License Note: Copied KiCad official footprints remain subject to CC BY-SA 4.0 + KiCad Library
License Exception (documented in NOTICE).
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

KICAD_FP = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
REPO = Path("/Users/frankhe/open-ai-recorder")
CARD_PRETTY = REPO / "ecad/voxcard_main/VoxCard.pretty"
DOCK_PRETTY = REPO / "ecad/voxdock/VoxDock.pretty"

OFFICIAL_CARD_FPS = {
    "Nordic_AQFN-94-1EP_7x7mm_P0.4mm": "Package_DFN_QFN.pretty/Nordic_AQFN-94-1EP_7x7mm_P0.4mm.kicad_mod",
    "QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm": "Package_DFN_QFN.pretty/QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm.kicad_mod",
    "WSON-8-1EP_8x6mm_P1.27mm_EP3.4x4.3mm": "Package_SON.pretty/WSON-8-1EP_8x6mm_P1.27mm_EP3.4x4.3mm.kicad_mod",
    "SOT-23-5": "Package_TO_SOT_SMD.pretty/SOT-23-5.kicad_mod",
    "MSOP-10_3x3mm_P0.5mm": "Package_SO.pretty/MSOP-10_3x3mm_P0.5mm.kicad_mod",
    "SOT-23-6": "Package_TO_SOT_SMD.pretty/SOT-23-6.kicad_mod",
    "Johanson_2450AT18x100": "RF_Antenna.pretty/Johanson_2450AT18x100.kicad_mod",
    "L_Murata_DFE201610P": "Inductor_SMD.pretty/L_Murata_DFE201610P.kicad_mod",
    "Crystal_SMD_2016-4Pin_2.0x1.6mm": "Crystal.pretty/Crystal_SMD_2016-4Pin_2.0x1.6mm.kicad_mod",
    "Crystal_SMD_2012-2Pin_2.0x1.2mm": "Crystal.pretty/Crystal_SMD_2012-2Pin_2.0x1.2mm.kicad_mod",
    "LED_Kingbright_APHBM2012_2x1.25mm": "LED_SMD.pretty/LED_Kingbright_APHBM2012_2x1.25mm.kicad_mod",
    "R_0402_1005Metric": "Resistor_SMD.pretty/R_0402_1005Metric.kicad_mod",
    "C_0402_1005Metric": "Capacitor_SMD.pretty/C_0402_1005Metric.kicad_mod",
    "C_0603_1608Metric": "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
    "L_0402_1005Metric": "Inductor_SMD.pretty/L_0402_1005Metric.kicad_mod",
    "D_0402_1005Metric": "Diode_SMD.pretty/D_0402_1005Metric.kicad_mod",
    "TestPoint_Pad_D1.0mm": "TestPoint.pretty/TestPoint_Pad_D1.0mm.kicad_mod",
}

OFFICIAL_DOCK_FPS = {
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12": "Connector_USB.pretty/USB_C_Receptacle_HRO_TYPE-C-31-M-12.kicad_mod",
    "SOT-23-6": "Package_TO_SOT_SMD.pretty/SOT-23-6.kicad_mod",
    "D_SMB": "Diode_SMD.pretty/D_SMB.kicad_mod",
    "R_0603_1608Metric": "Resistor_SMD.pretty/R_0603_1608Metric.kicad_mod",
    "C_0603_1608Metric": "Capacitor_SMD.pretty/C_0603_1608Metric.kicad_mod",
    "LED_0603_1608Metric": "LED_SMD.pretty/LED_0603_1608Metric.kicad_mod",
    "PinHeader_1x04_P2.54mm_Vertical": "Connector_PinHeader_2.54mm.pretty/PinHeader_1x04_P2.54mm_Vertical.kicad_mod",
}


def copy_official_fp(src_rel: str, dst_dir: Path, name: str) -> None:
    src = KICAD_FP / src_rel
    if not src.exists():
        raise FileNotFoundError(f"Missing official KiCad 10 footprint: {src}")
    txt = src.read_text(encoding="utf-8")
    # Ensure footprint name matches local filename cleanly
    dst = dst_dir / f"{name}.kicad_mod"
    dst.write_text(txt, encoding="utf-8")


def write_st_lis25ba_lga14(dst_dir: Path) -> None:
    """
    STMicroelectronics LIS25BA LGA-14 (2.50 x 2.50 x 0.86 mm, 0.50 mm pitch)
    Verified verbatim from official ST Datasheet DocID031510 Rev 4, Figure 1 & Figure 15.
    Bottom-view Pin 1 (top-right) mirrored in X -> Top-view PCB Land Pattern Pin 1 (top-left).
    """
    pads = [
        # Left side (x = -1.00, top-to-bottom: 1..4)
        ("1", -1.00, -0.75, 0.38, 0.28),
        ("2", -1.00, -0.25, 0.38, 0.28),
        ("3", -1.00, +0.25, 0.38, 0.28),
        ("4", -1.00, +0.75, 0.38, 0.28),
        # Bottom side (y = +1.00, left-to-right: 5..7)
        ("5", -0.50, +1.00, 0.28, 0.38),
        ("6",  0.00, +1.00, 0.28, 0.38),
        ("7", +0.50, +1.00, 0.28, 0.38),
        # Right side (x = +1.00, bottom-to-top: 8..11)
        ("8", +1.00, +0.75, 0.38, 0.28),
        ("9", +1.00, +0.25, 0.38, 0.28),
        ("10", +1.00, -0.25, 0.38, 0.28),
        ("11", +1.00, -0.75, 0.38, 0.28),
        # Top side (y = -1.00, right-to-left: 12..14)
        ("12", +0.50, -1.00, 0.28, 0.38),
        ("13",  0.00, -1.00, 0.28, 0.38),
        ("14", -0.50, -1.00, 0.28, 0.38),
    ]
    lines = [
        '(footprint "ST_LGA-14_2.5x2.5mm_P0.5mm" (version 20240108) (generator "voxcard_revc") (layer "F.Cu")',
        '  (descr "STMicroelectronics LIS25BA LGA-14 2.5x2.5x0.86mm P0.5mm (DocID031510 Rev 4 Fig.15)")',
        '  (attr smd)',
        '  (property "Reference" "REF**" (at 0 -2.1 0) (layer "F.SilkS") (effects (font (size 0.85 0.85) (thickness 0.14))))',
        '  (property "Value" "ST_LGA-14_2.5x2.5mm_P0.5mm" (at 0 2.1 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.13))))',
        '  (fp_rect (start -1.25 -1.25) (end 1.25 1.25) (stroke (width 0.10) (type solid)) (fill none) (layer "F.Fab"))',
        '  (fp_rect (start -1.50 -1.50) (end 1.50 1.50) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))',
        '  (fp_circle (center -1.45 -1.15) (end -1.35 -1.15) (stroke (width 0.15) (type solid)) (fill solid) (layer "F.SilkS"))',
    ]
    for pnum, x, y, sx, sy in pads:
        lines.append(
            f'  (pad "{pnum}" smd roundrect (at {x:.3f} {y:.3f}) (size {sx:.3f} {sy:.3f}) '
            f'(layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.18))'
        )
    lines.append(")")
    (dst_dir / "ST_LGA-14_2.5x2.5mm_P0.5mm.kicad_mod").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_st_mp34dt06j_hclga4(dst_dir: Path) -> None:
    """
    STMicroelectronics MP34DT06J Top-Port Digital PDM MEMS Microphone (HCLGA-4, 3.0 x 4.0 x 1.0 mm)
    Verified verbatim from official ST Datasheet DS12698 Rev 3, Figure 1, Figure 11 & Figure 12.
    Pin 1=VDD, Pin 2=LR, Pin 3=CLK, Pin 4=DOUT, Pin 5=Perimeter Ground Ring (4 bars).
    """
    lines = [
        '(footprint "ST_HCLGA-4_3.0x4.0mm_MP34DT06J" (version 20240108) (generator "voxcard_revc") (layer "F.Cu")',
        '  (descr "STMicroelectronics MP34DT06J Top-Port 1.8V PDM MEMS Mic HCLGA-4 3x4x1mm (DS12698 Fig.12)")',
        '  (attr smd)',
        '  (property "Reference" "REF**" (at 0 -2.8 0) (layer "F.SilkS") (effects (font (size 0.85 0.85) (thickness 0.14))))',
        '  (property "Value" "ST_HCLGA-4_3.0x4.0mm_MP34DT06J" (at 0 2.8 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.13))))',
        '  (fp_rect (start -1.50 -2.00) (end 1.50 2.00) (stroke (width 0.10) (type solid)) (fill none) (layer "F.Fab"))',
        '  (fp_rect (start -1.75 -2.25) (end 1.75 2.25) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))',
        '  (fp_circle (center 0.0 0.78) (end 0.125 0.78) (stroke (width 0.10) (type solid)) (fill none) (layer "F.Fab"))',
        '  (fp_circle (center 1.65 1.75) (end 1.75 1.75) (stroke (width 0.15) (type solid)) (fill solid) (layer "F.SilkS"))',
        # Exact Fig. 12 Top-View PCB Land Pattern (4 inner signal pads: 0.40 x 0.95 mm)
        '  (pad "1" smd rect (at 0.425 0.675) (size 0.400 0.950) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "2" smd rect (at 0.425 -0.675) (size 0.400 0.950) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "3" smd rect (at -0.425 -0.675) (size 0.400 0.950) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "4" smd rect (at -0.425 0.675) (size 0.400 0.950) (layers "F.Cu" "F.Paste" "F.Mask"))',
        # Exact Fig. 12 Perimeter Ground Ring (Pad 5 = 4 segmented copper+paste bars)
        '  (pad "5" smd rect (at 0.000 -1.725) (size 1.300 0.350) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "5" smd rect (at 0.000 1.725) (size 1.300 0.350) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "5" smd rect (at -1.225 0.000) (size 0.350 2.300) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "5" smd rect (at 1.225 0.000) (size 0.350 2.300) (layers "F.Cu" "F.Paste" "F.Mask"))',
        ")",
    ]
    (dst_dir / "ST_HCLGA-4_3.0x4.0mm_MP34DT06J.kicad_mod").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_custom_mechanical_fps(card_dir: Path, dock_dir: Path) -> None:
    # 1. Bottom-Side B.Cu 4-Pin Gold Pogo Target Pads (P0 FIX: pads on B.Cu facing -Z pogo bezel!)
    pogo_b = [
        '(footprint "POGO_Target_4P_2.54mm_Bottom" (version 20240108) (generator "voxcard_revc") (layer "B.Cu")',
        '  (descr "4-Pin ENIG Gold Magnetic Dock Target Pads on B.Cu (2.54mm pitch, facing -Z PEEK Bezel)")',
        '  (attr smd)',
        '  (property "Reference" "REF**" (at 0 -1.7 0) (layer "B.SilkS") (effects (font (size 0.85 0.85) (thickness 0.14)) (justify mirror)))',
        '  (property "Value" "POGO_Target_4P_2.54mm_Bottom" (at 0 1.7 0) (layer "B.Fab") (effects (font (size 0.8 0.8) (thickness 0.13)) (justify mirror)))',
        '  (fp_rect (start -4.90 -1.00) (end 4.90 1.00) (stroke (width 0.10) (type solid)) (fill none) (layer "B.Fab"))',
        '  (fp_rect (start -5.10 -1.20) (end 5.10 1.20) (stroke (width 0.05) (type solid)) (fill none) (layer "B.CrtYd"))',
        '  (pad "1" smd circle (at -3.81 0) (size 1.50 1.50) (layers "B.Cu" "B.Mask"))',
        '  (pad "2" smd circle (at -1.27 0) (size 1.50 1.50) (layers "B.Cu" "B.Mask"))',
        '  (pad "3" smd circle (at 1.27 0) (size 1.50 1.50) (layers "B.Cu" "B.Mask"))',
        '  (pad "4" smd circle (at 3.81 0) (size 1.50 1.50) (layers "B.Cu" "B.Mask"))',
        ")",
    ]
    (card_dir / "POGO_Target_4P_2.54mm_Bottom.kicad_mod").write_text("\n".join(pogo_b) + "\n", encoding="utf-8")

    # 2. 5-Pin LiPo Battery + NTC + Coin LRA Solder Pads (J2)
    j2 = [
        '(footprint "PAD_5P_2.0mm" (version 20240108) (generator "voxcard_revc") (layer "F.Cu")',
        '  (descr "5-Pad Wire-to-Board LiPo (VBAT, NTC, GND) + Coin LRA (LRA+, LRA-) Landing Pads")',
        '  (attr smd)',
        '  (property "Reference" "REF**" (at 2.0 0 0) (layer "F.SilkS") (effects (font (size 0.85 0.85) (thickness 0.14))))',
        '  (property "Value" "PAD_5P_2.0mm" (at 0 5.4 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.13))))',
        '  (fp_rect (start -1.00 -4.80) (end 1.00 4.80) (stroke (width 0.10) (type solid)) (fill none) (layer "F.Fab"))',
        '  (fp_rect (start -1.20 -5.00) (end 1.20 5.00) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))',
        '  (pad "1" smd rect (at 0 -4.0) (size 1.50 1.00) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "2" smd rect (at 0 -2.0) (size 1.50 1.00) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "3" smd rect (at 0  0.0) (size 1.50 1.00) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "4" smd rect (at 0  2.0) (size 1.50 1.00) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "5" smd rect (at 0  4.0) (size 1.50 1.00) (layers "F.Cu" "F.Paste" "F.Mask"))',
        ")",
    ]
    (card_dir / "PAD_5P_2.0mm.kicad_mod").write_text("\n".join(j2) + "\n", encoding="utf-8")

    # 3. Side-Actuated Tactile Record Button (Alps SKRPABE010)
    sw1 = [
        '(footprint "SW_Alps_SKRPABE010" (version 20240108) (generator "voxcard_revc") (layer "F.Cu")',
        '  (descr "Alps Alpine SKRPABE010 Side-Actuated Compact Tactile Switch")',
        '  (attr smd)',
        '  (property "Reference" "REF**" (at -1.5 2.6 0) (layer "F.SilkS") (effects (font (size 0.85 0.85) (thickness 0.14))))',
        '  (property "Value" "SW_Alps_SKRPABE010" (at 0 -2.6 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.13))))',
        '  (fp_rect (start -1.20 -1.80) (end 1.20 1.80) (stroke (width 0.10) (type solid)) (fill none) (layer "F.Fab"))',
        '  (fp_rect (start -1.45 -2.05) (end 1.45 2.05) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))',
        '  (pad "1" smd rect (at -0.80 -1.00) (size 0.70 0.65) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "2" smd rect (at -0.80  1.00) (size 0.70 0.65) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "3" smd rect (at  0.80 -1.40) (size 0.65 0.65) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "4" smd rect (at  0.80  1.40) (size 0.65 0.65) (layers "F.Cu" "F.Paste" "F.Mask"))',
        ")",
    ]
    (card_dir / "SW_Alps_SKRPABE010.kicad_mod").write_text("\n".join(sw1) + "\n", encoding="utf-8")

    # 4. Side-Actuated 2-Position Slide Switch (Alps SSSA212000)
    sw2 = [
        '(footprint "SW_Alps_SSSA212000" (version 20240108) (generator "voxcard_revc") (layer "F.Cu")',
        '  (descr "Alps Alpine SSSA212000 Ultra-Low-Profile Side Slide Switch")',
        '  (attr smd)',
        '  (property "Reference" "REF**" (at -2.2 0 0) (layer "F.Fab") (effects (font (size 0.85 0.85) (thickness 0.14))))',
        '  (property "Value" "SW_Alps_SSSA212000" (at 0 3.0 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.13))))',
        '  (fp_rect (start -1.20 -2.30) (end 1.20 2.30) (stroke (width 0.10) (type solid)) (fill none) (layer "F.Fab"))',
        '  (fp_rect (start -1.45 -2.55) (end 1.45 2.55) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))',
        '  (pad "1" smd rect (at -0.80 -1.50) (size 0.70 0.65) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "2" smd rect (at -0.80  0.00) (size 0.70 0.65) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "3" smd rect (at -0.80  1.50) (size 0.70 0.65) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "4" smd rect (at  0.80 -1.90) (size 0.65 0.65) (layers "F.Cu" "F.Paste" "F.Mask"))',
        '  (pad "5" smd rect (at  0.80  1.90) (size 0.65 0.65) (layers "F.Cu" "F.Paste" "F.Mask"))',
        ")",
    ]
    (card_dir / "SW_Alps_SSSA212000.kicad_mod").write_text("\n".join(sw2) + "\n", encoding="utf-8")

    # 5. Mounting Holes (board_only exclude_from_bom so 0 schematic parity drift!)
    for ddir, fname, dia in [(card_dir, "MTG_1.4mm", 1.4), (dock_dir, "MTG_2.2mm", 2.2)]:
        r = dia / 2.0 + 0.30
        mtg = [
            f'(footprint "{fname}" (version 20240108) (generator "voxcard_revc") (layer "F.Cu")',
            f'  (descr "Mechanical NPTH Mounting / Alignment Pin Hole {dia:.1f}mm")',
            '  (attr board_only exclude_from_bom)',
            f'  (property "Reference" "REF**" (at 0 {-r-0.6:.2f} 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.13))))',
            f'  (property "Value" "{fname}" (at 0 {r+0.6:.2f} 0) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.13))))',
            f'  (fp_circle (center 0 0) (end {r:.2f} 0) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))',
            f'  (pad "" np_thru_hole circle (at 0 0) (size {dia:.2f} {dia:.2f}) (drill {dia:.2f}) (layers "*.Cu" "*.Mask"))',
            ")",
        ]
        (ddir / f"{fname}.kicad_mod").write_text("\n".join(mtg) + "\n", encoding="utf-8")


def main() -> None:
    for d in (CARD_PRETTY, DOCK_PRETTY):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)

    for name, rel in OFFICIAL_CARD_FPS.items():
        copy_official_fp(rel, CARD_PRETTY, name)
    for name, rel in OFFICIAL_DOCK_FPS.items():
        copy_official_fp(rel, DOCK_PRETTY, name)

    write_st_lis25ba_lga14(CARD_PRETTY)
    write_st_mp34dt06j_hclga4(CARD_PRETTY)
    write_custom_mechanical_fps(CARD_PRETTY, DOCK_PRETTY)

    # Write local fp-lib-table files
    (REPO / "ecad/voxcard_main/fp-lib-table").write_text(
        '(fp_lib_table\n  (version 7)\n'
        '  (lib (name "VoxCard")(type "KiCad")(uri "${KIPRJMOD}/VoxCard.pretty")(options "")(descr "VoxCard Rev C Real IPC-7351 Footprints"))\n)\n',
        encoding="utf-8",
    )
    (REPO / "ecad/voxdock/fp-lib-table").write_text(
        '(fp_lib_table\n  (version 7)\n'
        '  (lib (name "VoxDock")(type "KiCad")(uri "${KIPRJMOD}/VoxDock.pretty")(options "")(descr "VoxDock Rev C Real IPC-7351 Footprints"))\n)\n',
        encoding="utf-8",
    )

    print(f"VoxCard.pretty: {len(list(CARD_PRETTY.glob('*.kicad_mod')))} real footprints ready.")
    print(f"VoxDock.pretty: {len(list(DOCK_PRETTY.glob('*.kicad_mod')))} real footprints ready.")


if __name__ == "__main__":
    raise SystemExit("Superseded: this would write an old revision over the Rev D boards. To rebuild Rev C, check out commit 635b4a6 first.")
    main()
