/* SIL / MOCKED VERIFICATION. Simulate the independently clocked display-enable line.
 * The board must implement this interlock outside the Zephyr scheduling domain. */
#include "hud_renderer.h"

_Static_assert(RV_PROGRESS_LIMIT_US + RV_ENABLE_DELAY_US + RV_LIGHT_DECAY_US < 15000u,
               "independent optical cutoff budget exceeded");

static bool recent(uint64_t now, uint64_t then) {
    return now >= then && now - then < RV_PROGRESS_LIMIT_US;
}

void rv_gate_poll(rv_glasses_t *g, uint64_t now, bool direct_fault) {
    rv_gate_t *gate = &g->gate;
    gate->enabled = false;
    if (direct_fault || !gate->safety_progress ||
        !recent(now, gate->safety_us) ||
        (gate->render_progress && !recent(now, gate->render_us)) ||
        rv_receiver_state(&g->receiver, now) == RV_CRITICAL_FAULT ||
        g->state == RV_CRITICAL_FAULT || g->hard_shutdown ||
        g->supervised_tx_us != rv_get_le(g->receiver.latest.tx_us_le, 8) ||
        now < g->inputs.left.at_us || now < g->inputs.right.at_us ||
        now - g->inputs.left.at_us > RV_TMP_MAX_AGE_US ||
        now - g->inputs.right.at_us > RV_TMP_MAX_AGE_US) {
        gate->safety_progress = gate->render_progress = false;
        g->render_pending = false;
        g->state = RV_CRITICAL_FAULT;
        g->frame = (rv_hud_frame_t){0};
        g->chime = RV_SILENT;
        return;
    }
    /* A poll between tasks must neither cancel a valid first render nor reuse
       a glyph from a previous snapshot after a withdrawal or state change. */
    if (g->render_pending || !gate->render_progress) return;
    gate->enabled = g->thermal.mode < RV_THERMAL_AUDIO && g->frame.count != 0 &&
                    g->frame.green_nits >= 5;
}
