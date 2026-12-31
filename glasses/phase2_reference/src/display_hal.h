#ifndef ROADVISION_DISPLAY_HAL_H
#define ROADVISION_DISPLAY_HAL_H
#include "hud_renderer.h"

/* One-bit, row-major MSB-first electrical test pattern for a logic analyzer.
 * No vendor controller commands. No screen or optics may be attached. */
#define RV_TILE_BYTES 128u
typedef struct {
    rv_thermal_t hotspot;
    uint64_t last_tick, last_contact, unchanged_since;
    double last_c;
    bool active, ticked, pulse;
} rv_fixture_t;
typedef struct {
    int (*enable)(bool on);
    int (*progress)(bool level);
    int (*write_tile)(const uint8_t data[RV_TILE_BYTES]);
    uint64_t (*now)(void);
    bool (*safe)(void);
} rv_fixture_io_t;

void rv_fixture_tick(rv_fixture_t *d, const rv_fixture_io_t *io, rv_tmp_t contact,
                     int64_t rail_uw, bool load_test_held);
#define RV_URGENT_BIT 4u
#define RV_CAL_DEGRADED 8u
#define RV_POD_DETACHED 16u
unsigned rv_maintenance_mask(const rv_receiver_t *rx, uint64_t at, uint64_t stamp, unsigned code);
#define RV_AUDIO_RESERVE_UW 16000 /* 15 mW driver plus 1 mW guard band */
typedef struct { unsigned previous; uint64_t onset; } rv_cadence_t;
unsigned rv_alert_mask(const rv_receiver_t *rx, uint64_t at);
unsigned rv_chime_hz(rv_cadence_t *clock, unsigned mask, uint64_t now, bool mute_caution);
unsigned rv_display_mask(const rv_receiver_t *rx, uint64_t at);
bool rv_tmp_code(uint16_t code, double *c);
void rv_columns(uint8_t tile[RV_TILE_BYTES], unsigned mask, bool dim);
#endif
