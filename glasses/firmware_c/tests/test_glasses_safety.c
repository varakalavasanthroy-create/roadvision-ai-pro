#include "hud_renderer.h"
#include "ota.h"
#include "crash_sos.h"
#include <math.h>

#include <assert.h>
#include <stdio.h>
#include <string.h>

static const char HEX[] = "0123456789abcdef";

static rv_safety_inputs_t inputs(uint64_t now, double left, double right, double lux) {
    return (rv_safety_inputs_t){
        .left = {left, now, RV_TMP_OK}, .right = {right, now, RV_TMP_OK},
        .ambient_c = 38, .speed_kmh = 45, .speed_valid = true,
        .self_test_ok = true, .ble_link = true, .lux = lux
    };
}

static void cycle(rv_glasses_t *g, uint64_t now, rv_safety_inputs_t in) {
    rv_supervise(g, now, in);
    rv_render_task(g, now);
}

static void fixture_tick(rv_glasses_t *g, uint64_t now, double left, double right, double lux) {
    cycle(g, now, inputs(now, left, right, lux));
}

static void send_test_packet(rv_glasses_t *g, uint64_t tx, unsigned seq, rv_state_t state,
                             rv_threat_kind_t kind, unsigned ttc, unsigned age) {
    roadvision_hazard_packet_t p = {
        .session_le = {42}, .version = RV_PROTOCOL_VERSION, .control = RV_CONTROL(state, 1)
    };
    p.threats[0].kind = (uint8_t)kind;
    p.threats[0].confidence_pct = 99;
    p.observation_age_ms = (uint8_t)age;
    rv_put_le(p.seq_le, 4, seq);
    rv_put_le(p.tx_us_le, 8, tx);
    rv_put_le(p.threats[0].ttc_ms_le, 2, ttc);
    uint8_t wire[RV_PACKET_SIZE];
    assert(rv_packet_encode(wire, &p));
    if (!g->receiver.session_id) assert(rv_bind_session(&g->receiver, 42));
    assert(rv_receive(&g->receiver, wire, sizeof wire, tx, 42));
}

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
    fixture_tick(&glasses, 1005000, 38, 37, 20);
    assert(glasses.state == RV_VISION_DEGRADED && glasses.frame.count == 2);
    assert(glasses.frame.glyphs[0].kind == RV_VISION_LIMITED);
    assert(glasses.frame.glyphs[1].kind == RV_CHEVRON && glasses.chime == RV_CHIME_LEFT);
    assert(!strcmp(rv_hud_label(glasses.frame.glyphs[0].kind), "VISION LIMITED"));
    rv_hud_stroke_t strokes[4];
    assert(rv_hud_strokes(&glasses.frame.glyphs[1], strokes, 4) == 2);
    assert(strokes[0].x1 < strokes[0].x0 && strokes[0].x0 < -5);
    assert(!rv_hud_place(&glasses.frame, RV_CHEVRON, 3, 3));
    fixture_tick(&glasses, 1006000, 41.4, 39, 0);
    assert(!glasses.ble_only && glasses.frame.green_nits == 5);
    fixture_tick(&glasses, 1007000, 41.5, 39, 0);
    assert(glasses.ble_only && !glasses.frame.count && glasses.frame.green_nits == 0);
    assert(glasses.chime == RV_CHIME_LEFT);
    fixture_tick(&glasses, 1008000, 39, 41.5, 49);
    assert(glasses.ble_only && !glasses.frame.count && glasses.frame.green_nits == 0);
    fixture_tick(&glasses, 1009000, 39, 41.5, 50);
    assert(glasses.ble_only && glasses.frame.count == 2 && glasses.frame.green_nits == 5);
    fixture_tick(&glasses, 1010000, 41.5, 39, 100);
    assert(glasses.ble_only && glasses.frame.green_nits == 7.5);
    fixture_tick(&glasses, 1011000, 41.0, 39, 100);
    assert(glasses.ble_only);
    fixture_tick(&glasses, 1012000, 40.9, 39, 100);
    assert(!glasses.ble_only && glasses.frame.green_nits == 15);
    fixture_tick(&glasses, 1015000, 42.3, 39, 20);
    assert(glasses.ble_only && !glasses.frame.count && glasses.chime == RV_CHIME_LEFT);
    fixture_tick(&glasses, 1020000, 43.0, 39, 20);
    assert(glasses.hard_shutdown && glasses.chime == RV_SILENT && !glasses.frame.count);
    fixture_tick(&glasses, 1025000, 35, 34, 20);
    assert(glasses.hard_shutdown);

    glasses = (rv_glasses_t){0};
    assert(rv_bind_session(&glasses.receiver, 0x01020304));
    assert(rv_receive(&glasses.receiver, wire, RV_PACKET_SIZE, 1004000, 0x01020304));
    fixture_tick(&glasses, 1150000, 38, 38, 1);
    assert(glasses.frame.count > 0);
    fixture_tick(&glasses, 1150000 + RV_SAFETY_TICK_US, 38, 38, 1);
    const rv_hud_frame_t empty = {0};
    assert(glasses.state == RV_CRITICAL_FAULT && glasses.chime == RV_SILENT);
    assert(!memcmp(&glasses.frame, &empty, sizeof empty));
    assert(RV_SAFETY_TICK_US < 15000u);

    rv_als_t als = {0};
    assert(rv_als_update(&als, 10000, 0) <= 15);
    assert(rv_als_update(&als, 10000, 20000000) == 1500);
    assert(rv_als_update(&als, 92, 20001000) <= 15);
    assert(rv_als_update(&als, 0, 40001000) == 5);
    als = (rv_als_t){.day=true};
    const double initial = rv_als_update(&als, 500, 0);
    assert(rv_als_update(&als, 55000, 25000) == initial);
    assert(rv_als_update(&als, 500, 50000) == initial);
    assert(rv_als_update(&als, 55000, 75000) == initial);
    assert(rv_als_update(&als, 55000, 100000) == initial);
    assert(rv_als_update(&als, 55000, 125000) == 1500 && als.high_beam);
    assert(rv_als_update(&als, 45000, 150000) == 1500 && als.high_beam);
    assert(rv_als_update(&als, 0, 175000) == 5);
    assert(rv_als_update(&als, 0, 225000) == 5 && !als.high_beam);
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
                fixture_tick(&glasses, 2, 38, 38, 0);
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

