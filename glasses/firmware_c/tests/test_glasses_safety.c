#include "hud_renderer.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static const char HEX[] = "0123456789abcdef";

static void test_packet(uint8_t wire[RV_PACKET_SIZE]) {
    assert(sizeof(roadvision_hazard_packet_t) == 64);
    assert(rv_crc32((const uint8_t *)"123456789", 9) == UINT32_C(0xcbf43926));
    roadvision_hazard_packet_t packet = {
        .session_le = {4, 3, 2, 1}, .version = RV_PROTOCOL_VERSION,
        .control = RV_CONTROL(RV_VISION_DEGRADED, 4), .weather_flags = 5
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
    assert(rv_bind_session(&glasses.receiver, 0x01020304));
    assert(rv_receive(&glasses.receiver, wire, RV_PACKET_SIZE, 1004000, 0x01020304));
    assert(!rv_receive(&glasses.receiver, wire, RV_PACKET_SIZE, 1005000, 0x01020304));
    rv_safety_tick(&glasses, 1005000, 38, 37, 20);
    assert(glasses.state == RV_VISION_DEGRADED && glasses.frame.count == 2);
    assert(glasses.frame.glyphs[0].kind == RV_VISION_LIMITED);
    assert(glasses.frame.glyphs[1].kind == RV_CHEVRON && glasses.chime == RV_CHIME_LEFT);
    assert(!strcmp(rv_hud_label(glasses.frame.glyphs[0].kind), "VISION LIMITED"));
    rv_hud_stroke_t strokes[4];
    assert(rv_hud_strokes(&glasses.frame.glyphs[1], strokes, 4) == 2);
    assert(strokes[0].x1 < strokes[0].x0 && strokes[0].x0 < -5);
    assert(!rv_hud_place(&glasses.frame, RV_CHEVRON, 3, 3));
    rv_safety_tick(&glasses, 1006000, 41.4, 39, 0);
    assert(!glasses.ble_only && glasses.frame.green_nits == 5);
    rv_safety_tick(&glasses, 1007000, 41.5, 39, 0);
    assert(glasses.ble_only && !glasses.frame.count && glasses.frame.green_nits == 0);
    assert(glasses.chime == RV_CHIME_LEFT);
    rv_safety_tick(&glasses, 1008000, 39, 41.5, 49);
    assert(glasses.ble_only && !glasses.frame.count && glasses.frame.green_nits == 0);
    rv_safety_tick(&glasses, 1009000, 39, 41.5, 50);
    assert(glasses.ble_only && glasses.frame.count == 2 && glasses.frame.green_nits == 5);
    rv_safety_tick(&glasses, 1010000, 41.5, 39, 100);
    assert(glasses.ble_only && glasses.frame.green_nits == 7.5);
    rv_safety_tick(&glasses, 1011000, 41.0, 39, 100);
    assert(glasses.ble_only);
    rv_safety_tick(&glasses, 1012000, 40.9, 39, 100);
    assert(!glasses.ble_only && glasses.frame.green_nits == 15);
    rv_safety_tick(&glasses, 1015000, 42.3, 39, 20);
    assert(glasses.ble_only && !glasses.frame.count && glasses.chime == RV_CHIME_LEFT);
    rv_safety_tick(&glasses, 1020000, 43.0, 39, 20);
    assert(glasses.hard_shutdown && glasses.chime == RV_SILENT && !glasses.frame.count);
    rv_safety_tick(&glasses, 1025000, 35, 34, 20);
    assert(glasses.hard_shutdown);

    glasses = (rv_glasses_t){0};
    assert(rv_bind_session(&glasses.receiver, 0x01020304));
    assert(rv_receive(&glasses.receiver, wire, RV_PACKET_SIZE, 1004000, 0x01020304));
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

static void check_envelope(const rv_vector_glyph_t *glyph) {
    const double x = glyph->x_deg, y = glyph->y_deg;
    assert(x*x + y*y >= 36 && x*x + y*y <= 100);
    rv_hud_stroke_t strokes[4];
    const size_t n = rv_hud_strokes(glyph, strokes, 4);
    assert(n > 0);
    /* The open unit disk is convex. Both endpoints inside it imply that
       every point of the segment is strictly outside the central 5 degrees. */
    for (size_t i = 0; i < n; ++i) {
        const double dx0 = strokes[i].x0 - x, dy0 = strokes[i].y0 - y;
        const double dx1 = strokes[i].x1 - x, dy1 = strokes[i].y1 - y;
        assert(dx0*dx0 + dy0*dy0 < 1 && dx1*dx1 + dy1*dy1 < 1);
    }
}

static void test_priority_and_geometry(void) {
    for (int kind = RV_CHEVRON; kind <= RV_VISION_LIMITED; ++kind) {
        const rv_vector_glyph_t at_limit = {(rv_glyph_t)kind, -6, 0};
        check_envelope(&at_limit);
    }
    rv_hud_frame_t frame = {0};
    assert(rv_hud_place(&frame, RV_CHEVRON, 6, 0));
    assert(!rv_hud_place(&frame, RV_SIGN_GLYPH, 7, 0));
    assert(!rv_hud_place(&frame, RV_LANE_GLYPH, 5.99, 0));
    assert(!rv_hud_place(&frame, RV_POTHOLE_GLYPH, 10.01, 0));

    /* Exercise every pair in both packet orders, plus an independent left slot. */
    for (unsigned high = RV_FCW; high < RV_SIGN; ++high) {
        for (unsigned low = high + 1; low <= RV_SIGN; ++low) {
            for (unsigned order = 0; order < 2; ++order) {
                rv_glasses_t glasses = {0};
                roadvision_hazard_packet_t p = {
                    .session_le = {4, 3, 2, 1}, .version = RV_PROTOCOL_VERSION,
                    .control = RV_CONTROL(RV_NOMINAL_FUSION, 3)
                };
                p.threats[order].kind = (uint8_t)high;
                p.threats[1 - order].kind = (uint8_t)low;
                p.threats[2].kind = RV_SIGN;
                rv_put_le(p.threats[2].azimuth_cdeg_le, 2, (uint16_t)-800);
                uint8_t wire[RV_PACKET_SIZE];
                assert(rv_packet_encode(wire, &p));
                assert(rv_bind_session(&glasses.receiver, 0x01020304));
                assert(rv_receive(&glasses.receiver, wire, sizeof wire, 1, 0x01020304));
                rv_safety_tick(&glasses, 2, 38, 38, 0);
                assert(glasses.frame.count == 2);
                const rv_vector_glyph_t *g = glasses.frame.glyphs;
                assert((unsigned)g[0].kind == high && g[0].x_deg == 8);
                assert(g[1].kind == RV_SIGN_GLYPH && g[1].x_deg == -8);
                check_envelope(&g[0]);
                check_envelope(&g[1]);
            }
        }
    }
}

static void test_session_expiry_and_withdrawal(void) {
    rv_receiver_t r = {0};
    uint8_t wire[RV_PACKET_SIZE], delayed[RV_PACKET_SIZE];
    roadvision_hazard_packet_t p = {
        .session_le = {42}, .version = RV_PROTOCOL_VERSION, .observation_age_ms = 100,
        .control = RV_CONTROL(RV_NOMINAL_FUSION, 1), .threats = {{.kind = RV_FCW}}
    };
    rv_put_le(p.tx_us_le, 8, 200000);
    assert(rv_packet_encode(delayed, &p));
    assert(!rv_receive(&r, delayed, sizeof delayed, 201000, 42));
    assert(rv_bind_session(&r, 42));
    assert(!rv_receive(&r, delayed, sizeof delayed, 201000, 0));
    assert(!rv_receive(&r, delayed, sizeof delayed, 201000, 43));
    assert(rv_receive(&r, delayed, sizeof delayed, 201000, 42));
    assert(rv_receiver_state(&r, 250000) == RV_NOMINAL_FUSION);
    assert(rv_receiver_state(&r, 250001) == RV_CRITICAL_FAULT);
    rv_put_le(p.seq_le, 4, 1);
    rv_put_le(p.tx_us_le, 8, 240000);
    p.observation_age_ms = 140;
    assert(rv_packet_encode(wire, &p));
    assert(!rv_receive(&r, wire, sizeof wire, 250001, 42));
    memset(p.threats, 0, sizeof p.threats);
    p.control = RV_CONTROL(RV_NOMINAL_FUSION, 0);
    p.observation_age_ms = 0;
    rv_put_le(p.tx_us_le, 8, 251000);
    rv_put_le(p.seq_le, 4, 2);
    assert(rv_packet_encode(wire, &p));
    assert(rv_receive(&r, wire, sizeof wire, 252000, 42));
    assert(!rv_receive(&r, delayed, sizeof delayed, 253000, 42));
    assert(rv_threat_count(&r.latest) == 0);
    assert(!rv_bind_session(&r, 42));
    assert(rv_bind_session(&r, 43));
    assert(!rv_receive(&r, wire, sizeof wire, 254000, 43));
    assert(rv_receiver_state(&r, 254000) == RV_CRITICAL_FAULT);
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
    test_session_expiry_and_withdrawal();
    test_hud(wire);
    test_priority_and_geometry();
    puts("PASS: wire, safety tick, BLE-only, post-derating luminance, priority, geometry, ALS");
    return 0;
}
