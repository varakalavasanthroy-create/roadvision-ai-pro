#include "hud_renderer.h"
#include <math.h>
#include <string.h>

static const rv_hud_stroke_t templates[][4] = {
    {{-.5, .55, .55, 0}, {.55, 0, -.5, -.55}},
    {{-.65, -.55, -.3, .55}, {.65, -.55, .3, .55}},
    {{-.6, .35, -.3, -.45}, {-.3, -.45, .3, -.45}, {.3, -.45, .6, .35}},
    {{0, .75, -.7, -.45}, {-.7, -.45, .7, -.45}, {.7, -.45, 0, .75}},
    {{-.6, -.35, .6, -.35}, {.6, -.35, .6, .35}, {.6, .35, -.6, .35}, {-.6, .35, -.6, -.35}},
    {{-.6, -.35, -.3, .45}, {-.3, .45, .3, .45}, {.3, .45, .6, -.35}},
    {{-.45, .6, .2, .2}, {.2, .2, -.2, -.2}, {-.2, -.2, .45, -.6}},
};
static const size_t template_lengths[] = {2, 2, 3, 3, 4, 3, 3};

const char *rv_hud_label(rv_glyph_t glyph) {
    return glyph == RV_VISION_LIMITED ? "VISION LIMITED" : NULL;
}

size_t rv_hud_strokes(const rv_vector_glyph_t *glyph, rv_hud_stroke_t *out, size_t capacity) {
    if (!glyph || !out || glyph->kind < RV_CHEVRON || glyph->kind > RV_CRACK_GLYPH)
        return 0;
    const double radius = hypot(glyph->x_deg, glyph->y_deg);
    if (!isfinite(radius) || radius < 6 || radius > 10) return 0;
    const size_t index = (size_t)glyph->kind - 1;
    const size_t count = template_lengths[index];
    if (capacity < count) return 0;
    for (size_t i = 0; i < count; ++i) {
        const rv_hud_stroke_t src = templates[index][i];
        const double mirror = glyph->kind == RV_CHEVRON && glyph->x_deg < 0 ? -1 : 1;
        out[i] = (rv_hud_stroke_t){glyph->x_deg + mirror * src.x0, glyph->y_deg + src.y0,
                                  glyph->x_deg + mirror * src.x1, glyph->y_deg + src.y1};
    }
    return count;
}

_Static_assert(RV_URGENT_FLASH_HZ >= 3 && RV_URGENT_FLASH_HZ <= 4, "urgent flash rate");
bool rv_urgent_flash_on(uint64_t now_us) {
    return ((now_us % UINT64_C(1000000)) * (2u * RV_URGENT_FLASH_HZ) / 1000000u) % 2u == 0;
}

/* Pulse only an accent. The primary direction remains legible at every phase. */
size_t rv_frame_strokes(const rv_hud_frame_t *frame, unsigned index,
                        rv_hud_stroke_t *out, size_t capacity) {
    if (!frame || index >= frame->count || index >= RV_MAX_THREATS + 1) return 0;
    const rv_vector_glyph_t *glyph = &frame->glyphs[index];
    size_t count = rv_hud_strokes(glyph, out, capacity);
    if (count == 2 && capacity >= 4 && glyph->kind == RV_CHEVRON &&
        frame->accent[index] && fabs(glyph->x_deg) == 8.0 && glyph->y_deg == 0) {
        const double dx = glyph->x_deg < 0 ? -.32 : .32;
        for (unsigned j = 0; j < 2; ++j) {
            out[2+j] = out[j];
            out[2+j].x0 += dx;
            out[2+j].x1 += dx;
        }
        count = 4;
    }
    return count;
}

/* Glyph templates have at most a one-degree radius in angular coordinates. */
bool rv_hud_place(rv_hud_frame_t *frame, rv_glyph_t kind, double x_deg, double y_deg) {
    const double radius = hypot(x_deg, y_deg);
    if (!frame || kind < RV_CHEVRON || kind > RV_CRACK_GLYPH ||
        !isfinite(radius) || radius < 6 || radius > 10 ||
        frame->count >= RV_MAX_THREATS + 1) return false;
    /* Reserve the complete one-degree stroke envelope, not just the centre. */
    for (unsigned i = 0; i < frame->count; ++i) {
        const rv_vector_glyph_t *other = &frame->glyphs[i];
        if (hypot(other->x_deg - x_deg, other->y_deg - y_deg) <= 2.0) return false;
    }
    frame->glyphs[frame->count++] = (rv_vector_glyph_t){kind, x_deg, y_deg};
    return true;
}

void rv_supervise(rv_glasses_t *g, uint64_t now, rv_safety_inputs_t in) {
    rv_thermal_sample(&g->thermal, now, in.left, in.right, in.ambient_c);
    g->inputs = in;
    g->ble_only = g->thermal.mode >= RV_THERMAL_DIM;
    g->hard_shutdown = g->thermal.mode == RV_THERMAL_OFF;
    const rv_state_t remote = rv_receiver_state(&g->receiver, now);
    const bool fail = !in.self_test_ok || !in.speed_valid || !isfinite(in.speed_kmh) ||
        in.speed_kmh < 0 || !isfinite(in.lux) || in.lux < 0 || in.critical_fault ||
        (g->ble_only && !in.ble_link) || g->hard_shutdown || remote == RV_CRITICAL_FAULT ||
        (g->gate.safety_progress && now < g->gate.safety_us);
    g->state = rv_state(in.vision_bad || remote == RV_VISION_DEGRADED,
                        in.radar_bad || remote == RV_RADAR_BLOCKED, fail);
    if (g->state == RV_CRITICAL_FAULT) {
        rv_gate_poll(g, now, true);
        return;
    }
    g->supervised_tx_us = rv_get_le(g->receiver.latest.tx_us_le, 8);
    g->gate.safety_us = now;
    g->gate.safety_progress = true;
    g->render_pending = true;
    g->gate.enabled = false;
    g->chime = RV_SILENT;
    g->frame.surface_soft = false;
    if (g->thermal.mode == RV_THERMAL_AUDIO) {
        g->frame = (rv_hud_frame_t){0};
        g->gate.enabled = false;
    }
}

