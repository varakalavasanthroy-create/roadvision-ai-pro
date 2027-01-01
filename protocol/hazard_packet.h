#ifndef ROADVISION_HAZARD_PACKET_H
#define ROADVISION_HAZARD_PACKET_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define RV_PACKET_SIZE 64u
#define RV_MAX_THREATS 4u
#define RV_PROTOCOL_VERSION 2u
#define RV_MAX_AGE_MS 150u
#define RV_WEATHER_MASK 0x0fu

typedef enum {
    RV_FCW = 1, RV_LANE = 2, RV_POTHOLE = 3, RV_SIGN = 4,
    GLYPH_POTHOLE_D40 = RV_POTHOLE, GLYPH_SPEED_BREAKER = 6, GLYPH_SURFACE_CRACK_D20 = 7
} rv_threat_kind_t;

static inline bool rv_surface_kind(unsigned kind) {
    return kind == GLYPH_POTHOLE_D40 || kind == GLYPH_SPEED_BREAKER ||
           kind == GLYPH_SURFACE_CRACK_D20;
}

static inline bool rv_valid_kind(unsigned kind) {
    return kind == RV_FCW || kind == RV_LANE || kind == RV_SIGN || rv_surface_kind(kind);
}

#pragma pack(push, 1)
typedef struct {
    uint8_t kind;
    uint8_t confidence_pct;
    uint8_t azimuth_cdeg_le[2];
    uint8_t distance_dm_le[2];
    uint8_t closing_cms_le[2];
    uint8_t ttc_ms_le[2];
} rv_threat_t;

typedef struct {
    uint8_t session_le[4];
    uint8_t version;
    uint8_t control; /* count in bits 2..4, FSM in bits 0..1, high bits zero */
    uint8_t weather_flags;
    uint8_t observation_age_ms; /* ceil((tx - oldest observation) / 1000 us) */
    uint8_t seq_le[4];
    uint8_t tx_us_le[8];
    rv_threat_t threats[RV_MAX_THREATS];
    uint8_t crc32_le[4];
} roadvision_hazard_packet_t;
#pragma pack(pop)

static inline unsigned rv_threat_count(const roadvision_hazard_packet_t *p) {
    return p->control >> 2;
}

static inline unsigned rv_packet_state(const roadvision_hazard_packet_t *p) {
    return p->control & 3u;
}

#define RV_CONTROL(state, count) ((uint8_t)(((count) << 2) | (state)))
_Static_assert(offsetof(roadvision_hazard_packet_t, threats) == 20, "threat offset");

_Static_assert(sizeof(roadvision_hazard_packet_t) == RV_PACKET_SIZE, "packet size");
_Static_assert(offsetof(roadvision_hazard_packet_t, crc32_le) == 60, "CRC position");

uint64_t rv_get_le(const uint8_t *bytes, size_t size);
void rv_put_le(uint8_t *bytes, size_t size, uint64_t value);
uint32_t rv_crc32(const uint8_t *bytes, size_t size);
bool rv_packet_decode(roadvision_hazard_packet_t *out, const uint8_t *wire, size_t size);
bool rv_packet_encode(uint8_t wire[RV_PACKET_SIZE], const roadvision_hazard_packet_t *packet);

#endif
