/*
 * First test of a bare VoxCard Rev D board: step 3.7 of docs/ASSEMBLY_GUIDE.md.
 *
 * Runs every test once, prints the results over the debug contacts (SEGGER RTT) and then keeps reporting the
 * record button. README.md says how to read the text.
 *
 * Two rules from firmware/ARCHITECTURE.md hold for every line added here:
 * - Never switch 3.0 V off while 1.8 V is on. The devicetree marks both as always on.
 * - Keep battery charging off. A bench supply stands in for the battery.
 *
 * SPDX-License-Identifier: MIT
 */

#include <math.h>
#include <stdarg.h>
#include <string.h>

#include <zephyr/audio/dmic.h>
#include <zephyr/drivers/clock_control/nrf_clock_control.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/led.h>
#include <zephyr/drivers/mfd/npm13xx.h>
#include <zephyr/drivers/regulator.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include <hal/nrf_clock.h>

static const struct device *const pmic = DEVICE_DT_GET(DT_NODELABEL(pmic));
static const struct device *const charger = DEVICE_DT_GET(DT_NODELABEL(charger));
static const struct device *const lights = DEVICE_DT_GET(DT_NODELABEL(lights));

/* nPM1300 registers that Zephyr's drivers do not offer. Source: Nordic's nPM1300 specification. */
#define MAIN_BANK	 0x00
#define BUCK_BANK	 0x04
#define BUCK_STATUS	 0x34
#define BUCK1_GOOD	 BIT(2)
#define BUCK2_GOOD	 BIT(6)
#define ADC_BANK	 0x05
#define ADC_MEASURE_VSYS 0x03
#define ADC_MEASURE_VBUS 0x07
#define ADC_VSYS_HIGH	 0x14
#define SHIP_BANK	 0x0B
#define BUTTON_LINE	 0x05
#define BUTTON_RELEASED	 BIT(0)
#define ERROR_BANK	 0x0E
#define ERROR_CLEAR	 0x00
#define RESTART_CAUSE	 0x03
#define CAUSE_LONG_PRESS BIT(3)
#define CAUSE_SUPPLY_LOW BIT(5)

static uint8_t restart_cause;

/* What a test ends with. OPEN: nothing is wrong, but the test has not proved what it is for. */
enum verdict { FAILED = false, PASSED = true, OPEN };

/* Prints one finding and says whether it is what a good board gives. */
static __printf_like(2, 3) bool check(bool good, const char *text, ...)
{
	va_list values;

	printk("  %s ", good ? "ok   " : "WRONG");
	va_start(values, text);
	vprintk(text, values);
	va_end(values);
	printk("\n");

	return good;
}

/* The same for a question that a good board answers with yes. */
static bool yes(bool answer, const char *question)
{
	return check(answer, "%s: %s", question, answer ? "yes" : "no");
}

/* Something the program cannot judge. */
static void look(const char *text)
{
	printk("  LOOK  %s\n", text);
}

/* ---- 0. Crystals ------------------------------------------------------------------------------------------------ */

static enum verdict test_crystals(void)
{
	const struct device *const hfclk = DEVICE_DT_GET(DT_NODELABEL(hfclk));
	nrf_clock_lfclk_t source = NRF_CLOCK_LFCLK_RC;
	bool good;

	good = yes(nrf_clock_control_request_sync(hfclk, NULL, K_MSEC(500)) == 0, "32 MHz crystal Y1 runs");

	/* Needs a fraction of a second. Until then the card runs on the processor's own oscillator. */
	for (int i = 0; i < 300 && source != NRF_CLOCK_LFCLK_XTAL; i++) {
		k_msleep(10);
		nrf_clock_is_running(NRF_CLOCK, NRF_CLOCK_DOMAIN_LFCLK, &source);
	}

	return yes(source == NRF_CLOCK_LFCLK_XTAL, "32.768 kHz crystal Y2 runs") && good;
}

/* ---- 1. Power chip ---------------------------------------------------------------------------------------------- */

/* Charging is off after power-up. Switching it off again covers a card that ran other firmware before. */
static bool stop_charging(void)
{
	const struct sensor_value off = {0};
	struct sensor_value state = {.val1 = 1};

	return sensor_attr_set(charger, SENSOR_CHAN_GAUGE_DESIRED_CHARGING_CURRENT,
			       SENSOR_ATTR_CONFIGURATION, &off) == 0 &&
	       sensor_attr_get(charger, SENSOR_CHAN_GAUGE_DESIRED_CHARGING_CURRENT,
			       SENSOR_ATTR_CONFIGURATION, &state) == 0 &&
	       state.val1 == 0;
}

