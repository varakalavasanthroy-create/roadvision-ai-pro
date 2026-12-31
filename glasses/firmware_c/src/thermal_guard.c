#include "thermal_guard.h"
#include <math.h>

rv_thermal_mode_t rv_thermal_update(rv_thermal_t *guard, double left_c, double right_c) {
    if (guard->mode == RV_THERMAL_OFF) return guard->mode;
    if (!isfinite(left_c) || !isfinite(right_c) || left_c < -40 || right_c < -40 ||
        left_c > 125 || right_c > 125 || fabs(left_c - right_c) > 8) {
        guard->mode = RV_THERMAL_OFF;
        return guard->mode;
    }
    return rv_thermal_hotspot(guard, fmax(left_c, right_c));
}

rv_thermal_mode_t rv_thermal_hotspot(rv_thermal_t *guard, double hot) {
    if (guard->mode == RV_THERMAL_OFF) return guard->mode;
    if (!isfinite(hot) || hot < -40 || hot > 125) return guard->mode = RV_THERMAL_OFF;
    if (hot >= 43.0) guard->mode = RV_THERMAL_OFF;
    else if (hot >= 42.3 || (guard->mode == RV_THERMAL_AUDIO && hot >= 41.8))
        guard->mode = RV_THERMAL_AUDIO;
    else if (hot >= 41.5 || (guard->mode != RV_THERMAL_NORMAL && hot >= 41.0))
        guard->mode = RV_THERMAL_DIM;
    else guard->mode = RV_THERMAL_NORMAL;
    return guard->mode;
}

static bool healthy(rv_tmp_t s, uint64_t now) {
    return s.status == RV_TMP_OK && now >= s.at_us && now - s.at_us <= RV_TMP_MAX_AGE_US &&
           isfinite(s.c) && s.c >= -40 && s.c <= 125;
}

/* A fresh timestamp alone cannot prove a changing ADC. Conservative bench
 * timeout may also trip at equilibrium. Requalify on calibrated hardware. */
static bool rv_tmp_progress(rv_thermal_t *g, unsigned side, rv_tmp_t s) {
    if (side >= 2 || s.status != RV_TMP_OK || !isfinite(s.c)) return false;
    if (g->probe[side].seen && s.at_us < g->probe[side].last) return false;
    if (!g->probe[side].seen || s.c != g->probe[side].c) {
        g->probe[side].changed = s.at_us;
        g->probe[side].c = s.c;
        g->probe[side].seen = true;
    }
    g->probe[side].last = s.at_us;
    return s.at_us - g->probe[side].changed < UINT64_C(10000000);
}

void rv_thermal_sample(rv_thermal_t *g, uint64_t now, rv_tmp_t left, rv_tmp_t right,
                       double ambient_c) {
    g->power_limit_w = 0;
    if (ambient_c >= 60 || left.c >= 60 || right.c >= 60) g->soaked = true;
    if (!healthy(left, now) || !healthy(right, now) ||
        !rv_tmp_progress(g, 0, left) || !rv_tmp_progress(g, 1, right) || !isfinite(ambient_c) ||
        ambient_c > 38 || ambient_c < -40 || g->soaked) {
        g->mode = RV_THERMAL_OFF;
        return;
    }
    rv_thermal_update(g, left.c, right.c);
    if (g->mode == RV_THERMAL_OFF) return;
    if (g->mode == RV_THERMAL_NORMAL &&
        (left.at_us - g->probe[0].changed >= UINT64_C(5000000) ||
         right.at_us - g->probe[1].changed >= UINT64_C(5000000))) {
        g->mode = RV_THERMAL_DIM;
    }
    /* SIL / MOCKED VERIFICATION. Include uncertainty and reserve before emergency dim. */
    g->power_limit_w = fmin(0.65, (41.0 - ambient_c - 0.3) / 4.8);
    if (fmax(left.c, right.c) >= 40.5) g->power_limit_w = fmin(g->power_limit_w, 0.50);
    if (g->mode == RV_THERMAL_AUDIO) g->power_limit_w = 0.19;
}

bool rv_thermal_reset(rv_thermal_t *g, uint64_t now, rv_tmp_t left, rv_tmp_t right,
                      double ambient_c, bool pack_and_unit_ok, bool deliberate) {
    if (g->mode != RV_THERMAL_OFF || !deliberate || !pack_and_unit_ok ||
        !healthy(left, now) || !healthy(right, now) || fabs(left.c - right.c) > 8 ||
        fmax(left.c, right.c) + 0.2 > 39 || !isfinite(ambient_c) ||
        ambient_c < -40 || ambient_c > 38) return false;
    *g = (rv_thermal_t){0};
    return true;
}
