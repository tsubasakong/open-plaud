# What was checked on Rev D, and what was not

**Nothing has been built.** Every result here comes from a computer check or a simulation. There is no product
firmware, only a test program that has never run on a board.

| Area | Result | What the result is worth |
|---|---|---|
| Wiring and board files | Pass | Strong. KiCad and a second, independent check agree, and both notice planted faults |
| Card, case and dock fit | Pass | Good. Every part is taken at the tallest its maker allows, but one switch size comes from a shop listing |
| Heat | Metal case: pass in a room up to about 34 °C. Printed case: only with a small charging current | Good for comparing designs. How well still air cools the case is an assumed figure |
| Strength of the metal case | Pass for bending, weak against a firm thumb press | Fair. How the screwed lid behaves is unknown, so both extremes were run |
| Antenna | 35 % of the radio power leaves the card | Fair. It ranks designs well, but the real card has to be measured and tuned |
| Supplies and data bus | Pass | Fair. The power chip's own control loop is not modelled |
| Phone calls through the vibration sensor | Good chance at the usual call volume, less than even when the phone is set quiet | Weak. An estimate from published figures. Nobody has tried it |
| Recording time | 15 to 37 h | Weak. Added up from datasheets, never measured |
| Test program for the first boards | It compiles, and its pins match the netlist | Weak. It has never run on a board |
| Product firmware, sound quality, radio range, charging | **Not checked** | Needs a board |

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
| Size | 37 × 48 × 0.83 mm, 6 layers | 41 × 17.5 × 1.60 mm, 2 layers |
| Track pieces / vias | 569 / 635 | 67 / 83 |
| Electrical check | 0 findings | 0 findings |
| Layout check | 0 findings, 0 unconnected | 0 findings, 0 unconnected |
| Board matches schematic | 0 differences | 0 differences |
| Checks switched off | none | none |

Pins have their real types, so the electrical check can find mistakes. In Rev C all pins had the type "passive", which
KiCad never objects to.

## 2. A second check that knows the datasheets

KiCad cannot know that a light is wired backwards or that a crystal is the wrong version.
[check_rev_d.py](../scripts/check_rev_d.py) holds those facts separately from the design, taken from the makers'
datasheets. It reads the finished netlist and board, not the scripts that made them.

**42 of 42 checks pass.** They cover the status light, record button, flash, processor supplies, crystals, radio path,
power chip, microphones and vibration sensor with their pads, USB, clock switch, motor driver, shared bus, static
protection, programming contacts, dock power, part heights, parts lists, assembly files, the connection of every pad,
solder paste and mask, capacitor distances, switching loops, fast lines, antenna line, the layer stack and the note for the
board maker, antenna clearance, dock contacts, the printed marks and wire labels, and the fit of card and dock.

One check asks whether every part and every second source can still be bought. It compares them with
[parts_status.csv](../ecad/parts_status.csv), where a shop's word and the maker's own were looked up by hand on 28 December
2026. It cannot notice what has changed since. A shop can lag behind: the first flash chips and one capacitor were still
active there when their makers already advised against them. So the check refuses a part if either of the two does.

For 26 of the 60 order codes there is only the shop's word that they are still made. 24 of them are listed by their maker
without a status, among them the processor, the power chip and the microphones. Two have no page: the vibration sensor and
the mode slider.

**The checks are tested too.** The script plants 96 faults one at a time, about twenty of them real mistakes from Rev C
or the first Rev D, and every one is caught. A check without a planted fault stops the script. Another AI agent,
asked to get past the script's own checks, still found sixteen faults that an earlier version did not notice, such as a
wrong chip on the parts list. They are among the 96 now.

## 3. Does it fit

[fit_check.py](../mcad/fit_check.py) builds the card and dock as solid models from the board files and measures them.
No parts collide, and all 13 planted faults are caught.