/* The power chip remembers why it last restarted the card. Read once, then cleared for the next start. */
static void read_restart_cause(void)
{
	if (mfd_npm13xx_reg_read(pmic, ERROR_BANK, RESTART_CAUSE, &restart_cause) != 0) {
		return;
	}
	mfd_npm13xx_reg_write(pmic, ERROR_BANK, ERROR_CLEAR, 1);

	if (restart_cause & CAUSE_SUPPLY_LOW) {
		printk("The card restarted because its supply collapsed.\n");
	} else if (restart_cause & CAUSE_LONG_PRESS) {
		printk("The card restarted because the record button was held for 10 seconds.\n");
	} else if (restart_cause != 0) {
		printk("The power chip restarted the card, cause 0x%02X.\n", restart_cause);
	}
}

/* System and USB voltage in millivolts. The charger driver measures the rest. */
static int read_supplies(int *vsys, int *vbus)
{
	uint8_t raw[7];
	int err;

	if (mfd_npm13xx_reg_write(pmic, ADC_BANK, ADC_MEASURE_VSYS, 1) != 0 ||
	    mfd_npm13xx_reg_write(pmic, ADC_BANK, ADC_MEASURE_VBUS, 1) != 0) {
		return -EIO;
	}
	k_msleep(2);

	err = mfd_npm13xx_reg_read_burst(pmic, ADC_BANK, ADC_VSYS_HIGH, raw, sizeof(raw));
	if (err == 0) {
		*vsys = ((raw[0] << 2) | (raw[1] >> 6)) * 6375 / 1023;
		*vbus = ((raw[5] << 2) | (raw[6] >> 6)) * 7500 / 1023;
	}

	return err;
}

/* One value from the charger driver, in thousandths of its unit. */
static int charger_milli(enum sensor_channel channel)
{
	struct sensor_value value = {0};

	sensor_channel_get(charger, channel, &value);

	return (int)sensor_value_to_milli(&value);
}

static enum verdict test_power_chip(void)
{
	const struct device *const vdd_1v8 = DEVICE_DT_GET(DT_NODELABEL(vdd_1v8));
	const struct device *const vdd_3v0 = DEVICE_DT_GET(DT_NODELABEL(vdd_3v0));
	int32_t set_1v8 = 0, set_3v0 = 0;
	int vsys = 0, vbus = 0, vbat, celsius;
	uint8_t bucks = 0, button = 0;
	bool good = true;

	if (!yes(device_is_ready(pmic) && device_is_ready(charger), "U2 answers on the I2C bus")) {
		return false;
	}

	good &= yes(stop_charging(), "battery charging is off");

	good &= yes(sensor_sample_fetch(charger) == 0 && read_supplies(&vsys, &vbus) == 0,
		    "U2 has measured its voltages");
	vbat = charger_milli(SENSOR_CHAN_GAUGE_VOLTAGE);
	good &= check(IN_RANGE(vbat, 3000, 4300), "battery contacts %d mV (3000 to 4300, compare TP5)", vbat);
	good &= check(vsys > vbat - 200, "system supply %d mV (close to the line above, compare TP1)", vsys);
	printk("        USB %d mV (about 0 without the dock)\n", vbus);

	celsius = charger_milli(SENSOR_CHAN_GAUGE_TEMP) / 1000;
	good &= check(IN_RANGE(celsius, 20, 30), "battery sensor %d C (20 to 30 with 10 k between T and B-)",
		      celsius);
	printk("        chip %d C\n", charger_milli(SENSOR_CHAN_DIE_TEMP) / 1000);

	/* The chip cannot measure its own outputs. It knows what R1 and R2 ask for and whether it gets there. */
	regulator_get_voltage(vdd_1v8, &set_1v8);
	regulator_get_voltage(vdd_3v0, &set_3v0);
	mfd_npm13xx_reg_read(pmic, BUCK_BANK, BUCK_STATUS, &bucks);
	good &= check(set_1v8 == 1800000 && (bucks & BUCK1_GOOD), "1.8 V supply set to %d mV and %s (compare TP2)",
		      set_1v8 / 1000, (bucks & BUCK1_GOOD) ? "reached" : "not reached");
	good &= check(set_3v0 == 3000000 && (bucks & BUCK2_GOOD), "3.0 V supply set to %d mV and %s (compare TP3)",
		      set_3v0 / 1000, (bucks & BUCK2_GOOD) ? "reached" : "not reached");

