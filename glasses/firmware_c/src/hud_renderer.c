#include "hud_renderer.h"
#include <math.h>
#include <string.h>

static const rv_hud_stroke_t templates[][4] = {
    {{-.5, .55, .55, 0}, {.55, 0, -.5, -.55}},
    {{-.65, -.55, -.3, .55}, {.65, -.55, .3, .55}},
    {{-.6, .35, -.3, -.45}, {-.3, -.45, .3, -.45}, {.3, -.45, .6, .35}},
    {{0, .75, -.7, -.45}, {-.7, -.45, .7, -.45}, {.7, -.45, 0, .75}},
    {{-.6, -.35, .6, -.35}, {.6, -.35, .6, .35}, {.6, .35, -.6, .35}, {-.6, .35, -.6, -.35}},
};
static const size_t template_lengths[] = {2, 2, 3, 3, 4};

const char *rv_hud_label(rv_glyph_t glyph) {
    return glyph == RV_VISION_LIMITED ? "VISION LIMITED" : NULL;
}

size_t rv_hud_strokes(const rv_vector_glyph_t *glyph, rv_hud_stroke_t *out, size_t capacity) {
    if (!glyph || !out || glyph->kind < RV_CHEVRON || glyph->kind > RV_VISION_LIMITED)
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

/* Glyph templates have at most a one-degree radius in angular coordinates. */
bool rv_hud_place(rv_hud_frame_t *frame, rv_glyph_t kind, double x_deg, double y_deg) {
    const double radius = hypot(x_deg, y_deg);
    if (!frame || kind < RV_CHEVRON || kind > RV_VISION_LIMITED ||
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

void rv_safety_tick(rv_glasses_t *glasses, uint64_t now_us, double left_c, double right_c,
                    double lux) {
    memset(&glasses->frame, 0, sizeof glasses->frame);
    glasses->chime = RV_SILENT;
    const rv_thermal_mode_t thermal = rv_thermal_update(&glasses->thermal, left_c, right_c);
    glasses->hard_shutdown = thermal == RV_THERMAL_OFF;
    glasses->ble_only = thermal >= RV_THERMAL_DIM;
    glasses->state = glasses->hard_shutdown ? RV_CRITICAL_FAULT :
        rv_receiver_state(&glasses->receiver, now_us);
    if (glasses->state == RV_CRITICAL_FAULT) return;

    double nits = rv_als_update(&glasses->als, lux, now_us);
    if (thermal == RV_THERMAL_DIM) nits *= 0.5;
    /* Darkness is immediate even while the ALS day-mode timer is pending. */
    if (!glasses->als.day || lux < 200.0) nits = fmin(nits, 15.0);
    const bool draw = thermal < RV_THERMAL_AUDIO && nits >= 5.0;
    if (draw && glasses->state == RV_VISION_DEGRADED)
        rv_hud_place(&glasses->frame, RV_VISION_LIMITED, 0, 8);

    const roadvision_hazard_packet_t *packet = &glasses->receiver.latest;
    /* Place higher priorities first. Equal-kind ties preserve the pod's TTC order. */
    static const rv_threat_kind_t priority[] = {RV_FCW, RV_LANE, RV_POTHOLE, RV_SIGN};
    for (size_t p = 0; p < sizeof priority / sizeof priority[0]; ++p) {
        if (!rv_threat_allowed(glasses->state, priority[p])) continue;
        for (unsigned i = 0; i < rv_threat_count(packet); ++i) {
            const rv_threat_t *threat = &packet->threats[i];
            if (threat->kind != priority[p]) continue;
            const uint64_t az = rv_get_le(threat->azimuth_cdeg_le, 2);
            const int signed_az = az >= 32768 ? (int)az - 65536 : (int)az;
            if (threat->kind == RV_FCW && glasses->chime == RV_SILENT)
                glasses->chime = signed_az < 0 ? RV_CHIME_LEFT :
                    signed_az > 0 ? RV_CHIME_RIGHT : RV_CHIME_CENTER;
            if (draw) rv_hud_place(&glasses->frame, (rv_glyph_t)threat->kind,
                                   signed_az < 0 ? -8 : 8, 0);
        }
    }
    if (glasses->frame.count) glasses->frame.green_nits = nits;
}
