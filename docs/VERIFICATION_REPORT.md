# VoxCard Rev B — Automated Engineering Verification Report

**Date**: 2026-12-25  
**Toolchain**: Zero-License Open-Source Stack — KiCad `10.0.8`, Build123d `0.12.0` / OpenCASCADE `7.9.3.1.1`, Ngspice `47`, Gmsh `5.0.0`, CalculiX `2.24` (Native ARM64), plus `scripts/pcb_quality_gate.py`.  
**Integrity Standard**: `STRICT_REAL_SOLVE = True` (all metrics computed directly by native kernels; zero synthetic numbers).

---

## 1. ECAD Verification (`kicad-cli 10.0.8` + `pcb_quality_gate.py`)

| Board | Layers & Thickness | Footprints / Nets / Tracks / Vias | ERC Errors / Warnings | DRC Violations / Unconnected / Sch Parity | Quality Gate (`RT-11..34, L18, RF-01`) | Gerber/Drill Gate (`GBR-01`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`voxcard_main` (Rev B)** | 4L, `0.60 mm` (`37×48 mm`) | `31` / `160` / `198` / `125` | **`0` / `0`** (`erc_clean: true`) | **`0` / `0` / `0`** (`drc_clean: true`) | **`100.0 / 100`** (`0` issues) | **`PASS`** (`20` files, `129/129` drills) |
| **`voxdock` (Rev B)** | 2L, `1.60 mm` (`50×16 mm`) | `12` / `45` / `42` / `21` | **`0` / `0`** (`erc_clean: true`) | **`0` / `0` / `0`** (`drc_clean: true`) | **`100.0 / 100`** (`0` issues) | **`PASS`** (`16` files, `27/27` drills) |

### Rev A → Rev B Quantitative PCB Quality & SI Delta
Measured with identical native KiCad S-expression + Gerber/Excellon rule criteria (`docs/rev_a_baseline_gate.json` vs `docs/rev_b_quality_gate.json`):
- **`voxcard_main`**: Quality score **`0.0 → 100.0`**, total routing/SI issues **`1,136 → 0`** (`RT-11: 104→0`, `RT-11B: 12→0`, `RT-25: 490→0`, `RT-26: 467→0`, `RT-31: 31→0`, `L18: 32→0`), copper track segment count reduced **`882 → 198` (`-77.6%`)**, schematic-to-PCB parity warnings reduced **`62 → 0`**.
- **`voxdock`**: Quality score **`0.0 → 100.0`**, total routing/SI issues **`167 → 0`** (`RT-11: 31→0`, `RT-25: 62→0`, `RT-26: 64→0`, `RT-31: 8→0`, `L18: 2→0`), track segment count reduced **`161 → 42` (`-73.9%`)**, schematic-to-PCB parity warnings reduced **`22 → 0`**.

### Key Electrical Audits Passed
- Solid `In1.Cu` GND reference plane + stitched outer `F.Cu` & `B.Cu` GND pours + `In2.Cu` `VDD_1V8` power pour, all strictly excluding the multi-layer copper-free RF keepout beneath `ANT1 (2450AT18D0100)` and flanked by a `<= 2.0 mm` pitch grounded RF boundary via fence.
- Every signal layer-transition via is paired with a companion `L18` GND return stitching via within `<= 0.94 mm` (verifiably stitched across `>= 2` copper layers, `0` dangling vias).
- Unified `1.8 V` digital signal domain (`nRF5340`, `2× W25N04KW`, `2× ICS-41350`, `LIS25BA`) — zero level-shifter or back-powering hazards.
- Dual-layer ESD/surge protection (`USBLC6-2SC6` on both card & dock + `SMBJ5.0A` + `AP2552` `500 mA` current-limit switch on dock).
- Self-contained project-local symbol (`*.kicad_sym` + `sym-lib-table`) and footprint (`*.pretty` + `fp-lib-table`) libraries with `0` schematic-parity mismatches.

---

## 2. MCAD B-Rep, Spatial & CNC DFM Verification (`Build123d 0.12.0` / `OCCT 7.9.3`)

| Assembly | Envelope (mm) | Solids | Valid B-Rep | Colliding Pairs | Floating Parts | Enclosure Contained | Spatial Audit |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`voxcard_reva_assembly.step`** | `85.60 × 54.00 × 3.40` | `25` | **`25/25` (`true`)** | **`0`** (`0.0 mm³`) | **`0`** (1 component) | **`true`** (`0` protrusions) | **`PASS`** |
| **`voxdock_reva_assembly.step`** | `58.00 × 22.00 × 9.50` | `10` | **`10/10` (`true`)** | **`0`** (`0.0 mm³`) | **`0`** (1 component) | **`true`** (`0` protrusions) | **`PASS`** |
| **`voxcard_thermal_shell.step`** | `85.60 × 54.00 × 3.40` | `1` | **`true`** (watertight) | N/A | N/A | N/A | **Manifold (`0` boundary edges)** |

### CNC DFM Triage & Remediation Log
- **Defect Caught & Fixed (Rev A Pass-1 → Pass-2)**: Initial `gemcad_check_step(process="cnc")` flagged a `0.275 mm` thin aluminum bridge above the side Record Button cutout on `Bottom_Tray_Al6061`. Remediated by converting both `+X` wall control apertures into **open-top CNC U-notches** cleanly capped by `Top_Lid_Al6061` at `Z = 2.90 mm`.
- **Intentional Thin-Wall Process Classifications**: `0.50 mm` aluminum top/bottom skins use vacuum-fixture micro-CNC tooling (`min_wall_mm = 0.45 mm`); non-CNC internal components (`0.20 mm` etched ferritic MagSafe ring, `0.32 mm` die-cut EPDM acoustic gaskets, `0.40 mm` PORON cushion, `0.45 mm` silicone TIM pad, `0.60 mm` FR-4 PCB) are die-cut/etched/PCB processes rather than milled aluminum.

---

## 3. Analog & Power SPICE Verification (`Ngspice 47`)

| Deck | Operating Point & Assumptions | Simulated Result (`ngspice -b`) | Engineering Target | Status |
| :--- | :--- | :--- | :--- | :---: |
| `buck1_vdd1v8.cir` | `3.7 V → 1.8 V`, `200 mA` burst, `2 MHz`, `2.2 µH` (`115 mΩ` DCR), `7 µF` eff. X5R | `Vout = 1.8047 V`, **`Vrip = 2.69 mVpp`**, `I_peak = 0.304 A` (`7.9×` < `2.4 A` `I_sat`) | `≤ 20 mVpp`, `I_sat ≥ 1.25·I_peak` | **PASS** |
| `ldo_avdd1v8_psrr.cir` | `TPS7A2018` (`2.8 V → 1.8 V`, `50 mA` mics/VPU, `4.7 µF` Cout, `50 mΩ` ESR) | **`-72.95 dB` @ 1 kHz**, **`-83.19 dB` @ 100 kHz**, **`-97.58 dB` @ 1 MHz`** | `≥ 60 dB` audio band, `≤ 1 mVpp` out ripple | **PASS** |
| `i2c0_400khz_rise.cir` | `VDD = 1.8 V`, `R_p = 2.2 kΩ`, `C_bus = 45 pF` (4 ICs on I2C0) | **`t_rise = 83.90 ns`** (`30%→70%`), `V_OL = 8.14 mV` | `≤ 300 ns` (400 kHz Fast-Mode) | **PASS** |

---

## 4. 3D Finite-Element Thermal & Structural Verification (`Gmsh 5.0.0` + `CalculiX 2.24`)

### 4.1 Steady-State 3D Thermal FEA — Worst-Case 500 mA Fast Charging (`voxcard_thermal.inp`)
- **Mesh**: `45,797` nodes, `23,266` quadratic `C3D10` tetrahedral elements, `0` solver warnings.
- **Material & BCs**: 6061-T6 Aluminum (`k = 167 W/(m·K)`), `0.65 W` area-weighted `*DFLUX` applied over exact `5.0 × 5.0 mm` (`25.0 mm²`) `U2 nPM1300` TIM pad footprint on inner lid roof, `*FILM` natural air convection (`h = 12 W/(m²·K)`, `T_amb = 25.0 °C`) on `14,942` exterior faces, plus docked aluminum cradle heat sink (`25.0 °C`) at `-Y` dock contact.
- **Results**:
  - **Peak Enclosure Temperature**: **`28.47 °C`** (`ΔT = +3.47 °C` above `25.0 °C` ambient) — **14.5 °C margin below IEC 62368-1 `43 °C` continuous skin-contact limit**.
  - **First-Principles Free-Air Bound (Un-Docked Conservative Estimate)**: Without dock conductive sink (`Q / (h·A) = 0.65 W / (12 W/m²K × 0.0092 m²)`), uniform steady-state rise is `~5.9 °C` → `~31–34 °C` peak at `25 °C` ambient (`~46 °C` at `40 °C` hot pocket ambient, where firmware `nPM1300` NTC loop throttles charge current above `42 °C`).

### 4.2 Static 3D Pocket-Bending Structural FEA (`voxcard_static_bending.inp`)
- **Mesh**: `32,572` nodes, `16,425` quadratic `C3D10` tetrahedral elements, `0` solver warnings.
- **Material & BCs**: 6061-T6 Aluminum (`E = 68,900 MPa`, `ν = 0.33`, `σ_y = 276 MPa`), cantilevered `-X` edge fixed, `15.0 N` total normal load across `+Z` face.
- **Results (`fea_trust = trusted`, `force_error_pct = 0.0%`)**:
  - **Max von Mises Stress**: **`23.06 MPa`** → **`Safety Factor = 11.97×`** against yield.
  - **Max Deflection**: **`0.186 mm`** (< `0.40 mm` PORON battery swelling gap → zero mechanical pinch on LiPo pouch cell).
