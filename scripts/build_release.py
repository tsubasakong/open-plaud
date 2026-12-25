#!/usr/bin/env python3
"""
VoxCard Rev C — Deterministic Open-Hardware Release Packager & Web Showcase Asset Builder

1. Extracts real per-solid triangulated 3D mesh data (with exact colors & explode offsets)
   directly from mcad/voxcard_assembly.py and mcad/voxdock_assembly.py via Build123d/OCP
   for the zero-CDN interactive 3D Web/Canvas viewer in site/index.html.
2. Packages releases/VoxCard-RevC-OpenHardware-Release.zip with HeyPCB-style numbered folders
   and a SHA-256 verified MANIFEST.json.
3. Syncs verified PNG/SVG/BOM/ZIP assets into site/assets/ and site/downloads/.
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path("/Users/frankhe/open-ai-recorder")
SITE_DIR = ROOT / "site"
SITE_ASSETS = SITE_DIR / "assets"
SITE_DOWNLOADS = SITE_DIR / "downloads"
RELEASES_DIR = ROOT / "releases"
ZIP_NAME = "VoxCard-RevC-OpenHardware-Release.zip"

EXPLODE_Z_CARD = {
    "MagSafe_Steel_Ring": -12.0,
    "Pogo_Bezel_PEEK": -7.0,
    "RF_Window_PEEK_Bot": -7.0,
    "Bottom_Tray_Al6061": 0.0,
    "VPU_Silicone_Acoustic_Coupler": 5.5,
    "LiPo_Battery_203840": 8.0,
    "Coin_LRA_Haptic": 8.0,
    "Dock_Magnet_N52_L": 8.0,
    "Dock_Magnet_N52_R": 8.0,
    "Main_PCB_6L_FR4": 10.5,
    "Record_Button_Al": 10.5,
    "Mode_Slider_Al": 10.5,
    "Battery_Poron_Pad": 16.0,
    "PMIC_Thermal_TIM_Pad": 17.0,
    "Acoustic_Gasket_MK1": 18.0,
    "Acoustic_Gasket_MK2": 18.0,
    "Top_Lid_Al6061": 22.0,
    "RF_Window_PEEK": 28.0,
}

EXPLODE_Z_DOCK = {
    "VoxDock_Base_Al6061": 0.0,
    "VoxDock_PCB_2L_FR4": 7.5,
    "USB_C_Receptacle": 7.5,
    "Pogo_Pin_1": 12.0,
    "Pogo_Pin_2": 12.0,
    "Pogo_Pin_3": 12.0,
    "Pogo_Pin_4": 12.0,
    "VoxDock_Magnet_N52_Key_L": 17.0,
    "VoxDock_Magnet_N52_Key_R": 17.0,
    "VoxDock_Cradle_TPU": 21.0,
}

PART_METADATA = {
    "Bottom_Tray_Al6061": ("CNC 6061-T6 Aluminum", "0.00 – 2.90 mm", "Unibody tray, bottom RF cutout, shear pockets & 0.40 mm M1.2 standoffs"),
    "Top_Lid_Al6061": ("CNC 6061-T6 Aluminum", "2.60 – 3.40 mm", "0.50 mm lid with 4-point CNC shear alignment tabs, acoustic ports & RF window"),
    "RF_Window_PEEK": ("Matte Black PEEK (εr≈3.2)", "2.90 – 3.40 mm", "Top RF-transparent dielectric window over 2.4 GHz ANT1 & D1"),
    "RF_Window_PEEK_Bot": ("Matte Black PEEK (εr≈3.2)", "0.00 – 0.50 mm", "Bottom RF window directly beneath ANT1 (eliminates Al Faraday detuning)"),
    "MagSafe_Steel_Ring": ("430 Ferritic Stainless Shim", "0.00 – 0.20 mm", "Inlaid flush MagSafe rear coupling ring (Ø47/Ø40 mm)"),
    "LiPo_Battery_203840": ("400 mAh HV LiPo Pouch", "0.50 – 2.50 mm", "2.00 mm pouch cell (~33 hr continuous Opus recording)"),
    "Battery_Poron_Pad": ("Closed-Cell PORON Foam", "2.50 – 2.90 mm", "0.40 mm (20%) battery swelling & retention cushion"),
    "Coin_LRA_Haptic": ("Ø8×2 mm Linear Resonant Actuator", "0.50 – 2.50 mm", "Crisp start/stop tactile haptic feedback"),
    "Dock_Magnet_N52_L": ("N52 Neodymium (N-Down)", "0.50 – 2.30 mm", "Keyed magnetic pole #1 (0.00 mm coaxial with VoxDock N52_Key_L)"),
    "Dock_Magnet_N52_R": ("N52 Neodymium (S-Down)", "0.50 – 2.30 mm", "Keyed magnetic pole #2 (0.00 mm coaxial with VoxDock N52_Key_R)"),
    "Main_PCB_6L_FR4": ("6-Layer 0.80 mm FR-4 ENIG POFV", "0.90 – 1.70 mm", "37×48 mm JLCPCB 6L POFV (0.30/0.15 mm) 0-DRC board (In1/In3 GND, In4 VDD_1V8)"),
    "U1_nRF5340": ("Nordic nRF5340-QKAA-R (aQFN-94)", "1.70 – 2.55 mm", "Real 95-pad dual-core Arm Cortex-M33 BLE 5.4 + USB 2.0 SoC"),
    "U2_nPM1300": ("Nordic nPM1300-QEAA-R (QFN-32)", "1.70 – 2.55 mm", "Real 33-pad PMIC: 800 mA LiPo charger, 2× Buck, LED0/LED1 drivers"),
    "U3_W25N04KW_0": ("Winbond W25N04KWZEIR (WSON-8)", "1.70 – 2.50 mm", "1.8 V 4-bit Quad-SPI NAND Flash Bank 0 (512 MB)"),
    "U4_W25N04KW_1": ("Winbond W25N04KWZEIR (WSON-8)", "1.70 – 2.50 mm", "1.8 V 4-bit Quad-SPI NAND Flash Bank 1 (512 MB)"),
    "MK1_MP34DT06J": ("ST MP34DT06JTR (HCLGA-4)", "1.70 – 2.70 mm", "Top-Port 1.8 V PDM MEMS mic (DS12698 exact footprint, 37 mm baseline)"),
    "MK2_MP34DT06J": ("ST MP34DT06JTR (HCLGA-4)", "1.70 – 2.70 mm", "Top-Port 1.8 V PDM MEMS mic (matches Top Lid acoustic port)"),
    "U6_LIS25BA_VPU": ("ST LIS25BATR (LGA-14)", "1.70 – 2.56 mm", "Wideband 4-wire TDM bone-conduction VPU (DocID031510 exact land pattern)"),
    "U7_DRV2605L": ("TI DRV2605LDGSR (MSOP-10)", "1.70 – 2.80 mm", "I2C LRA haptic driver in non-BGA MSOP-10 package"),
    "ANT1_2450MHz": ("Johanson 2450AT18D0100", "1.70 – 2.80 mm", "2.4 GHz chip antenna with full Pi-match & dual-sided PEEK RF windows"),
    "PMIC_Thermal_TIM_Pad": ("3.0 W/mK Silicone TIM", "2.55 – 2.90 mm", "0.35 mm TIM conducting U2 charging heat directly into aluminum lid"),
    "Acoustic_Gasket_MK1": ("0.20 mm Closed-Cell EPDM", "2.70 – 2.90 mm", "Seals Top-Port MK1 to Top Lid micro-port (zero cavity echo)"),
    "Acoustic_Gasket_MK2": ("0.20 mm Closed-Cell EPDM", "2.70 – 2.90 mm", "Seals Top-Port MK2 to Top Lid micro-port"),
    "VPU_Silicone_Acoustic_Coupler": ("Shore 50A Silicone Coupler", "0.50 – 0.90 mm", "0.40 mm acoustic coupler transferring phone chassis vibration to U6 VPU"),
    "Pogo_Bezel_PEEK": ("Insulated PEEK Bezel", "0.00 – 0.90 mm", "4-pin recessed dock insulator mating B.Cu J1 gold pads (VBUS/D-/D+/GND)"),
    "Record_Button_Al": ("Anodized 6061 Al (Crimson)", "1.65 – 2.80 mm", "Anti-fallout T-flange retained tactile record button with +/-15 kV ESD"),
    "Mode_Slider_Al": ("Anodized 6061 Al (Obsidian)", "1.65 – 2.80 mm", "Anti-fallout T-flange retained Ambient/VPU slide switch with +/-15 kV ESD"),
    "VoxDock_Base_Al6061": ("CNC 6061-T6 Aluminum", "0.00 – 7.50 mm", "Weighted aluminum USB-C dock base with diagonal M2 standoffs"),
    "VoxDock_Cradle_TPU": ("Matte Elastomer TPU", "7.50 – 9.50 mm", "Scratch-free cradle with X-axis pogo bores & coaxial N52 pockets"),
    "VoxDock_PCB_2L_FR4": ("2-Layer 1.60 mm FR-4", "2.60 – 4.20 mm", "50×16 mm 0-DRC PCB (16-pin USB-C, AP2552 EN#=GND, X-axis J2 pogo)"),
    "USB_C_Receptacle": ("HRO TYPE-C-31-M-12", "4.20 – 7.36 mm", "Real 16-pin USB-C 2.0 receptacle + 4 slotted shield mounts"),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def export_web_mesh(solids, explode_map: dict, default_dz: float, out_path: Path) -> dict:
    """Tessellate each real Build123d solid into compact rounded vertex/face JSON for browser 3D viewer."""
    parts = []
    total_tris = 0
    for idx, s in enumerate(solids):
        lbl = getattr(s, "label", f"Part_{idx}")
        col = getattr(s, "color", None)
        if col is not None:
            try:
                rgba = tuple(col)
                rgb = [int(round(c * 255)) for c in rgba[:3]]
            except Exception:
                rgb = [140, 150, 165]
        else:
            rgb = [140, 150, 165]

        # Tessellate using OpenCASCADE native tessellator via Build123d (coarse-clean tolerance for fast web render)
        verts, tris = s.tessellate(tolerance=0.18, angular_tolerance=0.35)
        v_flat = []
        for v in verts:
            v_flat.extend([round(v.X, 2), round(v.Y, 2), round(v.Z, 2)])
        t_flat = []
        for tri in tris:
            t_flat.extend([int(tri[0]), int(tri[1]), int(tri[2])])
        total_tris += len(tris)

        bb = s.bounding_box()
        mat, z_rng, note = PART_METADATA.get(
            lbl, ("Engineering Component", f"{bb.min.Z:.2f} – {bb.max.Z:.2f} mm", "Synchronized assembly solid")
        )
        parts.append(
            {
                "name": lbl,
                "rgb": rgb,
                "dz": float(explode_map.get(lbl, default_dz)),
                "material": mat,
                "z_range": z_rng,
                "note": note,
                "bbox": [
                    round(bb.min.X, 2), round(bb.min.Y, 2), round(bb.min.Z, 2),
                    round(bb.max.X, 2), round(bb.max.Y, 2), round(bb.max.Z, 2),
                ],
                "v": v_flat,
                "t": t_flat,
            }
        )

    payload = {"part_count": len(parts), "triangle_count": total_tris, "parts": parts}
    out_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return {"parts": len(parts), "triangles": total_tris, "bytes": out_path.stat().st_size}


def build_web_assets() -> dict:
    SITE_ASSETS.mkdir(parents=True, exist_ok=True)
    SITE_DOWNLOADS.mkdir(parents=True, exist_ok=True)

    sys.path.insert(0, str(ROOT / "mcad"))
    import voxcard_assembly as vc
    import voxdock_assembly as vd

    m_card = export_web_mesh(vc.all_solids, EXPLODE_Z_CARD, 10.5, SITE_ASSETS / "voxcard_3d.json")
    m_dock = export_web_mesh(vd.all_dock_solids, EXPLODE_Z_DOCK, 7.5, SITE_ASSETS / "voxdock_3d.json")

    # Copy verified visual renders & schematic SVGs
    asset_copies = [
        (ROOT / "ecad/voxcard_main/exports/voxcard_main_pcb_3d.png", SITE_ASSETS / "voxcard_main_pcb_3d.png"),
        (ROOT / "ecad/voxcard_main/exports/voxcard_main_pcb_bottom_3d.png", SITE_ASSETS / "voxcard_main_pcb_bottom_3d.png"),
        (ROOT / "ecad/voxcard_main/exports/voxcard_main.svg", SITE_ASSETS / "voxcard_main_sch.svg"),
        (ROOT / "ecad/voxdock/exports/voxdock_pcb_3d.png", SITE_ASSETS / "voxdock_pcb_3d.png"),
        (ROOT / "ecad/voxdock/exports/voxdock.svg", SITE_ASSETS / "voxdock_sch.svg"),
        (ROOT / "mcad/exports/voxcard_assembly_views.png", SITE_ASSETS / "voxcard_3d_views.png"),
        (ROOT / "mcad/exports/voxcard_assembly_section_views.png", SITE_ASSETS / "voxcard_section_views.png"),
        (ROOT / "mcad/exports/voxcard_exploded_views.png", SITE_ASSETS / "voxcard_exploded_views.png"),
        (ROOT / "mcad/exports/voxdock_assembly_views.png", SITE_ASSETS / "voxdock_3d_views.png"),
        (ROOT / "sim/thermal_fea/exports/voxcard_thermal_contour.png", SITE_ASSETS / "voxcard_thermal_contour.png"),
        (ROOT / "sim/structural_fea/exports/voxcard_static_bending_contour.png", SITE_ASSETS / "voxcard_bending_contour.png"),
        (ROOT / "sim/spice/exports/buck1_vdd1v8_waveforms.png", SITE_ASSETS / "spice_buck1.png"),
        (ROOT / "sim/spice/exports/ldo_avdd1v8_psrr_waveforms.png", SITE_ASSETS / "spice_ldo_psrr.png"),
        (ROOT / "sim/spice/exports/i2c0_400khz_rise_waveforms.png", SITE_ASSETS / "spice_i2c_rise.png"),
    ]
    for src, dst in asset_copies:
        shutil.copy2(src, dst)

    # Export combined BOM JSON for interactive table in site/index.html
    def read_bom(csv_path: Path) -> list[dict]:
        with csv_path.open("r", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    bom_data = {
        "voxcard_main": read_bom(ROOT / "ecad/voxcard_main/voxcard_main_bom.csv"),
        "voxdock": read_bom(ROOT / "ecad/voxdock/voxdock_bom.csv"),
    }
    (SITE_ASSETS / "bom.json").write_text(json.dumps(bom_data, indent=2), encoding="utf-8")

    return {"card_mesh": m_card, "dock_mesh": m_dock}


def build_release_zip() -> dict:
    RELEASES_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = RELEASES_DIR / ZIP_NAME

    # Curated HeyPCB-style open-source release structure (excludes huge binary .frd/.raw dumps
    # which are 100% reproducible via ccx & ngspice from the included .inp & .cir files!)
    mapping: list[tuple[Path, str]] = [
        (ROOT / "README.md", "VoxCard-RevC/README.md"),
        (ROOT / "LICENSE", "VoxCard-RevC/LICENSE"),
        (ROOT / "NOTICE", "VoxCard-RevC/NOTICE"),
        (ROOT / "docs/ARCHITECTURE.md", "VoxCard-RevC/04_Docs_and_Firmware/ARCHITECTURE.md"),
        (ROOT / "docs/ASSEMBLY_GUIDE.md", "VoxCard-RevC/04_Docs_and_Firmware/ASSEMBLY_GUIDE.md"),
        (ROOT / "docs/VERIFICATION_REPORT.md", "VoxCard-RevC/04_Docs_and_Firmware/VERIFICATION_REPORT.md"),
        (ROOT / "docs/LAUNCH_VIDEO_PLAN.md", "VoxCard-RevC/04_Docs_and_Firmware/LAUNCH_VIDEO_PLAN.md"),
        (ROOT / "docs/rev_a_baseline_gate.json", "VoxCard-RevC/04_Docs_and_Firmware/rev_a_baseline_gate.json"),
        (ROOT / "docs/rev_b_quality_gate.json", "VoxCard-RevC/04_Docs_and_Firmware/rev_b_quality_gate.json"),
        (ROOT / "docs/rev_c_quality_gate.json", "VoxCard-RevC/04_Docs_and_Firmware/rev_c_quality_gate.json"),
        (ROOT / "firmware/ARCHITECTURE.md", "VoxCard-RevC/04_Docs_and_Firmware/FIRMWARE_ARCHITECTURE.md"),
        (ROOT / "scripts/pcb_quality_gate.py", "VoxCard-RevC/01_ECAD_KiCad/pcb_quality_gate.py"),
        (ROOT / "scripts/build_rev_c_libs.py", "VoxCard-RevC/01_ECAD_KiCad/build_rev_c_libs.py"),
        (ROOT / "ecad/generate_rev_c.py", "VoxCard-RevC/01_ECAD_KiCad/generate_rev_c.py"),
    ]

    # Add ECAD trees (excluding .kicad_prl user state)
    for board in ("voxcard_main", "voxdock"):
        bdir = ROOT / "ecad" / board
        for p in sorted(bdir.rglob("*")):
            if p.is_file() and p.suffix != ".kicad_prl" and ".DS_Store" not in p.name:
                rel = p.relative_to(ROOT / "ecad")
                mapping.append((p, f"VoxCard-RevC/01_ECAD_KiCad/{rel.as_posix()}"))

    # Add MCAD source scripts & fresh Rev C STEP/STL/SVG/PNG exports (skip obsolete reva duplicates)
    mdir = ROOT / "mcad"
    for p in sorted(mdir.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and ".DS_Store" not in p.name and "_reva_" not in p.name:
            rel = p.relative_to(mdir)
            mapping.append((p, f"VoxCard-RevC/02_MCAD_STEP_STL_Source/{rel.as_posix()}"))

    # Add SPICE & FEA decks + contour/waveform PNGs (skip multi-MB .frd/.raw so ZIP stays compact!)
    sdir = ROOT / "sim"
    for p in sorted(sdir.rglob("*")):
        if p.is_file() and p.suffix not in (".frd", ".raw") and ".DS_Store" not in p.name:
            rel = p.relative_to(sdir)
            mapping.append((p, f"VoxCard-RevC/03_Simulation_SPICE_FEA/{rel.as_posix()}"))

    manifest_entries = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for src, arcname in mapping:
            zf.write(src, arcname)
            manifest_entries.append(
                {
                    "path": arcname,
                    "bytes": src.stat().st_size,
                    "sha256": sha256_file(src),
                }
            )
        manifest = {
            "project": "VoxCard Open-Source Ultra-Slim Magnetic AI Voice Recorder",
            "revision": "Rev C (Proto-1 Build-Ready — 6L 0.80mm POFV + 100% Real IPC-7351 Footprints + FreeRouting 0-DRC)",
            "license": "MIT (original design/code); KiCad library assets CC BY-SA 4.0 + Design Exception",
            "file_count": len(manifest_entries),
            "files": manifest_entries,
        }
        zf.writestr("VoxCard-RevC/MANIFEST.json", json.dumps(manifest, indent=2) + "\n")

    # Sync ZIP to site/downloads/ (remove stale Rev A ZIP from site/downloads) and write zip metadata JSON
    for old_z in SITE_DOWNLOADS.glob("VoxCard-*.zip"):
        if old_z.name != ZIP_NAME:
            old_z.unlink()
    dst_zip = SITE_DOWNLOADS / ZIP_NAME
    shutil.copy2(zip_path, dst_zip)
    zip_info = {
        "filename": ZIP_NAME,
        "size_bytes": zip_path.stat().st_size,
        "size_mb": round(zip_path.stat().st_size / (1024 * 1024), 2),
        "file_count": len(manifest_entries) + 1,
        "sha256": sha256_file(zip_path),
    }
    (SITE_ASSETS / "release_info.json").write_text(json.dumps(zip_info, indent=2) + "\n", encoding="utf-8")
    (RELEASES_DIR / "SHA256SUMS.txt").write_text(f"{zip_info['sha256']}  {ZIP_NAME}\n", encoding="utf-8")

    # Emit offline-safe data_bundle.js so site/index.html works over BOTH file:// and HTTPS GitHub Pages!
    bundle_js = (
        "window.VOXCARD_DATA = {\n"
        f'  cardMesh: {(SITE_ASSETS / "voxcard_3d.json").read_text(encoding="utf-8")},\n'
        f'  dockMesh: {(SITE_ASSETS / "voxdock_3d.json").read_text(encoding="utf-8")},\n'
        f'  bom: {(SITE_ASSETS / "bom.json").read_text(encoding="utf-8")},\n'
        f'  release: {json.dumps(zip_info)}\n'
        "};\n"
    )
    (SITE_ASSETS / "data_bundle.js").write_text(bundle_js, encoding="utf-8")
    return zip_info


if __name__ == "__main__":
    mesh_info = build_web_assets()
    zip_info = build_release_zip()
    print(json.dumps({"meshes": mesh_info, "release_zip": zip_info}, indent=2))
