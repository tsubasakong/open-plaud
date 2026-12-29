# Building the first VoxCards

**Nobody has built Rev D yet.** Build about five, in this order, and expect to find mistakes. Do not order metal cases
until the printed one fits (section 8).

**Before you order any VoxCard board, try the vibration sensor on a phone** with the [test kit](../trial/README.md): a
small board that sticks to a phone like the card, a program for a Nordic nRF5340 development kit, and a script that leads
you through two calls. It ends with GO, NO GO or TRY AGAIN. Its page says what to buy and what to do. Nobody has used the
kit yet, and it only covers calls in a quiet room. If it says NO GO on several phones, the phone-call half of the product
does not work, and the board has to change again.

The [test program](../firmware/bringup/README.md) for section 3 has never run on a board. The product firmware does not
exist yet, and without it the card will not charge.

## 1. Order the boards

Send everything in the `gerbers` folder of each board as one zip:
[card](../ecad/voxcard_main/exports/gerbers), [dock](../ecad/voxdock/exports/gerbers).

| | Card | Dock |
|---|---|---|
| Size | 37 × 48 mm | 41 × 17.5 mm |
| Layers | 6 | 2 |
| Thickness | choose 0.8 mm. With this layer stack it comes out at 0.83 mm | 1.60 mm |
| Layer stack | `JLC06081H-2116` of the maker JLCPCB ([layer by layer](ARCHITECTURE.md#the-cards-circuit-board)) | standard |
| Material | Nan Ya NP-155F, which JLCPCB's impedance calculator [assumes](https://jlcpcb.com/help/article/user-guide-to-the-jlcpcb-impedance-calculator) | standard FR-4 |
| Copper | 35 µm (1 oz) outside, 15 µm (0.5 oz) inside | 35 µm (1 oz) |
| Surface | ENIG gold. Hard gold on the four dock contacts for cards that will be docked daily | ENIG gold |
| Vias | 0.30 mm with 0.15 mm hole, filled and plated over ("Epoxy Filled & Capped") | standard |
| Smallest track and gap | 0.09 mm | 0.15 mm |
| Impedance | control to ± 10 %, for the antenna line only: 50 Ω, 0.18 mm wide, on the top layer over the ground on inner layer 1 | none |

The card's column uses the names on JLCPCB's [order form](https://cart.jlcpcb.com/quote) of 29 December 2026. The only thing
missing there is hard gold on single contacts, so ask for it if you want it. **Nobody at JLCPCB has looked at the files yet.**
So have the production file sent to you, and look at it before you approve it.

- **Antenna line.** It needs 50 Ω, and the maker adjusts its width for that. A [picture](../ecad/voxcard_main/exports/gerbers/voxcard_main_impedance.jpg) and a [spreadsheet](../ecad/voxcard_main/exports/gerbers/voxcard_main_impedance.xlsx) in the card's `gerbers` folder say which line it is. Leave both in the zip. In the production file no other track may have changed. Switch on "Impedance Test Report" as well: the maker then sends what it measured.
- **Break-off strips.** JLCPCB's standard assembly needs boards of at least 70 × 70 mm and [adds strips to smaller ones](https://jlcpcb.com/help/article/common-pcba-after-sales-issues-and-faq). For the card, write this under "PCB Remark": "No V-cut. Use small perforated tabs (mouse bites), only on the left edge and on the lower third of the right edge, seen from the parts side with the antenna at the top right. Keep their holes outside the board outline." The reason: a V-shaped groove needs [0.4 mm without copper](https://jlcpcb.com/blog/v-cut-panelization-standards) beside it, and the card's copper begins 0.25 mm from the edge. The antenna and the vibration sensor sit at the top edge, and the switches on the right one. File the stumps flat, or the board will not go into the case.
- **Another maker.** The width of the antenna line depends on the insulation below it. If the layers are not the same, enter them in [rules.py](../ecad/revd/rules.py) and in [check_rev_d.py](../scripts/check_rev_d.py), find the width `RF_W` with [line_impedance.py](../sim/rf/line_impedance.py), and generate the board again.

For assembly, send the parts list and the placement file: card
([parts](../ecad/voxcard_main/voxcard_main_bom.csv), [placement](../ecad/voxcard_main/voxcard_main_pnp.csv)), dock
([parts](../ecad/voxdock/voxdock_bom.csv), [placement](../ecad/voxdock/voxdock_pnp.csv)).

- All parts sit on the top side.
- Leave out the parts marked "by hand": the card's battery and motor, and the dock's four spring pins (`J2`). You solder them yourself in sections 4 and 5. The positions `C28`, `C29` and `C30` stay empty until the antenna is tuned. `U4` stays empty too: it is a place for a second flash chip.
- **Send these rules along.** The two microphones (`MK1`, `MK2`) and the vibration sensor (`U6`) each have a small open hole. The rules follow the datasheets of the [microphone](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/8310/SPK0641HT4H-1.pdf) and the [sensor](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/6255/SDV01_003.pdf):
  - **Picking up:** the nozzle must stay off the holes, and the placement file only gives the middle of each part. On a microphone it belongs 0.7 mm off the middle, on the side of pads 1 and 4. On the sensor it belongs 0.54 mm off the middle, on the side of pads 4 to 6.
  - **Soldering:** the holes stay open. At most 260 °C, 60 to 80 seconds above 217 °C, at most 2.5 °C per second while heating up, and at most three passes. No vapour-phase soldering.
  - **Cleaning:** none. No washing, no brushing, no alcohol, no ultrasonic bath. Ask for no-clean flux.
  - **Air:** no compressed air into the holes, no suction on them, and no quick vacuum-packing.
- **Look up every order code again on the day you order.** Parts get discontinued: the first Rev D had a microphone that was no longer made. [parts_status.csv](../ecad/parts_status.csv) says what a shop and the maker showed for each code on 28 December 2026, and on which page. The last column of the parts lists, "Also accepted", names replacements that fit.
- **Buy the scarce parts first.** On 28 December 2026 Digi-Key had 2,875 vibration sensors and quoted about 31 weeks for more. Several capacitors and resistors were sold out there, but LCSC had them. The flash chip (`U3`) was on sale in one shop only: [LCSC](https://www.lcsc.com/product-detail/C54438339.html) had 452.
- **Read the flash chip's order code letter by letter.** GD5F8GM8**R**EYIGR runs on 1.8 V. With a **U** in that place it needs 3.3 V and does not work on this board. The same goes for the second choice of the diodes `D2` and `D3`: TPD1E05U06**DPY**R fits, with **DYA** in that place it is too large for the pads.
- Look at one vibration sensor from below: it must have six pads. An early version has five, in other places, and will not work. Store the sensors dry and away from strong magnets.
- In the maker's preview, compare pin 1 of every chip, both microphones, both switches, the light and the two small diodes (`D2`, `D3`) with the [assembly drawing](../ecad/voxcard_main/exports/voxcard_main_assembly_drawing.pdf). Makers count rotation differently. On the board, a dot, corner or triangle is printed at pin 1 of each chip and microphone. Two other parts differ: the antenna has its dot at the end that the radio line reaches, and the light (`D1`) has it between pins 2 and 3. At the diodes the printed frame is closed at the end of pin 1. Turned round, a diode pulls its line down, and the button or slider stops working. Compare the dock with [its drawing](../ecad/voxdock/exports/voxdock_assembly_drawing.pdf) as well, above all the surge clamp `D1`: turned round, it shorts the 5 V.
- Order a few mode sliders (MSK12C02) early and measure one. The design allows 1.50 mm of height and 1.6 mm of travel, and both numbers come from a shop listing.

## 2. Print the case and buy the rest

- Print the seven `print_*.stl` files in [mcad/exports](../mcad/exports) in resin or MJF nylon, in layers of 0.05 mm or finer. The tray and lid come out in one piece here; in metal they need the glued plastic corner.
- Everything else, from the battery to the rubber feet, is in [case_parts.csv](../mcad/case_parts.csv) with sizes.
- The battery is a custom order. For the first cards, a stock 2.0 × 30 × 40 mm cell of about 180 mAh should do. Nobody has tried one. It needs its own protection circuit, and with that it may be at most 42 mm long and 2.0 mm thick. Glue a separate 10 kΩ thermistor (B 3380) to its edge. One wire of it goes to the pad `T`, the other to `B−`.
- **Measure how thick the card's boards are when they arrive.** JLCPCB may deliver 0.73 to 0.93 mm, and in the 3D model all of that fits. At 0.93 mm the record switch just touches the lid. The thickness decides what you cut the four washers from: 0.3 mm silicone sheet for a board of 0.83 mm or more, **0.4 mm sheet for a thinner one.** With the wrong sheet a thin board sits loose.
- Measure the printed tray. From floor to rim it has to be 2.40 mm deep, because the motor needs up to 2.3 mm.

## 3. Test each board before it goes into a case

1. Check the solder joints under magnification. Do not wash or brush the board, and keep compressed air away from it. Then stick the seal over the hole in the vibration sensor (`U6`), a 2 mm dot of thin polyester tape as in [case_parts.csv](../mcad/case_parts.csv). The sensor's figures only hold with the hole closed. From now on no hot air and no oven, because heat with the hole closed can damage it. A soldering iron at the wire pads is far enough away.
2. With a multimeter, check that none of the pads `TP1` to `TP5` on the underside is shorted to `TP6`. The board only shows their names, which are in the table below.
3. Solder a 10 kΩ resistor between the pads `T` and `B−`. It stands in for the battery's thermistor.
4. Feed 3.7 V from a bench supply, limited to 100 mA, into `B+` and `B−`.
5. Measure against `TP6`:

| Pad | Printed on the board | What it is | Expect |
|---|---|---|---|
| `TP1` | SYS | `VSYS`, the system supply | about 3.7 V |
| `TP2` | 1V8 | 1.8 V supply | 1.75 to 1.85 V |
| `TP3` | 3V0 | 3.0 V supply | 2.9 to 3.1 V |
| `TP4` | MIC | microphone supply | 0 V until firmware switches it on |
| `TP5` | BAT | battery | 3.7 V |
| `TP6` | GND | ground | |

6. Connect a J-Link debug probe that works at 1.8 V through a Tag-Connect TC2030-CTX-NL cable (the one wired for Arm Cortex) and read the processor's ID.
7. Load the [test program](../firmware/bringup/README.md) and read its report. It checks the power chip, the flash chip, both microphones, the vibration sensor, both lights and the record button. Test 5 has to end with `[OPEN]` here, because the motor is not soldered yet, and all others with `[PASS]`.
8. Try the motor. Its wires are 15 mm long, but the way to the board is about 50 mm. So first lengthen both by 40 mm, with thin insulated wire (AWG 32) and shrink sleeves. Stick the motor's bare side onto the flash chip (`U3`) with double-sided tape, because the program also checks that the vibration sensor feels it. Save the motor's own tape for the case. Hold red on `M+` and blue on `M−` and run the program again. The motor should buzz for a good second. It takes [at most 50 mA](https://vybronics.hk/wp-content/uploads/datasheet-files/Vybronics-VCLP0820B004L-datasheet.pdf), so the limit of 100 mA can stay. Test 5 must now end with `[PASS]`. The report may say that `U7` finds no motor but `U6` feels one run. That is fine.
9. When everything passes, remove the resistor. The motor and the battery are soldered in section 4.

## 4. Put the card together

![Every part of the card](../mcad/exports/voxcard_exploded_views.png)

1. **Back.** Glue the steel ring into its groove. The gap in the ring faces the contacts.
2. **Tray.** Glue in the contact bezel and the two magnets. The magnets' poles are in [case_parts.csv](../mcad/case_parts.csv). Try them against the dock's magnets before the glue sets. Stick the motor down with its own tape, pressing with less than 0.5 kg. Its wires go round the free end of the cross rib and up between the battery and the middle rib. That gap is only 1.1 mm wide, so the two joints stay down beside the motor.
3. **Under the board.** Lay in the insulating film. It has a hole where the vibration sensor (`U6`) will sit. Glue the sensor shim into that hole, straight onto the tray, with a thin layer of epoxy. Put another thin layer on top just before the board goes in. Soft glue or tape would swallow the phone's vibration. After this the board stays in the tray for good, so finish every measurement on its underside first.
4. **Board.** Set it over the four pillars, parts facing up. Hold it down beside the pillars, for example with small clamps, until the epoxy is hard. Do not press on the sensor. Drop the button and slider into their slots from above.
5. **Battery.** Fix it with thin double-sided tape and lay the foam on top. Lead the wires through the opening in the rib. Solder the motor first, red to `M+` and blue to `M−`, then the battery: `B−`, `T`, and `B+` last. Keep the bare ends covered until then. Run the test program once more before the lid goes on: test 5 must end with `[PASS]`, and you must feel the motor buzz.
6. **On the board.** Put on the four washers, cut from the sheet that fits the board's thickness (section 2), the thermal pad on the power chip (`U2`), the silicone pad behind the contacts, and a gasket on each microphone. **The gasket's hole goes over the sound port, which is 0.97 mm off the middle.** Nothing may be pushed into the port.
7. **Lid.** Put in the light pipe, or a drop of clear UV resin. Hook in the antenna corner first, then lay the lid down. The washers, the pads and the foam are a little thicker than their gaps, so it stands up by a few tenths of a millimetre at first. Press along its rim until it lies flat. By a rough calculation that takes the weight of 2 to 5 kg. Then tighten the six M1.2 screws by hand, crosswise.

If the lid rocks, or needs clearly more than that, stop and find out what is in the way. Do not pull it down with the
screws.

- **Close the lid for good only when firmware that can charge is loaded.** The contacts for the debug probe lie under it, and threads in printed plastic wear out soon.
- **Do not press on a printed lid over the battery.** It is about thirty times softer than the aluminium one and reaches the battery at once.

## 5. Put the dock together

1. Glue the two magnets into the cradle from below, poles as in [case_parts.csv](../mcad/case_parts.csv).
2. Put the four spring pins into the board, screw the board to the cradle with four M2 × 5 screws so that the cradle holds the pins straight, and solder them from below.
3. Plug in USB-C without a card. The green light comes on, and a multimeter between the two outer spring pins reads 5 V.
4. Close the base with the other four screws and stick on the feet.

## 6. The first charge

- **Firmware.** Charge only with firmware that sets the end voltage to 4.20 V and stops below 0 °C and above 45 °C. The test program does not charge.
- **Current.** Start with half of the battery's capacity: 90 mA for the stock cell of about 180 mAh, 105 mA for the custom one. Never go above what the cell's datasheet allows.
- **Keep a printed card at 90 mA.** Plastic does not spread the heat. At 210 mA the spot over the power chip would get about 35 °C warmer than the room, by [simulation](VERIFICATION_REPORT.md#4-heat-while-charging). That is too hot to hold and may soften the plastic.
- **Battery.** Charge only a cell with its own protection circuit, on a surface that cannot burn, and stay with it.
- **Temperature.** Measure it yourself during the first charge, and do not rely on the thermistor alone. The dock only works with the lid on, because its pins push the board up. So tape a thin thermocouple to the battery's edge before you close the lid, and lead its wire out through the slider's opening. Stop at 45 °C.

## 7. What to measure on the first five

| Measure | The design expects |
|---|---|
| Current while recording a meeting | 5 to 13 mA |
| Current in sleep | about 7 µA plus the power chip |
| Supply ripple | a few mV, up to 50 mV in the battery-saving mode |
| Motor start with a nearly empty battery (3.3 V) | the card does not restart. The motor takes at most 50 mA, and the power chip allows about 270 mA |
| Speed of the 32 MHz crystal | less than 40 ppm too fast or too slow. Its setting in the [firmware plan](../firmware/ARCHITECTURE.md) is calculated |
| Warmest spot on the case, while charging | 17 °C above the room with a printed case at 90 mA, over the power chip. 12 °C with a metal case at 210 mA |
| Motor, with a phone's magnets on the card's back | it starts and buzzes as before. Its maker advises against magnets nearby, and its edge is 4.6 mm from the steel ring |
| Antenna, with the lid on, from 2.40 to 2.48 GHz | at least 10 dB return loss after tuning `R10` and `C28` to `C30` |
| Bluetooth range, next to a Nordic development kit | shorter; about half the radiated power |
| Dock contacts | all four connect in 100 of 100 tries |
| Sound from both microphones | no whistle from the supplies, no echo from a leaking gasket |
| Sound data wire, with an oscilloscope, in both positions of the switch `U9` | the data stands still within 125 ns after each clock edge |
| A phone call through the vibration sensor | **not known.** An [estimate](VERIFICATION_REPORT.md#9-phone-calls) gives a good chance at the usual call volume and less than an even one when the phone is set quiet, both in a quiet place. This is the biggest open question of the product |

## 8. When to order metal cases

All of these have to be true for the printed version first:

- The lid closes with light pressure on its rim, and the button and slider work through the case.
- The dock connects every time.
- A phone call recorded through the vibration sensor can be understood.
- The mode slider, the board thickness and the battery have been measured.

Then order one metal set. The STEP files are in [mcad/exports](../mcad/exports). Tell the maker:

- `Bottom_Tray_Al6061` and `Top_Lid_Al6061` are 6061-T6 aluminium. No anodising on the four pillars inside the tray, because they ground the case.
- The six holes of 0.95 mm in the tray get an M1.2 × 0.25 thread.
- The antenna corner is two plastic parts, `Tray_Corner_Plastic` and `Lid_Corner_Plastic`, one glued to the tray and one to the lid. They are polycarbonate with 20 % glass and must never be plated or painted with metal.

Measure and tune the antenna again in the metal case. Printed plastic hides what the aluminium does to it.
