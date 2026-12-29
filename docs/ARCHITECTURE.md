# How VoxCard Rev D works

**Designed and checked on the computer, not built.** What was checked is in
[VERIFICATION_REPORT.md](VERIFICATION_REPORT.md), what changed since Rev C in [REV_D_CHANGES.md](REV_D_CHANGES.md).

## What it is

- **VoxCard** is a voice recorder the size of a bank card, 85.6 × 54 × 3.4 mm, that sticks to the back of a phone by the phone's magnet ring. It records meetings through two microphones. In a phone call, one microphone takes your own voice, and a vibration sensor on the phone's back is meant to take the caller's.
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
    PMIC -- 3.0 V --> LDO[Regulator for sound]
    PMIC -- 3.0 V --> HAP[Motor driver]
    PMIC --> LED[Red and green light]
    LDO -- 1.8 V --> MIC[2 microphones]
    LDO -- 1.8 V --> VIB[Vibration sensor]
    MIC -- sound --> CPU
    VIB -- voice of the caller --> CPU
    SLIDE[Mode slider] --> CPU
    CPU <-- recordings --> FLASH[Flash chip, 1 GB]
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
| `VDD_1V8` | 1.8 V | first converter, set by `R1` | processor, flash, shared bus |
| `VDD_3V0` | 3.0 V | second converter, set by `R2` | regulator for sound, motor driver |
| `AVDD_1V8` | 1.8 V | `U5`, switched by the processor | microphones, vibration sensor, clock switch |

Both converters start on their own when a battery or USB is connected. Charging does not: firmware has to turn it on.

**Keep 3.0 V on while 1.8 V is on.** The shared bus is pulled up to 1.8 V. If 3.0 V were switched off alone, the bus
would push current into the motor driver. To switch everything off, use the power chip's ship mode.

## Why it is made this way

| Choice | Reason |
|---|---|
| Flash on ordinary SPI | The processor's fast flash port only runs another kind of flash (NOR). Ordinary SPI at 32 MHz is still far faster than USB can take the recordings |
| One flash chip, GD5F8GM8REYIG, and an empty place for a second (`U4`) | The maker of the two chips used before advises against them for new designs. The new one holds as much as both and costs about half. The empty place is there for more storage, or for a pair of smaller chips if this one cannot be bought |
| Vibration sensor SDV01-003 | Made for picking up a voice through a solid body, and connected like a microphone. By [calculation](VERIFICATION_REPORT.md#9-phone-calls) it needs a twentieth of the movement that the motion sensor used before it needs. Whether it picks up a call through a phone's back **has not been tried** |
| Microphones SPK0641HT4H-1 | They run at the clock of meetings, 1.28 MHz, and also at 768 kHz, the only one for which the vibration sensor's datasheet gives figures. So one clock can serve both in a phone call, if the processor can record at 768 kHz |
| A switch in the sound clock (`U9`) | One data wire carries two channels. In a phone call the left one takes your own voice and the right one the caller, so a transcript can tell who said what |
| Sensor between two pillars | Lid and board hardly give way there. In the simulation of the metal case, the lid does not touch the sensor even under a firm thumb press |
| Record button on the power chip | The button wakes the card from ship mode, and its line carries battery voltage that the processor must not see |
| One plastic corner | An aluminium wall beside the antenna leaves less than 1 % of the radio power |
| Six screws, no glue | The battery can be replaced. EU rules generally require that from 18 February 2027 |
| Case grounded on four pillars | Static from a hand goes to ground instead of into the electronics |
| A ready-made layer stack for the circuit board | The width of the antenna line depends on how thick the insulation is. A maker's own stack costs nothing extra, and every thickness in it is published |
| Battery about 210 mAh | That is what a 2.0 mm thin cell of this size really holds |

## The card's circuit board

37 × 48 mm, 0.83 mm thick, 6 layers. All parts are on one side, so it is assembled in one pass. The underside only has
the dock contacts and test pads.

| Layer | Thickness | Use |
|---|---|---|
| Top copper | 0.035 mm | parts, antenna line, short connections |
| Insulation | 0.1164 mm | |
| Inner 1 | 0.0152 mm | ground, unbroken |
| Insulation | 0.13 mm | |
| Inner 2 | 0.0152 mm | signals |
| Insulation | 0.2028 mm | |
| Inner 3 | 0.0152 mm | ground |
| Insulation | 0.13 mm | |
| Inner 4 | 0.0152 mm | 1.8 V |
| Insulation | 0.1164 mm | |
| Bottom copper | 0.035 mm | signals, dock contacts, ground |

This is `JLC06081H-2116`, a ready-made stack of the board maker JLCPCB, copied from
[its calculator](https://jlcpcb.com/pcb-impedance-calculator) on 29 December 2026. JLCPCB gives 0.83 mm for the finished
board. A delivered one may be up to 0.10 mm thinner or thicker.

- Smallest track and gap 0.09 mm, vias 0.30 mm with a 0.15 mm hole, filled and plated over where they sit in a pad.
- The antenna line is 0.18 mm wide for 50 Ω, with solid ground right below it. On the top layer only the way to the antenna is that wide, and a [note](../ecad/voxcard_main/exports/gerbers/voxcard_main_impedance.jpg) among the factory files shows the maker which line it is.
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
| Battery / board | 0.50 to 2.50 mm | 0.70 to 1.53 mm |
| Foam / parts | 2.50 to 2.80 mm | 1.53 to 2.90 mm |
| Lid | 2.80 to 3.40 mm | 2.90 to 3.40 mm |

The lid is hollowed by 0.28 mm over the record switch, by 0.25 mm over the mode slider and the vibration sensor, and by
0.15 mm over the antenna. That leaves 0.22 mm of metal over the record switch, and no metalworker has confirmed yet that it
can be milled so thin. Metal parts are 6061-T6 aluminium, the corner is polycarbonate with 20 % glass, glued on with a 2 mm
overlap.

![The card without its lid](../mcad/exports/voxcard_inside_view.png)

## The dock

A recess 1.6 mm deep in the shape of the whole card, with 0.2 mm of play. The board hangs under it, so the height of the
pins depends on one printed part only. When the card is in, each pin is pressed 0.70 mm of its 1.40 mm. One magnet on
each side of the pins pulls the card down, together about 8 N, and the pins push back with about 2.4 N.

A card put in the wrong way round finds no magnets and rides up on the pins. Its metal back could then bridge them. The
current limiter is there for that, and for keys and coins.

![The card in its dock](../mcad/exports/voxdock_with_card.png)