/* SIL / MOCKED VERIFICATION. Poll the independent clock without task callbacks. */
static void test_progress(void) {
    rv_glasses_t g = {0};
    const uint64_t start = 1000000;
    rv_gate_poll(&g, start, false);
    assert(!g.gate.enabled && g.state == RV_CRITICAL_FAULT);
    send_test_packet(&g, start, 1, RV_NOMINAL_FUSION, RV_FCW, 1800, 0);
    cycle(&g, start, (rv_safety_inputs_t){0});
    assert(g.hard_shutdown && !g.gate.enabled);
    for (unsigned mode = 0; mode < 4; ++mode) {
        g = (rv_glasses_t){0};
        send_test_packet(&g, start, 1, RV_NOMINAL_FUSION, RV_FCW, 1800, 0);
        rv_safety_inputs_t in = inputs(start, 38, 38, 50);
        rv_supervise(&g, start, in);
        rv_gate_poll(&g, start, false);
        assert(!g.gate.enabled && g.render_pending);
        rv_render_task(&g, start);
        assert(g.gate.enabled && g.chime != RV_SILENT);
        if (mode == 0) { /* Scheduler stalled. */
            rv_gate_poll(&g, start + RV_PROGRESS_LIMIT_US - 1, false);
            assert(g.gate.enabled);
        } else if (mode == 1) { /* Frozen renderer, live radio and supervisor. */
            send_test_packet(&g, start + 4000, 2, RV_NOMINAL_FUSION, RV_FCW, 1700, 0);
            rv_supervise(&g, start + 4000, in);
            rv_gate_poll(&g, start + 4000, false);
            assert(!g.gate.enabled && g.chime == RV_SILENT);
        } else if (mode == 2) { /* Calling the renderer alone cannot refresh safety. */
            rv_render_task(&g, start + 4000);
            assert(g.gate.render_us == start && g.gate.safety_us == start);
        }
        const uint64_t elapsed = mode == 3 ? 1 : RV_PROGRESS_LIMIT_US;
        rv_gate_poll(&g, start + elapsed, mode == 3);
        assert(!g.gate.enabled && g.frame.count == 0 && g.chime == RV_SILENT);
        assert(elapsed + RV_ENABLE_DELAY_US + RV_LIGHT_DECAY_US < 15000);
        rv_gate_poll(&g, start + elapsed + 1, false);
        assert(!g.gate.enabled);
    }
    for (unsigned age = 0; age <= 150; age += 150) {
        g = (rv_glasses_t){0};
        send_test_packet(&g, start, 1, RV_NOMINAL_FUSION, RV_FCW, 1800, age);
        uint64_t limit = start + RV_WATCHDOG_US - age * 1000u;
        fixture_tick(&g, limit, 38, 38, 50);
        assert(g.gate.enabled);
        rv_gate_poll(&g, limit + 1, false);
        assert(!g.gate.enabled && g.state == RV_CRITICAL_FAULT);
    }
}

