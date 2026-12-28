/*
 * Records the vibration sensor and the microphone on the trial board, and sends both to a computer over USB.
 * trial/README.md says what the trial is for. trial/trial.py is the program on the computer.
 *
 * One line of text is one command:
 *
 *   info                                     says which program this is
 *   wire                                     watches the shared data wire: who speaks on it, and when
 *   record <kHz> <left> <right> <mic> <n>    records n blocks of 1600 samples of both channels
 *                                            kHz: 1280 or 768, the clock. That gives 16,000 or 12,000 samples a second
 *                                            left, right: gain in half decibels, 40 is 0 dB and 80 is +20 dB
 *                                            mic: 1 joins the microphone to the data wire, 0 takes it off
 *
 * Every answer ends with a line that begins with "ok" or "error". Left is the microphone, right is the sensor.
 *
 * SPDX-License-Identifier: MIT
 */

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <zephyr/drivers/clock_control/nrf_clock_control.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/irq.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/crc.h>
#include <zephyr/timing/timing.h>

#include <hal/nrf_gpio.h>
#include <nrfx_pdm.h>

/* Pins of the kit. The trial board carries the same names, A0 to A3. */
#define A0_POWER NRF_GPIO_PIN_MAP(0, 4)
#define A1_MIC	 NRF_GPIO_PIN_MAP(0, 5)
#define A2_DATA	 NRF_GPIO_PIN_MAP(0, 6)
#define A3_CLOCK NRF_GPIO_PIN_MAP(0, 7)
#define LED1	 NRF_GPIO_PIN_MAP(0, 28) /* lit when low */

/* The card records meetings at 32 MHz / 25 = 1.28 MHz. For phone calls it is to try 768 kHz first, because the sensor's
 * datasheet gives noise and output only for that. The sound port makes them from the audio clock, 12.288 MHz / 16. The
 * value comes from the formula in Nordic's specification, 4096 * floor(768000 * 2^20 / (12288000 + 768000 / 2)). Nordic
 * lists no clock below 1 MHz, so nobody promises that it works.
 */
#define CLOCK_768K ((nrf_pdm_freq_t)0x0F83E000)

#define SAMPLES 1600 /* of each channel in one block: 0.1 s at the fast clock */
#define BLOCKS	32   /* 3.2 s in memory, for when the computer is busy */

struct block {
	char mark[4];
	uint32_t number; /* a block that was lost leaves a gap here */
	uint32_t ticks;	 /* when the block was full, in ticks of the 32768 Hz crystal */
	uint32_t crc;	 /* CRC-32 of the sound */
	int16_t sound[2 * SAMPLES];
};

static struct block blocks[BLOCKS], spare;
K_MSGQ_DEFINE(empty, sizeof(struct block *), BLOCKS, 4);
K_MSGQ_DEFINE(full, sizeof(struct block *), BLOCKS, 4);
static uint32_t number;
static nrfx_pdm_t sound_port = NRFX_PDM_INSTANCE(DT_REG_ADDR(DT_NODELABEL(pdm0)));

static const struct device *const usb = DEVICE_DT_GET(DT_NODELABEL(usb_serial));
K_MSGQ_DEFINE(typed, 1, 128, 1);
static K_SEM_DEFINE(sent, 0, 1);
static const uint8_t *to_send;
static size_t left_to_send;

/* ---- text and sound to the computer ---- */

static void on_usb(const struct device *dev, void *unused)
{
	uint8_t text[16];
	int n;

	ARG_UNUSED(unused);

	uart_irq_update(dev);

	if (uart_irq_rx_ready(dev)) {
		n = uart_fifo_read(dev, text, sizeof(text));
		for (int i = 0; i < n; i++) {
			k_msgq_put(&typed, &text[i], K_NO_WAIT);
		}
	}

	if (uart_irq_tx_ready(dev)) {
		if (left_to_send > 0) {
			n = uart_fifo_fill(dev, to_send, left_to_send);
			to_send += n;
			left_to_send -= n;
			if (n == 0) {
				/* The computer sleeps, and Zephyr's driver sits on a full buffer. It would call this function
				 * again without end, and main() would never run. So this stops here, and send() tries again.
				 * The driver has no room for the zero, but it makes it look whether the buffer can go now.
				 */
				uart_irq_tx_disable(dev);
				uart_poll_out(dev, 0);
			}
		}
		if (left_to_send == 0) {
			uart_irq_tx_disable(dev);
			k_sem_give(&sent);
		}
	}
}