	mfd_npm13xx_reg_read(pmic, SHIP_BANK, BUTTON_LINE, &button);

	return yes(button & BUTTON_RELEASED, "record button is released") && good;
}

/* ---- 2. Flash chips --------------------------------------------------------------------------------------------- */

#define SPI_BYTES (SPI_WORD_SET(8) | SPI_TRANSFER_MSB)

static const struct spi_dt_spec nand[] = {
	SPI_DT_SPEC_GET(DT_NODELABEL(nand0), SPI_BYTES),
	SPI_DT_SPEC_GET(DT_NODELABEL(nand1), SPI_BYTES),
};

/* Sends one command byte. The answer's first byte arrives together with the command and means nothing. */
static int spi_ask(const struct spi_dt_spec *chip, uint8_t command, uint8_t *answer, size_t size)
{
	const struct spi_buf out = {.buf = &command, .len = 1};
	const struct spi_buf in = {.buf = answer, .len = size};
	const struct spi_buf_set outs = {.buffers = &out, .count = 1};
	const struct spi_buf_set ins = {.buffers = &in, .count = 1};

	return spi_transceive_dt(chip, &outs, &ins);
}

/* With a solder bridge between the two select lines both chips would answer at once, with the right ID. */
static bool selects_are_separate(void)
{
	const struct gpio_dt_spec *first = &nand[0].config.cs.gpio;
	const struct gpio_dt_spec *second = &nand[1].config.cs.gpio;
	int follows;

	gpio_pin_configure_dt(second, GPIO_INPUT); /* R11 pulls it up */
	gpio_pin_set_dt(first, 1);
	k_busy_wait(100);
	follows = gpio_pin_get_dt(second);
	gpio_pin_set_dt(first, 0);
	gpio_pin_configure_dt(second, GPIO_OUTPUT_INACTIVE);

	return follows == 0;
}

static enum verdict test_flash(void)
{
	static const uint8_t expected[] = DT_PROP(DT_NODELABEL(nand0), jedec_id);
	static const char *const names[] = {"U3", "U4"};
	bool good = true;

	if (!yes(spi_is_ready_dt(&nand[0]) && spi_is_ready_dt(&nand[1]), "SPI port is ready")) {
		return false;
	}

	good &= yes(selects_are_separate(), "U3 and U4 have separate select lines");

	for (int i = 0; i < ARRAY_SIZE(nand); i++) {
		/* The ID follows after one more empty byte */
		uint8_t answer[2 + sizeof(expected)] = {0};
		const uint8_t *id = &answer[2];
		int err = spi_ask(&nand[i], 0x9F, answer, sizeof(answer));

		good &= check(err == 0 && memcmp(id, expected, sizeof(expected)) == 0,
			      "%s says %02X %02X %02X (EF BA 23, error %d)", names[i], id[0], id[1], id[2],
			      err);
	}

	return good;
}

/* ---- 3 and 4. Sound --------------------------------------------------------------------------------------------- */

#define SAMPLE_RATE	 16000
#define BLOCK_SAMPLES	 (SAMPLE_RATE / 10)
#define BLOCK_BYTES	 (BLOCK_SAMPLES * 2 * sizeof(int16_t))
#define BLOCKS_THROWN	 2
#define BLOCKS_USED	 10
#define SAMPLES_MEASURED (BLOCK_SAMPLES * BLOCKS_USED)

K_MEM_SLAB_DEFINE_STATIC(sound_blocks, BLOCK_BYTES, 8, 4);

static const struct device *const sound_supply = DEVICE_DT_GET(DT_NODELABEL(mic_supply));
static const struct device *const sound_port = DEVICE_DT_GET(DT_NODELABEL(pdm0));
static const struct gpio_dt_spec call_select = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), call_select_gpios);

/* The left channel is always the microphone MK1. The switch U9 decides who answers on the right one. */
enum right_channel {
	MEETING,    /* the microphone MK2 */
	PHONE_CALL, /* the vibration sensor U6 */
};

