# VoxCard Rev C (`open-plaud`) — Open-Source Proto-1 Ultra-Slim AI Voice Recorder & Dock

> **Interactive 3D Web Showcase**: https://tsubasakong.github.io/open-plaud/  
> **Latest Release Download (`v0.3.0-rev-c`)**: https://github.com/tsubasakong/open-plaud/releases/tag/v0.3.0-rev-c  
> **Clean-Room Open-Source Hardware (`Rev C — Proto-1 Build-Ready Reference Design`)**  
> Inspired by ultra-slim magnetic card-style AI voice recorders (such as Plaud Note). Independent design — **unaffiliated with Plaud Inc.** or any commercial manufacturer. See [NOTICE](NOTICE) and [LICENSE](LICENSE).

---

## Why VoxCard Rev C?

Most open-source hardware concepts stop at synthetic placeholder footprints or an unverified PCB with no enclosure, RF window, thermal model, or mechanical mating verification. **VoxCard Rev C** closes every Apple Chief Hardware Engineer **Proto-1 EVT bring-up P0 blocker** in a complete, zero-license multidisciplinary open-hardware package built end-to-end with **KiCad 10 + FreeRouting v2.1.0 + Build123d (OpenCASCADE) + Ngspice 47 + Gmsh 5 + CalculiX 2.24**:

| Subsystem | Design Target | Verified Result (Real Kernels) |
| :--- | :--- | :--- |
| **Form Factor** | ISO/IEC 7810 ID-1 credit-card footprint (`85.6 × 54.0 mm`), ultra-slim magnetic mount | **`85.60 × 54.00 × 3.40 mm`** CNC 6061-T6 aluminum shell + inlaid rear MagSafe ring + **dual Top & Bottom PEEK RF windows** |
| **Main ECAD (`voxcard_main`)** | **6-Layer `0.80 mm` JLCPCB free POFV** (`0.30/0.15 mm`), **100% real IPC-7351 / vendor full-pinout footprints** (`95-pad nRF5340 aQFN-94`, `33-pad nPM1300 QFN-32`, `2× W25N04KW WSON-8`, `ST LIS25BA LGA-14`, `2× Top-Port MP34DT06J`, `TI DRV2605L MSOP-10`, `B.Cu J1` pogo + `B.Cu TP1..TP5` SWD) | **KiCad 10 ERC: `0 / 0`**; **DRC: `0` violations / `0` unconnected / `0` parity (`drc_clean: true`)**; **FreeRouting v2.1.0**: `482` segs, `253` POFV/stitching vias (`RF-01: 0`, `RT-34: 0`); **Gerber Gate: `PASS`** (`22` files, `257/257` drills) |
| **Companion Dock (`voxdock`)** | 2-Layer `1.60 mm` FR-4 (`50.0 × 16.0 mm`), **real 16-pin `HRO TYPE-C-31-M-12`** (+ 4 shield slots & 2 NPTH holes) + `SMBJ5.0A` + `USBLC6-2SC6` + **`AP2552W6-7` (`EN#=GND`)** + **X-axis coaxial `J2` pogo** | **KiCad 10 ERC: `0 / 0`**; **DRC: `0` violations / `0` unconnected / `0` parity (`drc_clean: true`)**; **FreeRouting v2.1.0**: `74` segs, `23` vias (`RT-34: 0`); **Gerber Gate: `PASS`** (`16` files, `35/35` drills/slots) |
| **3D MCAD Assemblies** | Multi-body parametric CNC housings, **dual Top+Bottom PEEK RF windows**, `0.80 mm` 6L Z-stackup, **anti-fallout T-flange controls**, **4-point lid shear tabs**, **0.00 mm coaxial dock mating** | **27 solids (VoxCard) + 10 solids (VoxDock)** — **`37/37` valid B-Rep**, **`0` collisions (`0.0 mm³`)**, **`0` floating parts**, **`spatial_audit_passed: true`** |
| **SPICE Power & Signal** | `1.8 V` Buck transient ripple, `75 dB` Analog Mic LDO PSRR, `400 kHz` I2C rise time | **Ngspice 47**: `1.805 V` (`2.69 mVpp` ripple), `-73 dB @ 1 kHz` / `-98 dB @ 1 MHz` PSRR, `83.9 ns` I2C rise (`≤ 300 ns`) |
| **3D Thermal FEA** | Worst-case `0.65 W` 500 mA fast charging via PMIC TIM pad to CNC aluminum lid (`25 °C` ambient) | **CalculiX 2.24 (`45,797` nodes / `23,266` C3D10)**: **`T_max = 28.47 °C`** (`ΔT = +3.47 °C`, well below `43 °C` skin limit) |
| **3D Structural FEA** | `15 N` pocket-bending load on hollow `3.40 mm` CNC 6061-T6 aluminum shell with central thermal rib | **CalculiX 2.24 (`32,572` nodes / `16,425` C3D10)**: `23.06 MPa` von Mises, **`SF = 11.97×`**, `0.186 mm` max deflection |

