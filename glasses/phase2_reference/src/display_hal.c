#include "display_hal.h"
#include <string.h>

_Static_assert(RV_PROGRESS_LIMIT_US + RV_ENABLE_DELAY_US + RV_LIGHT_DECAY_US <= 8000,
               "D2 timing budget exceeded");

/* Drop both requests on a fault. An independent edge watchdog MUST still
 * cut the supply on a wedged CPU, stuck output or failed GPIO transaction. */
static void off(rv_fixture_t *d, const rv_fixture_io_t *io, bool fault) {
    int a = io->enable(false);
    int b = io->progress(false);
    d->active = d->pulse = false;
    if (fault || a || b) d->hotspot.mode = RV_THERMAL_OFF;
}

void rv_fixture_tick(rv_fixture_t *d, const rv_fixture_io_t *io, rv_tmp_t contact,
                     int64_t rail_uw, bool load_test_held) {
    uint64_t now = io->now();
    if ((d->ticked && (now <= d->last_tick || now - d->last_tick >= RV_PROGRESS_LIMIT_US)) ||
        rail_uw <= 0 || rail_uw > 650000 ||
        contact.status != RV_TMP_OK || contact.at_us > now || contact.at_us < d->last_contact ||
        now - contact.at_us > RV_TMP_MAX_AGE_US) {
        off(d, io, true);
        return;
    }
    const uint64_t previous = d->ticked ? d->last_tick : now;
    d->ticked = true;
    d->last_tick = now;
    d->last_contact = contact.at_us;
    rv_thermal_mode_t mode = rv_thermal_hotspot(&d->hotspot, contact.c);
    if (!load_test_held || mode >= RV_THERMAL_AUDIO) {
        off(d, io, false);
        return;
    }
    uint8_t tile[RV_TILE_BYTES];
    /* Halve the lit bit count once for the dim state. This is not a nits calibration. */
    memset(tile, mode == RV_THERMAL_DIM ? 0xaa : 0xff, sizeof tile);
    if (io->write_tile(tile)) {
        off(d, io, true);
        return;
    }
    uint64_t done = io->now();
    if (done < now || done - previous >= RV_PROGRESS_LIMIT_US ||
        done - contact.at_us > RV_TMP_MAX_AGE_US ||
        io->progress(!d->pulse) || io->enable(true)) {
        off(d, io, true);
        return;
    }
    d->pulse = !d->pulse;
    d->active = true;
}