/* Returns false if the computer has stopped listening. */
static bool send(const void *data, size_t size)
{
	k_sem_reset(&sent);
	to_send = data;
	left_to_send = size;
	for (int i = 0; i < 100; i++) {
		uart_irq_tx_enable(usb);
		if (k_sem_take(&sent, K_MSEC(20)) == 0) {
			return true;
		}
	}

	uart_irq_tx_disable(usb);
	left_to_send = 0;

	return false;
}

static __printf_like(1, 2) void say(const char *text, ...)
{
	char line[96];
	va_list values;

	va_start(values, text);
	vsnprintf(line, sizeof(line), text, values);
	va_end(values);
	send(line, strlen(line));
}

/* ---- the trial board ---- */

/* The parts start as on the card: first the supply, with the clock held low, and the clock only later. */
static void power(bool on)
{
	if (on) {
		nrf_gpio_pin_set(A0_POWER);
		k_msleep(20); /* the pin's normal strength fills the 10 uF gently */
		nrf_gpio_cfg(A0_POWER, NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
		k_msleep(100);
	} else {
		nrf_gpio_pin_clear(A1_MIC);
		nrf_gpio_cfg_output(A0_POWER);
		nrf_gpio_pin_clear(A0_POWER);
		k_msleep(300); /* empties the 10 uF, so that the next start is a cold one */
	}
}

static void pins(void)
{
	nrf_gpio_pin_set(LED1);
	nrf_gpio_cfg_output(LED1);
	nrf_gpio_pin_clear(A3_CLOCK);
	/* The sensor wants clock edges faster than 13 ns, and that takes the strong setting. */
	nrf_gpio_cfg(A3_CLOCK, NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
	nrf_gpio_cfg_input(A2_DATA, NRF_GPIO_PIN_NOPULL);
	nrf_gpio_pin_clear(A1_MIC);
	nrf_gpio_cfg_output(A1_MIC);
	power(false);
}

/* ---- sound port ---- */

static void on_sound(const nrfx_pdm_evt_t *event)
{
	struct block *b;

	if (event->buffer_released != NULL) {
		b = (struct block *)((char *)event->buffer_released - offsetof(struct block, sound));
		b->number = number++;
		b->ticks = k_cycle_get_32();
		if (b != &spare) {
			k_msgq_put(&full, &b, K_NO_WAIT);
		}
	}

	if (event->buffer_requested) {
		if (k_msgq_get(&empty, &b, K_NO_WAIT) != 0) {
			b = &spare; /* the computer is too slow. This block is lost, and its number will be missing */
		}
		nrfx_pdm_buffer_set(&sound_port, b->sound, ARRAY_SIZE(b->sound));
	}
}

static int start_sound(bool fast, uint8_t left, uint8_t right)
{
	nrfx_pdm_config_t config = NRFX_PDM_DEFAULT_CONFIG(A3_CLOCK, A2_DATA);
	int err;

	config.mode = NRF_PDM_MODE_STEREO;
	config.edge = NRF_PDM_EDGE_LEFTRISING; /* a part with L/R at ground, the microphone, is on the left */
	config.mclksrc = fast ? NRF_PDM_MCLKSRC_PCLK32M : NRF_PDM_MCLKSRC_ACLK;
	config.prescalers.clock_freq = fast ? NRF_PDM_FREQ_1280K : CLOCK_768K;
	config.prescalers.ratio = fast ? NRF_PDM_RATIO_80X : NRF_PDM_RATIO_64X;
	config.gain_l = left;
	config.gain_r = right;
	config.skip_gpio_cfg = true; /* pins() has set them */

	number = 0;
	k_msgq_purge(&full);
	k_msgq_purge(&empty);
	for (int i = 0; i < BLOCKS; i++) {
		struct block *b = &blocks[i];

		k_msgq_put(&empty, &b, K_NO_WAIT);
	}

	err = nrfx_pdm_init(&sound_port, &config, on_sound);
	if (err == 0) {
		nrf_gpio_pin_clear(LED1);
		err = nrfx_pdm_start(&sound_port);
	}

	return err;
}

static void stop_sound(void)
{
	nrfx_pdm_stop(&sound_port);
	k_msleep(5);
	nrfx_pdm_uninit(&sound_port); /* gives the pins back, and the clock rests low */
	nrf_gpio_pin_set(LED1);
}

static void record(bool fast, uint8_t left, uint8_t right, bool mic, uint32_t count)
{
	const char *trouble = NULL;
	uint32_t done = 0;

	power(true);
	nrf_gpio_pin_write(A1_MIC, mic);
	say("sound %u\n", count);

	if (start_sound(fast, left, right) != 0) {
		trouble = "the sound port does not start";
	}

	while (trouble == NULL && done < count) {
		struct block *b;

		if (k_msgq_get(&full, &b, K_SECONDS(1)) != 0) {
			trouble = "the sound port delivers nothing";
			break;
		}
		done = b->number + 1;
		b->crc = crc32_ieee((const uint8_t *)b->sound, sizeof(b->sound));
		if (!send(b, sizeof(*b))) {
			trouble = "the computer stopped listening";
		}
		k_msgq_put(&empty, &b, K_NO_WAIT);
	}

	stop_sound();
	power(false);

	if (trouble == NULL) {
		say("ok\n");
	} else {
		say("error %s\n", trouble);
	}
}

/* ---- data wire ---- */

/* A wire that nobody drives follows the weak resistor in the kit's pin: up reads 1, down reads 0. A wire that somebody
 * drives reads the same with both.
 */
static const nrf_gpio_pin_pull_t pulls[] = {NRF_GPIO_PIN_PULLUP, NRF_GPIO_PIN_PULLDOWN};

#define READS 2000

static void watch_at_rest(const char *when)
{
	uint32_t ones[2] = {0};

	for (int p = 0; p < 2; p++) {
		nrf_gpio_cfg_input(A2_DATA, pulls[p]);
		for (int i = 0; i < READS; i++) {
			k_busy_wait(20);
			ones[p] += nrf_gpio_pin_read(A2_DATA);
		}
	}
	nrf_gpio_cfg_input(A2_DATA, NRF_GPIO_PIN_NOPULL);
	say("wire %s %u %u %u\n", when, ones[0], ones[1], READS);
}

/* One half of a clock period by hand, and what the wire reads at its end. The weak resistor alone needs too long to move the
 * wire in that time. So in a half in which nobody should speak, push is set: the kit drives the wire to the level of the
 * resistor for a moment and lets go again. If it reads something else at the end, somebody does speak.
 */
static ALWAYS_INLINE uint32_t half(volatile uint32_t *edge, bool push)
{
	uint32_t start;

	*edge = BIT(A3_CLOCK);
	start = DWT->CYCCNT; /* 64 in a microsecond */
	if (push) {
		while (DWT->CYCCNT - start < 16) { /* the sensor lets go of the wire within 2 */
		}
		NRF_P0->DIRSET = BIT(A2_DATA);
		while (DWT->CYCCNT - start < 24) {
		}
		NRF_P0->DIRCLR = BIT(A2_DATA);
	}
	while (DWT->CYCCNT - start < 56) {
	}

	return (NRF_P0->IN >> A2_DATA) & 1;
}

/* About 480 periods in a millisecond, which both parts accept as a clock. */
static void clock_by_hand(uint32_t periods, uint32_t *high, uint32_t *low, bool push)
{
	unsigned int key = irq_lock();
	uint32_t h = 0, l = 0;

	while (periods-- > 0) {
		h += half(&NRF_P0->OUTSET, false);
		l += half(&NRF_P0->OUTCLR, push);
	}
	irq_unlock(key);
	*high += h;
	*low += l;
}

static void watch_with_clock(const char *who, bool mic)
{
	uint32_t high[2] = {0}, low[2] = {0}, unused = 0;

	nrf_gpio_pin_write(A1_MIC, mic);

	/* wakes the parts up at the fast clock */
	if (start_sound(true, NRF_PDM_GAIN_DEFAULT, NRF_PDM_GAIN_DEFAULT) == 0) {
		k_msleep(300);
	}
	stop_sound();

	for (int p = 0; p < 2; p++) {
		nrf_gpio_pin_write(A2_DATA, pulls[p] == NRF_GPIO_PIN_PULLUP);
		nrf_gpio_cfg_input(A2_DATA, pulls[p]);
		for (int i = 0; i < 200; i++) { /* 0.2 s, because the clock has just stood still for a moment */
			clock_by_hand(500, &unused, &unused, !mic);
		}
		for (int i = 0; i < READS / 500; i++) {
			clock_by_hand(500, &high[p], &low[p], !mic);
		}
	}
	nrf_gpio_cfg_input(A2_DATA, NRF_GPIO_PIN_NOPULL);
	say("wire %s_high %u %u %u\n", who, high[0], high[1], READS);
	say("wire %s_low %u %u %u\n", who, low[0], low[1], READS);
}

static void wire(void)
{
	power(true);
	watch_at_rest("before"); /* the sensor has its supply, and has never seen a clock edge */
	watch_with_clock("sensor", false);
	k_msleep(1000);
	watch_at_rest("after"); /* its clock has stopped, as on the card after a phone call */
	watch_with_clock("both", true); /* the microphone speaks in the low half */
	power(false);
	say("ok\n");
}

/* ---- commands ---- */

static void command(char *line)
{
	char *at = line;
	unsigned long value[5];

	if (strcmp(line, "info") == 0) {
		say("ok voxcard-trial 1 samples %u ticks %u\n", SAMPLES, sys_clock_hw_cycles_per_sec());
		return;
	}
	if (strcmp(line, "wire") == 0) {
		wire();
		return;
	}
	if (strncmp(line, "record ", 7) != 0) {
		say("error unknown command\n");
		return;
	}

	at += 7;
	for (int i = 0; i < ARRAY_SIZE(value); i++) {
		char *end;

		value[i] = strtoul(at, &end, 10);
		if (end == at) {
			say("error record needs five numbers\n");
			return;
		}
		at = end;
	}
	if ((value[0] != 1280 && value[0] != 768) || value[1] > NRF_PDM_GAIN_MAXIMUM || value[2] > NRF_PDM_GAIN_MAXIMUM || value[3] > 1 || value[4] < 1 || value[4] > 6000) {
		say("error a number is out of range\n");
		return;
	}
	record(value[0] == 1280, value[1], value[2], value[3] == 1, value[4]);
}

int main(void)
{
	char line[64];
	size_t used = 0;

	pins();
	for (int i = 0; i < BLOCKS; i++) {
		memcpy(blocks[i].mark, "VXT1", sizeof(blocks[i].mark));
	}
	timing_init();
	timing_start();
	IRQ_CONNECT(DT_IRQN(DT_NODELABEL(pdm0)), DT_IRQ(DT_NODELABEL(pdm0), priority), nrfx_pdm_irq_handler, &sound_port, 0);

	/* The processor's own 32 MHz source is too unsteady for sound. */
	if (nrf_clock_control_request_sync(DEVICE_DT_GET(DT_NODELABEL(hfclk)), NULL, K_SECONDS(1)) < 0) {
		printk("the 32 MHz crystal does not start\n");
	}
	if (nrf_clock_control_request_sync(DEVICE_DT_GET(DT_NODELABEL(hfclkaudio)), NULL, K_SECONDS(1)) < 0) {
		printk("the audio clock does not start\n");
	}

	uart_irq_callback_set(usb, on_usb);
	uart_irq_rx_enable(usb);

	while (true) {
		char c;

		k_msgq_get(&typed, &c, K_FOREVER);
		if (c == '\r' || c == '\n') {
			line[used] = '\0';
			if (used > 0) {
				command(line);
			}
			used = 0;
		} else if (used < sizeof(line) - 1) {
			line[used++] = c;
		}
	}
}
