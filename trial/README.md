# Can the sensor pick up a phone call?

VoxCard is meant to feel a caller's voice through the back of the phone, with a Goertek SDV01-003 vibration sensor. That is
only [calculated](../docs/VERIFICATION_REPORT.md#9-phone-calls). This trial finds out, before anyone orders a VoxCard board:
the sensor sits on a small board of its own that sticks to a phone like the card, and a program leads you through two calls.
It ends with GO, NO GO or TRY AGAIN.

> **Nobody has tried any of this.** The board has not been made, the kit's program has never run on a kit, and the
> judging has only seen made-up recordings. Expect to find mistakes.

A rehearsal shows what awaits you. It needs no hardware, only [uv](https://docs.astral.sh/uv/) and a terminal in the main
folder of this project:

```bash
uv run trial/trial.py --demo
```

## What to buy

| | Order code |
|---|---|
| Nordic development kit nRF5340-DK | Digi-Key 1490-NRF5340-DK-ND |
| Two USB cables, type A to micro-B | Adafruit 592, Digi-Key 1528-592-ND |
| Jumper wires, 30 cm, socket to pin | Adafruit 824, Digi-Key 1528-1160-ND |
| Two steel rings, 45 to 46 mm inside, 55 to 56 mm outside, at most 0.6 mm thick, sold for MagSafe. Plain steel, not rings of magnets | Amazon B0CN2DVDXL, or Baseus PCCH000001 |
| Polyester tape, 0.05 mm thin | 3M 850R-0.5-5, Digi-Key 1067-850R-0.5-5-ND |
| Small strong magnet, 9.5 × 3.2 mm | Radial Magnets 9151, Digi-Key 469-9151-ND |
| Epoxy glue with two parts | Devcon 14250 |

You also need a phone with a magnet ring in its back (MagSafe or Qi2), and somebody who can call you from another place.

## What to do

**1. Order the board.** You need a maker that also buys and solders the parts, such as JLCPCB or PCBWay. Ask first whether it
can get `U1` in the version with six pads. Then order five boards with 2 layers, 1.6 mm thick, with a gold surface (ENIG), two
of them fitted with parts on the top side. Send the [board files](board/voxtrial_gerbers.zip), the
[parts list](board/voxtrial_bom.csv) and the [placement list](board/voxtrial_pnp.csv). In the maker's preview, `U1`, `MK1` and
`U2` must be turned as in this [drawing](board/exports/voxtrial_assembly_drawing.pdf). Copy this into the remarks:

> U1 (sensor) and MK1 (microphone) have small holes on top, which must stay open. Keep the nozzle off them: pick up U1 0.54 mm
> off its middle, on the side of pads 4 to 6, and MK1 0.7 mm off its middle, on the side of pads 1 and 4. Reflow at most
> 260 °C, 60 to 80 seconds above 217 °C, heating up by at most 2.5 °C per second, at most 3 passes, no vapour phase. No-clean
> flux. Do not wash or brush the boards, blow no air into the holes, and do not pack the boards under vacuum. Please remove
> the rails.

If strips are left on two sides, snap them off and file the edges flat. Write 1 and 2 into the field "board number".

**2. Close the hole.** The sensor is the metal box marked VIBRATION SENSOR. Its hole is only three pinpricks, in the half that
the printed arrow points to. The clearer dot in a corner is just a mark. Cut a piece of the polyester tape, 3 × 2 mm, lay it
over the lid with tweezers, and press it down along its edges. From now on, no hot air, no oven and no washing.

**3. Put it together.** Glue each finished board onto a bare one with a thin layer of epoxy, parts up, edges in line. Hold
them together with clothes pegs until the glue is hard. Stick a steel ring into the circle on the underside.

```
        sensor     microphone      plugs, taped down
     _____▂__________▂_______________▄▄▄▄____
    |____________ finished board ____________|
    |______________ bare board ______________|     glued together, about 28 g
          ▀▀▀▀▀                  ▀▀▀▀▀             steel ring
    ==========================================     back of the phone, without its case
```

The weight matters. The card weighs about as much, and a lighter board shakes more, so the result would look too good. Pull
five wires off the strip in one piece. While the kit is off, connect `A0`, `A1`, `A2`, `A3` and `GND` of board 1 to the pins
of the same name on the kit. Tape the plugs to the board so that nothing rattles.

**4. Load the program.** Connect both USB sockets of the kit to the computer and switch it on. Install Nordic's free
[nRF Connect for Desktop](https://www.nordicsemi.com/Products/Development-tools/nRF-Connect-for-Desktop), open
"Programmer" in it, select the kit, add the file [voxtrial.hex](firmware/voxtrial.hex) and click "Erase & write". If the
app says that the chip is protected, click "Recover" first.

**5. Make the recordings.** Start this, and do what it says:

```bash
uv run trial/trial.py
```

It first makes two files to send: a tone for your phone, and a sheet of digits for the caller, who needs it on paper or on a
second screen. Then it measures the sensor by itself. After that come two calls: one at the volume that sounds comfortable to
you, which the report calls normal volume, and one at full volume. Set the first one with care and in a quiet room: by the
[calculation](../docs/VERIFICATION_REPORT.md#9-phone-calls), nothing matters more than how loud the call is. The program asks
how many presses of the volume key lie between the two, so that you can repeat a call at the same volume.

In each call the caller is silent for half a minute and then reads digits aloud. You hold the phone to your ear as always, with
the loudspeaker off, keep still and say nothing. At the end somebody listens to what the sensor felt and types the digits.

Everything in the calls is recorded twice, because two speeds are possible for the card: 768 kHz, for which the sensor's maker
gives figures, and 1280 kHz, as in a meeting. The better one counts.

Ask the caller for permission first. The recordings stay on your computer, in `trial/results`.

## What the result means

| Result | Meaning | What next |
|---|---|---|
| **GO** | The caller can be understood, even at normal volume | Repeat the calls with two other phones |
| **GO, BUT ONLY WHEN LOUD** | Only at full volume | The same. Then decide whether that is good enough |
| **NO GO** | Not even at full volume | Repeat it with board 2, because soldering can damage a sensor. Then try two other phones. If they all say NO GO, do not order VoxCard boards with this sensor |
| **TRY AGAIN** | Something went wrong, and the report says what | Put it right and make the calls again |

If the phones disagree, that is the result: it depends on the phone. "Understood" means two things at once: the voice stands
out from the noise by the limit of the calculation and 2 dB more, and at least 80 % of the typed digits are right. A GO
answers this one question. It does not make VoxCard ready to build. If the report ends with a list "To do before VoxCard
boards are ordered", that comes first.

## What else the report answers

| Open question | Good answer | Bad answer |
|---|---|---|
| Can the processor record at 768 kHz? Its maker does not say | yes | no: the card has to use 1280 kHz for calls as well |
| How much does the sensor hiss at each speed? | at most 6 / 3 / 2, "kept" | "times as much": quiet callers get lost |
| How strong is its output at 1280 kHz? | −13 to −17 dBFS | about −31, as in an old datasheet: calls are better recorded at 768 kHz |
| Does the gain act before the rounding to 16 bits? | yes | no: a weak output then costs even more |
| Does it leave the shared data wire alone, also before its first clock edge? | three times yes | no: it disturbs the microphones in a meeting. The report says what the card then needs |
| In which direction does it feel? | up and down through the board | also along the board: more noise from the hand |
| Do magnets disturb it? | twice "no effect" | "disturb": the card has to keep it away from the ring |

The trial cannot show everything. It takes place in a quiet room, and a noisy one makes it harder. It goes by the volume that
you like, and somebody who likes calls quieter may get another result. The kit runs the sensor at 3.0 V and the card at 1.8 V.
There is no case around the board, and nobody walks about with the phone in a pocket.

## Parts on the board

The board maker buys these. On 28 December 2026 all of them were in stock: see [this list](board/parts_status.csv) and the
[card's list](../ecad/parts_status.csv). If `C1` is sold out, any 10 µF capacitor for 10 V in size 0603 will do. `U1`, `MK1`
and `U2` must be exactly these.

| Part | Name | Order code |
|---|---|---|
| `U1` vibration sensor | Goertek SDV01-003 | Digi-Key 4090-SDV01-003CT-ND |
| `MK1` microphone | Syntiant SPK0641HT4H-1 | Digi-Key 6017-SPK0641HT4H-1CT-ND |
| `U2` switch | Texas Instruments SN74LVC1G66DBVR | Digi-Key 296-13253-1-ND |
| `J1` pins | Harwin M20-8900505 | Digi-Key 952-3266-ND |
| `C1` 10 µF | Samsung CL10A106KP8NNNC | LCSC C19702 |
| `C2` `C3` `C4` 100 nF | Murata GRM155R71C104KA88D | Digi-Key 490-3261-1-ND |
| `R1` 47 Ω | Yageo RC0402FR-0747RL | Digi-Key 311-47.0LRCT-ND |
| `R2` `R3` 100 Ω | Yageo RC0402FR-07100RL | Digi-Key 311-100LRCT-ND |
| `R4` `R5` 100 kΩ | Yageo RC0402FR-07100KL | Digi-Key 311-100KLRCT-ND |

After a change, run [board/generate.py](board/generate.py) and [board/check.py](board/check.py) for the board,
[firmware/build.py](firmware/build.py) for the kit's program, and [test_judge.py](test_judge.py) for the rest.
