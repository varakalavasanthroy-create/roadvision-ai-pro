#include "als_dimmer.h"
#include <math.h>

double rv_als_update(rv_als_t *dimmer, double lux, uint64_t now_us) {
    if (!isfinite(lux) || lux < 0 || now_us < dimmer->last_us) {
        *dimmer = (rv_als_t){0};
        return 0;
    }
    /* Hold pre-spike brightness while qualifying an upward step. Do not
     * elevate the output on missing samples or delay a transition to dark. */
    if (now_us - dimmer->last_us > 100000u) dimmer->beam_pending = false;
    const bool transition = dimmer->high_beam ? lux < 40000.0 : lux > 50000.0;
    if (!transition) dimmer->beam_pending = false;
    else if (!dimmer->beam_pending) {
        dimmer->beam_since_us = now_us;
        dimmer->beam_pending = true;
    } else if (now_us - dimmer->beam_since_us >= 50000u) {
        dimmer->high_beam = !dimmer->high_beam;
        dimmer->beam_pending = false;
    }
    if (!dimmer->high_beam && lux > 50000.0) lux = dimmer->baseline_lux;
    else if (lux <= 50000.0) dimmer->baseline_lux = lux;
    dimmer->last_us = now_us;
    const bool switch_mode = dimmer->day ? lux <= 100 : lux >= 200;
    if (!switch_mode) dimmer->pending = false;
    else if (!dimmer->pending) {
        dimmer->pending = true;
        dimmer->since_us = now_us;
    } else if (now_us - dimmer->since_us >= UINT64_C(20000000)) {
        dimmer->day = !dimmer->day;
        dimmer->pending = false;
    }
    /* Darkness limits output immediately, independently of mode hysteresis. */
    if (!dimmer->day || lux < 200) return fmin(15.0, 5.0 + lux / 10.0);
    return fmin(1500.0, 15.0 + (lux - 200.0) * 0.30);
}
