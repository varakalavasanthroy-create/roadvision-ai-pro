#ifndef RV_HUD_RENDERER_H
#define RV_HUD_RENDERER_H
#include "als_dimmer.h"
#include "sotif_fsm.h"
#include "thermal_guard.h"

typedef enum {
    RV_CHEVRON = 1, RV_LANE_GLYPH, RV_POTHOLE_GLYPH, RV_SIGN_GLYPH, RV_VISION_LIMITED
} rv_glyph_t;
typedef enum { RV_SILENT, RV_CHIME_LEFT, RV_CHIME_RIGHT, RV_CHIME_CENTER } rv_chime_t;
typedef struct { rv_glyph_t kind; double x_deg; double y_deg; } rv_vector_glyph_t;
typedef struct { double x0, y0, x1, y1; } rv_hud_stroke_t;

typedef struct {
    rv_vector_glyph_t glyphs[RV_MAX_THREATS + 1];
    unsigned count;
    double green_nits;
} rv_hud_frame_t;

typedef struct {
    rv_receiver_t receiver;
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
const char *rv_hud_label(rv_glyph_t glyph);
void rv_safety_tick(rv_glasses_t *glasses, uint64_t now_us, double left_c, double right_c,
                    double lux);
#endif
