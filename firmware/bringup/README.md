# First test program for a bare VoxCard Rev D

This is the program for step 3.7 of the [assembly guide](../../docs/ASSEMBLY_GUIDE.md). It checks the chips one after
the other and prints a pass or fail line for each. The board definition is in [boards/voxcard](boards/voxcard).

**It has never run on a card, because nobody has built one.** It compiles without warnings with Zephyr 4.5.1, which
says nothing about a real board.

## Build

Set up Zephyr once, in a folder outside this repository. You need `git` and Python 3.12, the version that
[Zephyr's guide](https://docs.zephyrproject.org/latest/develop/getting_started/index.html) recommends. The commands
below download about 0.4 GB and take 2.7 GB on disk.

```bash
python3.12 -m venv ~/voxcard-zephyr/.venv
source ~/voxcard-zephyr/.venv/bin/activate
pip install west cmake ninja
west init -o=--depth=1 -m https://github.com/zephyrproject-rtos/zephyr --mr v4.5.1 ~/voxcard-zephyr
cd ~/voxcard-zephyr
west update --narrow -o=--depth=1 cmsis_6 hal_nordic segger
pip install -r zephyr/scripts/requirements-base.txt
west sdk install -b ~/voxcard-zephyr -t arm-zephyr-eabi
```

Then build, in the same folder and with the same environment active:

```bash
west build -b voxcard/nrf5340/cpuapp <this repository>/firmware/bringup
```

## Flash

You need a J-Link debug probe that works at 1.8 V, SEGGER's J-Link software, and Nordic's `nrfutil` with its `device`
command. Power the board as in steps 3.3 to 3.5 of the guide: bench supply on the battery pads, 10 kΩ between `T` and
`B−`, no battery.

```bash
west flash --recover
```

`--recover` erases the chip and unlocks it. Only a new chip needs it. After that, `west flash` is enough.

## Read the results

```bash
west rtt
```

The report waits in the card's memory until you read it. `west reset` runs everything again. Be ready for the last
test: you have one minute to press the record button.

| Line begins with | Meaning |
|---|---|
| `[PASS]` or `[FAIL]` | the verdict on one test, repeated in a list at the end |
| `[OPEN]` | only for test 5: nothing is wrong, but no motor was noticed |
| `ok` or `WRONG` | one finding. What a good board gives is in brackets |
| `LOOK` | something only you can see or measure |
| `E:` or `W:` | an error or a warning from Zephyr itself |

| Test | A pass means | It does not mean |
|---|---|---|
| 0 crystals | both crystals of the processor run | that they run at exactly the right speed |
| 1 power chip | it answers, charging is off, its voltages and the battery sensor are plausible | that 1.8 V and 3.0 V are right. The chip cannot measure them, so use TP2 and TP3 |
| 2 flash chips | both give the right ID | that they store data |
| 3 microphones | both deliver sound, and not the same sound | that they sound good |
| 4 vibration sensor | it delivers a signal of its own once `U9` is set to a phone call | that it feels movement. That comes out in test 5 |
| 5 motor and lights | the driver chips accept the commands, and the vibration sensor feels the motor run | that a light came on, or that the sensor can pick up a phone call |
| 6 record button | press and release arrive as events | |

The mode slider, the radio and charging are not tested.

- **The motor** is only soldered in section 4 of the guide. Until then, test 5 ends with `[OPEN]`. Once the motor is
  connected, `[OPEN]` means a fault: a loose wire, a dead motor or a driver that does not drive. Step 3.8 says how to
  try the motor earlier.
- **"U7 finds no motor, but U6 feels one run"** is a good result. The motor on the parts list has 80 to 150 Ω, and TI
  does not say up to how many its driver notices one. So the vibration sensor has the last word.
- **"U6 feels the motor"** compares a recording at rest with one while the motor runs. It needs a motor that is stuck to
  the board or sits in the tray. With one that lies beside the board, this line says `WRONG` and means nothing. If the
  motor is stuck on and the line still says `WRONG`, the switch `U9` probably does not turn.
- **If the supply gives in** while the motor runs, the card restarts, says so and leaves the motor out. This motor needs
  at most 50 mA, so look for a short circuit at its wires. Then run `west reset`.

## Check the pins

```bash
python3 firmware/bringup/check_pins.py
```

The compiler does not notice a wrong pin. This script compares every pin in the board definition with the
[netlist](../../ecad/voxcard_main/exports/voxcard_main.net) and exits with status 1 on a difference. Each run also
plants faults in copies and fails if it misses one. Run it after every change to the board definition.

## For the firmware that follows

- **32 MHz crystal:** the setting is 13 pF, although the crystal is made for a load of 8 pF.
  [ARCHITECTURE.md](../ARCHITECTURE.md) explains why, under "Clocks". Set to 8 pF, it would run too fast: an estimated
  30 to 100 millionths, where Bluetooth allows 40. The 13 pF are calculated, so measure the frequency on the first card.
- **Sound channels:** Zephyr's usual order puts the right channel first. The test asks for the other order, so MK1 is
  the first channel, and MK2 or the vibration sensor the second.
- **Switch `U9`:** turn it only while the sound clock stands still. The clock line is low before a recording, and again
  shortly after it has ended. The test waits 10 ms for that.
- **Sound clock:** keep the strong drive that the board definition sets for `PDM_CLK`. The test runs at 1.28 MHz.
  Zephyr's own example allows 1 MHz, where the vibration sensor is not specified. For phone calls, try 768 kHz first.
- **Gain:** the test uses +20 dB, because the vibration sensor may be weak at 1.28 MHz. For real calls only its channel
  should get that much. [ARCHITECTURE.md](../ARCHITECTURE.md) explains both, under "Recording".
