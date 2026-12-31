#include "field_guard.h"
/* PHASE2_REFERENCE_BOARD_PENDING_CUSTOM_PCB. No production optical output. */
#include <zephyr/kernel.h>
#include <zephyr/drivers/pwm.h>
static const struct device *const buzzer = DEVICE_DT_GET(DT_NODELABEL(pwm1));
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/drivers/watchdog.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/sys/byteorder.h>
#include "link.h"
#include "display_hal.h"

#define FIX DT_NODELABEL(fixture)
static const struct i2c_dt_spec contact = I2C_DT_SPEC_GET(DT_NODELABEL(contact));
static const struct device *const wdt = DEVICE_DT_GET(DT_NODELABEL(wdt0));
static const struct gpio_dt_spec alert = GPIO_DT_SPEC_GET(FIX, alert_gpios);
static struct gpio_callback irq;
static atomic_t hot;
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
static bool blank(void) {
    return !gpio_pin_set_dt(&enable, 0) && gpio_pin_get_dt(&enable)==0;
}
static void trip(const struct device *port, struct gpio_callback *cb, uint32_t pins) {
    ARG_UNUSED(port); ARG_UNUSED(cb); ARG_UNUSED(pins);
    atomic_set(&hot, 1);
    blank();
}
static bool safe(void) {
    return !atomic_get(&hot) && gpio_pin_get_dt(&alert)==0 && gpio_pin_get_dt(&interlock)==1;
}
static unsigned rendered, frequency;
static rv_cadence_t cadence;
static int tone(unsigned mask) {
    unsigned hz = rv_chime_hz(&cadence, mask, now_us(), false);
    if (hz == frequency) return 0;
    uint32_t period = hz ? PWM_HZ(hz) : PWM_MSEC(1);
    int rc = pwm_set(buzzer, 0, period, hz ? period/2 : 0, PWM_POLARITY_NORMAL);
    if (!rc) frequency = hz;
    return rc;
}
static int power(bool on) {
    if (!on) {
        int rc = gpio_pin_set_dt(&enable, 0);
        return tone(0) || rc;
    }
    unsigned key = irq_lock();
    bool ok = IS_ENABLED(CONFIG_RV_DUMMY_LOAD) && safe() && rendered && rendered==rv_link_mask();
    int rc = gpio_pin_set_dt(&enable, ok);
    irq_unlock(key);
    return ok ? rc : -EACCES;
}
static int pulse(bool on) { return gpio_pin_set_dt(&progress, on); }
/* Reference SPI sink protocol v1, single active-low CS, MSB first.
 * CLEAR, WINDOW(x=0,y=0,w=64,h=16), RAM, 128 bytes, COMMIT.
 * Replace only with the approved display controller's actual command table. */
static int send_tile(const uint8_t *data) {
    uint8_t tx[7 + RV_TILE_BYTES + 1] = {0x01,0x02,0,0,64,16,0x03};
    rendered = rv_link_mask();
    rv_columns(tx+7, rendered, data[0]==0xaa);
    tx[sizeof(tx)-1] = 0x04;
    const struct spi_buf b = { .buf = tx, .len = sizeof(tx) };
    const struct spi_buf_set set = { .buffers = &b, .count = 1 };
    /* Both outputs are gated by the same enable and external cutoff. */
    return spi_write_dt(&spi, &set) || tone(rendered);
}
static int set16(uint8_t reg, uint16_t value) {
    uint8_t b[3]={reg};
    sys_put_be16(value,b+1);
    return i2c_write_dt(&contact,b,sizeof(b));
}
static int read16(uint8_t reg, uint16_t *value) {
    uint8_t b[2];
    int ret=i2c_write_read_dt(&contact,&reg,1,b,2);
    if (!ret) *value=sys_get_be16(b);
    return ret;
}
static bool threshold(uint8_t reg, uint16_t code) {
    uint16_t echo;
    return !set16(reg,code) && !read16(reg,&echo) && code==echo;
}
static bool sample_tmp(double *c) {
    uint16_t cfg, word;
    if (set16(1,0xe1c0)) return false; /* OS, SD, normal, comparator, active-low */
    k_msleep(13);
    return !read16(1,&cfg) && (cfg & 0xffd0)==0xe1c0 && !read16(0,&word) &&
        rv_tmp_code(word,c);
}
static const rv_fixture_io_t io = { power, pulse, send_tile, now_us, safe };

