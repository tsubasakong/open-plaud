# VoxCard Rev A — Clean-Room Hardware Architecture & Engineering Specification

> **Status**: `Rev A — Unbuilt Reference Design` (Automated KiCad ERC/DRC, OpenCASCADE B-Rep/DFM, Ngspice Power/PSRR/I2C, and CalculiX Thermal FEA verified).
> **License**: MIT (Original ECAD/MCAD/Sim/Docs); KiCad standard library assets remain CC BY-SA 4.0 + Design Exception (see `../NOTICE`).

---

## 1. Product Concept & Industrial Design Differentiation

**VoxCard** is an independent, open-source, ultra-slim magnetic AI voice recorder system consisting of two matched hardware assemblies:

1. **VoxCard Main Unit (`85.6 × 54.0 × 3.40 mm`, ISO/IEC 7810 ID-1 credit-card footprint)**
   - **Original ID Language**: Bead-blasted CNC 6061-T6 aluminum unibody tray + flush stepped top cover with `0.35 mm × 45°` perimeter chamfers, a corner-inlaid **PEEK RF & Status Window (`18.0 × 12.0 mm`)** on the `+X/+Y` quadrant (eliminating Faraday attenuation of the 2.4 GHz chip antenna), dual top-edge acoustic slots, a tactile 2-position mode slider (`Ambient Meeting` vs `Phone-Back Bone-Conduction`), and an inlaid rear magnetic coupling ring (`Ø48 mm OD × Ø40 mm ID × 0.35 mm`) for direct MagSafe attachment without a bulky case.
   - **Why `3.40 mm` thickness (vs `2.99 mm` commercial extreme)?** Adding `0.41 mm` of Z-budget lets the design use **standard JLCPCB/PCBWay 4-layer `0.60 mm` FR-4 PCBs**, **WSON-8 `1.27 mm` pitch QSPI NAND** (zero HDI blind/buried microvias), an off-the-shelf `2.00 mm` pouch LiPo with a **`0.40 mm` (20%) battery swelling margin**, and a `0.45 mm` silicone TIM bridge from the PMIC directly to the CNC aluminum lid for passive heat spreading during 500 mA fast charging.

2. **VoxDock Companion Magnetic USB-C Dock (`58.0 × 22.0 × 9.50 mm`)**
   - CNC 6061-T6 aluminum base + elastomer cradle + 2-layer `1.60 mm` FR-4 PCB (`50.0 × 16.0 mm`).
   - USB-C 2.0 receptacle (`5.1 kΩ` CC1/CC2), ESD/TVS protection (`USBLC6-2SC6`), 500 mA VBUS protection, dual charge/ready LEDs, keyed N-S `Ø4.0 × 2.0 mm` N52 magnets, and 4 spring-loaded pogo pins (`VBUS_5V`, `USB_D-`, `USB_D+`, `GND`) enabling both **~1.1 hr fast charging** and **direct USB 2.0 high-speed audio offload**.

---

## 2. Coordinate Frame & Master Mechanical Z-Stackup

All CAD, ECAD, and FEA artifacts share one unified right-handed Cartesian datum:
- Origin `(0, 0, 0)` at the **center of the bottom exterior face** of the VoxCard enclosure:
  - `X ∈ [-42.80, +42.80]` (`85.60 mm` length)
  - `Y ∈ [-27.00, +27.00]` (`54.00 mm` width)
  - `Z ∈ [0.00, +3.40]` (`3.40 mm` total thickness)

### 2.1 Side-by-Side Internal Cavity Allocation (`X` Partitioning)