| Measured | Value |
|---|---|
| Lid to the tallest part, the record switch | 0.10 mm |
| The same with a board 0.10 mm too thick | 0.0 mm, just touching |
| Lid to the vibration sensor with its seal | 0.15 mm |
| Lid to the vibration motor at its thickest | 0.10 mm |
| Foam seal squeezed by the thinnest microphone | 0.33 of its 0.80 mm |
| Washers that hold the board squeezed, on any board from 0.73 to 0.93 mm | at least 0.05 mm, if they are cut from [the right sheet](ASSEMBLY_GUIDE.md#2-print-the-case-and-buy-the-rest) |
| Antenna to the plastic above it | 0.12 mm |
| Antenna to the nearest metal of the case | 7.30 mm |
| Room for the battery to swell | 0.30 mm |
| Dock pins compressed when docked | 0.70 mm, with 0.30 mm to spare either way in the worst case |
| Dock pins off centre | 0.0 mm |
| Magnets pull / pins push | 8.3 N / 2.4 N |
| Weight without the parts on the board | 26 g |

The record switch is taken at 1.55 mm, the tallest Panasonic allows; the usual one is 1.35 mm. So the second row needs
the worst board and the worst switch in the same card. A lid milled or printed too low is not covered: measure the
first ones.

## 4. Heat while charging

Solved by CalculiX on the finished design, with an aluminium case, and on the first cards with their printed case
([heat.py](../sim/thermal_fea/heat.py)). The power chip burns 0.45 W, which is the start of a 210 mA charge into an empty
battery, and 0.21 W at 90 mA. The processor adds 0.03 W. Results are degrees above room temperature.

| | Case, warmest point | Battery |
|---|---|---|
| Metal case, in the dock, still air | +12.2 °C | +11.0 °C |
| Metal case, in the dock, normal room air | +8.6 °C | +7.4 °C |
| Metal case, held in the open, still air | +7.3 °C | +6.0 °C |
| Printed case, in the dock, still air | +35.0 °C | +4.4 °C |
| Printed case, in the dock, still air, 90 mA | +17.2 °C | +2.2 °C |

**Metal case.** Lithium cells are usually not to be charged above 45 °C. In still air that is reached at a room
temperature of about 34 °C, so the firmware has to use the battery's temperature sensor.

**Printed case.** Plastic does not spread the heat. The battery stays cooler, but at 210 mA the spot over the power chip
gets too hot to hold and may soften the plastic. So the first cards have to charge with 90 mA.

Heat put in and taken out agree, and a coarser mesh gives the same battery temperature.

![Card temperature while charging](../sim/thermal_fea/exports/voxcard_thermal_contour.png)

## 5. Strength

Solved by CalculiX for the metal case ([bending.py](../sim/structural_fea/bending.py)). The six screws hold the lid
down, but between them it may slide on the walls. Reality lies between the two columns.

| | Lid free to slide | Lid as if glued |
|---|---|---|
| 100 N in the middle of a 75 mm span: card bends | 0.57 mm | 0.21 mm |
| Springs back fully up to | 122 to 144 N | 274 N |
| Thumb on the lid: touches the battery at | 28 N | 44 N |
| Thumb on the lid: touches the vibration sensor at | 592 N | 666 N |

A printed case is far weaker. Its plastic is about thirty times softer than aluminium, so a light press on the lid
already reaches the battery.

100 N is roughly the weight of 10 kg. The battery, board and foam are left out, so the real card is a little stiffer.
The support pad behind the contacts cuts how far the dock's pins bow the board from 0.064 to 0.024 mm.

![Card under a bending load](../sim/structural_fea/exports/voxcard_static_bending_contour.png)

## 6. Radio

**Antenna line:** 49.9 Ω as drawn, on the layers of JLCPCB's stack, target 50 ± 5 Ω. It stays between 47 and 53 Ω if one thing
is off: insulation 10 % thinner or thicker, board material 10 % different, or the line 0.02 mm too narrow or too wide. If
insulation and width are off together, it can end up just outside, at 44.7 or 55.3 Ω. So the maker has to adjust and measure it
([line_impedance.py](../sim/rf/line_impedance.py)).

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

Both supplies were run at 200 mA, the most each is rated for. The motor
[takes at most 50 mA](https://vybronics.hk/wp-content/uploads/datasheet-files/Vybronics-VCLP0820B004L-datasheet.pdf) of
that to start. How far the voltage dips at that moment was not simulated. The [assembly guide](ASSEMBLY_GUIDE.md) lists
the motor start among the things to measure on the first boards.

The ripple is for the power chip's fixed-frequency mode. In its battery-saving mode Nordic lists 50 mV. If that can be
heard in recordings, firmware can switch the mode while recording. The microphone supply noise is calculated from the
makers' figures, not simulated.

One recommendation is not followed. The microphone's maker wants no ordinary ceramic capacitors (class 2) near it,
because they turn movement into voltage and voltage into movement. `C36` and `C37` are of that kind. They stay, because
their supply feeds nothing but sound parts and has a calculated ripple of only 9 µV. The better kind (C0G) is much larger
at this value. If a whistle or a rumble shows up in recordings, look there first.

## 8. Recording time and sleep

Added up from datasheets. **None of it has been measured.**

| While recording a meeting | mA |
|---|---|
| Processor at 64 MHz, always busy | 3.2 |
| Two microphones at 1.28 MHz, read from their maker's curve | 0.8 |
| Microphone interface | 0.6 |
| Everything else | 0.1 |
| **Total, best case** | **4.7** |

Real firmware will use more. Between 5 and 13 mA, 90 % of a 210 mAh battery lasts 37 down to 15 hours.

A phone call takes a little less, because the vibration sensor needs less than the microphone it replaces.

In sleep the listed currents add up to about 7 µA: processor 0.9, flash 2, motor driver 4. The power chip's own current
and the battery's self-discharge come on top. That is months of standby, not days.

## 9. Phone calls

Calculated by [pickup.py](../sim/phone_call/pickup.py). **Nobody has tried it, and it is the biggest open question of
the product.** There is a [test kit](../trial/README.md) to find out, but nobody has used it yet. While the earpiece
speaks, the phone shakes a little, and the card on its back shakes with it. The sensor has to shake by 0.17 mg
(thousandths of the pull of gravity) before a caller stands out clearly from its own noise.

![What a phone delivers and what the sensor needs](../sim/phone_call/pickup.png)

| Chance that the caller can be understood, by loudness at the ear | Earpiece closed at the back | Earpiece open to the inside |
|---|---|---|
| Quiet, 65 to 75 dB | 21 % | 46 % |
| Usual, 74 to 84 dB | 68 % | 84 % |
| Loud, 80 to 90 dB | 91 % | 96 % |
| Loud, with ST's motion sensor, used until 28 December 2026 | 1 % | 9 % |

These are shares of 200,000 random draws, not shares of real phones. What goes into them:

- **Measured by others:** how an ear pushes back on the phone, from 104 people ([ITU-T P.57](https://www.itu.int/rec/T-REC-P.57), edition of December 2011, figure I.4), and how loud people like a call, 79 dB ([ITU-T P.830](https://www.itu.int/rec/T-REC-P.830), 8.1.2).
- **Only guessed, as wide ranges:** how much the phone bends, how well it passes the shaking on to the card, and how much air an open earpiece blows under the back cover. No source gives the shaking of a phone's back.

One published measurement of a loudspeaker agrees with the way the shaking is worked out.

**The first version of this estimate had two weak inputs.** Until 28 December 2026 the ear was a guess, and the usual
loudness came from a study of music on earphones. A second calculation, written separately, found both. They worked
against each other, so the result did not change completely: for the usual volume it was 45 to 74 %, and is now 68 to
84 %.

**It could be worse.** The maker gives the sensor's noise for a clock of 768 kHz. The microphone that records along with
it can run at that clock too. Whether the processor can is open: Nordic lists only faster ones, 1.032 and 1.280 MHz. If it
cannot, phone calls have to be recorded at 1.280 MHz as well. For such a clock only an older datasheet has figures: the
same noise, but a 16 dB weaker output. This is what one thing going wrong would cost:

| If | Shaking needed | Quiet | Usual | Loud |
|---|---|---|---|---|
| nothing is worse, in a quiet place | 0.17 mg | 21 to 46 % | 68 to 84 % | 91 to 96 % |
| the clock has to be 1.280 MHz, and the weaker output gets lost in the rounding to 16 bits | 0.27 mg | 8 to 29 % | 45 to 68 % | 77 to 89 % |
| the sensor has twice the noise | 0.34 mg | 5 to 22 % | 35 to 59 % | 68 to 84 % |
| the call takes place on a loud street, 75 dB | 0.39 mg | 3 to 19 % | 29 to 54 % | 61 to 80 % |

Four things are left out:

- **Direction.** The datasheet does not say in which direction the sensor feels. The calculation assumes the right one, across the card, as in the maker's analog version of it.
- **Magnets.** The phone's magnet ring sits right below the sensor. The datasheet warns of strong magnets in storage and says nothing about use.
- **Hand and pocket.** Their noise is not counted.
- **The shape of the phone.** The people held a narrow bar to the ear, 42 mm wide. A wide flat phone may seal better or worse.

A call on speakerphone does not depend on any of this. The two microphones record it like a meeting.

## 10. The old quality score

`scripts/pcb_quality_gate.py` scored Rev B and Rev C. It mostly rates tidiness, such as the distance between bends.

| | Rev C | Rev D |
|---|---|---|
| Card | 0 of 100, 192 remarks, fail | 0 of 100, 356 remarks, fail |
| Dock | 70.5 of 100, 26 remarks, fail | 2.5 of 100, 24 remarks, fail |
| Factory files match the board | yes | yes |

I went through each kind of remark on Rev D. The "loose ends" are false alarms that KiCad's own check does not share.
Tracks between small parts are legal, and two of them copy Nordic's layout. One kind was worth fixing, fast lines that
change layer far from a ground via, and it is fixed and now has its own check. The rest is tidiness. The script stays
for comparison but decides nothing.

## 11. Not covered

- **No hardware.** Sound quality, phone-call recording through the vibration sensor, radio range, charging, sleep current and wear of the contacts can only be measured.
- **No product firmware.** Without it the card does not even charge. The [test program](../firmware/bringup/README.md) leaves charging off on purpose.
- **Flash chip.** Zephyr's own driver has stored 15 minutes of sound and read it back, but only on a simulated chip written from the datasheet. That simulation is not part of this repository. Nobody has tried a real chip, or the software for wear and files on top of the driver.
- **Board maker.** The layer stack is one that JLCPCB offers, and its order form takes all the choices in the guide. But nobody there has looked at the files.
- **Thin metal in the lid.** Over the record switch it is 0.22 mm. No metalworker has confirmed that it can be milled so thin.
- **Motor and its driver.** The driver chip checks by itself whether a motor is connected. This motor has 80 to 150 Ω, and TI does not say whether the chip notices one like that. So the test program also lets the vibration sensor listen for it.
- **Mode slider.** Its height and travel come from a shop listing.
- **Phone magnets.** One of the card's dock magnets sits under the phone's magnet ring.
- **Approvals.** No radio, safety or battery transport tests (FCC, CE, UN 38.3).
