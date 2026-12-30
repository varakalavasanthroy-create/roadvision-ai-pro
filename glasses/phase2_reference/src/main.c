/* PHASE2_REFERENCE_BOARD_PENDING_CUSTOM_PCB. No production optical output. */
#include <zephyr/kernel.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/drivers/spi.h>
#include "display_hal.h"

#define FIX DT_NODELABEL(fixture)
static const struct device *const contact = DEVICE_DT_GET(DT_NODELABEL(contact));
static const struct spi_dt_spec spi = SPI_DT_SPEC_GET(FIX, SPI_WORD_SET(8) | SPI_TRANSFER_MSB);
static const struct gpio_dt_spec enable = GPIO_DT_SPEC_GET(FIX, enable_gpios);
static const struct gpio_dt_spec interlock = GPIO_DT_SPEC_GET(FIX, interlock_gpios);
static const struct gpio_dt_spec progress = GPIO_DT_SPEC_GET(FIX, progress_gpios);
static const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static const struct device *const monitor = DEVICE_DT_GET(DT_NODELABEL(monitor));
typedef struct { rv_tmp_t contact; int64_t rail_uw; } reading_t;
K_MSGQ_DEFINE(samples, sizeof(reading_t), 1, 8);

static uint64_t now_us(void) { return k_ticks_to_us_floor64(k_uptime_ticks()); }
/* The external latched supervisor also gates the load switch directly. */
static bool safe(void) { return gpio_pin_get_dt(&interlock) == 1; }
static int power(bool on) { return gpio_pin_set_dt(&enable, on && IS_ENABLED(CONFIG_RV_DUMMY_LOAD)); }
static int pulse(bool on) { return gpio_pin_set_dt(&progress, on); }
static int send_tile(const uint8_t *data) {
    const struct spi_buf b = { .buf = (void *)data, .len = RV_TILE_BYTES };
    const struct spi_buf_set set = { .buffers = &b, .count = 1 };
    return spi_write_dt(&spi, &set);
}
static const rv_fixture_io_t io = { power, pulse, send_tile, now_us, safe };

/* A blocking one-shot conversion never runs in the cutoff service. Date
 * each observation at the START of the conversion to bound its age. */
static void acquire(void *a, void *b, void *c) {
    ARG_UNUSED(a); ARG_UNUSED(b); ARG_UNUSED(c);
    for (;;) {
        struct sensor_value value;
        reading_t sample = { .contact = { .at_us = now_us(), .status = RV_TMP_UNKNOWN } };
        if (sensor_sample_fetch(contact) == 0 &&
            sensor_channel_get(contact, SENSOR_CHAN_AMBIENT_TEMP, &value) == 0) {
            sample.contact.c = sensor_value_to_double(&value);
            if (sensor_sample_fetch(monitor) == 0 &&
                sensor_channel_get(monitor, SENSOR_CHAN_POWER, &value) == 0) {
                sample.rail_uw = sensor_value_to_micro(&value);
                sample.contact.status = RV_TMP_OK;
            }
        }
        k_msgq_put(&samples, &sample, K_FOREVER);
        k_msleep(20);
    }
}
K_THREAD_DEFINE(reader, 2048, acquire, NULL, NULL, NULL, 5, 0, SYS_FOREVER_MS);

int main(void) {
    if (!gpio_is_ready_dt(&enable) || gpio_pin_configure_dt(&enable, GPIO_OUTPUT_INACTIVE) ||
        !gpio_is_ready_dt(&progress) || gpio_pin_configure_dt(&progress, GPIO_OUTPUT_INACTIVE) ||
        !gpio_is_ready_dt(&interlock) || gpio_pin_configure_dt(&interlock, GPIO_INPUT) ||
        !gpio_is_ready_dt(&button) || gpio_pin_configure_dt(&button, GPIO_INPUT) ||
        !spi_is_ready_dt(&spi) || !device_is_ready(contact) || !device_is_ready(monitor)) {
        printk("RV fixture unavailable, keep external disconnect open\n");
        return 1;
    }
    rv_fixture_t fixture = {0};
    reading_t sample;
    printk("PHASE2_REFERENCE_BOARD_PENDING_CUSTOM_PCB PHYSICAL_GATE_OPEN dummy=%d\n",
           IS_ENABLED(CONFIG_RV_DUMMY_LOAD));
    k_thread_start(reader);
    if (k_msgq_get(&samples, &sample, K_MSEC(100))) return 1;
    bool released = false;
    for (;;) {
        reading_t next;
        if (!k_msgq_get(&samples, &next, K_NO_WAIT)) sample = next;
        int pressed = gpio_pin_get_dt(&button);
        if (pressed == 0) released = true;
        if (pressed < 0) sample.contact.status = RV_TMP_UNKNOWN;
        rv_fixture_tick(&fixture, &io, sample.contact, sample.rail_uw,
                        IS_ENABLED(CONFIG_RV_DUMMY_LOAD) && released && pressed == 1);
        if (fixture.hotspot.mode == RV_THERMAL_OFF) {
            printk("RV power, thermal or service fault latched, load off\n");
            return 1;
        }
        k_msleep(1);
    }
}
