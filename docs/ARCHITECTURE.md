# How VoxCard Rev D works

**Designed and checked on the computer, not built.** What was checked is in
[VERIFICATION_REPORT.md](VERIFICATION_REPORT.md), what changed since Rev C in [REV_D_CHANGES.md](REV_D_CHANGES.md).

## What it is

- **VoxCard** is a voice recorder the size of a bank card, 85.6 × 54 × 3.4 mm, that sticks to the back of a phone by the phone's magnet ring. It records meetings through two microphones. For phone calls it has a vibration sensor that feels the phone's back.
- **VoxDock** charges the card and connects it to a computer over USB-C. The card drops into a recess, magnets pull it down, and four spring pins touch its gold contacts.

## The parts and how they connect

```mermaid
flowchart LR
  subgraph Dock
    USBC[USB-C port] -- 5 V --> LIM[Current limiter, 0.6 A]
    LIM --> PINS[4 spring pins]
    USBC -- USB data --> PINS
  end
  subgraph Card
    PADS[4 gold contacts] -- 5 V --> PMIC[Power chip nPM1300]
    PADS -- USB data --> CPU[Processor nRF5340]
    BAT[Battery, about 210 mAh] <--> PMIC
    BTN[Record button] --> PMIC
    PMIC -- 1.8 V --> CPU
    PMIC -- 3.0 V --> LDO[Microphone regulator]
    PMIC -- 3.0 V --> HAP[Motor driver]
    PMIC --> LED[Red and green light]
    LDO -- 1.8 V --> MIC[2 microphones]
    MIC -- sound --> CPU
    IMU[Vibration sensor] -- phone calls --> CPU
    SLIDE[Mode slider] --> CPU
    CPU <-- recordings --> FLASH[2 flash chips, 1 GB]
    CPU --> ANT[Bluetooth antenna]
    HAP --> MOT[Vibration motor]
  end
  PINS --- PADS
```

Exact parts with order codes: [card](../ecad/voxcard_main/voxcard_main_bom.csv), [dock](../ecad/voxdock/voxdock_bom.csv),
[everything that is not on a board](../mcad/case_parts.csv). The schematics are
[here](../ecad/voxcard_main/exports/voxcard_main_schematic.pdf) and [here](../ecad/voxdock/exports/voxdock_schematic.pdf).
Which processor pin does what is in [firmware/ARCHITECTURE.md](../firmware/ARCHITECTURE.md).

## Supplies

| Name | Voltage | Made by | Feeds |
|---|---|---|---|
| `VSYS` | battery or USB voltage | power chip | both converters, status light |
| `VDD_1V8` | 1.8 V | first converter, set by `R1` | processor, flash, vibration sensor, shared bus |
| `VDD_3V0` | 3.0 V | second converter, set by `R2` | microphone regulator, motor driver |
| `AVDD_1V8` | 1.8 V | `U5`, switched by the processor | microphones |

Both converters start on their own when a battery or USB is connected. Charging does not: firmware has to turn it on.

**Keep 3.0 V on while 1.8 V is on.** The shared bus is pulled up to 1.8 V. If 3.0 V were switched off alone, the bus
would push current into the motor driver. To switch everything off, use the power chip's ship mode.

## Why it is made this way

| Choice | Reason |
|---|---|
| Flash on ordinary SPI | The processor's fast flash port only runs another kind of flash (NOR). Ordinary SPI at 32 MHz is still far faster than USB can take the recordings |
| Vibration sensor LSM6DSV16X | Reads vibration 7,680 times a second, enough for speech up to about 3 kHz. The part made for this job, LIS25BA, is being discontinued. Whether it picks up a call through a phone's back **has not been tried** |
| Record button on the power chip | The button wakes the card from ship mode, and its line carries battery voltage that the processor must not see |
| One plastic corner | An aluminium wall beside the antenna leaves less than 1 % of the radio power |
| Six screws, no glue | The battery can be replaced. EU rules generally require that from 18 February 2027 |
| Case grounded on four pillars | Static from a hand goes to ground instead of into the electronics |
| Battery about 210 mAh | That is what a 2.0 mm thin cell of this size really holds |

## The card's circuit board

37 × 48 mm, 0.80 mm thick, 6 layers. All parts are on one side, so it is assembled in one pass. The underside only has
the dock contacts and test pads.

| Layer | Thickness | Use |
|---|---|---|
| Top copper | 0.035 mm | parts, antenna line, short connections |
| Insulation | 0.10 mm | |
| Inner 1 | 0.0175 mm | ground, unbroken |
| Insulation | 0.14 mm | |
| Inner 2 | 0.0175 mm | signals |
| Insulation | 0.14 mm | |
| Inner 3 | 0.0175 mm | ground |
| Insulation | 0.14 mm | |
| Inner 4 | 0.0175 mm | 1.8 V |
| Insulation | 0.10 mm | |
| Bottom copper | 0.035 mm | signals, dock contacts, ground |

- Smallest track and gap 0.09 mm, vias 0.30 mm with a 0.15 mm hole, filled and plated over where they sit in a pad.
- The antenna line is 0.15 mm wide for 50 Ω, with solid ground right below it.
- The antenna has 4 × 6 mm at the board edge without copper on any layer, as its maker asks.

The dock's board is 41 × 17.5 × 1.6 mm with 2 layers and ordinary tolerances.

## The card's case

All files share one coordinate system: the origin is the middle of the back face, X to the right, Y up, Z towards the
front. The case reads hole positions and part heights from the board file, so the two cannot drift apart.

| Area | X | What is in it |
|---|---|---|
| Battery bay | −41.0 to 1.2 mm | battery, vibration motor |
| Rib | 1.2 to 2.7 mm | stiffens the card, with an opening for the wires |
| Board bay | 2.7 to 41.0 mm | circuit board, dock magnets, contacts |
| Plastic corner | beyond X 26 and Y 13 | antenna |

| Height above the back face | Over the battery | Over the board |
|---|---|---|
| Floor | 0 to 0.50 mm | 0 to 0.50 mm |
| Insulating film, sensor shim | | 0.50 to 0.70 mm |
| Battery / board | 0.50 to 2.50 mm | 0.70 to 1.50 mm |
| Foam / parts | 2.50 to 2.80 mm | 1.50 to 2.90 mm |
| Lid | 2.80 to 3.40 mm | 2.90 to 3.40 mm |

The lid is hollowed by 0.25 mm over the two switches and by 0.15 mm over the antenna. Metal parts are 6061-T6
aluminium, the corner is polycarbonate with 20 % glass, glued on with a 2 mm overlap.

![The card without its lid](../mcad/exports/voxcard_inside_view.png)

## The dock

A recess 1.6 mm deep in the shape of the whole card, with 0.2 mm of play. The board hangs under it, so the height of the
pins depends on one printed part only. When the card is in, each pin is pressed 0.70 mm of its 1.40 mm. One magnet on
each side of the pins pulls the card down, together about 8 N, and the pins push back with about 2.4 N.

A card put in the wrong way round finds no magnets and rides up on the pins. Its metal back could then bridge them. The
current limiter is there for that, and for keys and coins.

![The card in its dock](../mcad/exports/voxdock_with_card.png)
