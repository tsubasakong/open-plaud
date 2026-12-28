# What changed from Rev C to Rev D

Rev C was reviewed on 25 December 2026 and got a no-go. As drawn it could not charge through its dock, its lid could
not close, its status light could not light, and its metal case blocked most of the Bluetooth signal.

Rev D fixes every hardware point of that review. **It has not been built.** Everything below was checked on the
computer only, and there is still no product firmware.

On 28 December 2026 some parts were changed once more: first the [vibration sensor](#changed-again-the-vibration-sensor),
then the [microphones and seven others](#changed-again-the-microphones-and-seven-other-parts).

## The twelve must-fix points

| # | Problem in Rev C | Rev D |
|---|---|---|
| 1 | Status light wired backwards, and hidden under an opaque cover | Wired to the maker's pin numbers. Both anodes go to `VSYS`, as Nordic draws it, not to `VDD_2V7` as the review suggested. A light pipe brings the light through the lid |
| 2 | Record button put battery voltage on a 1.8 V processor pin | The button goes only to the power chip. The power chip tells the processor over an interrupt line |
| 3 | Flash memory on a controller that cannot run it | Ordinary SPI on the processor's fast port (SPIM4, up to 32 MHz) |
| 4 | Antenna footprint of a different part | The maker's four-pad pattern |
| 5 | Metal case around the antenna | That whole corner is plastic: floor, lid and both walls. The antenna has the maker's 4 × 6 mm area without copper and is 7.3 mm from the nearest metal |
| 6 | Parts taller than the space under the lid | 1.40 mm above the board instead of 1.20 mm, lower parts for `U5` and `U8`, a side-push record switch, and pockets in the lid over the switches and antenna |
| 7 | Plastic covered the charging contacts | The contact holes go right through |
| 8 | Card did not fit the dock | A recess shaped to the whole card, a magnet on each side of the pins, and 0.70 mm of pin travel |
| 9 | Screw holes too large to grip | 0.95 mm holes for M1.2 and 1.60 mm for M2 |
| 10 | Crystal, power chip and antenna laid out badly | Nordic's layouts followed for both chips. The numbers are in the next table |
| 11 | Parts wrong, discontinued or missing from the list | The parts that the review named were replaced, and the battery, motor, magnets, foam and screws are now listed. But the first Rev D still had [discontinued parts](#changed-again-the-microphones-and-seven-other-parts) |
| 12 | No firmware | **Still open.** [firmware/ARCHITECTURE.md](../firmware/ARCHITECTURE.md) now lists the pins and what the firmware must set up first. A [test program](../firmware/bringup/README.md) for the first boards is written, but it has never run on one |

Point 10 in numbers, measured on the board files. The gate has a limit for each and fails if one is passed.

| On the card's board | Rev C | Rev D |
|---|---|---|
| Track from the 32 MHz crystal to the processor | 12.4 mm | 3.9 mm |
| Gap between that track and the antenna line | 0.16 mm | 1.18 mm |
| Power chip's input capacitor to its pin | 8.6 mm | 2.1 mm |
| Antenna line without ground below it | 7.7 mm | none |
| Antenna line (target 50 Ω) | 0.19 mm wide, 43.7 Ω | 0.15 mm wide, 49.1 Ω |

## The review's second list

| Point | Rev D |
|---|---|
| Microphone seals too thin | Gaskets fill 0.30 to 0.50 mm. Buy 0.8 mm soft foam |
| Thumb press reaches the battery | Better, not solved: see "Still weak" below |
| Weak hold on a phone | Steel ring moved out to 46–52 mm, so it covers about 70 % of a MagSafe magnet ring instead of 12 % |
| Shared I2C bus could feed a switched-off chip | The vibration sensor left the bus. The motor driver is still on it and on the 3.0 V supply, so firmware must keep 3.0 V on whenever 1.8 V is on. In sleep that costs about 4 µA |
| Contact pads, assembly marks, programming pads | Flat pads without vias (order hard gold), three marks per board, and Tag-Connect contacts on the component side |
| Glued lid and the EU battery rule from 18 February 2027 | Six screws hold the lid |

## Mistakes found in Rev C after the review

These were found while drawing Rev D and are not in the review. All are fixed.

- **Radio supply pin left open.** The processor's `DECRF` pin (G31) must be joined to `DECR` (A27).
- **Two capacitors swapped.** The values on `DECA` and `DECN` were the wrong way round.
- **USB supply resistor missing.** Nordic puts 2.2 Ω in front of the processor's `VBUS` pin.
- **Power chip short of capacitors.** One 10 µF on `VSYS` instead of three, none on `VDDIO`, wrong values on `VBUS` and `VBAT`, and no separate return path for each switching supply.
- **The power chip's unused load-switch pins left floating.** They are now grounded, as Nordic draws them.
- **Microphone lines beside the 32 kHz crystal pins.** Moved away.
- **Nothing held the flash, motor driver and microphone supply off at power-up.** Each now has a resistor that does.
- **Sound holes in the wrong place.** They sat over the middle of each microphone, but the opening was 0.78 mm off centre, and is 0.97 mm off centre on the present microphone. The sealing ring would have covered part of it.
- **The microphone supply simulation proved nothing.** The answer it reported had been typed in as an input.

## Parts that changed

| Job | Rev C | Rev D | Why |
|---|---|---|---|
| Phone-call vibration sensor | ST LIS25BA | Goertek SDV01-003 | The old one is being discontinued. Rev D first used ST's LSM6DSV16X: see the next section |
| Microphones | ST MP34DT06J | Syntiant SPK0641HT4H-1 | The old one is discontinued: see [below](#changed-again-the-microphones-and-seven-other-parts) |
| Dock's current limiter | Diodes AP2552W6-7 | TI TPS2552DBVR | Its maker no longer wants the old one in new designs |
| Record button | Alps SKRPABE010 | Panasonic EVQP7J01P | The old one is pressed from above, not from the side |
| Mode slider | Alps SSSA212000 | Shou Han MSK12C02 | The old one was not on sale anywhere I looked |
| Microphone supply | TPS7A2018, SOT-23-5 | TPS7A2018, X2SON | Height |
| Card USB protection | USBLC6-2, SOT-23-6 | USBLC6-2P6, SOT-666 | Height |
| 32 kHz crystal | 12.5 pF version | 9 pF version | 9 pF is the most the processor supports |
| Button protection | PESD5V0U1UB | PESD5V0U1UL | Has to match its pads |
| Second supply | 2.7 V | 3.0 V | More room for the microphone regulator and motor |
| Battery | "400 mAh" | about 210 mAh | See below |

## Changed again: the vibration sensor

The first Rev D had ST's LSM6DSV16X, a motion sensor. An estimate on 28 December 2026 showed that its own noise would
have drowned nearly every phone call. It was replaced before any board was ordered.

| | Before | Now |
|---|---|---|
| Sensor (`U6`) | ST LSM6DSV16X, a motion sensor | Goertek SDV01-003, made for picking up a voice through a solid body |
| Movement it needs for clear speech | 3.6 mg | 0.17 mg |
| Chance that a caller can be understood, [estimated](VERIFICATION_REPORT.md#9-phone-calls) | at most 3 % at the usual call volume, 1 to 9 % when loud | 68 to 84 % and 91 to 96 % |
| Connected | on its own SPI port, five wires | on the microphones' data wire. A new switch (`U9`) gives the clock either to the right microphone or to the sensor |
| Recorded in a phone call | the caller only | the caller, and your own voice through the left microphone |
| Current in sleep | about 12 µA | about 9 µA. The sensor's supply is switched off |
| Place | next to the motor driver | between two of the pillars, over the edge of the steel ring |
| Case | | a hollow in the lid above the sensor, a seal on its vent hole, and a shim of glass-epoxy |

What the new sensor brings with it:

- **It has not been tried on a phone.** Do that before ordering VoxCard boards. There is a [test kit](../trial/README.md) for it. The sensor's datasheet gives noise and output only for a clock of 768 kHz. The first microphones could not run that slowly, the present ones can. So the kit compares 768 kHz with 1.28 MHz.
- **It needs care in the factory.** It has a small hole in its lid that must stay open during soldering, away from the pick-up nozzle. The finished board must not be washed. The [assembly guide](ASSEMBLY_GUIDE.md) says how to order that.
- **There are two pin-outs on the web.** The datasheet of October 2023 (version 1.2) has six pads. A preliminary one from 2021 has five, with the clock where the newer one has ground. The board follows the newer one.
- **It is hard to get.** One distributor had 2,875 in stock on 28 December 2026 at 3.58 dollars each, not returnable, with a standard lead time of about 31 weeks.

## Changed again: the microphones and seven other parts

The first Rev D had microphones that are no longer made. ST
[announced their end](https://www.anglia.com/registration/pcn_ptn/docs/ptn/PTNSTM2515782.pdf) in August 2025 and took
the last orders on 15 February 2026. I had not looked that up, and the gate did not ask for it. So I looked up every
part and changed eight of them:

| Part | Before | Now | Why |
|---|---|---|---|
| Microphones (`MK1`, `MK2`) | ST MP34DT06J | Syntiant SPK0641HT4H-1, formerly sold by Knowles | no longer made |
| Four kinds of capacitor: the 1 µF ones, `C7` and `C18` on the card, `C2` on the dock | Murata types | other types of the same size | no longer made or no longer sold |
| Dock's current limiter (`U2`) | Diodes AP2552W6-7 | Texas Instruments TPS2552DBVR, with the same pins | "not for new designs" |
| Dock's surge clamp (`D1`) | Littelfuse SMBJ5.0A | ST SMBJ5.0A-TR | sold out until March 2027. The old one still fits |
| Vibration motor | INEED C0820BE03L27 | Vybronics VCLP0820B004L | It would not have fitted. With its sponge and tape it is 2.55 mm thick, and the case has 2.40 mm. I had written down 2.0 mm |

The new microphone has the same size, and its four signals are in the same places. What is different:

- **Sound hole:** 0.97 mm off the middle instead of 0.78 mm. Case, gaskets and checks follow. The maker wants a hole of 1.0 to 1.5 mm in the case, so the lid now has 1.3 mm.
- **Clock:** it also runs at 350 to 800 kHz. So a phone call might be recorded at 768 kHz, the clock for which the vibration sensor's figures hold. The [firmware plan](../firmware/ARCHITECTURE.md) says how.
- **In the factory:** it has rules of its own, for example no washing and no brushing. They are in the [assembly guide](ASSEMBLY_GUIDE.md).

**The printed marks were wrong too.** In the first Rev D, the mark for pin 1 of both microphones was in the wrong corner.
An assembler who went by it would have soldered them the wrong way round. Rev C had it right. I made the mistake when I
redrew the pattern for Rev D: I took the pads from ST's drawing, but put the mark where it usually is. The antenna had
no mark at all, and the label `B−` stood halfway between two pads. All of that is put right.

**What should keep it from happening again.** The gate now compares every printed mark with pin 1 and every wire label
with its pad. It also refuses an order code that is not in [parts_status.csv](../ecad/parts_status.csv), or that is
discontinued there. That record holds the status, the page and the day for each code. The gate cannot look anything up
by itself, but it says so when the record is more than 30 days old.

**What two independent checks found afterwards.** Two other AI agents went over the result. One compared the changed
parts with their datasheets, the other went through the documents. They found no mistake in the wiring, but these, all
corrected since:

- The guide let the first cards charge with up to 210 mA. Their stock battery should not get that much, and a printed case would get too hot.
- The foam for the microphone seals was too thin for the thinnest microphones.
- The test program passed a board whose motor did not run. It now says `[OPEN]`.
- The dock's order files told the factory to fit the four spring pins. Those have to be soldered by hand, while the cradle holds them straight.
- The gate's own checks did not notice sixteen planted faults, for example a wrong chip on the parts list. They do now.

## Rev C numbers that should no longer be quoted

| Published for Rev C | What holds |
|---|---|
| "Build-ready" | Rev C would not have worked. Rev D is unbuilt |
| 28.47 °C while charging | Rev C: 33 to 36 °C in a 25 °C room. Rev D: 37 °C with its metal case |
| Bending safety factor 11.97 | It was not a bending test. Rev D springs back fully from at least 122 N |
| Microphone supply rejects noise by 98 dB at 1 MHz | The regulator's maker lists about 45 dB |
| Under 3 µA in sleep | About 9 µA in Rev D, plus the power chip's own current |
| 400 mAh battery, about 33 h | About 210 mAh, 15 to 37 h |
| 500 mA charging in 1.1 h | At most 210 mA, so well over an hour |
| "High-speed" USB | Full speed, 12 Mbit/s |

## How the design is made now

- **One list of connections.** [circuits.py](../ecad/revd/circuits.py) is the only place a connection is written down. The schematic is drawn from it, KiCad exports the netlist, and the board takes its connections from that. In Rev C the schematic was generated from the board, so the two always agreed.
- **Pins have their real types,** so KiCad's electrical check can find mistakes. In Rev C every pin had the type "passive", which KiCad never objects to.
- **No KiCad check is switched off.** The ones KiCad ships switched off are on.
- **FreeRouting is no longer used.** The sensitive parts are placed and routed by hand-written rules and the rest by a small router in [autoroute.py](../ecad/revd/autoroute.py).
- **The case is built from the board file.** Hole positions and part heights are read from KiCad, not typed in twice.
- **The checks are tested.** [check_rev_d.py](../scripts/check_rev_d.py) plants 82 deliberate faults, about twenty of them real mistakes from Rev C or the first Rev D, and [fit_check.py](../mcad/fit_check.py) plants 11 more. If a check misses its fault, the gate fails.

## Still weak

- **Phone calls are the biggest open question.** By the estimate, the new sensor makes them likely at the usual call volume. When the phone is set quiet, the chance is less than even. Nothing has been measured.
- **The battery is small.** A real 2.0 mm thin cell this size holds about 210 mAh, not 400 mAh. At an average of 5 to 13 mA, which nobody has measured yet, that is 15 to 37 hours of recording. The cell is a custom order; a stock 2.0 × 30 × 40 mm cell of about 180 mAh should fit for prototypes.
- **A firm thumb press still reaches the battery.** The simulated lid touches it at 28 N if it slides on its walls and at 44 N if it holds as if glued. By the hand formula used in the review, Rev C managed 28 to 33 N and Rev D 46 N.
- **Half of the antenna's best performance is lost.** The simulation puts 35 % of the radio power outside the card, against 72 % on the maker's own test board. The case is not to blame: the bare board gives the same 35 %. A card with a metal corner like Rev C's gives less than 1 %.
- **Charging needs a cool room.** At 210 mA in the dock the battery warms by 11 °C, so above a room temperature of about 34 °C firmware must charge more slowly.
- **The first cards must charge slowly.** Their printed case does not spread the heat. At 210 mA one spot would get 35 °C warmer than the room, at 90 mA 17 °C.
- **Some parts are hard to get.** On 28 December 2026 Digi-Key had 826 of the flash chips, with a limit per customer, and 2,875 vibration sensors, which cannot be returned. Several capacitors and resistors were sold out there, but not at LCSC.
- **The mode slider's size comes from a shop listing,** not from a maker's drawing. Measure one before ordering metal cases.
- **One dock magnet sits under a phone's magnet ring, and the motor beside it.** The motor's maker advises against magnets nearby. Check on a prototype that none of them disturbs another.
