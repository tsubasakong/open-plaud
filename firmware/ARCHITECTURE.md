# Firmware plan for VoxCard Rev D

**No product firmware exists.** This is the plan for it, and the list of facts about the board that it needs. Without it
the card does not even charge. There is a [test program for the first boards](bringup/README.md), which has never run on
one.

Planned base: Zephyr 4.4 or newer, or a Nordic nRF Connect SDK built on it. That is the first Zephyr release with the
NAND flash support the recordings need.

## Pins of the processor

| Signal | Pin | Use |
|---|---|---|
| `NAND_SCK`, `NAND_MOSI`, `NAND_MISO` | P0.08, P0.09, P0.10 | SPIM4, the fast SPI port, up to 32 MHz |
| `NAND_CS0`, `NAND_CS1` | P0.11, P0.13 | select one of the two flash chips |
| `IMU_SCK`, `IMU_MOSI`, `IMU_MISO` | P0.19, P0.21, P1.04 | vibration sensor on its own SPI port, up to 8 MHz |
| `IMU_CS`, `IMU_INT` | P1.06, P1.08 | sensor select, sensor interrupt |
| `PDM_CLK`, `PDM_DATA` | P0.07, P0.06 | both microphones: `MK1` left, `MK2` right |
| `MIC_PWR_EN` | P0.04 | high switches the microphone supply on |
| `HAPT_EN` | P0.05 | high wakes the motor driver |
| `I2C_SDA`, `I2C_SCL` | P1.02, P1.03 | power chip and motor driver, 400 kHz |
| `PMIC_INT` | P0.16 | interrupt from the power chip's GPIO3 |
| `SW_MODE` | P0.28 | mode slider: low at one end, high at the other |
| `XL1`, `XL2` | P0.00, P0.01 | 32.768 kHz crystal |

`python3 scripts/check_rev_d.py` checks these connections against the datasheets. The full netlist is
[voxcard_main.net](../ecad/voxcard_main/exports/voxcard_main.net).

## What the firmware must set up first

