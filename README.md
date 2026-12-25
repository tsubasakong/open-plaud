# VoxCard Rev A (`open-plaud`) — Open-Source Ultra-Slim Magnetic AI Voice Recorder & Dock

> **Interactive 3D Web Showcase**: https://tsubasakong.github.io/open-plaud/  
> **Release Download (`v0.1.0-rev-a`)**: https://github.com/tsubasakong/open-plaud/releases/tag/v0.1.0-rev-a  
> **Clean-Room Open-Source Hardware Concept (`Rev A — Unbuilt Reference Design`)**  
> Inspired by ultra-slim magnetic card-style AI voice recorders (such as Plaud Note). Independent design — **unaffiliated with Plaud Inc.** or any commercial manufacturer. See [NOTICE](NOTICE) and [LICENSE](LICENSE).

---

## Why VoxCard?

Most open-source hardware concepts stop at an unrouted schematic or a bare PCB without an enclosure, thermal model, or power verification. **VoxCard Rev A** ships as a complete, coupled, zero-license multidisciplinary open-hardware package built end-to-end with **KiCad 10 + Build123d (OpenCASCADE) + Ngspice 47 + Gmsh 5 + CalculiX 2.24**:

| Subsystem | Design Target | Verified Result (Real Kernels) |
| :--- | :--- | :--- |
| **Form Factor** | ISO/IEC 7810 ID-1 credit-card footprint (`85.6 × 54.0 mm`), ultra-slim magnetic mount | **`85.60 × 54.00 × 3.40 mm`** CNC 6061-T6 aluminum shell + inlaid rear MagSafe coupling ring |
| **Main ECAD (`voxcard_main`)** | 4-Layer `0.60 mm` FR-4 (`37.0 × 48.0 mm`), `nRF5340` + `nPM1300` + `1 GB` QSPI NAND + `2× ICS-41350` + `LIS25BA` VPU | **KiCad 10 ERC: 0 errors / 0 warnings**; **DRC: 0 violations / 0 unconnected**; Gerbers + STEP + BOM/PnP |
| **Companion Dock (`voxdock`)** | 2-Layer `1.60 mm` FR-4 (`50.0 × 16.0 mm`), USB-C 2.0 + ESD + `500 mA` load switch + 4-pin magnetic pogo | **KiCad 10 ERC: 0 errors / 0 warnings**; **DRC: 0 violations / 0 unconnected**; Gerbers + STEP + BOM/PnP |
| **3D MCAD Assemblies** | Multi-body parametric CNC housings, PEEK RF window, acoustic gaskets, TIM pad, battery swelling gap | **25 solids (VoxCard) + 10 solids (VoxDock)** — `is_valid_brep: true`, **0 collisions**, **0 floating parts**, **`spatial_audit_passed: true`** |
| **SPICE Power & Signal** | `1.8 V` Buck transient ripple, `75 dB` Analog Mic LDO PSRR, `400 kHz` I2C rise time | **Ngspice 47**: `1.805 V` (`2.69 mVpp` ripple), `-73 dB @ 1 kHz` / `-98 dB @ 1 MHz` PSRR, `83.9 ns` I2C rise (`≤ 300 ns`) |
| **3D Thermal FEA** | Worst-case `0.65 W` 500 mA fast charging via PMIC TIM pad to CNC aluminum lid (`25 °C` ambient) | **CalculiX 2.24 (`45,797` nodes / `23,266` C3D10)**: **`T_max = 28.47 °C`** (`ΔT = +3.47 °C`, well below `43 °C` skin limit) |
| **3D Structural FEA** | `15 N` pocket-bending load on hollow `3.40 mm` CNC 6061-T6 aluminum shell with central thermal rib | **CalculiX 2.24 (`32,572` nodes / `16,425` C3D10)**: `23.06 MPa` von Mises, **`SF = 11.97×`**, `0.186 mm` max deflection |

---

## Visual Overview

| Main 4-Layer PCB (`voxcard_main`) | Companion USB-C Dock PCB (`voxdock`) |
| :---: | :---: |
| ![VoxCard Main PCB](ecad/voxcard_main/exports/voxcard_main_pcb_3d.png) | ![VoxDock PCB](ecad/voxdock/exports/voxdock_pcb_3d.png) |

| VoxCard 3D CNC Assembly | Exploded Z-Stackup |
| :---: | :---: |
| ![VoxCard 3D Assembly](mcad/exports/voxcard_reva_assembly_views.png) | ![VoxCard Exploded View](mcad/exports/voxcard_reva_exploded_views.png) |

