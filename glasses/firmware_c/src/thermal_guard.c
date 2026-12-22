#include "thermal_guard.h"
#include <math.h>

rv_thermal_mode_t rv_thermal_update(rv_thermal_t *guard, double left_c, double right_c) {
    if (guard->mode == RV_THERMAL_OFF) return guard->mode;
    if (!isfinite(left_c) || !isfinite(right_c) || left_c < -40 || right_c < -40 ||
        left_c > 125 || right_c > 125 || fabs(left_c - right_c) > 8) {
        guard->mode = RV_THERMAL_OFF;
        return guard->mode;
    }
    const double hot = fmax(left_c, right_c);
    if (hot >= 43.0) guard->mode = RV_THERMAL_OFF;
    else if (hot >= 42.3 || (guard->mode == RV_THERMAL_AUDIO && hot >= 41.8))
        guard->mode = RV_THERMAL_AUDIO;
    else if (hot >= 41.5 || (guard->mode != RV_THERMAL_NORMAL && hot >= 41.0))
        guard->mode = RV_THERMAL_DIM;
    else guard->mode = RV_THERMAL_NORMAL;
    return guard->mode;
}