/*
 * In dB, on both channels. A quiet room needs the most that the port offers. The datasheet gives U6's output only for a
 * slower clock. An older one says 16 dB less for a clock like this one: 1 g would be -31 dBFS, and U6's own noise less
 * than one step of a 16-bit number. The motor gets much less gain, in case U6 is as strong as at the slower clock.
 */
#define GAIN_ROOM  20
#define GAIN_MOTOR (-10)

/* In dBFS, with GAIN_ROOM. The microphones' own noise gives about -70. U6's gives -65 to -90, a dead part -99. */
#define QUIETEST_MICROPHONE   (-80)
#define QUIETEST_VIBRATION    (-95)
#define NOISE_OF_A_LOOSE_WIRE (-10)

struct sound {
	int64_t sum;
	int64_t squares;
};

struct recording {
	struct sound left;
	struct sound right;
	struct sound difference;
};

static void add_sample(struct sound *sound, int sample)
{
	sound->sum += sample;
	sound->squares += (int64_t)sample * sample;
}

/* Mean square around the mean, so that a constant offset does not count as sound. */
static float power(const struct sound *sound)
{
	const int64_t n = SAMPLES_MEASURED;

	return (float)(sound->squares * n - sound->sum * sound->sum) / (float)(n * n);
}

/* In dBFS: 0 is the loudest pure tone that fits into 16 bits, -99 means no change at all. */
static int level(const struct sound *sound)
{
	const float mean_square = power(sound);

	return mean_square > 0 ? MAX((int)(10.0f * log10f(mean_square / BIT(29)) - 0.5f), -99) : -99;
}

/* The supply stays on once it is on. */
static bool switch_sound_on(void)
{
	static bool on;

	if (!on) {
		on = device_is_ready(sound_supply) && device_is_ready(sound_port) &&
		     gpio_is_ready_dt(&call_select) && regulator_enable(sound_supply) == 0;
		k_msleep(100);
	}

	return yes(on, "sound supply U5 is switched on");
}

static int read_blocks(struct recording *heard)
{
	for (int block = 0; block < BLOCKS_THROWN + BLOCKS_USED; block++) {
		const int16_t *samples;
		void *buffer;
		size_t size;
		int err = dmic_read(sound_port, 0, &buffer, &size, 1000);

		if (err != 0) {
			return err;
		}

		samples = buffer;
		for (int i = 0; block >= BLOCKS_THROWN && i < BLOCK_SAMPLES; i++) {
			int left = samples[2 * i];
			int right = samples[2 * i + 1];

			add_sample(&heard->left, left);
			add_sample(&heard->right, right);
			add_sample(&heard->difference, left - right);
		}
		k_mem_slab_free(&sound_blocks, buffer);
	}

	return 0;
}

/*
 * One second of sound. U9 may only be turned while the sound clock stands still. The clock's pin is low before the
 * first recording and after each one.
 */
static bool record(enum right_channel source, int8_t gain_db, struct recording *heard)
{
	struct pcm_stream_cfg stream = {
		.pcm_rate = SAMPLE_RATE,
		.pcm_width = 16,
		.block_size = BLOCK_BYTES,
		.gain_db = gain_db,
		.mem_slab = &sound_blocks,
	};
	struct dmic_cfg config = {
		/*
		 * The microphones accept 1.0 to 4.8 MHz, the vibration sensor 1.17 to 3.1. Zephyr picks 1.28 MHz,
		 * which gives exactly 16 kHz.
		 */
		.io = {
			.min_pdm_clk_freq = 1200000,
			.max_pdm_clk_freq = 3100000,
			.min_pdm_clk_dc = 40,
			.max_pdm_clk_dc = 60,
		},
		.streams = &stream,
		.channel = {
			.req_num_streams = 1,
			.req_num_chan = 2,
			/*
			 * MK1 has its select pin on ground and is read at the rising clock edge. Zephyr's usual
			 * order starts with the falling edge and would put the right channel first.
			 */
			.req_chan_map_lo = dmic_build_channel_map(0, 0, PDM_CHAN_RIGHT) |
					   dmic_build_channel_map(1, 0, PDM_CHAN_LEFT),
		},
	};
	int err;

	memset(heard, 0, sizeof(*heard));

	err = gpio_pin_configure_dt(&call_select, source == PHONE_CALL ? GPIO_OUTPUT_ACTIVE : GPIO_OUTPUT_INACTIVE);
	if (err == 0) {
		err = dmic_configure(sound_port, &config);
	}
	if (err == 0) {
		err = dmic_trigger(sound_port, DMIC_TRIGGER_START);
	}
	if (err == 0) {
		err = read_blocks(heard);
		dmic_trigger(sound_port, DMIC_TRIGGER_STOP);
		k_msleep(10); /* until the clock stands still */
	}

	return check(err == 0, "one second of recording ended with error %d (0)", err);
}