static bool speed_allowed(rv_safety_inputs_t in, const rv_threat_t *threat) {
    switch (threat->kind) {
    case RV_FCW: return in.speed_kmh >= 20 || rv_get_le(threat->ttc_ms_le, 2) <= 2000;
    case RV_LANE: return in.speed_kmh >= 45;
    case GLYPH_SPEED_BREAKER:
    case GLYPH_SURFACE_CRACK_D20:
    case RV_POTHOLE: return in.speed_kmh <= 45 && !in.heavy_rain && !in.standing_water;
    case RV_SIGN: return true;
    default: return false;
    }
}

void rv_render_task(rv_glasses_t *glasses, uint64_t now_us) {
    if (!glasses->render_pending) {
        rv_gate_poll(glasses, now_us, false);
        return;
    }
    glasses->render_pending = false;
    const double lux = glasses->inputs.lux;
    const rv_thermal_mode_t thermal = glasses->thermal.mode;
    memset(&glasses->frame, 0, sizeof glasses->frame);
    glasses->chime = RV_SILENT;
    double nits = rv_als_update(&glasses->als, lux, now_us);
    if (thermal == RV_THERMAL_DIM) nits *= 0.5;
    /* Darkness is immediate even while the ALS day-mode timer is pending. */
    if (!glasses->als.day || lux < 200.0) nits = fmin(nits, 15.0);
    /* During a cold ALS start in glare the previous baseline may be zero.
     * Reserve the 5 nit floor for one urgent chevron only. Keep the
     * normal dimming rule and never override the D2 audio/off veto. */
    const bool minimal = thermal == RV_THERMAL_DIM && lux > 80000 && nits < 5;
    const bool draw = thermal < RV_THERMAL_AUDIO && nits >= 5.0;
    if (draw && glasses->state == RV_VISION_DEGRADED)
        rv_hud_place(&glasses->frame, RV_VISION_LIMITED, 0, 8);

    const roadvision_hazard_packet_t *packet = &glasses->receiver.latest;
    /* Place higher priorities first. Equal-kind ties preserve the pod's TTC order. */
    static const rv_threat_kind_t priority[] = {RV_FCW, RV_LANE, RV_POTHOLE,
        GLYPH_SPEED_BREAKER, GLYPH_SURFACE_CRACK_D20, RV_SIGN};
    for (size_t p = 0; p < sizeof priority / sizeof priority[0]; ++p) {
        if (!rv_threat_allowed(glasses->state, priority[p])) continue;
        if (rv_surface_kind(priority[p]) && glasses->chime != RV_SILENT) continue;
        for (unsigned i = 0; i < rv_threat_count(packet); ++i) {
            const rv_threat_t *threat = &packet->threats[i];
            if (threat->kind != priority[p] || !speed_allowed(glasses->inputs, threat)) continue;
            const uint64_t az = rv_get_le(threat->azimuth_cdeg_le, 2);
            const int signed_az = az >= 32768 ? (int)az - 65536 : (int)az;
            if (threat->kind == RV_FCW && glasses->chime == RV_SILENT)
                glasses->chime = signed_az < 0 ? RV_CHIME_LEFT :
                    signed_az > 0 ? RV_CHIME_RIGHT : RV_CHIME_CENTER;
            const bool urgent = threat->kind == RV_FCW &&
                rv_get_le(threat->ttc_ms_le, 2) <= RV_URGENT_TTC_MS;
            if (minimal && urgent && !glasses->frame.count) {
                rv_hud_place(&glasses->frame, RV_CHEVRON, signed_az < 0 ? -8 : 8, 0);
                nits = 5.0;
            }
            if (draw && rv_hud_place(&glasses->frame, (rv_glyph_t)threat->kind,
                                     signed_az < 0 ? -8 : 8, 0)) {
                /* A soft cue only when the surface glyph actually won a slot. */
                if (rv_surface_kind(threat->kind) && glasses->chime == RV_SILENT &&
                    thermal == RV_THERMAL_NORMAL && glasses->state == RV_NOMINAL_FUSION)
                    glasses->frame.surface_soft = true;
                glasses->frame.accent[glasses->frame.count-1] =
                    threat->kind == RV_FCW &&
                    rv_get_le(threat->ttc_ms_le, 2) <= RV_URGENT_TTC_MS &&
                    rv_urgent_flash_on(now_us);
            }
        }
    }
    if (glasses->frame.count) glasses->frame.green_nits = nits;
    glasses->gate.render_us = now_us;
    glasses->gate.render_progress = true;
    rv_gate_poll(glasses, now_us, false);
}