/* A blocking one-shot conversion never runs in the cutoff service. Date
 * each observation at the START of the conversion to bound its age. */
static void acquire(void *a, void *b, void *c) {
    ARG_UNUSED(a); ARG_UNUSED(b); ARG_UNUSED(c);
    for (;;) {
        struct sensor_value value;
        reading_t sample = { .contact = { .at_us = now_us(), .status = RV_TMP_UNKNOWN } };
        if (sample_tmp(&sample.contact.c)) {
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
    if (!device_is_ready(buzzer) || !gpio_is_ready_dt(&enable) || gpio_pin_configure_dt(&enable, GPIO_INPUT | GPIO_OUTPUT_INACTIVE) ||
        !gpio_is_ready_dt(&progress) || gpio_pin_configure_dt(&progress, GPIO_OUTPUT_INACTIVE) ||
        !gpio_is_ready_dt(&interlock) || gpio_pin_configure_dt(&interlock, GPIO_INPUT) ||
        !gpio_is_ready_dt(&button) || gpio_pin_configure_dt(&button, GPIO_INPUT) ||
        !spi_is_ready_dt(&spi) || !i2c_is_ready_dt(&contact) || !device_is_ready(monitor)) {
        printk("RV fixture unavailable, keep external disconnect open\n");
        return 1;
    }
    rv_fixture_t fixture = {0};
    reading_t sample;
    printk("PHASE2_REFERENCE_BOARD_PENDING_CUSTOM_PCB PHYSICAL_GATE_OPEN dummy=%d\n",
           IS_ENABLED(CONFIG_RV_DUMMY_LOAD));
    if (!gpio_is_ready_dt(&alert) || gpio_pin_configure_dt(&alert,GPIO_INPUT)) return 1;
    gpio_init_callback(&irq,trip,BIT(alert.pin));
    if (gpio_add_callback(alert.port,&irq) ||
        gpio_pin_interrupt_configure_dt(&alert,GPIO_INT_EDGE_TO_ACTIVE) ||
        set16(1,0x61c0) || !threshold(2,0x2980) || !threshold(3,0x2b00) || !safe()) return 1;
    if (rv_link_start(blank)) {
        printk("RV unprovisioned or no BLE peer controller: output inhibited\n");
        return 1;
    }
    k_thread_start(reader);
    if (k_msgq_get(&samples, &sample, K_MSEC(100))) return 1;
    const struct wdt_timeout_cfg limit={
        .window={.min=0,.max=5}, .flags=WDT_FLAG_RESET_SOC
    };
    if (!device_is_ready(wdt)) return 1;
    int channel=wdt_install_timeout(wdt,&limit);
    if (channel<0 || wdt_setup(wdt,0)) return 1;
    bool released = false;
    rv_power_t power={0};
    for (;;) {
        reading_t next;
        if (!k_msgq_get(&samples, &next, K_NO_WAIT)) sample = next;
        int pressed = gpio_pin_get_dt(&button);
        if (pressed == 0) released = true;
        if (pressed < 0) sample.contact.status = RV_TMP_UNKNOWN;
        rv_fixture_tick(&fixture, &io, sample.contact,
                        sample.rail_uw > 0 ? sample.rail_uw + RV_AUDIO_RESERVE_UW : 0,
                        IS_ENABLED(CONFIG_RV_DUMMY_LOAD) && released && pressed == 1 && rv_link_mask());
        if (!rv_power_step(&power, sample.rail_uw > 0, fixture.hotspot.mode == RV_THERMAL_OFF, false)) {
            printk("RV power, thermal or service fault latched, load off\n");
            return 1;
        }
        if (wdt_feed(wdt,channel)) { blank(); return 1; }
        k_msleep(1);
    }
}