| Bay / Zone | X Range (mm) | Y Range (mm) | Contents | Engineering Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Battery Bay** | `-40.80 .. +1.20` | `-14.50 .. +25.00` | `203840` HV LiPo Pouch (`40.0 × 38.0 × 2.00 mm`, `380–400 mAh`) | Isolates LiPo from tall ICs; `0.40 mm` Z swelling gap |
| **Actuator & Dock Bay** | `-40.80 .. +1.20` | `-25.00 .. -15.50` | `Ø8.0 × 2.0 mm` Coin LRA Haptic Motor + 2× `Ø4.0 × 1.5 mm` N52 Dock Magnets + 4-pin Pogo Contact Pad Interface | Keeps magnetic flux away from inductors/VPU; recessed `-Y` dock interface |
| **Structural Thermal Rib** | `+1.20 .. +2.70` | `-25.00 .. +25.00` | `1.50 mm` CNC 6061-T6 partition rib (with `6.0 mm` battery tab pass-through at `Y ∈ [-2.0, +4.0]`) | Prevents card bending onto LiPo + conducts PMIC heat to shell |
| **Main PCB Bay** | `+2.70 .. +40.80` | `-25.00 .. +25.00` | 4-Layer `0.60 mm` FR-4 PCB (`37.0 × 48.0 mm`, centered at `X = +21.75, Y = 0.0`) | Hosts SoC, PMIC, 2× QSPI NAND, 2× MEMS Mics, VPU, RF Antenna |
| **PEEK RF Window** | `+22.80 .. +40.80` | `+13.00 .. +25.00` | `18.0 × 12.0 × 0.50 mm` PEEK lid inlay ($\varepsilon_r \approx 3.2$) over copper-free PCB RF corner | Unobstructed 2.4 GHz BLE radiation & RGB LED status light-pipe |

### 2.2 Precision Z-Axis Stackup (`Z = 0.00 → 3.40 mm`)

| Layer (Bottom → Top) | Battery Bay Z (mm) | PCB Bay Z (mm) | Thickness (mm) | Material / Notes |
| :--- | :--- | :--- | :--- | :--- |
| Rear Magnetic Coupling Ring (inlaid flush) | `0.00 .. 0.35` (annulus `R20..24`) | — | `0.35` | High-$\mu$ ferritic steel ring inlaid in machined rear groove + `0.10 mm` PET wear film |
| CNC Bottom Tray Floor | `0.00 .. 0.45` | `0.00 .. 0.50` | `0.45 / 0.50` | 6061-T6 Aluminum; `0.50 mm` integral standoffs in PCB bay reach `Z = 1.00` |
| PSA Tape / Bottom-Side Clearance | `0.45 .. 0.55` (PSA) | `0.50 .. 1.00` | `0.10 / 0.50` | PCB bottom holds only `0402` passives (`0.35 mm`) & VPU `0.50 mm` silicone acoustic coupler |
| LiPo Cell / 4-Layer PCB | `0.55 .. 2.55` (`2.00 mm` LiPo) | `1.00 .. 1.60` (`0.60 mm` FR-4) | `2.00 / 0.60` | 4-layer stack: `L1 Sig / L2 Solid GND / L3 PWR+Audio / L4 Sig` |
| Top Clearance / Components | `2.55 .. 2.95` (PORON swelling gap) | `1.60 .. 2.90` (`1.30 mm` max IC) | `0.40 / 1.30` | Max IC height `1.10 mm` (chip ant), `0.98 mm` (MEMS), `0.85 mm` (nRF5340/nPM1300) + `0.45 mm` TIM on PMIC |
| CNC Top Lid / PEEK RF Window | `2.95 .. 3.40` | `2.90 .. 3.40` | `0.45 / 0.50` | 6061-T6 Al lid with stepped rabbet seam & PEEK inlay over RF keepout |
| **Total Stackup** | **`3.40 mm`** | **`3.40 mm`** | **`3.40 mm`** | **Zero interference; ≥ 0.20 mm clearance on all ICs** |

---

## 3. Electronics Architecture & Unified `1.8 V` Signal Domain

### 3.1 Block Diagram

