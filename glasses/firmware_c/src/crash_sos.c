/* Local simulation only. This module has no transport or external dispatch interface. */
#include "crash_sos.h"
rv_sos_state_t rv_sos_update(rv_sos_t *s, rv_crash_inputs_t e, uint64_t now, bool cancel) {
    if (cancel || !e.synchronized || e.clipped || e.glasses_dropped || e.pothole ||
        e.braking_only || (s->state == RV_COUNTDOWN && now < s->start_us)) {
        *s = (rv_sos_t){0};
    } else if (s->state == RV_IDLE && e.chassis_impact && e.brow_impact && e.speed_collapse) {
        s->start_us = now;
        s->state = RV_COUNTDOWN;
    } else if (s->state == RV_COUNTDOWN && now - s->start_us >= RV_CANCEL_WINDOW_US) {
        s->state = RV_LOCAL_EVENT;
    }
    return s->state;
}