static void test_local_overrides(void) {
    for (unsigned dim=0; dim<=1; ++dim) {
        rv_glasses_t hud={0};
        send_test_packet(&hud,1000,1,RV_NOMINAL_FUSION,RV_FCW,1800,0);
        double c=dim ? 41.5 : 38;
        rv_safety_inputs_t glare=inputs(3000,c,c,81000);
        glare.speed_kmh=11;
        cycle(&hud,3000,glare);
        assert(hud.gate.enabled && hud.frame.count && hud.chime!=RV_SILENT);
        fixture_tick(&hud,4000,43,43,81000);
        assert(!hud.gate.enabled && hud.chime==RV_SILENT);
    }
    const struct { rv_threat_kind_t kind; double speed; unsigned ttc; bool rain, draw; } cases[] = {
        {RV_LANE,44.99,0,false,false}, {RV_LANE,45,0,false,true},
        {RV_FCW,19.99,2001,false,false}, {RV_FCW,20,2001,false,true},
        {RV_FCW,19.99,2000,false,true}, {RV_POTHOLE,45,0,false,true},
        {RV_POTHOLE,45.01,0,false,false}, {RV_POTHOLE,40,0,true,false}
    };
    for (unsigned i = 0; i < sizeof cases / sizeof cases[0]; ++i) {
        rv_glasses_t g = {0};
        rv_safety_inputs_t in = inputs(1000, 38, 38, 50);
        in.speed_kmh = cases[i].speed;
        in.heavy_rain = cases[i].rain;
        send_test_packet(&g, 1000, 1, RV_NOMINAL_FUSION, cases[i].kind, cases[i].ttc, 0);
        cycle(&g, 1000, in);
        assert(g.gate.enabled == cases[i].draw);
        if (!cases[i].draw) assert(g.chime == RV_SILENT);
        assert(g.frame.surface_soft == (cases[i].kind == RV_POTHOLE && cases[i].draw));
        if (g.frame.surface_soft) assert(g.chime == RV_SILENT);
    }
    rv_glasses_t g = {0};
    send_test_packet(&g, 1000, 1, RV_NOMINAL_FUSION, RV_FCW, 1000, 0);
    rv_safety_inputs_t in = inputs(1000, 38, 38, 50);
    in.radar_bad = true;
    cycle(&g, 1000, in);
    assert(g.state == RV_RADAR_BLOCKED && !g.gate.enabled && g.chime == RV_SILENT);
    in.vision_bad = true;
    cycle(&g, 1001, in);
    assert(g.state == RV_CRITICAL_FAULT && !g.gate.enabled);
    in.radar_bad = false;
    cycle(&g, 1002, in);
    assert(g.state == RV_VISION_DEGRADED && g.gate.enabled);
    in.critical_fault = true;
    rv_supervise(&g, 1003, in);
    assert(g.state == RV_CRITICAL_FAULT && !g.gate.enabled);
    in = inputs(1004, 41.5, 39, 100);
    in.ble_link = false;
    cycle(&g, 1004, in);
    assert(g.ble_only && !g.gate.enabled && g.chime == RV_SILENT);
    in = inputs(1005, 38, 38, NAN);
    cycle(&g, 1005, in);
    assert(g.state == RV_CRITICAL_FAULT && !g.gate.enabled);
}

