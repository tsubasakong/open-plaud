# What was checked on Rev D, and what was not

**Nothing has been built.** Every result here comes from a computer check or a simulation. There is no product
firmware, only a test program that has never run on a board.

| Area | Result | What the result is worth |
|---|---|---|
| Wiring and board files | Pass | Strong. KiCad and a second, independent check agree, and both notice planted faults |
| Card, case and dock fit | Pass | Good. Every part is taken at the tallest its maker allows, but one switch size comes from a shop listing |
| Heat | Pass in a room up to about 34 °C | Good for comparing designs. How well still air cools the case is an assumed figure |
| Strength | Pass for bending, weak against a firm thumb press | Fair. How the screwed lid behaves is unknown, so both extremes were run |
| Antenna | 35 % of the radio power leaves the card | Fair. It ranks designs well, but the real card has to be measured and tuned |
| Supplies and data bus | Pass | Fair. The power chip's own control loop is not modelled |
| Recording time | 15 to 37 h | Weak. Added up from datasheets, never measured |
| Test program for the first boards | It compiles, and its pins match the netlist | Weak. It has never run on a board |
| Product firmware, sound, radio range, charging | **Not checked** | Needs a board |

## Run it again

```bash
python3 scripts/check_rev_d.py --kicad
```

This re-runs KiCad on the files as they are now, compares the factory files with the boards, and checks the wiring
against the makers' datasheets. It needs KiCad 10 and takes less than a minute. The saved result is
[rev_d_quality_gate.json](rev_d_quality_gate.json). The gate refuses an old fit check: if a board or a case model
changes, `mcad/fit_check.py` has to run again first. How to run the simulations is in [sim/README.md](../sim/README.md).

## 1. KiCad's own checks

| | Card | Dock |
|---|---|---|
| Size | 37 × 48 × 0.80 mm, 6 layers | 41 × 17.5 × 1.60 mm, 2 layers |
| Track pieces / vias | 559 / 649 | 67 / 83 |
| Electrical check | 0 findings | 0 findings |
| Layout check | 0 findings, 0 unconnected | 0 findings, 0 unconnected |
| Board matches schematic | 0 differences | 0 differences |
| Checks switched off | none | none |

Pins have their real types, so the electrical check can fail. In Rev C all pins were "passive" and it could not.

## 2. A second check that knows the datasheets

KiCad cannot know that a light is wired backwards or that a crystal is the wrong version.
[check_rev_d.py](../scripts/check_rev_d.py) holds those facts separately from the design, taken from the makers'
datasheets. It reads the finished netlist and board, not the scripts that made them.

**32 of 32 checks pass.** They cover the status light, record button, flash, processor supplies, crystals, radio path,
power chip, microphones, USB, motion sensor, motor driver, shared bus, static protection, programming contacts, dock
power, part heights, part availability, assembly file, capacitor distances, switching loops, fast lines, antenna line,
antenna clearance, dock contacts, and the fit of card and dock.

**The checks are tested too.** The script plants 43 faults one at a time, more than a dozen of them real Rev C
mistakes, and every one is caught. A check without a planted fault stops the script.

## 3. Does it fit

[fit_check.py](../mcad/fit_check.py) builds the card and dock as solid models from the board files and measures them.
No parts collide, and all 8 planted faults are caught.

| Measured | Value |
|---|---|
| Lid to the tallest part, the record switch | 0.10 mm |
| The same with a board 0.10 mm too thick | 0.0 mm, just touching |
| Antenna to the plastic above it | 0.15 mm |
| Antenna to the nearest metal of the case | 7.30 mm |
| Room for the battery to swell | 0.30 mm |
| Dock pins compressed when docked | 0.70 mm, with 0.30 mm to spare either way in the worst case |
| Dock pins off centre | 0.0 mm |
| Magnets pull / pins push | 8.3 N / 2.4 N |
| Weight without the parts on the board | 26 g |

The record switch is taken at 1.55 mm, the tallest Panasonic allows; the usual one is 1.35 mm. So the last row needs
the worst board and the worst switch in the same card. A lid milled or printed too low is not covered: measure the
first ones.

## 4. Heat while charging

Solved by CalculiX on the real case, board and battery ([heat.py](../sim/thermal_fea/heat.py)). The power chip burns
0.45 W, which is the start of a 210 mA charge into an empty battery. Results are degrees above room temperature.

| | Case, warmest point | Battery |
|---|---|---|
| In the dock, still air | +12.2 °C | +11.0 °C |
| In the dock, normal room air | +8.6 °C | +7.4 °C |
| Held in the open, still air | +7.3 °C | +6.0 °C |

Lithium cells are usually not to be charged above 45 °C. In still air that is reached at a room temperature of about
34 °C, so the firmware has to use the battery's temperature sensor. Heat put in and taken out agree, and a coarser mesh
gives the same battery temperature.

![Card temperature while charging](../sim/thermal_fea/exports/voxcard_thermal_contour.png)

