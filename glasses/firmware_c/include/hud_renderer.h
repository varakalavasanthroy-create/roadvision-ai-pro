#ifndef RV_HUD_RENDERER_H
#define RV_HUD_RENDERER_H
#include "als_dimmer.h"
#include "sotif_fsm.h"
#include "thermal_guard.h"

typedef enum {
    RV_CHEVRON = 1, RV_LANE_GLYPH, RV_POTHOLE_GLYPH, RV_SIGN_GLYPH, RV_VISION_LIMITED,
    RV_BUMP_GLYPH = GLYPH_SPEED_BREAKER, RV_CRACK_GLYPH = GLYPH_SURFACE_CRACK_D20
} rv_glyph_t;
typedef enum { RV_SILENT, RV_CHIME_LEFT, RV_CHIME_RIGHT, RV_CHIME_CENTER } rv_chime_t;
typedef struct { rv_glyph_t kind; double x_deg; double y_deg; } rv_vector_glyph_t;
typedef struct { double x0, y0, x1, y1; } rv_hud_stroke_t;

#define RV_URGENT_FLASH_HZ 4u
#define RV_HUD_EMITTER_NM 525u
#define RV_URGENT_TTC_MS 2000u
bool rv_urgent_flash_on(uint64_t now_us);
typedef struct {
    bool accent[RV_MAX_THREATS + 1];
    rv_vector_glyph_t glyphs[RV_MAX_THREATS + 1];
    unsigned count;
    double green_nits;
    bool surface_soft; /* Low-priority cue. Never encode as a directional FCW. */
} rv_hud_frame_t;

typedef struct {
    rv_tmp_t left, right;
    double ambient_c, lux, speed_kmh;
    bool self_test_ok, speed_valid, ble_link, heavy_rain, standing_water;
    bool vision_bad, radar_bad, critical_fault;
} rv_safety_inputs_t;

/* SIL image of a default-low hardware enable. No radio heartbeat input. */
typedef struct {
    uint64_t safety_us, render_us;
    bool safety_progress, render_progress, enabled;
} rv_gate_t;
#define RV_PROGRESS_LIMIT_US 5000u
#define RV_ENABLE_DELAY_US 1000u
#define RV_LIGHT_DECAY_US 2000u

typedef struct {
    rv_receiver_t receiver;
    rv_gate_t gate;
    rv_safety_inputs_t inputs;
    bool render_pending;
    uint64_t supervised_tx_us;
    rv_thermal_t thermal;
    rv_als_t als;
    rv_hud_frame_t frame;
    rv_chime_t chime;
    rv_state_t state;
    bool ble_only; /* Inhibit Wi-Fi even when BLE is unavailable. Shutdown overrides both. */
    bool hard_shutdown;
} rv_glasses_t;

bool rv_hud_place(rv_hud_frame_t *frame, rv_glyph_t kind, double x_deg, double y_deg);
size_t rv_hud_strokes(const rv_vector_glyph_t *glyph, rv_hud_stroke_t *out, size_t capacity);
size_t rv_frame_strokes(const rv_hud_frame_t *frame, unsigned index,
                        rv_hud_stroke_t *out, size_t capacity);
const char *rv_hud_label(rv_glyph_t glyph);
void rv_supervise(rv_glasses_t *g, uint64_t now, rv_safety_inputs_t inputs);
void rv_render_task(rv_glasses_t *g, uint64_t now);
void rv_gate_poll(rv_glasses_t *g, uint64_t now, bool direct_fault);
#endif
