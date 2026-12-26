# Building the first VoxCards

**Nobody has built Rev D yet.** Build about five, in this order, and expect to find mistakes. Do not order metal cases
until the printed one fits (step 8).

The [test program](../firmware/bringup/README.md) for section 3 has never run on a board. The product firmware does not
exist yet, and without it the card will not charge.

## 1. Order the boards

Send everything in the `gerbers` folder of each board as one zip:
[card](../ecad/voxcard_main/exports/gerbers), [dock](../ecad/voxdock/exports/gerbers).

| | Card | Dock |
|---|---|---|
| Size | 37 × 48 mm | 41 × 17.5 mm |
| Layers | 6 | 2 |
| Thickness | 0.80 mm | 1.60 mm |
| Layer stack | as in [ARCHITECTURE.md](ARCHITECTURE.md#the-cards-circuit-board) | standard |
| Copper | 35 µm outside, 17.5 µm inside | 35 µm |
| Surface | ENIG gold. Hard gold on the four dock contacts for cards that will be docked daily | ENIG gold |
| Vias | 0.30 mm with 0.15 mm hole, filled and plated over | standard |
| Smallest track and gap | 0.09 mm | 0.15 mm |
| Impedance | 50 Ω ± 10 % for the 0.15 mm antenna line on the top layer, over the ground on inner layer 1 | none |

Ask the maker to confirm the card's layer stack **before** paying. If they use other insulation thicknesses, the
antenna line needs another width: change `RF_W` in [rules.py](../ecad/revd/rules.py) and generate the board again.

For assembly, send the parts list and the placement file: card
([parts](../ecad/voxcard_main/voxcard_main_bom.csv), [placement](../ecad/voxcard_main/voxcard_main_pnp.csv)), dock
([parts](../ecad/voxdock/voxdock_bom.csv), [placement](../ecad/voxdock/voxdock_pnp.csv)).

- All parts sit on the top side.
- Leave out the parts marked "wired by hand". The positions `C28`, `C29` and `C30` stay empty until the antenna is tuned.
- Leave out the dock's four spring pins (`J2`) too. You solder them yourself in step 5.
- Compare pin 1 of every chip, both switches and the light with the [assembly drawing](../ecad/voxcard_main/exports/voxcard_main_assembly_drawing.pdf) in the maker's preview. Makers count rotation differently.
- Order a few mode sliders (MSK12C02) early and measure one. The design allows 1.50 mm of height and 1.6 mm of travel, and both numbers come from a shop listing.

## 2. Print the case and buy the rest

- Print the seven `print_*.stl` files in [mcad/exports](../mcad/exports) in resin or MJF nylon, in layers of 0.05 mm or finer. The tray and lid come out in one piece here; in metal they need the glued plastic corner.
- Everything else, from the battery to the rubber feet, is in [case_parts.csv](../mcad/case_parts.csv) with sizes.
- The battery is a custom order. A stock 2.0 × 30 × 40 mm cell with its own protection circuit fits for the first cards. Glue a separate 10 kΩ thermistor to it.
- Measure the boards when they arrive. Up to 0.90 mm thick, everything fits even with the tallest parts.

## 3. Test each board before it goes into a case

1. Check the solder joints under magnification.
2. With a multimeter, check that none of the pads `TP1` to `TP5` on the underside is shorted to `TP6`.
3. Solder a 10 kΩ resistor between the pads `T` and `B−`. It stands in for the battery's thermistor.
4. Feed 3.7 V from a bench supply, limited to 100 mA, into `B+` and `B−`.
5. Measure against `TP6` (ground):

| Pad | What it is | Expect |
|---|---|---|
| `TP1` | `VSYS` | about 3.7 V |
| `TP2` | 1.8 V supply | 1.75 to 1.85 V |
| `TP3` | 3.0 V supply | 2.9 to 3.1 V |
| `TP4` | microphone supply | 0 V until firmware switches it on |
| `TP5` | battery | 3.7 V |

6. Connect a debug probe that works with 1.8 V through a Tag-Connect TC2030-CTX-NL cable (the one wired for Arm Cortex) and read the processor's ID.
7. Load the [test program](../firmware/bringup/README.md) and read its report. It checks the power chip, both flash chips, the vibration sensor, both microphones, both lights and the record button. "U7 finds no motor" is right here, because the motor is not soldered yet.
8. Try the motor. Raise the supply's limit to 300 mA first, because this motor takes [up to 190 mA](https://datasheet.sic-components.com/small-electric-vibrator-motor.html) to start. Hold its two leads on `M+` and `M−` and run the program again. The motor should buzz for half a second.
9. When everything passes, remove the resistor. The motor and the battery are soldered in section 4.

## 4. Put the card together

![Every part of the card](../mcad/exports/voxcard_exploded_views.png)

1. **Back.** Glue the steel ring into its groove. The gap in the ring faces the contacts.
2. **Tray.** Glue in the contact bezel, the two magnets and the motor. The magnets' poles are in [case_parts.csv](../mcad/case_parts.csv). Try them against the dock's magnets before the glue sets.
3. **Under the board.** Lay in the insulating film, then glue the sensor shim where the vibration sensor (`U6`) will sit.
4. **Board.** Set it over the four pillars, parts facing up. Drop the button and slider into their slots from above.
5. **Battery.** Fix it with thin double-sided tape and lay the foam on top. Lead the wires through the opening in the rib. Solder the motor to `M+` and `M−` first, then the battery: `B−`, `T`, and `B+` last. Keep the bare ends covered until then. Run the test program once more before the lid goes on: the motor must buzz now.
6. **On the board.** Put on the four washers, the thermal pad on the power chip (`U2`), the silicone pad behind the contacts, and a gasket on each microphone. **The gasket's hole goes over the sound port, which is 0.78 mm off the middle.**
7. **Lid.** Put in the light pipe, or a drop of clear UV resin. Hook in the antenna corner first, then lay the lid down and tighten the six M1.2 screws by hand, crosswise.

If the lid does not lie flat on its own, stop and find out what is in the way. Do not pull it down with the screws.

## 5. Put the dock together

1. Glue the two magnets into the cradle from below, poles as in [case_parts.csv](../mcad/case_parts.csv).
2. Put the four spring pins into the board, screw the board to the cradle with four M2 × 5 screws so that the cradle holds the pins straight, and solder them from below.
3. Plug in USB-C without a card. The green light comes on, and `TP1` to `TP2` on the dock's board reads 5 V.
4. Close the base with the other four screws and stick on the feet.

## 6. The first charge

- Charge only with firmware that sets the end voltage to 4.20 V, starts at 105 mA or less, and stops below 0 °C and above 45 °C.
- Charge only a cell with its own protection circuit, on a surface that cannot burn, and stay with it.
- Measure the battery's temperature yourself during the first charge. Do not rely on the thermistor alone.

## 7. What to measure on the first five

| Measure | The design expects |
|---|---|
| Current while recording a meeting | 5 to 13 mA |
| Current in sleep | about 12 µA plus the power chip |
| Supply ripple | a few mV, up to 50 mV in the battery-saving mode |
| Motor start with a nearly empty battery (3.3 V) | the card does not restart. It may take 220 mA, and the power chip allows about 270 mA |
| Speed of the 32 MHz crystal | less than 40 ppm too fast or too slow. Its setting in the [firmware plan](../firmware/ARCHITECTURE.md) is calculated |
| Warmest spot on the case, charging at 210 mA | 12 °C above the room |
| Antenna, with the lid on, from 2.40 to 2.48 GHz | at least 10 dB return loss after tuning `R10` and `C28` to `C30` |
| Bluetooth range, next to a Nordic development kit | shorter; about half the radiated power |
| Dock contacts | all four connect in 100 of 100 tries |
| Sound from both microphones | no whistle from the supplies, no echo from a leaking gasket |
| A phone call through the vibration sensor | **unknown.** This is the biggest open question of the product |

## 8. When to order metal cases

All of these have to be true for the printed version first:

- The lid closes without force, and the button and slider work through the case.
- The dock connects every time.
- A phone call recorded through the vibration sensor can be understood.
- The mode slider, the board thickness and the battery have been measured.

Then order one metal set. The STEP files are in [mcad/exports](../mcad/exports). Tell the maker: 6061-T6 aluminium, no
anodising on the four pillars inside the tray (they ground the case), and the antenna corner is a separate plastic part
that must never be plated or painted with metal. Measure and tune the antenna again in the metal case. Printed plastic
hides what the aluminium does to it.