## 5. Strength

Solved by CalculiX ([bending.py](../sim/structural_fea/bending.py)). The six screws hold the lid down, but between them
it may slide on the walls. Reality lies between the two columns.

| | Lid free to slide | Lid as if glued |
|---|---|---|
| 100 N in the middle of a 75 mm span: card bends | 0.57 mm | 0.21 mm |
| Springs back fully up to | 122 to 144 N | 273 N |
| Thumb on the lid: touches the battery at | 28 N | 45 N |

100 N is roughly the weight of 10 kg. The battery, board and foam are left out, so the real card is a little stiffer.
The support pad behind the contacts cuts how far the dock's pins bow the board from 0.071 to 0.026 mm.

![Card under a bending load](../sim/structural_fea/exports/voxcard_static_bending_contour.png)

## 6. Radio

**Antenna line:** 49.1 Ω as drawn, target 50 Ω. It stays between 46 and 52 Ω with 10 % thinner or thicker insulation,
a different board material, or 0.02 mm of etching error ([line_impedance.py](../sim/rf/line_impedance.py)).

**Share of the radio power that leaves the card**, at 2.44 GHz ([antenna.py](../sim/rf/antenna.py)):

| | Share |
|---|---|
| Antenna maker's own test board, measured by the maker | 72 % |
| Rev D board without a case | 35 % |
| **Rev D card** | **35 %** |
| Same card with a metal corner, as in Rev C | below 1 % |

The solver was tested on two textbook antennas and was 1 to 2 % off. The case and battery count as perfect metal. A
card on the back of a phone or in the dock was not simulated, and both will take some of the signal.

![Share of the radio power that leaves the card](../sim/rf/antenna_efficiency.png)

## 7. Supplies, bus and microphones

Simulated in ngspice ([run.py](../sim/spice/run.py)).

| | Result | Limit |
|---|---|---|
| 1.8 V supply, ripple | 1.4 mV | 10 mV |
| 3.0 V supply, ripple | 1.2 mV | 10 mV |
| Coil current, peak | 258 mA | 850 mA, half of the lowest rating sellers list |
| Shared bus, rise time | 179 ns | 300 ns |
| Supply noise in a recording | −171 dBFS | −110 dBFS, 20 dB below the microphone's own noise |

Both supplies were run at 200 mA, the most each is rated for. The 3.0 V supply comes close to that when the motor starts:
[a supplier lists up to 190 mA](https://datasheet.sic-components.com/small-electric-vibrator-motor.html). How far the voltage dips at that moment was not simulated. The
[assembly guide](ASSEMBLY_GUIDE.md) lists the motor start among the things to measure on the first boards.

The ripple is for the power chip's fixed-frequency mode. In its battery-saving mode Nordic lists 50 mV. If that can be
heard in recordings, firmware can switch the mode while recording. The microphone supply noise is calculated from the
makers' figures, not simulated.

## 8. Recording time and sleep

Added up from datasheets. **None of it has been measured.**

| While recording a meeting | mA |
|---|---|
| Processor at 64 MHz, always busy | 3.2 |
| Two microphones | 1.0 |
| Microphone interface | 0.6 |
| Everything else | 0.1 |
| **Total, best case** | **4.9** |

Real firmware will use more. Between 5 and 13 mA, 90 % of a 210 mAh battery lasts 37 down to 15 hours.

In sleep the listed currents add up to about 12 µA: processor 0.9, flash 4, sensor 2.6, motor driver 4. The power
chip's own current and the battery's self-discharge come on top. That is months of standby, not days.

## 9. The old quality score

`scripts/pcb_quality_gate.py` scored Rev B and Rev C. It mostly rates tidiness, such as the distance between bends.

| | Rev C | Rev D |
|---|---|---|
| Card | 0 of 100, 192 remarks, fail | 0 of 100, 341 remarks, fail |
| Dock | 70.5 of 100, 26 remarks, fail | 2.5 of 100, 24 remarks, fail |
| Factory files match the board | yes | yes |

I went through each kind of remark on Rev D. The "loose ends" are false alarms that KiCad's own check does not share.
Tracks between small parts are legal, and two of them copy Nordic's layout. One kind was worth fixing, fast lines that
change layer far from a ground via, and it is fixed and now has its own check. The rest is tidiness. The script stays
for comparison but decides nothing.

## 10. Not covered

- **No hardware.** Sound quality, phone-call recording through the vibration sensor, radio range, charging, sleep current and wear of the contacts can only be measured.
- **No product firmware.** Without it the card does not even charge. The [test program](../firmware/bringup/README.md) leaves charging off on purpose.
- **Board maker.** The layer stack is a request. No maker has confirmed or quoted it.
- **Mode slider.** Its height and travel come from a shop listing.
- **Phone magnets.** One of the card's dock magnets sits under the phone's magnet ring.
- **Approvals.** No radio, safety or battery transport tests (FCC, CE, UN 38.3).
