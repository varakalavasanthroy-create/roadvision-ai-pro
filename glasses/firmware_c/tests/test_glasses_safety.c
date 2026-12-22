#include "hud_renderer.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static const char HEX[] = "0123456789abcdef";

static void test_packet(uint8_t wire[RV_PACKET_SIZE]) {
    assert(sizeof(roadvision_hazard_packet_t) == 64);
    assert(rv_crc32((const uint8_t *)"123456789", 9) == UINT32_C(0xcbf43926));
    roadvision_hazard_packet_t packet = {
        .magic = {'R', 'V', 'A', 'I'}, .version = 1, .fsm_state = RV_VISION_DEGRADED,
        .weather_flags = 5, .threat_count = 4
    }, decoded;
    rv_put_le(packet.seq_le, 4, UINT32_MAX);
    rv_put_le(packet.tx_us_le, 8, UINT64_C(1000000));
    for (unsigned i = 0; i < 4; ++i) {
        packet.threats[i].kind = (uint8_t)(i + 1);
        packet.threats[i].confidence_pct = 98;
        rv_put_le(packet.threats[i].azimuth_cdeg_le, 2, (uint16_t)-800);
        rv_put_le(packet.threats[i].distance_dm_le, 2, 800);
        rv_put_le(packet.threats[i].closing_cms_le, 2, 2222);
        rv_put_le(packet.threats[i].ttc_ms_le, 2, 3600);
    }
    assert(rv_packet_encode(wire, &packet));
    assert(rv_packet_decode(&decoded, wire, RV_PACKET_SIZE));
    for (unsigned i = 0; i < RV_PACKET_SIZE; ++i) {
        wire[i] ^= 1u;
        assert(!rv_packet_decode(&decoded, wire, RV_PACKET_SIZE));
        wire[i] ^= 1u;
    }
    assert(!rv_packet_decode(&decoded, wire, RV_PACKET_SIZE - 1));
}

static void test_hud(const uint8_t wire[RV_PACKET_SIZE]) {
    rv_glasses_t glasses = {0};
    assert(rv_state(true, true, false) == RV_CRITICAL_FAULT);
    assert(rv_state(false, true, false) == RV_RADAR_BLOCKED);
    assert(rv_receive(&glasses.receiver, wire, RV_PACKET_SIZE, 1004000));
    assert(!rv_receive(&glasses.receiver, wire, RV_PACKET_SIZE, 1005000));
    rv_safety_tick(&glasses, 1005000, 38, 37, 20);
    assert(glasses.state == RV_VISION_DEGRADED && glasses.frame.count == 2);
    assert(glasses.frame.glyphs[0].kind == RV_VISION_LIMITED);
    assert(glasses.frame.glyphs[1].kind == RV_CHEVRON && glasses.chime == RV_CHIME_LEFT);
    assert(!strcmp(rv_hud_label(glasses.frame.glyphs[0].kind), "VISION LIMITED"));
    rv_hud_stroke_t strokes[4];
    assert(rv_hud_strokes(&glasses.frame.glyphs[1], strokes, 4) == 2);
    assert(strokes[0].x1 < strokes[0].x0 && strokes[0].x0 < -5);
    assert(!rv_hud_place(&glasses.frame, RV_CHEVRON, 3, 3));
    const double normal_nits = glasses.frame.green_nits;
    rv_safety_tick(&glasses, 1010000, 41.5, 39, 20);
    assert(glasses.prefer_ble && glasses.frame.green_nits == normal_nits / 2);
    rv_safety_tick(&glasses, 1015000, 42.3, 39, 20);
    assert(!glasses.frame.count && glasses.chime == RV_CHIME_LEFT);
    rv_safety_tick(&glasses, 1020000, 43.0, 39, 20);
    assert(glasses.hard_shutdown && glasses.chime == RV_SILENT && !glasses.frame.count);
    rv_safety_tick(&glasses, 1025000, 35, 34, 20);
    assert(glasses.hard_shutdown);

    glasses = (rv_glasses_t){0};
    assert(rv_receive(&glasses.receiver, wire, RV_PACKET_SIZE, 1004000));
    rv_safety_tick(&glasses, 1150000, 38, 38, 1);
    assert(glasses.frame.count > 0);
    rv_safety_tick(&glasses, 1150000 + RV_SAFETY_TICK_US, 38, 38, 1);
    const rv_hud_frame_t empty = {0};
    assert(glasses.state == RV_CRITICAL_FAULT && glasses.chime == RV_SILENT);
    assert(!memcmp(&glasses.frame, &empty, sizeof empty));
    assert(RV_SAFETY_TICK_US < 15000u);

    rv_als_t als = {0};
    assert(rv_als_update(&als, 10000, 0) <= 15);
    assert(rv_als_update(&als, 10000, 20000000) == 1500);
    assert(rv_als_update(&als, 92, 20001000) <= 15);
    assert(rv_als_update(&als, 0, 40001000) == 5);
}

int main(int argc, char **argv) {
    uint8_t wire[RV_PACKET_SIZE];
    test_packet(wire);
    if (argc == 2 && !strcmp(argv[1], "--emit")) {
        for (unsigned i = 0; i < RV_PACKET_SIZE; ++i)
            printf("%02x", (unsigned)wire[i]);
        puts("");
        return 0;
    }
    if (argc == 2) {
        if (strlen(argv[1]) != RV_PACKET_SIZE * 2) return 2;
        for (unsigned i = 0; i < RV_PACKET_SIZE; ++i) {
            const char *high = strchr(HEX, argv[1][i * 2]);
            const char *low = strchr(HEX, argv[1][i * 2 + 1]);
            if (!high || !low) return 2;
            wire[i] = (uint8_t)((high - HEX) * 16 + (low - HEX));
        }
        roadvision_hazard_packet_t decoded;
        if (!rv_packet_decode(&decoded, wire, sizeof wire)) return 2;
        assert(rv_packet_encode(wire, &decoded));
        for (unsigned i = 0; i < RV_PACKET_SIZE; ++i)
            printf("%02x", (unsigned)wire[i]);
        puts("");
        return 0;
    }
    test_hud(wire);
    puts("PASS: 64-byte layout, CRC corruption, degraded glyph policy, 5 ms blanking, thermal, ALS");
    return 0;
}
