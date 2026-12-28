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
| `NAND_CS0`, `NAND_CS1` | P0.11, P0.13 | select the flash chip `U3`, and the empty place for a second one, `U4` |
| `PDM_CLK`, `PDM_DATA` | P0.07, P0.06 | sound from the microphones and the vibration sensor |
| `CALL_SEL` | P0.19 | switch `U9`: low for a meeting, high for a phone call |
| `MIC_PWR_EN` | P0.04 | high switches on the supply of the microphones, the vibration sensor and `U9` |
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
| `current-microamp` | 90000 to begin with, 210000 at most | half of the 180 mAh of the first cards' stock cell, and the full 210 mAh of the custom one. The cell's datasheet has the last word |
| `dischg-limit-microamp` | 200000 | the smaller of the two allowed values. The chip then really allows about 270 mA. The motor takes at most 50 mA of that to start |
| `vbus-limit-microamp` | 500000 | below the dock's limiter |
| `thermistor-ohms`, `thermistor-beta` | 10000, 3380 | the battery's sensor |
| `thermistor-cold-millidegrees`, `thermistor-hot-millidegrees` | 0, 45000 | usual limits for lithium cells |
| `charging-enable` | set | off otherwise |

With the metal case, the battery gets about 11 °C warmer than the room at 210 mA in the dock. In a room above 34 °C the
charge has to slow down, not just stop and start at the limit. With a printed case, stay at 90 mA: at 210 mA the spot
over the power chip gets [about 35 °C warmer than the room](../docs/VERIFICATION_REPORT.md#4-heat-while-charging).

## Recording

1. A press on the button wakes the processor. The motor gives a short pulse and the red light comes on. Nothing starts by itself, not even in a phone call.
2. The slider decides what is recorded: both microphones for a meeting, or one microphone and the vibration sensor for a phone call.
3. Sound is cut into frames and packed with Opus at 16 to 24 kbit/s.
4. Packed sound collects in memory and goes to flash in bursts. 64 KB holds 32 seconds at 16 kbit/s, so the flash sleeps most of the time. A sudden loss of power costs at most that much.
5. A second press closes the file. So does a nearly empty battery.

The microphones and the vibration sensor share one data wire with two channels. The switch `U9` decides who gets the
clock on the right channel. The part without a clock should sleep and leave the wire alone. The microphone's
[datasheet](https://mm.digikey.com/Volume0/opasdata/d220001/medias/docus/8310/SPK0641HT4H-1.pdf) promises that. The
sensor's only says that it lets go after a clock edge, not what it does before the first one. If it holds the wire then,
let the clock run for a moment in both positions of the switch before each recording.

| `CALL_SEL` | Left channel | Right channel |
|---|---|---|
| low: meeting | microphone `MK1` | microphone `MK2` |
| high: phone call | microphone `MK1`: your own voice | vibration sensor `U6`: the caller |

- **Order.** Switch the supply on and wait 50 ms, set the switch, then start the clock, and throw away the first tenth of a second. Only turn the switch while the clock stands still. Keep `PDM_CLK` and `CALL_SEL` low while the supply is off.
- **Clock in a phone call.** Try 768 kHz first, with a ratio of 64. That gives 12 kHz, which Opus accepts. The sensor's current datasheet gives noise and output only for this clock, and the microphones run at it too. The processor can divide it exactly from its 12.288 MHz audio clock. In Zephyr, set `clock-source = "ACLK"` for `&pdm0` and `hfclkaudio-frequency = <12288000>` for `&hfclkaudio`. But Nordic's electrical table has only 1.032 and 1.280 MHz and names no slowest clock, so it has to be tried. If it does not work, use 1.280 MHz here as well.
- **Clock in a meeting.** 1.280 MHz with a ratio of 80 gives exactly 16 kHz, but only from the usual 32 MHz source. Zephyr fixes the source when the firmware is built. **With the audio clock, use 1.024 MHz and a ratio of 64 in a meeting.** Otherwise the driver takes 1.229 MHz and records at 15.36 kHz without an error, and everything recorded plays back too fast. The microphones run at 1.024 MHz, and the vibration sensor gets no clock in a meeting.
- **Clocks to avoid.** The microphones take 350 to 800 kHz and 1.0 to 4.8 MHz, the sensor 380 to 980 kHz and 1.17 to 3.1 MHz. So nothing between 800 kHz and 1.17 MHz suits both, and that includes the processor's usual 1.032 MHz.
- **Strong drive.** Set the high drive for the `PDM_CLK` pin. The microphones and the sensor want clock edges of at most 13 ns. The wire carries about 30 pF, most of it inside `U9`. For 25 to 50 pF [Nordic gives](https://docs.nordicsemi.com/r/bundle/ps_nrf5340/page/gpio.html) 14 to 26 ns with the normal drive and 5 to 9 ns with the high one.
- **Gain.** In a phone call the right channel needs the sound port's highest gain, +20 dB. Even at 768 kHz, a faint caller is only about as large as one step of a 16-bit number. At 1.280 MHz the sensor gives 16 dB less, by an older datasheet, and the caller is six times smaller still. The left channel needs less, because your own voice is loud. The port has [a gain for each channel](https://docs.nordicsemi.com/r/bundle/ps_nrf5340/page/pdm.html), but Zephyr's driver sets both alike. Nordic does not say whether the gain acts before the rounding to 16 bits. If it does not, [the chances fall](../docs/VERIFICATION_REPORT.md#9-phone-calls).
- **Data timing.** The sensor may take 100 ns after a clock edge to put its data on the wire, and the processor allows 125. The microphone's datasheet does not say how long it takes. The wire is 52 mm long, so check this with an oscilloscope on the first board.

**Phone calls.** Keep the two channels apart, so that a transcript can tell who said what. The sensor will also pick up
some of your own voice, but that is the one that is loud on the left channel. Filter the sensor's channel below 100 Hz,
where the hand shakes the phone, and steeply above 3.4 kHz: the sensor itself rings at about 4.5 kHz, 20 dB louder than
at 1 kHz, and gives 8 dB too much at 3.4 kHz already.

Whether the caller can be understood has not been tried. An [estimate](../docs/VERIFICATION_REPORT.md#9-phone-calls)
gives a good chance at the usual call volume and less than an even one when the phone is set quiet, so the firmware
should warn when the sensor hears next to nothing. It can be tried now, with the [test kit](../trial/README.md). The kit
also [answers what is open above](../trial/README.md#what-else-the-report-answers) about the clock, the gain and the
shared data wire.

**Speakerphone** needs no sensor. Both sides are loud in the room, so the setting for meetings records them.

If a whistle from the supplies can be heard, set both converters to forced PWM while recording. It costs battery, so
measure first.

## Storage

One GigaDevice GD5F8GM8REYIG with 1 GB (`U3`). `U4` is a place for a second one and stays empty. It is NAND flash: some
blocks are bad from the factory and more go bad with use, so raw writing is not possible.

- Driver: Zephyr's [jedec,spi-nand](https://docs.zephyrproject.org/latest/build/dts/api/bindings/mtd/jedec%2Cspi-nand.html), which needs the chip's ID, sizes and timings from the GigaDevice datasheet. They are in the [test program's board definition](bringup/boards/voxcard/voxcard_nrf5340_cpuapp.dts). It writes pages of 4 KB and erases blocks of 256 KB.
- Start: the chip takes no command in the first 3 ms after its supply is up. So mark it `zephyr,deferred-init` and start it from the program.
- Wear and bad blocks: Zephyr's Dhara layer, `zephyr,ftl-dhara`. It keeps a part of the chip for itself. By its own formulas, with its usual setting and as many bad blocks as the datasheet allows, 923 MB are left. That is about 128 hours at 16 kbit/s.
- Files on top of that, one per recording. With pages of 4 KB the file system needs `CONFIG_FS_FATFS_MAX_SS=4096`.

Zephyr's driver has run against a simulated chip written from the datasheet, at 8 MHz. It has never run with a real one.
The two layers above it have not been tried at all, and neither has 32 MHz.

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
| Sleep | both supplies, processor in System OFF, flash in deep power-down, sound supply and motor driver off | button through `PMIC_INT`, or dock |
| Recording | everything it needs | button |
| Docked | USB, charging | lifting the card |

Sleep needs about 7 µA plus the power chip's own current by the datasheets. The flash has to be told to go into deep
power-down (B9h), which Zephyr's driver does not do. In plain standby it takes 10 µA instead of 2, and up to 60. It wakes
up with ABh, or with the FFh that the driver sends first.

## Order of work

1. Phone call through the vibration sensor, with the [test kit](../trial/README.md), before any VoxCard board is ordered. It decides whether the product works as planned.
2. Run the [test program](bringup/README.md) on the first boards: steps 3.6 to 3.8 of the [assembly guide](../docs/ASSEMBLY_GUIDE.md#3-test-each-board-before-it-goes-into-a-case).
3. Charging, with the limits above.
4. Record to flash, copy over USB.
5. Bluetooth, updates over the air, encryption.
