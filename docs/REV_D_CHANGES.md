# What changed from Rev C to Rev D

Rev C was reviewed on 25 December 2026 and got a no-go. As drawn it could not charge through its dock, its lid could
not close, its status light could not light, and its metal case blocked most of the Bluetooth signal.

Rev D fixes every hardware point of that review. **It has not been built.** Everything below was checked on the
computer only, and there is still no product firmware.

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
| 11 | Parts wrong, discontinued or missing from the list | Every part replaced or confirmed. The battery, motor, magnets, foam and screws are now listed |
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
| Microphone seals too thin | Gaskets fill 0.30 to 0.40 mm. Buy 0.5 mm soft foam |
| Thumb press reaches the battery | Better, not solved: see "Still weak" below |
| Weak hold on a phone | Steel ring moved out to 46–52 mm, so it covers about 70 % of a MagSafe magnet ring instead of 12 % |
| Shared I2C bus could feed a switched-off chip | The sensor moved to its own SPI port. The motor driver is still on the bus and on the 3.0 V supply, so firmware must keep 3.0 V on whenever 1.8 V is on. In sleep that costs about 4 µA |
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
- **Sound holes in the wrong place.** They sat over the middle of each microphone, but the opening is 0.78 mm off centre. The sealing ring would have covered part of it.
- **The microphone supply simulation proved nothing.** The answer it reported had been typed in as an input.

## Parts that changed

| Job | Rev C | Rev D | Why |
|---|---|---|---|
| Phone-call vibration sensor | ST LIS25BA | ST LSM6DSV16X | The old one is being discontinued. The closest replacement with an audio port, LSM6DSV16BX, needs at least 128 clocks per frame and the nRF5340 makes at most 64. The new sensor is read over SPI at 7.68 kHz |
| Record button | Alps SKRPABE010 | Panasonic EVQP7J01P | The old one is pressed from above, not from the side |
| Mode slider | Alps SSSA212000 | Shou Han MSK12C02 | The old one was not on sale anywhere I looked |
| Microphone supply | TPS7A2018, SOT-23-5 | TPS7A2018, X2SON | Height |
| Card USB protection | USBLC6-2, SOT-23-6 | USBLC6-2P6, SOT-666 | Height |
| 32 kHz crystal | 12.5 pF version | 9 pF version | 9 pF is the most the processor supports |
| Button protection | PESD5V0U1UB | PESD5V0U1UL | Has to match its pads |
| Second supply | 2.7 V | 3.0 V | More room for the microphone regulator and motor |
| Battery | "400 mAh" | about 210 mAh | See below |

## Rev C numbers that should no longer be quoted

| Published for Rev C | What holds |
|---|---|
| "Build-ready" | Rev C would not have worked. Rev D is unbuilt |
| 28.47 °C while charging | Rev C: 33 to 36 °C in a 25 °C room. Rev D: 37 °C |
| Bending safety factor 11.97 | It was not a bending test. Rev D springs back fully from at least 122 N |
| Microphone supply rejects noise by 98 dB at 1 MHz | The regulator's maker lists about 45 dB |
| Under 3 µA in sleep | About 12 µA in Rev D, plus the power chip's own current |
| 400 mAh battery, about 33 h | About 210 mAh, 15 to 37 h |
| 500 mA charging in 1.1 h | At most 210 mA, so well over an hour |
| "High-speed" USB | Full speed, 12 Mbit/s |

## How the design is made now

- **One list of connections.** [circuits.py](../ecad/revd/circuits.py) is the only place a connection is written down. The schematic is drawn from it, KiCad exports the netlist, and the board takes its connections from that. In Rev C the schematic was generated from the board, so the two always agreed.
- **Pins have their real types,** so KiCad's electrical check can fail. In Rev C every pin was "passive".
- **No KiCad check is switched off.** The ones KiCad ships switched off are on.
- **FreeRouting is no longer used.** The sensitive parts are placed and routed by hand-written rules and the rest by a small router in [autoroute.py](../ecad/revd/autoroute.py).
- **The case is built from the board file.** Hole positions and part heights are read from KiCad, not typed in twice.
- **The checks are tested.** [check_rev_d.py](../scripts/check_rev_d.py) plants 43 deliberate faults, more than a dozen of them real Rev C mistakes, and [fit_check.py](../mcad/fit_check.py) plants 8 more. If a check misses its fault, the gate fails.

## Still weak

- **The battery is small.** A real 2.0 mm thin cell this size holds about 210 mAh, not 400 mAh. At an average of 5 to 13 mA, which nobody has measured yet, that is 15 to 37 hours of recording. The cell is a custom order; a stock 2.0 × 30 × 40 mm cell of about 180 mAh fits for prototypes.
- **A firm thumb press still reaches the battery.** The simulated lid touches it at 28 N if it slides on its walls and at 45 N if it holds as if glued. By the hand formula used in the review, Rev C managed 28 to 33 N and Rev D 46 N.
- **Half of the antenna's best performance is lost.** The simulation puts 35 % of the radio power outside the card, against 72 % on the maker's own test board. The case is not to blame: the bare board gives the same 35 %. A card with a metal corner like Rev C's gives less than 1 %.
- **Charging needs a cool room.** At 210 mA in the dock the battery warms by 11 °C, so above a room temperature of about 34 °C firmware must charge more slowly.
- **The mode slider's size comes from a shop listing,** not from a maker's drawing. Measure one before ordering metal cases.
- **One dock magnet sits under a phone's magnet ring.** Check on a prototype that they do not disturb each other.