1. **Clocks.** Both crystals rely on the processor's internal capacitors, so nothing is fitted outside. Set 13 pF for the 32 MHz crystal (`&hfxo`, `load-capacitance-femtofarad = <13000>`) and 9 pF for the 32.768 kHz crystal (`&lfxo`, `load-capacitance-picofarad = <9>`). The two numbers do not mean the same thing. The 13 pF are one capacitor on each side of the crystal. The pin adds 2.5 pF according to Nordic's specification, and the board an estimated 0.5 to 1 pF. The crystal sees half of the sum: about 8 pF, the load it is made for. The 9 pF are the load itself. This is calculated, not measured, so check the frequency of the 32 MHz crystal on the first board.
2. **Converters.** Switch on the processor's DC/DC converters for the main and the radio supply; the coils are fitted. The high-voltage converter is not used, because the processor runs from 1.8 V.
3. **Charging.** The power chip waits for software. The table below has the values.
4. **USB current.** The power chip draws at most 100 mA from USB until software raises the limit (500 mA on newer chips, according to Nordic's forum). The dock allows about 600 mA. The limit falls back when the card is lifted off, so set it again each time.
5. **Record button.** It is wired to the power chip, not to the processor. Read press and release as power chip events after `PMIC_INT`. Holding it for 10 seconds restarts the whole card, because that is the power chip's default. This rescues a card that hangs, but it also cuts off a recording. Either switch it off in the chip's `LPRESETCONFIG` register or make sure that the file survives.
6. **Status light.** Both colours hang on the power chip's light drivers `LED0` (red) and `LED1` (green). Red must be on while recording.
7. **Supplies.** Never switch 3.0 V off while 1.8 V is on. The bus would feed current into the motor driver.

Charger settings, with the names used by Zephyr's
[nordic,npm1300-charger](https://docs.zephyrproject.org/latest/build/dts/api/bindings/sensor/nordic,npm1300-charger.html):

| Property | Value | Why |
|---|---|---|
| `term-microvolt` | 4200000 | ordinary lithium-polymer cell |
| `current-microamp` | 100000 to begin with, 210000 at most | half and full rate of a 210 mAh cell. The cell's datasheet has the last word |
| `dischg-limit-microamp` | 200000 | the smaller of the two allowed values. The chip then really allows about 270 mA. Starting the motor may take 220 mA of that, so measure it |
| `vbus-limit-microamp` | 500000 | below the dock's limiter |
| `thermistor-ohms`, `thermistor-beta` | 10000, 3380 | the battery's sensor |
| `thermistor-cold-millidegrees`, `thermistor-hot-millidegrees` | 0, 45000 | usual limits for lithium cells |
| `charging-enable` | set | off otherwise |

In the dock the battery gets about 11 °C warmer than the room at 210 mA. In a room above 34 °C the charge has to slow
down, not just stop and start at the limit.

## Recording

1. A press on the button wakes the processor. The motor gives a short pulse and the red light comes on.
2. The slider decides the source: both microphones for a meeting, the vibration sensor for a phone call.
3. Sound is cut into frames and packed with Opus at 16 to 24 kbit/s.
4. Packed sound collects in memory and goes to flash in bursts. 64 KB holds 32 seconds at 16 kbit/s, so the flash sleeps most of the time. A sudden loss of power costs at most that much.
5. A second press closes the file. So does a nearly empty battery.

**Meetings.** Microphones at 16 kHz in stereo. Switch their supply on first and throw away the first tenth of a second.

**Phone calls.** The LSM6DSV16X runs at 7.68 kHz with all three axes going through its internal buffer: about 54 KB/s
including its tags. Firmware picks the axis with the most speech or mixes them, filters out slow movement, and resamples
to 16 kHz. Whether that gives understandable speech through the back of a phone has not been tried. It can be tried now,
with an ST evaluation board and a Nordic development kit.

If a whistle from the supplies can be heard, set both converters to forced PWM while recording. It costs battery, so
measure first.

## Storage

Two Winbond W25N04KW chips of 512 MB each hold about 149 hours at 16 kbit/s. They are NAND flash: some blocks are bad
from the factory and more go bad with use, so raw writing is not possible.

- Driver: Zephyr's [jedec,spi-nand](https://docs.zephyrproject.org/latest/build/dts/api/bindings/mtd/jedec%2Cspi-nand.html), which needs the chip's ID, sizes and timings from the Winbond datasheet.
- Wear and bad blocks: Zephyr's Dhara layer, `zephyr,ftl-dhara`, one per chip.
- Files on top of that, one per recording.

Whether this combination works with this chip and keeps up at 32 MHz has not been tried.

## Getting recordings out

- **USB in the dock:** the card shows up as a drive. The processor's USB runs at full speed, 12 Mbit/s, so ten hours of sound (72 MB) take a bit over a minute at best.
- **Bluetooth:** start, stop, battery level and mode, and slow copying of recordings with a checksum and resume.
- **Transcription** happens on the user's own computer or service. Recordings are ordinary Opus files, so Whisper and similar tools can read them. No account or subscription is needed.

Recordings of people are sensitive. Before anyone uses the card for real, decide on encryption in flash, pairing that
needs the button, and a light that cannot be switched off while recording.

## Power states

| State | On | How it ends |
|---|---|---|
| Ship mode | power chip only | button or dock |
| Sleep | both supplies, processor in System OFF, flash in deep power-down, sensor and motor driver off | button through `PMIC_INT`, or dock |
| Recording | everything it needs | button |
| Docked | USB, charging | lifting the card |

Sleep needs about 12 µA plus the power chip's own current by the datasheets. The flash has to be told to go into deep
power-down: in plain standby the two chips take ten times as much.

## Order of work

1. Run the [test program](bringup/README.md) on the first boards: steps 3.6 to 3.8 of the [assembly guide](../docs/ASSEMBLY_GUIDE.md#3-test-each-board-before-it-goes-into-a-case).
2. Phone call through the vibration sensor, on development kits. It decides whether the product works as planned.
3. Charging, with the limits above.
4. Record to flash, copy over USB.
5. Bluetooth, updates over the air, encryption.