static bool alive(const char *name, const struct sound *sound, int quietest)
{
	return check(IN_RANGE(level(sound), quietest, NOISE_OF_A_LOOSE_WIRE), "%s gives %d dBFS (%d to %d), offset %d",
		     name, level(sound), quietest, NOISE_OF_A_LOOSE_WIRE, (int)(sound->sum / SAMPLES_MEASURED));
}

/* Both channels share one wire. If the part on one of them is silent, the wire keeps the other one's last bit. */
static bool two_signals(const struct recording *heard, const char *question)
{
	return yes(power(&heard->difference) > power(&heard->left) / 1000, question);
}

static enum verdict test_microphones(void)
{
	struct recording heard;
	bool good;

	if (!switch_sound_on()) {
		return false;
	}
	look("TP4 should now read about 1.8 V. The supply stays on.");
	if (!record(MEETING, GAIN_ROOM, &heard)) {
		return false;
	}

	good = alive("MK1", &heard.left, QUIETEST_MICROPHONE);
	good &= alive("MK2", &heard.right, QUIETEST_MICROPHONE);

	return two_signals(&heard, "MK1 and MK2 are two different signals") && good;
}

static enum verdict test_vibration_sensor(void)
{
	struct recording heard;
	bool good;

	if (!switch_sound_on() || !record(PHONE_CALL, GAIN_ROOM, &heard)) {
		return false;
	}

	good = alive("U6", &heard.right, QUIETEST_VIBRATION);
	printk("        Whether U6 feels movement comes out in test 5, with the motor on the board.\n");

	return two_signals(&heard, "MK1 and U6 are two different signals") && good;
}

/* ---- 5. Motor and lights ---------------------------------------------------------------------------------------- */

/* DRV2605L registers. Source: TI's datasheet, SLOS854D. */
#define MOTOR_STATUS	0x00
#define STATUS_OVERLOAD (BIT(0) | BIT(1))
#define STATUS_NO_MOTOR BIT(3)
#define MOTOR_MODE	0x01
#define MODE_PLAY	0x05
#define MODE_DIAGNOSE	0x06
#define MODE_STANDBY	0x40
#define MOTOR_STRENGTH	0x02
#define MOTOR_GO	0x0C

#define RED_LIGHT   0
#define GREEN_LIGHT 1

static const struct i2c_dt_spec motor = I2C_DT_SPEC_GET(DT_NODELABEL(haptic));
static const struct gpio_dt_spec motor_enable = GPIO_DT_SPEC_GET(DT_NODELABEL(haptic), en_gpios);

/* The chip sends a pulse through the motor and listens to the echo. */
static bool diagnose_motor(uint8_t *status)
{
	uint8_t busy = 1;

	if (i2c_reg_write_byte_dt(&motor, MOTOR_MODE, MODE_DIAGNOSE) != 0 ||
	    i2c_reg_write_byte_dt(&motor, MOTOR_GO, 1) != 0) {
		return false;
	}
	for (int i = 0; i < 100 && busy != 0; i++) {
		k_msleep(20);
		if (i2c_reg_read_byte_dt(&motor, MOTOR_GO, &busy) != 0) {
			return false;
		}
	}

	return busy == 0 && i2c_reg_read_byte_dt(&motor, MOTOR_STATUS, status) == 0;
}

/* By how many dB the right channel is louder than the left one */
static int lead(const struct recording *heard)
{
	return level(&heard->right) - level(&heard->left);
}

/*
 * The motor shakes U6 directly, while a microphone mostly hears its buzz. So U6 gains on MK1 once the motor runs, by
 * about 20 dB or more in a rough calculation. If U9 has not turned, MK2 is still on the right channel, and gains less
 * than 10. Comparing with a recording at rest leaves out how strong U6's output is, which nobody has measured yet.
 */
static int gained(const struct recording *at_rest, const struct recording *running)
{
	return lead(running) - lead(at_rest);
}

/* In dBFS, with GAIN_MOTOR. A motor gives about -60 or more. Without one, rounding alone can look like 13 dB gained. */
#define QUIETEST_MOTOR (-75)

