#include "display_hal.h"
#include <assert.h>
#include <math.h>

static bool powered, level, fail_spi, fail_enable, fail_progress;
static uint64_t clock_us, delay_us;
static unsigned pattern, grants;
static bool stall_progress, stall_enable, tripped, trip_on_progress;
static bool safe(void) { return !tripped; }
static int enable(bool on) {
    if (on) {
        grants++;
        if (stall_enable) clock_us += RV_PROGRESS_LIMIT_US;
    }
    powered = on;
    return fail_enable && on ? -1 : 0;
}
static int progress(bool on) {
    if (stall_progress) clock_us += RV_PROGRESS_LIMIT_US;
    if (trip_on_progress) tripped = true;
    level = on;
    return fail_progress ? -1 : 0;
}
static uint64_t now(void) { return clock_us; }
static int send_tile(const uint8_t *data) {
    clock_us += delay_us;
    pattern = data[0];
    for (unsigned i = 0; i < RV_TILE_BYTES; ++i) assert(data[i] == pattern);
    return fail_spi ? -1 : 0;
}
static const rv_fixture_io_t io = {enable, progress, send_tile, now, safe};
static void tick(rv_fixture_t *d, double c, bool button) {
    clock_us += 1000;
    rv_fixture_tick(d, &io, (rv_tmp_t){c,clock_us,RV_TMP_OK}, 650000, button);
    assert(powered == d->active);
}

int main(void) {
    rv_fixture_t d = {0};
    tick(&d, 38, false); assert(!powered && !level);
    tick(&d, 41, true); assert(powered && level && pattern == 0xff);
    tick(&d, 41.5, true); assert(powered && !level && pattern == 0xaa);
    tick(&d, 42.2, true); assert(powered && level && pattern == 0xaa);
    tick(&d, 42.3, true); assert(!powered && !level && d.hotspot.mode == RV_THERMAL_AUDIO);
    tick(&d, 41.9, true); assert(!powered);
    tick(&d, 40, true); assert(powered);
    tick(&d, 43, true); assert(!powered && !level);
    tick(&d, 38, true); assert(!powered && d.hotspot.mode == RV_THERMAL_OFF);
    for (unsigned f=0; f<9; ++f) {
        d = (rv_fixture_t){0};
        tick(&d, 38, true);
        assert(powered);
        fail_spi = f == 0;
        fail_enable = f == 1;
        fail_progress = f == 2;
        delay_us = f == 3 ? 4000 : 0;
        clock_us += f == 4 ? RV_PROGRESS_LIMIT_US : 1000;
        rv_tmp_t s = {f == 5 ? NAN : 38, clock_us, f == 6 ? RV_TMP_OPEN : RV_TMP_OK};
        if (f == 7) s.at_us++;
        if (f == 8) s.at_us = 0;
        rv_fixture_tick(&d, &io, s, 600000, true);
        assert(!powered && !level && d.hotspot.mode == RV_THERMAL_OFF);
        fail_spi = fail_enable = fail_progress = false;
        delay_us = 0;
    }
    d = (rv_fixture_t){0};
    clock_us = RV_TMP_MAX_AGE_US + 1;
    rv_fixture_tick(&d, &io, (rv_tmp_t){38,0,RV_TMP_OK}, 600000, true);
    assert(!powered && !level && d.hotspot.mode == RV_THERMAL_OFF);
    for (int64_t i = 0; i < 2; ++i) {
        d = (rv_fixture_t){0};
        tick(&d, 39, true);
        assert(powered);
        clock_us += 1000;
        rv_fixture_tick(&d, &io, (rv_tmp_t){39,clock_us,RV_TMP_OK}, i * 650001, true);
        assert(!powered && d.hotspot.mode == RV_THERMAL_OFF);
        tick(&d, 39, true);
        assert(!powered);
    }
    for (unsigned i = 0; i < 4; ++i) {
        d = (rv_fixture_t){0};
        grants = 0;
        stall_progress = i == 0;
        stall_enable = i == 1;
        tripped = i == 2;
        trip_on_progress = i == 3;
        tick(&d, 38, true);
        assert(!powered && !level && d.hotspot.mode == RV_THERMAL_OFF);
        assert(grants == (unsigned)stall_enable);
        stall_progress = stall_enable = tripped = trip_on_progress = false;
        tick(&d, 38, true);
        assert(!powered);
    }
    d = (rv_fixture_t){0};
    for (unsigned i = 0; i <= 10000; ++i) {
        tick(&d, 38, true);
        if (i < 10000) assert(powered && pattern == (i >= 5000 ? 0xaa : 0xff));
    }
    assert(!powered && d.hotspot.mode == RV_THERMAL_OFF);
    tick(&d, 37, true);
    assert(!powered);
    return 0;
}
