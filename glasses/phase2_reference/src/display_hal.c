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

/* Each callback can stall. Check again before granting power and before
 * reporting success. The external interlock remains authoritative during I/O. */
static bool timely(const rv_fixture_io_t *io, uint64_t *last, uint64_t previous, uint64_t sample) {
    if (!io->safe()) return false;
    uint64_t done = io->now();
    if (done < *last || done - previous >= RV_PROGRESS_LIMIT_US ||
        done - sample > RV_TMP_MAX_AGE_US) return false;
    *last = done;
    return true;
}

void rv_fixture_tick(rv_fixture_t *d, const rv_fixture_io_t *io, rv_tmp_t contact,
                     int64_t rail_uw, bool load_test_held) {
    uint64_t now = io->now();
    if (!io->safe() || (d->ticked && (now <= d->last_tick || now - d->last_tick >= RV_PROGRESS_LIMIT_US)) ||
        rail_uw <= 0 || rail_uw > 650000 ||
        contact.status != RV_TMP_OK || contact.at_us > now || contact.at_us < d->last_contact ||
        now - contact.at_us > RV_TMP_MAX_AGE_US) {
        off(d, io, true);
        return;
    }
    const uint64_t previous = d->ticked ? d->last_tick : now;
    /* Constant codes can also mean a stable fixture. Conservatively inhibit
     * a long plateau rather than silently clearing possible sensor failure. */
    if (!d->ticked || d->last_c != contact.c) d->unchanged_since = now;
    d->last_c = contact.c;
    if (now - d->unchanged_since >= 10000000u) {
        off(d, io, true);
        return;
    }
    d->ticked = true;
    d->last_tick = now;
    d->last_contact = contact.at_us;
    rv_thermal_mode_t mode = rv_thermal_hotspot(&d->hotspot, contact.c);
    if (!load_test_held || mode >= RV_THERMAL_AUDIO) {
        off(d, io, false);
        return;
    }
    if (now - d->unchanged_since >= 5000000u) mode = RV_THERMAL_DIM;
    uint8_t tile[RV_TILE_BYTES];
    /* Halve the lit bit count once for the dim state. This is not a nits calibration. */
    memset(tile, mode == RV_THERMAL_DIM ? 0xaa : 0xff, sizeof tile);
    if (io->write_tile(tile) || !timely(io, &now, previous, contact.at_us) ||
        io->progress(!d->pulse) || !timely(io, &now, previous, contact.at_us) ||
        io->enable(true) || !timely(io, &now, previous, contact.at_us)) {
        off(d, io, true);
        return;
    }
    d->pulse = !d->pulse;
    d->active = true;
}
