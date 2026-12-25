# VoxCard Rev A — Mechanical Assembly & Manufacturing Guide

This guide walks through fabricating and assembling **VoxCard Rev A** (`85.6 × 54.0 × 3.40 mm`) and **VoxDock Rev A** (`58.0 × 22.0 × 9.50 mm`).

---

## 1. Fabrication Notes

| Part | Recommended Process | Material & Finish | Key Tolerance / DFM Notes |
| :--- | :--- | :--- | :--- |
| `Bottom_Tray_Al6061` | 3-Axis / 5-Axis Vacuum-Fixture CNC | 6061-T6 Al, bead-blast + matte dark-gray hard anodize | `0.50 mm` cavity floor; open-top U-notches on `+X` wall prevent fragile thin top slivers; mask 4× M1.2 standoff tops for GND contact |
| `Top_Lid_Al6061` | Vacuum-Fixture CNC / Stamped + CNC | 6061-T6 Al, matched anodize | `0.50 mm` thick; `Ø1.20 mm` acoustic ports aligned to `MK1`/`MK2`; `14.0 × 11.8 mm` cutout for PEEK RF window |
| `RF_Window_PEEK` | CNC / Injection Molded | Matte Black PEEK or Glass-Filled PC ($\varepsilon_r \approx 3.2$) | Flush-bonded into `Top_Lid_Al6061` aperture with structural cyanoacrylate/epoxy |
| `MagSafe_Steel_Ring` | Photo-Etched / Laser-Cut Shim | `0.20 mm` 430 Ferritic Stainless Steel | Bonded flush into `0.20 mm` rear annular groove (`R20.0 .. R23.5 mm`); cover exterior with `0.10 mm` laser-etched PET wear film |
| `Main_PCB_4L_FR4` | Standard 4-Layer PCB + SMT (JLCPCB) | `0.60 mm` FR-4 TG155, ENIG gold finish | `0.127 mm` min trace/space, `0.20/0.40 mm` vias; ENIG required for wear-resistant `J1` pogo pads |
| `VoxDock_PCB_2L_FR4` | Standard 2-Layer PCB + SMT | `1.60 mm` FR-4, ENIG / HASL | Standard `0.15 mm` rules; hand-solder or wave-solder `J2` 4-pin Mill-Max spring pogo pins |
| `PMIC_Thermal_TIM_Pad` | Die-Cut Thermal Pad | `0.45 mm` Silicone TIM ($k \ge 3.0\text{ W/(m·K)}$) | Bridges `U2 nPM1300` top (`Z = 2.45 mm`) directly to `Top_Lid_Al6061` inner roof (`Z = 2.90 mm`) |
| `Acoustic_Gasket_MK1/2` | Die-Cut Acoustic Seal | `0.32 mm` Closed-Cell EPDM Foam (`Ø2.5 OD / Ø1.2 ID`) | Seals `ICS-41350` acoustic ports directly to `Top_Lid` to prevent internal cavity echo |
| `VPU_Silicone_Coupler` | Die-Cut High-Durometer Elastomer | `0.50 mm` Shore 50A Silicone (`2.8 × 2.8 mm`) | Mechanically couples bottom aluminum skin (`Z = 0.50`) to PCB underside directly beneath `U6 LIS25BA` (`Z = 1.00`) |

---

## 2. Step-by-Step VoxCard Assembly Sequence

1. **Bottom Tray Prep**: Bond `MagSafe_Steel_Ring` flush into the rear `-Z` annular groove. Press-fit `Pogo_Bezel_PEEK` into the `-Y` floor cutout from inside (`Z = 0.00 .. 1.00 mm`). Bond the two `Ø4.0 × 1.8 mm` N52 alignment magnets (`Dock_Magnet_N52_L` = North-down, `Dock_Magnet_N52_R` = South-down for foolproof polarization!) and the `Ø8.0 × 2.0 mm` `Coin_LRA_Haptic` into the Actuator Bay using thin cyanoacrylate.
2. **VPU Acoustic Coupler**: Place the `0.50 mm` `VPU_Silicone_Acoustic_Coupler` pad directly on the PCB-bay floor at `(+17.75, +2.00)` (aligned under `U6 LIS25BA`).
3. **Side Controls**: Drop `Record_Button_Al` (crimson anodized) and `Mode_Slider_Al` (matte black) into the two open-top CNC U-notches on the `+X` wall (`Y = +4.00` and `Y = -2.50`).
4. **Main PCB Installation**: Seat `Main_PCB_4L_FR4` onto the 4× integral M1.2 aluminum standoffs (`Z = 1.00 mm`), ensuring `J1` gold pads seat cleanly over `Pogo_Bezel_PEEK` and `SW1`/`SW2` actuators mate with the side controls. Secure with 4× `M1.2 × 1.5 mm` ultra-low-head micro-screws (or structural staking adhesive).
5. **Battery & LRA Wiring**: Seat the `203840` (`40 × 38 × 2.0 mm`) HV LiPo cell into the Left Battery Bay with thin PSA transfer tape. Route the `VBAT+`, `NTC`, `GND`, `LRA+`, `LRA-` micro-flex leads through the `9.0 mm` partition-rib notch and solder cleanly to PCB `J2`.
6. **Acoustic Gaskets, TIM Pad & Swelling Cushion**:
   - Place `Acoustic_Gasket_MK1` & `MK2` concentrically over `MK1`/`MK2` MEMS mics (`Z = 2.58 .. 2.90 mm`).
   - Place `PMIC_Thermal_TIM_Pad` (`4.8 × 4.8 × 0.45 mm`) onto `U2 nPM1300` (`Z = 2.45 .. 2.90 mm`).
   - Place `Battery_Poron_Pad` (`38 × 36 × 0.40 mm`) atop the LiPo cell (`Z = 2.50 .. 2.90 mm`) for gentle retention + 20% swelling compliance.
7. **Lid Closure**: Pre-bond `RF_Window_PEEK` into `Top_Lid_Al6061`. Dispense a `0.4 mm` bead of reworkable structural perimeter adhesive (e.g., Loctite 3D / T-7000) along the tray perimeter rim and thermal rib top, then clamp `Top_Lid_Al6061` flush to `Z = 3.40 mm`.

---

## 3. Step-by-Step VoxDock Assembly Sequence

1. Bond the two keyed `Ø4.0 × 1.2 mm` N52 magnets into the blind underside pockets of `VoxDock_Cradle_TPU` (matching opposite polarity to `VoxCard` so the card snaps in strictly one orientation).
2. Mount `VoxDock_PCB_2L_FR4` (with `J1` USB-C and `J2` 4-pin pogo pins soldered) onto the 2× M2 standoffs inside `VoxDock_Base_Al6061` with 2× `M2 × 3 mm` screws, aligning USB-C flush with the `-X` cutout.
3. Seat `VoxDock_Cradle_TPU` onto `VoxDock_Base_Al6061` (`Z = 7.50 mm`), guiding the 4 spring pogo pin tips cleanly through the 4 cradle bores.