```
                        +-------------------+
 [4-Pin Magnetic Pogo]  |  nPM1300 PMIC     |---- BUCK1 (1.8V, 200mA) ---> VDD_1V8 (SoC, Flash, Digital I/O)
  VBUS_5V / D- / D+ /   |  - 500mA LiPo Chg |---- BUCK2 (2.8V, 250mA) ---> VDD_2V8 (LRA Driver, LED, LDO In)
  GND  + USBLC6 ESD --->|  - Fuel Gauge ADC |                                    |
                        |  - I2C0 Control   |                            [TPS7A2018 LDO] (75dB PSRR)
                        +---------+---------+                                    v
                                  | VBAT (3.85V / 400mAh + 10k NTC)     AVDD_1V8_MIC (Low-Noise Analog)
                                  v                                              |
                        +-------------------+       PDM_CLK / PDM_DATA   +-------+-------+
  [2.4GHz Chip Ant] <---|   nRF5340-QKAA    |<---------------------------| 2x ICS-41350  | (Ambient Stereo/Beamform)
  (Pi Matching Net)     | Dual-Core Arm M33 |       I2S/TDM (24kHz)      +---------------+
  [32MHz + 32.768kHz]   | - App Core 128MHz |<---------------------------| ST LIS25BA    | (Phone-Back Bone VPU)
                        | - Net Core BLE5.4 |       QSPI (96MHz, 1.8V)   +---------------+
  [Rec Button + Mode] ->| - USB 2.0 FS PHY  |<=========================> | 2x W25N04KW   | (1 GB = ~140h Opus)
  [Slide Switch]        | - I2C0 (400kHz)   |<----> [DRV2605L Haptic]    +---------------+
                        +-------------------+       + [RGB Status LED]
```

### 3.2 Key Design Choices & Tradeoffs

1. **Unified `1.8 V` Digital Domain**: Selecting `W25N04KW` (`1.8 V` QSPI NAND) + `ICS-41350` (`1.8 V` PDM) + `LIS25BA` (`1.8 V` TDM) + `nRF5340` (`1.8 V` I/O) eliminates all level shifters and back-powering hazards.
2. **2× WSON-8 QSPI NAND (`1 GB` total) vs FBGA-153 eMMC**:
   - `16 kbps` wideband Opus voice = `7.2 MB/hr`. `1 GB` holds **`~140 hours`** of recordings (`4.5×` single-charge battery life).
   - `WSON-8` (`1.27 mm` pitch) routes cleanly on a low-cost 4-layer `0.60 mm` JLCPCB board (`0.20 / 0.40 mm` standard through-vias) without expensive HDI blind/buried vias.
3. **Dual-Mode Acoustic Isolation**:
   - **Mode 0 (Ambient Meeting)**: Dual top-port `ICS-41350` PDM MEMS microphones spaced `36.0 mm` apart along the `+Y` top edge (`X = +10.0` and `X = +34.0`? Placed at `X = +8.0` and `X = +22.0`, clear of the `+X/+Y` RF window, spacing `14.0 mm` — or along the `Y` axis at `Y = +19.0` and `Y = -19.0` for a **`38.0 mm` acoustic baseline** for superior beamforming!). Let's place `MIC1` at `(X = +8.5, Y = +20.0)` and `MIC2` at `(X = +8.5, Y = -20.0)` — **`40.0 mm` end-fire/broadside baseline**, completely clear of the `+X/+Y` RF antenna corner!
   - **Mode 1 (Phone-Back Call Recording)**: Mechanical slide switch (`SW_MODE`) interrupts `nRF5340` to engage `ST LIS25BA` wideband bone-conduction accelerometer (`2.4 kHz` voice band), mechanically bonded to the `-Z` bottom aluminum skin via a `0.50 mm` high-durometer silicone elastomer pad so phone earpiece/chassis vibrations transfer cleanly while rejecting room noise.