---

## Rev A → Rev B → Rev C Proto-1 Engineering Progression

| Engineering Milestone / Gate | Rev A (Concept) | Rev B (SI Hardened) | Rev C (Proto-1 Build-Ready) |
| :--- | :---: | :---: | :---: |
| **Main PCB Stackup & Footprints** | 4L `0.60 mm` · Synthetic | 4L `0.60 mm` · Synthetic | **6L `0.80 mm` JLCPCB Free POFV · 100% Real IPC-7351** |
| **Verified BOM Depth (`Card + Dock`)** | `27 + 10` parts | `27 + 10` parts | **`64 + 12` parts (`95p aQFN-94`, `33p QFN-32`, `16p USB-C`)** |
| **Routing Engine** | Grid A* (`882 + 161` segs) | Octilinear Trunk (`198 + 42`) | **FreeRouting v2.1.0 + `0.30/0.15 mm` POFV (`482 + 74` segs)** |
| **KiCad 10 ERC / DRC / Schematic Parity** | `0 / 0 / 62+22` | `0 / 0 / 0` | **`0 / 0 / 0` (`erc_clean` + `drc_clean` on BOTH boards)** |
| **P0 Circuit & Bring-Up Fixes** | No SWD · Top J1 · 2.8V LED | No SWD · Top J1 | **`B.Cu` SWD `TP1..5` · `B.Cu J1` · PMIC `LED0/1` · `EN#=GND` · Side ESD** |
| **RF & Acoustic Coupling** | Top PEEK only · Bottom-port mic | +RF via fence | **Dual Top+Bottom PEEK · 45° Pi-Match · Top-Port `MP34DT06J`** |
| **Mechanical Retention & Dock Mating** | `25+10` solids · Dock J2 90° off | `25+10` solids | **`27+10` solids · T-Flange Keys · Lid Shear Tabs · `0.00 mm` Coaxial Dock** |
| **Gerber/Excellon Gate (`GBR-01`)** | `79 + 17` hits | `129 + 27` hits | **`PASS` (`22+16` files · `257/257` + `35/35` exact drills/slots)** |

---

## Visual Overview (Rev C Real Kernel Renders)

| Main 6-Layer POFV PCB — Top (`voxcard_main`) | Main 6-Layer POFV PCB — Bottom `B.Cu` (`J1` + `TP1..5`) |
| :---: | :---: |
| ![VoxCard Main PCB Top](ecad/voxcard_main/exports/voxcard_main_pcb_3d.png) | ![VoxCard Main PCB Bottom](ecad/voxcard_main/exports/voxcard_main_pcb_bottom_3d.png) |

| Companion USB-C Dock PCB (`voxdock` Rev C) | VoxCard 27-Solid Exploded Z-Stackup (Rev C) |
| :---: | :---: |
| ![VoxDock PCB](ecad/voxdock/exports/voxdock_pcb_3d.png) | ![VoxCard Exploded View](mcad/exports/voxcard_exploded_views.png) |

| CalculiX Thermal FEA (`0.65 W` Charging) | CalculiX Structural Bending FEA (`15 N`) |
| :---: | :---: |
| ![Thermal FEA Contour](sim/thermal_fea/exports/voxcard_thermal_contour.png) | ![Structural FEA Contour](sim/structural_fea/exports/voxcard_static_bending_contour.png) |

---

## Repository Map