static bool feels_motor(const struct recording *at_rest, const struct recording *running)
{
	return level(&running->right) >= QUIETEST_MOTOR && gained(at_rest, running) >= 12;
}

static enum verdict run_motor(void)
{
	struct recording at_rest, running;
	uint8_t status = 0;
	bool checked, heard, good, noticed;
	int err;

	err = i2c_reg_read_byte_dt(&motor, MOTOR_STATUS, &status);
	if (!check(err == 0 && status >> 5 == 7, "U7 is chip type %d (7, error %d)", status >> 5, err)) {
		return FAILED;
	}

	good = checked = yes(diagnose_motor(&status), "U7 has finished its own check of the motor");

	heard = switch_sound_on() && record(PHONE_CALL, GAIN_ROOM, &at_rest);

	/* Full strength is 3 V, the motor's rated voltage. */
	good &= yes(i2c_reg_write_byte_dt(&motor, MOTOR_MODE, MODE_PLAY) == 0 &&
			    i2c_reg_write_byte_dt(&motor, MOTOR_STRENGTH, 127) == 0,
		    "U7 drives the motor");
	if (heard) {
		heard = record(PHONE_CALL, GAIN_MOTOR, &running);
	} else {
		k_msleep(1000);
	}
	i2c_reg_write_byte_dt(&motor, MOTOR_STRENGTH, 0);
	i2c_reg_write_byte_dt(&motor, MOTOR_MODE, MODE_STANDBY);

	good &= heard;

	noticed = checked && !(status & STATUS_NO_MOTOR);
	if (noticed) {
		look("U7 finds a motor.");
		good &= heard && check(feels_motor(&at_rest, &running),
				       "U6 feels the motor: it gives %d dBFS (%d or more) and gains %d dB on MK1 (12 or more)",
				       level(&running.right), QUIETEST_MOTOR, gained(&at_rest, &running));
	} else if (heard && feels_motor(&at_rest, &running)) {
		/* The motor has 80 to 150 ohm. TI does not say up to how many U7 notices one. */
		noticed = true;
		look("U7 finds no motor, but U6 feels one run. That is fine, U7 may not notice this kind.");
	} else {
		look("No motor noticed. Right until the motor is connected, a fault afterwards.");
	}

	err = i2c_reg_read_byte_dt(&motor, MOTOR_STATUS, &status);
	good &= yes(err == 0 && !(status & STATUS_OVERLOAD), "U7 stayed free of overload");
	look("With a motor connected: did it buzz?");

	return !good ? FAILED : noticed ? PASSED : OPEN;
}

static bool show_light(uint32_t light)
{
	bool good = led_on(lights, light) == 0;

	k_msleep(1000);

	return led_off(lights, light) == 0 && good;
}

static enum verdict test_motor_and_lights(void)
{
	enum verdict verdict = FAILED;
	bool good;

	if (restart_cause & CAUSE_SUPPLY_LOW) {
		/* Without this the card would restart itself again and again. */
		check(false, "motor left out, because the supply collapsed in the last run. "
			     "Look for a short circuit at the motor's wires, then reset the card.");
	} else if (yes(i2c_is_ready_dt(&motor) && gpio_is_ready_dt(&motor_enable) &&
			       gpio_pin_configure_dt(&motor_enable, GPIO_OUTPUT_ACTIVE) == 0,
		       "motor driver U7 is switched on")) {
		k_msleep(1);
		verdict = run_motor();
		gpio_pin_set_dt(&motor_enable, 0);
	}

	if (!yes(device_is_ready(lights), "light driver in U2 is ready")) {
		return FAILED;
	}
	good = yes(show_light(RED_LIGHT), "U2 has switched red on and off");
	good &= yes(show_light(GREEN_LIGHT), "U2 has switched green on and off");
	look("Did D1 light up red, then green, one second each?");

	return good ? verdict : FAILED;
}

/* ---- 6. Record button ------------------------------------------------------------------------------------------- */

#define PRESSED	 BIT(NPM13XX_EVENT_SHIPHOLD_PRESS)
#define RELEASED BIT(NPM13XX_EVENT_SHIPHOLD_RELEASE)

K_MSGQ_DEFINE(button_events, sizeof(uint32_t), 16, 4);

