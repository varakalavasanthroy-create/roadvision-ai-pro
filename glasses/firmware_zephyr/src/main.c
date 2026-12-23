/* Scheduler-independent gate model. No physical output. */
#include <zephyr/kernel.h>
#include <zephyr/sys/__assert.h>
#include "hud_renderer.h"

int main(void) {
    rv_glasses_t g = {0};
    __ASSERT_NO_MSG(rv_bind_session(&g.receiver, 42));
    rv_gate_poll(&g, 0, false);
    __ASSERT_NO_MSG(!g.gate.enabled);
    g.gate.enabled = true;
    g.gate.safety_progress = g.gate.render_progress = true;
    rv_gate_poll(&g, RV_PROGRESS_LIMIT_US, false);
    __ASSERT_NO_MSG(!g.gate.enabled && g.state == RV_CRITICAL_FAULT);
    printk("RoadVision native_sim | boot and stale progress blanked | SIL only\n");
    return 0;
}