4. **Power & Runtime Budget (`380–400 mAh`, `1.48 Wh` nominal)**:
   - Deep sleep (System OFF / RTC + button wake): `< 3 µA` → **> 60 days standby**.
   - Active Ambient Recording (nRF5340 App Core @ 64 MHz running Opus @ 16 kbps, 2× PDM mics, periodic QSPI burst write, BLE advertising slow): `~11.5 mA` avg (`~42 mW`) → **~33 hours continuous recording**.
   - Fast Charging on VoxDock (`5 V`, `500 mA` CC / `4.35 V` CV, linear/switch PMIC loss): peak PMIC + path heat dissipation `P_heat ≈ 0.65 W` worst case during CC onset (`5.0 V → 3.5 V` @ `430 mA` linear/buck charger loss) — verified in CalculiX Thermal FEA against the `<= 43 °C` IEC 62368-1 skin-contact comfort limit!

---

## 4. Verified Component BOM (Main Board + Companion Dock)

### 4.1 VoxCard Main PCB (`voxcard_main`, 4-Layer `0.60 mm` FR-4, `37.0 × 48.0 mm`)

| RefDes | Part / MPN | Function | Package | Height (mm) | Est. Unit Cost (USD, 100+) |
| :--- | :--- | :--- | :--- | :---: | :---: |
| `U1` | Nordic `nRF5340-QKAA-R` | Dual-core Arm Cortex-M33 SoC + BLE 5.4 + USB 2.0 | aQFN-94 (`7×7`) | `0.85` | `$4.60` |
| `U2` | Nordic `nPM1300-QEAA-R` | PMIC: 800mA LiPo Charger, 2× Buck, Fuel Gauge, I2C | QFN-32 (`5×5`) | `0.85` | `$2.45` |
| `U3`, `U4` | Winbond `W25N04KWZEIR` | 4 Gbit (512 MB) 1.8V QSPI NAND Flash (×2 = 1 GB) | WSON-8 (`8×6`) | `0.80` | `$2.10 × 2` |
| `U5` | TI `TPS7A2018PDBVR` | 1.8V 300mA Ultra-Low-Noise LDO (`75 dB` PSRR) | SOT-23-5 | `1.10` | `$0.35` |
| `U6` | ST `LIS25BA` | Wideband Bone-Conduction Voice Pickup Unit (VPU) | LGA-14 (`2.5×2.5`) | `0.86` | `$1.65` |
| `U7` | TI `DRV2605LYZFR` | I2C LRA/ERM Haptic Actuator Driver | DSBGA-9 / VSSOP-10 | `0.62` | `$1.10` |
| `U8` | ST `USBLC6-2SC6` | Low-Cap USB 2.0 + VBUS ESD/TVS Protection | SOT-23-6 | `1.10` | `$0.18` |
| `MK1`, `MK2` | TDK `ICS-41350` | Top/Bottom-Port Digital PDM MEMS Microphone | LGA-5 (`3.5×2.65`) | `0.98` | `$0.95 × 2` |
| `ANT1` | Johanson `2450AT18D0100` | 2.4 GHz Ceramic Chip Antenna | `3.2 × 1.6` | `1.10` | `$0.35` |
| `L1`, `L2` | Murata `DFE201610E-2R2M` | `2.2 µH` Molded Power Inductor ($I_{sat}=2.4\text{ A}$) | `2016` (`2.0×1.6`) | `1.00` | `$0.22 × 2` |
| `Y1`, `Y2` | Epson `FA-128 32MHz` + `FC-12M 32.768kHz` | Main RF & RTC Crystals | `2016` / `2012` | `0.55` | `$0.30 × 2` |
| `SW1`, `SW2` | Alps `SKRPABE010` + `SSSA212000` | Tactile Record Button + 2-Pos Mode Slide Switch | SMD Side-Actuated | `1.20` | `$0.40 × 2` |
| `D1` | Kingbright `APHB1608LZGKSURKC` | Dual-Color / RGB Low-Current Status LED | `0603` | `0.50` | `$0.15` |
| `J1`, `J2` | 4-Pin Gold Pogo Target Pads + 3-Pin LiPo/NTC Pads | Dock Interface (`VBUS, D-, D+, GND`) + Battery Tab | PCB Castellation/Pad | `0.00` | `$0.00` |
| `Passives` | `0402` MLCCs (`10 µF`, `4.7 µF`, `100 nF`) & `1%` Resistors | Decoupling, Pi-Matching, `2.2 kΩ` I2C Pull-ups, VBUS Div | `0402` / `0603` | `0.55` | `~$0.85` |