```text
open-ai-recorder/
├── README.md                          # Project overview & Rev A->B->C dashboard
├── LICENSE                            # MIT License (original hardware, CAD, scripts, docs)
├── NOTICE                             # Clean-room non-affiliation, Proto-1 Rev C status, KiCad CC BY-SA 4.0 notice
├── docs/
│   ├── ARCHITECTURE.md                # System block diagram, Z-stackup, XY bay datum, BOM, analytical power sizing
│   ├── ASSEMBLY_GUIDE.md              # Step-by-step mechanical assembly, acoustic sealing, RF windows & TIM installation
│   ├── VERIFICATION_REPORT.md         # Consolidated KiCad ERC/DRC, OpenCASCADE B-Rep/DFM, Ngspice & CalculiX FEA report
│   └── rev_{a,b,c}_quality_gate.json  # Quantitative SI/DFM & Gerber audit snapshots across all revisions
├── ecad/
│   ├── generate_rev_c.py              # Reproducible Rev C 6L POFV + FreeRouting v2.1.0 + 0-parity schematic generator
│   ├── voxcard_main/                  # 6-Layer 0.80mm POFV Main PCB (.kicad_sch/.kicad_pcb/.kicad_pro, 24 real FPs, BOM/PnP, exports/)
│   └── voxdock/                       # 2-Layer 1.60mm 16-pin USB-C Magnetic Dock (.kicad_sch/.kicad_pcb/.kicad_pro, 8 real FPs, exports/)
├── scripts/
│   ├── build_rev_c_libs.py            # Extracts official KiCad 10 IPC-7351 + ST datasheet footprints into local .pretty libs
│   ├── pcb_quality_gate.py            # Native KiCad SI/DFM (RT-11..34, L18, RF-01) + Gerber/Excellon (GBR-01) gate
│   └── build_release.py               # Deterministic OpenCASCADE web-mesh & SHA-256 ZIP release packager
├── mcad/
│   ├── voxcard_assembly.py            # Parametric Build123d 27-solid Rev C VoxCard assembly (dual RF windows, T-flanges, shear tabs)
│   ├── voxcard_exploded.py            # Exploded presentation stackup script
│   ├── voxcard_thermal_enclosure.py   # Watertight fused Al-6061 thermal/structural FEA shell
│   ├── voxdock_assembly.py            # Parametric Build123d 10-solid Rev C VoxDock assembly (0.00 mm coaxial Card mating)
│   └── exports/                       # Verified ISO-10303 STEP, STL, SVG, multi-view & quarter-section renders
├── sim/
│   ├── spice/                         # Ngspice 47 decks (.cir) + .raw & waveform plots (Buck1, LDO PSRR, I2C0)
│   ├── thermal_fea/exports/           # CalculiX 2.24 (.inp, .frd, contour PNG) steady-state charging thermal study
│   └── structural_fea/exports/        # CalculiX 2.24 (.inp, .frd, contour PNG) 15 N bending stiffness study
└── firmware/
    └── ARCHITECTURE.md                # Dual-core nRF5340 Zephyr RTOS recording, Opus 16kbps ring-buffer & open AI offload plan
```

---

## Reproducing / Fabricating Proto-1 Locally

1. **Open ECAD in KiCad 10**: Open `ecad/voxcard_main/voxcard_main.kicad_pro` or `ecad/voxdock/voxdock.kicad_pro`. Local `sym-lib-table` and `fp-lib-table` resolve all 100% real IPC-7351 footprints out of the box.
2. **Order Proto-1 PCBs (JLCPCB 6L Free POFV)**:
   - Zip `ecad/voxcard_main/exports/gerbers/` → Select **6-Layer**, **`0.80 mm`**, **ENIG**, **Via-in-Pad POFV (`0.30/0.15 mm` — free on JLCPCB 6L+)**.
   - Zip `ecad/voxdock/exports/gerbers/` → Select **2-Layer**, **`1.60 mm`**, **ENIG / HASL**.
3. **Regenerate From Scratch**:
   - Footprints: `python3 scripts/build_rev_c_libs.py`
   - ECAD + FreeRouting: `/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 ecad/generate_rev_c.py`
   - MCAD STEP/STL: `build123d==0.12.0` on `mcad/voxcard_assembly.py` and `mcad/voxdock_assembly.py`
   - Quality Gate & Simulations: `python3 scripts/pcb_quality_gate.py`, `ngspice -b sim/spice/*.cir`, `ccx sim/*_fea/exports/*.inp`

---

## Bring-Up Caveats (`Unbuilt Rev C` Prototype Notes)

Because **Rev C** is an unbuilt Proto-1 reference design, anyone fabricating physical prototype units should budget standard hardware bring-up for:
- **RF VNA Tuning**: Tune Pi-match values (`C27`, `L3`, `C28`) on a VNA with BOTH Top and Bottom PEEK RF windows installed to match `2450AT18D0100` to `50 Ω` at `2.44 GHz`.
- **Acoustic Chamber Calibration**: Tune `0.20 mm` EPDM gasket compression over Top-Port `MP34DT06J` (`MK1`/`MK2`) and `0.40 mm` Shore 50A silicone elastomer under `U6 LIS25BA` for crisp phone-call bone-conduction SNR.
- **Vacuum-Fixture Thin-Wall CNC**: Bottom tray floor and top lid skin are `0.50 mm` 6061-T6 aluminum (standard ultra-slim consumer electronics vacuum-chuck CNC; `0.30 mm` minimum web behind the inlaid `0.20 mm` rear MagSafe steel groove).