static void test_thermal_inputs(void) {
    const uint64_t now = 1000000;
    for (unsigned i = 0; i < 7; ++i) {
        rv_glasses_t g = {0};
        send_test_packet(&g, now, 1, RV_NOMINAL_FUSION, RV_FCW, 1800, 0);
        rv_safety_inputs_t in = inputs(now, 38, 38, 100);
        if (i == 0) in.left.status = RV_TMP_OPEN;
        if (i == 1) in.right.status = RV_TMP_SHORT;
        if (i == 2) in.left.at_us -= RV_TMP_MAX_AGE_US + 1;
        if (i == 3) in.right.at_us++;
        if (i == 4) in.left.c = 29.99;
        if (i == 5) in.right.c = NAN;
        if (i == 6) in.left.status = RV_TMP_UNKNOWN;
        cycle(&g, now, in);
        assert(g.hard_shutdown && !g.gate.enabled && g.thermal.power_limit_w == 0);
    }
    rv_glasses_t g = {0};
    send_test_packet(&g, now, 1, RV_NOMINAL_FUSION, RV_FCW, 1800, 0);
    fixture_tick(&g, now, 38, 38, 100);
    assert(g.thermal.power_limit_w <= 0.5625001 && g.gate.enabled);
    fixture_tick(&g, now + 1, 40.5, 38, 100);
    assert(g.thermal.power_limit_w == 0.50 && !g.ble_only);
    fixture_tick(&g, now + 2, 41.5, 38, 0);
    assert(g.ble_only && !g.gate.enabled && g.frame.green_nits == 0);
    fixture_tick(&g, now + 3, 42.3, 38, 100);
    assert(!g.gate.enabled && g.chime != RV_SILENT && g.thermal.power_limit_w < 0.20);
    fixture_tick(&g, now + 4, 43, 38, 100);
    assert(g.hard_shutdown && !g.gate.enabled && g.chime == RV_SILENT);
    for (unsigned soak = 60; soak <= 75; soak += 15) {
        rv_thermal_t guard = {0};
        rv_tmp_t hot = {soak, now, RV_TMP_OK}, cool = {38.8, now, RV_TMP_OK};
        rv_thermal_sample(&guard, now, hot, hot, soak);
        assert(guard.soaked && guard.mode == RV_THERMAL_OFF);
        assert(!rv_thermal_reset(&guard, now, hot, cool, 38, true, true));
        assert(!rv_thermal_reset(&guard, now, cool, cool, 38.1, true, true));
        assert(!rv_thermal_reset(&guard, now, cool, cool, 38, true, false));
        assert(!rv_thermal_reset(&guard, now, cool, cool, 38, false, true));
        assert(rv_thermal_reset(&guard, now, cool, cool, 38, true, true));
    }
}

/* Mock the secure-boot service with an exact allowlist of signed test artifacts. */
static rv_package_t package(uint8_t hardware, uint8_t version) {
    rv_package_t p = {.bytes = {hardware, 2, version, 0, 0, 0, 0xAA},
                      .length = 7, .signature_length = 64};
    p.signature[0] = version;
    p.signature[1] = hardware;
    return p;
}

static bool mock_verify(const uint8_t *bytes, size_t length, const uint8_t *sig, size_t n) {
    for (unsigned hw = 1; hw <= 2; ++hw) {
        for (unsigned ver = 1; ver <= 2; ++ver) {
            rv_package_t p = package((uint8_t)hw, (uint8_t)ver);
            if (length == p.length && n == p.signature_length &&
                memcmp(bytes, p.bytes, length) == 0 && memcmp(sig, p.signature, n) == 0)
                return true;
        }
    }
    return false;
}

static void test_ota(void) {
    for (uint8_t hw = 1; hw <= 2; ++hw) {
        rv_ota_t ota = {.hardware = hw, .peer_abi = 2, .floor = 1};
        ota.slot[0] = package(hw, 1);
        rv_package_t next = package(hw, 2);
        assert(!rv_ota_stage(&ota, &next));
        ota.verify = mock_verify;
        assert(rv_ota_recover(&ota));
        for (unsigned i = 0; i < 6; ++i) {
            rv_package_t bad = next;
            if (i == 0) bad.signature_length = 0;
            if (i == 1) bad.signature[6] ^= 1;
            if (i == 2) bad.bytes[6] ^= 1;
            if (i == 3) bad = package((uint8_t)(3 - hw), 2);
            if (i == 4) bad.bytes[1]++;
            if (i == 5) bad.length = sizeof bad.bytes + 1;
            assert(!rv_ota_stage(&ota, &bad));
        }
        assert(rv_ota_stage(&ota, &next));
        ota.slot[1].length = 4; /* interrupted inactive write */
        assert(rv_ota_recover(&ota) && ota.active == 0 && ota.floor == 1);
        assert(!rv_ota_finish(&ota, true));
        assert(rv_ota_stage(&ota, &next));
        assert(!rv_ota_finish(&ota, false) && ota.active == 0);
        assert(rv_ota_stage(&ota, &next));
        ota.slot[1].bytes[6] ^= 1;
        assert(!rv_ota_finish(&ota, true) && ota.active == 0);
        assert(rv_ota_stage(&ota, &next) && rv_ota_finish(&ota, true));
        assert(ota.floor == 2 && ota.active == 1);
        assert(!rv_ota_stage(&ota, &ota.slot[0]));
        assert(!rv_ota_stage(&ota, &next));
        ota.slot[1].signature[0] ^= 1;
        assert(!rv_ota_recover(&ota));
    }
}

