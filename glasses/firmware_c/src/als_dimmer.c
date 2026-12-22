#include "als_dimmer.h"
#include <math.h>

double rv_als_update(rv_als_t *dimmer, double lux, uint64_t now_us) {
    if (!isfinite(lux) || lux < 0 || now_us < dimmer->last_us) {
        *dimmer = (rv_als_t){0};
        return 0;
    }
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