### 4.2 VoxDock Companion Charging & Offload Dock (`voxdock`, 2-Layer `1.60 mm` FR-4, `50.0 × 16.0 mm`)

| RefDes | Part / MPN | Function | Package | Est. Cost |
| :--- | :--- | :--- | :--- | :---: |
| `J1` | HRO `TYPE-C-31-M-12` | 16-Pin USB-C 2.0 Receptacle (`5.1 kΩ` CC1/CC2) | Mid/Top-Mount SMD | `$0.25` |
| `U1` | ST `USBLC6-2SC6` | USB 2.0 ESD/TVS Array | SOT-23-6 | `$0.18` |
| `U2` | Diodes `AP2552W6-7` | `500 mA` Precision Current-Limit Load Switch | SOT-26 | `$0.30` |
| `D1` | Littlefuse `SMBJ5.0A` | VBUS Surge TVS Diode (`Vrwm=5.0 V`, `Vcl=9.2 V`) | SMB | `$0.12` |
| `J2` | Mill-Max `0908-0-15-20-75-14-11-0` (×4) | Spring-Loaded Gold Pogo Pins (`2.54 mm` pitch) | SMD Pogo | `$1.60` |
| `D2`, `D3` | `0603` Amber / Emerald LEDs | VBUS Power & Active Load Indicators | `0603` | `$0.08` |

---

## 5. Analytical Power Sizing Verification (Pre-SPICE Bounds)

All power rails and analog interfaces were sized via `gemcad_power_and_spice_calc` prior to schematic capture:

| Rail / Subcircuit | Spec | Calculated Value | Limit / Margin | Status |
| :--- | :--- | :--- | :--- | :---: |
| **BUCK1 (`VDD_1V8`)** | `3.7 V → 1.8 V`, `200 mA`, `2 MHz`, `2.2 µH`, `10 µF` | `I_peak = 0.311 A`, `V_rip = 3.59 mVpp`, `Droop = 0.61 mV` | `I_sat = 2.4 A` (`7.7×`), `≤ 20 mVpp` | **PASS** |
| **BUCK2 (`VDD_2V8`)** | `3.7 V → 2.8/3.0 V`, `250 mA`, `2 MHz`, `2.2 µH`, `10 µF` | `I_peak = 0.335 A`, `V_rip = 2.77 mVpp`, `Droop = 0.83 mV` | `I_sat = 2.4 A` (`7.2×`), `≤ 25 mVpp` | **PASS** |
| **Analog LDO (`AVDD_1V8_MIC`)** | `2.8–3.0 V → 1.8 V`, `50 mA`, `4.7 µF`, `75/60/45 dB` PSRR | `T_j = 49.0 °C` @ `40 °C` amb; `V_rip ≤ 0.141 mVpp` @ 1 MHz | `T_j < 125 °C`, `≤ 1.0 mVpp` | **PASS** |
| **I2C0 (`400 kHz` Fast)** | `1.8 V`, `R_p = 2.2 kΩ`, `C_bus = 45 pF` | `t_rise = 83.88 ns`, `I_sink = 0.655 mA` | `t_rise ≤ 300 ns`, `I_ol ≥ 3 mA` | **PASS** |
| **VBUS Detect Divider** | `5.0 V → 1.66 V`, `20 kΩ / 10 kΩ (1%)` | `1.638–1.682 V` (`±1.34%`), `I_q = 167 µA` (docked only) | Safe `< 1.8 V` GPIO abs max | **PASS** |