static void test_local_sos(void) {
    const rv_crash_inputs_t impact = {.chassis_impact = true, .brow_impact = true,
        .speed_collapse = true, .synchronized = true};
    rv_sos_t sos = {0};
    for (unsigned i = 0; i < 8; ++i) {
        rv_crash_inputs_t e = impact;
        if (i == 0) e.pothole = true;
        if (i == 1) e.braking_only = true;
        if (i == 2) e.clipped = true;
        if (i == 3) e.glasses_dropped = true;
        if (i == 4) e.chassis_impact = false;
        if (i == 5) e.brow_impact = false;
        if (i == 6) e.speed_collapse = false;
        if (i == 7) e.synchronized = false;
        assert(rv_sos_update(&sos, e, 0, false) == RV_IDLE);
    }
    assert(rv_sos_update(&sos, impact, 0, false) == RV_COUNTDOWN);
    assert(rv_sos_update(&sos, impact, RV_CANCEL_WINDOW_US - 1, true) == RV_IDLE);
    const uint64_t t = RV_CANCEL_WINDOW_US;
    assert(rv_sos_update(&sos, impact, t, false) == RV_COUNTDOWN);
    assert(rv_sos_update(&sos, impact, 2*t - 1, false) == RV_COUNTDOWN);
    assert(rv_sos_update(&sos, impact, 2*t, false) == RV_LOCAL_EVENT);
}

static void test_urgent_cadence(void) {
    assert(RV_HUD_EMITTER_NM == 525 && RV_URGENT_FLASH_HZ == 4);
    assert(rv_urgent_flash_on(124999) && !rv_urgent_flash_on(125000));
    assert(!rv_urgent_flash_on(249999) && rv_urgent_flash_on(250000));
    rv_glasses_t g = {0};
    unsigned rising = 0;
    bool last = false;
    for (unsigned i=0; i<1000; ++i) {
        const uint64_t now = 1000000u + i*1000u;
        send_test_packet(&g, now, i+1, RV_NOMINAL_FUSION, RV_FCW, 2000, 0);
        fixture_tick(&g, now, 38, 38, 60);
        rv_hud_stroke_t strokes[4];
        size_t n = rv_frame_strokes(&g.frame, 0, strokes, 4);
        assert(n==2 || n==4);
        assert(g.frame.green_nits>=5 && g.frame.green_nits<=15);
        for (unsigned j=0; j<n; ++j) {
            assert(strokes[j].x0>6 && strokes[j].x1>6);
            assert(hypot(strokes[j].x0,strokes[j].y0)<10);
            assert(hypot(strokes[j].x1,strokes[j].y1)<10);
        }
        if (n==4 && !last) ++rising;
        last = n==4;
    }
    assert(rising==4);
    send_test_packet(&g, 2000000, 1001, RV_NOMINAL_FUSION, RV_FCW, 2001, 0);
    fixture_tick(&g, 2000000, 38, 38, 60);
    assert(!g.frame.accent[0]);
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
    assert(rv_radar_telemetry(20, 18.01) == 0);
    assert(rv_radar_telemetry(20, 18) == RADAR_WET_DEGRADED);
    assert(rv_radar_telemetry(20, -2.779) == RADAR_WET_DEGRADED);
    test_urgent_cadence();
    test_progress();
    test_local_overrides();
    test_thermal_inputs();
    for (unsigned side = 0; side < 2; ++side) {
        rv_thermal_t guard = {0};
        rv_tmp_t a = {37, 0, RV_TMP_OK}, b = a;
        rv_thermal_sample(&guard, 0, a, b, 30);
        a.at_us = b.at_us = UINT64_C(5000000);
        rv_thermal_sample(&guard, a.at_us, a, b, 30);
        assert(guard.mode == RV_THERMAL_DIM);
        a.at_us = b.at_us = UINT64_C(10000000);
        if (side) a.c += 0.0625; else b.c += 0.0625;
        rv_thermal_sample(&guard, a.at_us, a, b, 30);
        assert(guard.mode == RV_THERMAL_OFF && guard.power_limit_w == 0);
    }
    test_ota();
    test_local_sos();
    test_session_expiry_and_withdrawal();
    test_hud(wire);
    test_priority_and_geometry();
    puts("SIL / MOCKED VERIFICATION PASS - wire, FSM, watchdog, thermal, HUD, OTA, local SOS");
    return 0;
}