static void on_button(const struct device *dev, struct gpio_callback *callback, uint32_t event)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(callback);

	k_msgq_put(&button_events, &event, K_NO_WAIT);
}

/* Prints the next press or release. Returns 0 if none came in time. */
static uint32_t next_button_event(k_timeout_t timeout)
{
	uint32_t event;

	if (k_msgq_get(&button_events, &event, timeout) != 0) {
		return 0;
	}
	printk("        button %s at %u ms\n", event == PRESSED ? "pressed" : "released", k_uptime_get_32());

	return event;
}

/*
 * The power chip keeps its settings when only the processor restarts. Interrupts that other firmware has left on would
 * hold PMIC_INT high, and a press could not show there any more.
 */
static void stop_old_interrupts(void)
{
	/* One register for each group of events. It reads as the interrupts that are on, and a 1 switches one off. */
	static const uint8_t groups[] = {0x05, 0x09, 0x0D, 0x11, 0x15, 0x19, 0x1D, 0x25};

	for (int i = 0; i < ARRAY_SIZE(groups); i++) {
		uint8_t on = 0;

		mfd_npm13xx_reg_read(pmic, MAIN_BANK, groups[i], &on);
		if (on != 0) {
			mfd_npm13xx_reg_write(pmic, MAIN_BANK, groups[i], on);
		}
	}
}

static enum verdict test_button(void)
{
	static struct gpio_callback callback;
	bool pressed = false;
	int unreported = 0;

	stop_old_interrupts();
	gpio_init_callback(&callback, on_button, PRESSED | RELEASED);
	if (!yes(device_is_ready(pmic) && mfd_npm13xx_add_callback(pmic, &callback) == 0,
		 "U2 is set to report the button")) {
		return false;
	}

	look("Press the record button and let it go. You have one minute.");
	printk("        Do not hold it: after 10 seconds the power chip restarts the card.\n");

	for (int i = 0; i < 60 * 20; i++) {
		uint32_t event = next_button_event(K_MSEC(50));
		uint8_t line = BUTTON_RELEASED;

		if (event == PRESSED) {
			pressed = true;
		} else if (event == RELEASED && pressed) {
			return yes(true, "press and release arrive as events");
		}

		/* Ask U2 directly as well. That tells a broken button from a broken interrupt wire. */
		mfd_npm13xx_reg_read(pmic, SHIP_BANK, BUTTON_LINE, &line);
		if (!pressed && !(line & BUTTON_RELEASED) && ++unreported == 3) {
			return check(false, "U2 sees the button, but no event arrives. Look at PMIC_INT: "
					    "U2 pin 10, U1 pin AL9.");
		}
	}

	return check(false, "no press and release within a minute. If you did press, look at SW1 and at U2 pin 15.");
}

/* ----------------------------------------------------------------------------------------------------------------- */

static const struct {
	const char *name;
	enum verdict (*run)(void);
} tests[] = {
	{"0 crystals", test_crystals},
	{"1 power chip", test_power_chip},
	{"2 flash chips", test_flash},
	{"3 microphones", test_microphones},
	{"4 vibration sensor", test_vibration_sensor},
	{"5 motor and lights", test_motor_and_lights},
	{"6 record button", test_button},
};

static const char *const in_words[] = {[FAILED] = "FAIL", [PASSED] = "PASS", [OPEN] = "OPEN"};

int main(void)
{
	enum verdict verdicts[ARRAY_SIZE(tests)];
	int count[ARRAY_SIZE(in_words)] = {0};

	/* First of all. Test 1 checks it again and reports it. */
	stop_charging();

	printk("\nVoxCard Rev D, first test of a bare board\n");
	read_restart_cause();

	for (int i = 0; i < ARRAY_SIZE(tests); i++) {
		printk("\n%s\n", tests[i].name);
		verdicts[i] = tests[i].run();
		count[verdicts[i]]++;
		printk("[%s] %s\n", in_words[verdicts[i]], tests[i].name);
	}

	printk("\nRESULT: %d of %d passed, %d failed, %d open\n", count[PASSED], (int)ARRAY_SIZE(tests), count[FAILED],
	       count[OPEN]);
	for (int i = 0; i < ARRAY_SIZE(tests); i++) {
		printk("[%s] %s\n", in_words[verdicts[i]], tests[i].name);
	}
	printk("Lines marked LOOK are yours to judge. The record button is reported from here on.\n\n");

	while (true) {
		next_button_event(K_FOREVER);
	}
}
