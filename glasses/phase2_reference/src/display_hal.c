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

bool rv_tmp_code(uint16_t word, double *c) {
    if (!c || (word & 15u)) return false; /* 12-bit normal mode only */
    int code = word >> 4;
    if (code & 0x800) code -= 4096;
    *c = code * 0.0625;
    return *c >= -40 && *c <= 125;
}

unsigned rv_alert_mask(const rv_receiver_t *rx, uint64_t at) {
    const roadvision_hazard_packet_t *p = &rx->latest;
    if (rv_receiver_state(rx, at) > RV_VISION_DEGRADED ||
        (p->weather_flags & 8u) || at - rx->last_rx_us >= 40000) return 0;
    unsigned mask = 0;
    for (unsigned i=0; i<rv_threat_count(p); ++i) {
        const rv_threat_t *t = &p->threats[i];
        if (t->kind == RV_FCW && t->confidence_pct > 90 &&
            (int16_t)rv_get_le(t->closing_cms_le, 2) > 0) {
            mask |= (t->azimuth_cdeg_le[1] & 128) ? 1u : 2u;
            if (rv_get_le(t->ttc_ms_le, 2) <= RV_URGENT_TTC_MS) mask |= RV_URGENT_BIT;
        }
    }
    return mask;
}

/* A status is only meaningful alongside the exact signed D5 withdrawal. */
unsigned rv_maintenance_mask(const rv_receiver_t *rx, uint64_t at, uint64_t stamp, unsigned code) {
    if (!stamp || code > 1 || rv_receiver_state(rx, at) != RV_RADAR_BLOCKED ||
        rv_threat_count(&rx->latest) || (rx->latest.weather_flags & 8u) ||
        stamp != rv_get_le(rx->latest.tx_us_le,8) || at < stamp || at-stamp >= 40000) return 0;
    return code ? RV_POD_DETACHED : RV_CAL_DEGRADED;
}

/* Fixed 64x16 1bpp peripheral window. Logical x=0..15 and 624..639
 * map to the outer strips of the 640x480 HUD, all other pixels dark. */
void rv_columns(uint8_t tile[RV_TILE_BYTES], unsigned mask, bool dim) {
    memset(tile, 0, RV_TILE_BYTES);
    for (unsigned y=0; y<16; ++y) {
        /* Left strip only. Crosshair for alignment, X for detachment. */
        if (mask == RV_CAL_DEGRADED || mask == RV_POD_DETACHED) {
            for (unsigned col=2; col<14; ++col) {
                bool lit = mask == RV_POD_DETACHED ? (col==y || 15-col==y) :
                    (col==7 || y==7);
                if (lit && y>=2 && y<14)
                    tile[8*y+col/8] |= (uint8_t)(0x80u >> (col%8));
            }
            continue;
        }
        unsigned x = 3u + (y < 8 ? 7-y : y-8);
        for (unsigned side=0; side<2; ++side) {
            if (!(mask & (1u << side))) continue;
            for (unsigned w=0; w<(dim ? 1u : 2u); ++w) {
                unsigned pos = side ? 63-x-w : x+w;
                tile[8*y+pos/8] |= (uint8_t)(0x80u >> (pos%8));
            }
        }
    }
}

unsigned rv_display_mask(const rv_receiver_t *rx, uint64_t at) {
    return rv_alert_mask(rx, at) & 3u;
}

/* Trigger on onset/escalation, not every 25 Hz refresh. An urgent FCW is
 * never user-mutable, including during glare and D2 dimming. */
unsigned rv_chime_hz(rv_cadence_t *clock, unsigned mask, uint64_t now, bool mute_caution) {
    unsigned level = !(mask & 3u) ? 0 : ((mask & RV_URGENT_BIT) ? 2 : 1);
    if (level != clock->previous || now < clock->onset) clock->onset = now;
    clock->previous = level;
    uint64_t elapsed = now - clock->onset;
    if (level == 2) return elapsed % 250000 < 125000 ? 2000 : 0;
    return level == 1 && !mute_caution && elapsed % 1000000 < 100000 ? 1000 : 0;
}