| CalculiX Thermal FEA (`0.65 W` Charging) | CalculiX Structural Bending FEA (`15 N`) |
| :---: | :---: |
| ![Thermal FEA Contour](sim/thermal_fea/exports/voxcard_thermal_contour.png) | ![Structural FEA Contour](sim/structural_fea/exports/voxcard_static_bending_contour.png) |

---

## Repository Map

```text
open-ai-recorder/
├── README.md                          # Project overview & verification dashboard
├── LICENSE                            # MIT License (original hardware, CAD, scripts, docs)
├── NOTICE                             # Clean-room non-affiliation, unbuilt Rev A status, KiCad CC BY-SA 4.0 notice
├── docs/
│   ├── ARCHITECTURE.md                # System block diagram, Z-stackup, XY bay datum, BOM, analytical power sizing
│   ├── ASSEMBLY_GUIDE.md              # Step-by-step mechanical assembly, acoustic sealing, RF window & TIM installation
│   ├── VERIFICATION_REPORT.md         # Consolidated KiCad ERC/DRC, OpenCASCADE B-Rep/DFM, Ngspice & CalculiX FEA report
│   └── LAUNCH_VIDEO_PLAN.md           # 30s 9:16 launch film script & shot list for Launch Video Studio
├── ecad/
│   ├── generate_ecad.py               # Reproducible KiCad 10 generator + collision-free octilinear A* router
│   ├── voxcard_main/                  # 4-Layer 0.60mm Main PCB (.kicad_sch/.kicad_pcb/.kicad_pro, local libs, BOM/PnP, exports/)
│   └── voxdock/                       # 2-Layer 1.60mm Magnetic USB-C Dock (.kicad_sch/.kicad_pcb/.kicad_pro, local libs, BOM/PnP, exports/)
├── mcad/
│   ├── voxcard_assembly.py            # Parametric Build123d 25-solid VoxCard assembly (synchronized to KiCad datum)
│   ├── voxcard_exploded.py            # Exploded presentation stackup script
│   ├── voxcard_thermal_enclosure.py   # Watertight fused Al-6061 thermal/structural FEA shell
│   ├── voxdock_assembly.py            # Parametric Build123d 10-solid VoxDock assembly
│   └── exports/                       # Verified ISO-10303 STEP, STL, SVG, multi-view & quarter-section renders
├── sim/
│   ├── spice/                         # Ngspice 47 decks (.cir) + .raw & waveform plots (Buck1, LDO PSRR, I2C0)
│   ├── thermal_fea/exports/           # CalculiX 2.24 (.inp, .frd, contour PNG) steady-state charging thermal study
│   └── structural_fea/exports/        # CalculiX 2.24 (.inp, .frd, contour PNG) 15 N bending stiffness study
└── firmware/
    └── ARCHITECTURE.md                # Dual-core nRF5340 Zephyr RTOS recording, Opus 16kbps ring-buffer & open AI offload plan
```

---

## Reproducing / Forking Locally

1. **Open ECAD in KiCad 8/9/10**: Open `ecad/voxcard_main/voxcard_main.kicad_pro` or `ecad/voxdock/voxdock.kicad_pro`. Local `sym-lib-table` and `fp-lib-table` are bundled so all symbols and footprints resolve out of the box.
2. **Regenerate Parametric 3D CAD**: Run `mcad/voxcard_assembly.py` or `mcad/voxdock_assembly.py` using `build123d==0.12.0` + `cadquery-ocp==7.9.3.1.1`. All coordinates derive from named parametric constants at the top of each file.
3. **Re-run Simulations**:
   - SPICE: `ngspice -b sim/spice/buck1_vdd1v8.cir` (and `ldo_avdd1v8_psrr.cir`, `i2c0_400khz_rise.cir`)
   - FEA: `ccx sim/thermal_fea/exports/voxcard_thermal` and `ccx sim/structural_fea/exports/voxcard_static_bending`

---

## Bring-Up Caveats (`Rev A -> Rev B` Roadmap)

Because **Rev A** is an unbuilt reference design, anyone fabricating prototype units should budget engineering bring-up for:
- **RF VNA Tuning**: Populate `L3` (and optional shunt Pi pads) on a VNA with the PEEK RF window installed to match `2450AT18D0100` to `50 Ω` at `2.44 GHz`.
- **Acoustic Chamber Calibration**: Tune EPDM gasket compression (`0.32 mm` nominal) over `MK1`/`MK2` and silicone elastomer Shore hardness (`~50A`) under `U6 LIS25BA` for crisp phone-call bone-conduction SNR.
- **Vacuum-Fixture Thin-Wall CNC**: Bottom tray floor and top lid skin are `0.50 mm` 6061-T6 aluminum (standard ultra-slim consumer electronics vacuum-chuck CNC; `0.30 mm` minimum web behind the inlaid `0.20 mm` rear MagSafe steel groove).
