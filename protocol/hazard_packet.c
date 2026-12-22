#include "hazard_packet.h"
#include <string.h>

uint64_t rv_get_le(const uint8_t *bytes, size_t size) {
    uint64_t result = 0;
    for (size_t i = 0; i < size && i < sizeof result; ++i)
        result |= (uint64_t)bytes[i] << (8u * i);
    return result;
}

void rv_put_le(uint8_t *bytes, size_t size, uint64_t value) {
    for (size_t i = 0; i < size; ++i) {
        bytes[i] = (uint8_t)value;
        value >>= 8;
    }
}

uint32_t rv_crc32(const uint8_t *bytes, size_t size) {
    uint32_t crc = UINT32_MAX;
    for (size_t i = 0; i < size; ++i) {
        crc ^= bytes[i];
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ ((crc & 1u) ? UINT32_C(0xedb88320) : 0u);
    }
    return crc ^ UINT32_MAX;
}

static bool payload_valid(const roadvision_hazard_packet_t *packet) {
    if (!rv_get_le(packet->session_le, 4) || packet->version != RV_PROTOCOL_VERSION ||
        (packet->weather_flags & ~RV_WEATHER_MASK) || rv_threat_count(packet) > RV_MAX_THREATS ||
        packet->observation_age_ms > RV_MAX_AGE_MS ||
        rv_get_le(packet->tx_us_le, 8) < packet->observation_age_ms * 1000u) return false;
    const rv_threat_t empty = {0};
    for (unsigned i = 0; i < RV_MAX_THREATS; ++i) {
        const rv_threat_t *t = &packet->threats[i];
        if (i >= rv_threat_count(packet)) {
            if (memcmp(t, &empty, sizeof empty)) return false;
        } else {
            const uint64_t az = rv_get_le(t->azimuth_cdeg_le, 2);
            if (t->kind < RV_FCW || t->kind > RV_SIGN || t->confidence_pct > 100 ||
                (az > 18000 && az < 65536 - 18000)) return false;
        }
    }
    return true;
}

bool rv_packet_decode(roadvision_hazard_packet_t *out, const uint8_t *wire, size_t size) {
    if (!out || !wire || size != RV_PACKET_SIZE) return false;
    roadvision_hazard_packet_t packet;
    memcpy(&packet, wire, sizeof packet);
    if (rv_get_le(packet.crc32_le, 4) != rv_crc32(wire, 60) || !payload_valid(&packet))
        return false;
    *out = packet;
    return true;
}

bool rv_packet_encode(uint8_t wire[RV_PACKET_SIZE], const roadvision_hazard_packet_t *packet) {
    if (!wire || !packet || !payload_valid(packet)) return false;
    roadvision_hazard_packet_t result = *packet;
    rv_put_le(result.crc32_le, 4, rv_crc32((const uint8_t *)&result, 60));
    memcpy(wire, &result, sizeof result);
    return true;
}
