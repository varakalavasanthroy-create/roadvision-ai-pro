/* Host-only ICD-07 replay. One process per trace, no GPIO or radio hardware. */
#include "hud_renderer.h"
#include "ota.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

static bool fixture_verify(const uint8_t *data, size_t len, const uint8_t *sig, size_t n) {
    return len == 7 && n == 64 && (data[0] == 1 || data[0] == 2) && data[1] == 2 &&
           data[2] == sig[0] && data[6] == 42;
}

static bool recover(unsigned event, uint8_t hardware) {
    rv_ota_t ota = {.hardware=hardware, .peer_abi=2, .floor=1, .verify=fixture_verify};
    rv_package_t p = {.bytes={hardware,2,1,0,0,0,42}, .length=7, .signature={1}, .signature_length=64};
    ota.slot[0] = p;
    p.bytes[2] = p.signature[0] = 2;
    if (event == 2) p.bytes[1] = 3;
    if (!rv_ota_stage(&ota, &p)) return false;
    ota.slot[1].length = 3; /* interrupted inactive flash */
    return rv_ota_recover(&ota) && ota.active == 0 && ota.floor == 1 && !ota.pending;
}

#ifdef __ZEPHYR__
int rv_native_replay(int argc, char **argv);
int rv_native_replay(int argc, char **argv) {
#else
int main(int argc, char **argv) {
#endif
#ifdef __ZEPHYR__
    const bool hud = argc == 2 && strcmp(argv[1], "--hud") == 0;
#else
    const bool handshake = argc == 2 && strcmp(argv[1], "--hud-ready") == 0;
    const bool hud = handshake || (argc == 2 && strcmp(argv[1], "--hud") == 0);
#endif
    /* --snr adds dry and observed dB after each legacy frame. */
    const bool snr = argc == 2 && strcmp(argv[1], "--snr") == 0;
    rv_glasses_t g = {0};
    if (!rv_bind_session(&g.receiver, 42)) return 2;
#ifndef __ZEPHYR__
    /* Match the native_sim startup boundary. No dummy packet is consumed. */
    if (handshake) {
        puts("RV-LINK HOST");
        fflush(stdout);
    }
#endif
    char line[768], hex[129];
    uint64_t last_step = 0;
    while (fgets(line, sizeof line, stdin)) {
        uint64_t now;
        unsigned auth, actions, flags, left, right, ota;
        double speed, l, r, lux;
        int consumed = 0;
        if (sscanf(line, "%" SCNu64 " %u %u %u %u %u %u %lf %lf %lf %lf %128s%n",
                   &now, &auth, &actions, &flags, &left, &right, &ota, &speed, &l, &r,
                   &lux, hex, &consumed) != 12 || strlen(hex) != 128) return 3;
        unsigned telemetry = 0;
        if (snr) {
            double dry, observed;
            char extra;
            telemetry = sscanf(line + consumed, "%lf %lf %c", &dry, &observed, &extra) == 2
                ? rv_radar_telemetry(dry, observed) : RADAR_REFERENCE_INVALID;
        }
        uint8_t wire[RV_PACKET_SIZE];
        for (size_t i = 0; i < sizeof wire; i++)
            if (sscanf(hex + 2*i, "%2hhx", &wire[i]) != 1) return 4;
        /* Keep the 1 kHz supervisory task separate from the 40 Hz radar input.
           Between captures, reuse the old sample timestamps and let them age. */
        if (hud && last_step && now > last_step && now - last_step < 1000000) {
            for (uint64_t t = last_step + 1000; t < now; t += 1000) {
                rv_supervise(&g, t, g.inputs);
                rv_render_task(&g, t);
                rv_gate_poll(&g, t, false);
            }
        }
        last_step = now;
        bool received = auth && rv_receive(&g.receiver, wire, sizeof wire, now, auth);
        bool compatible = ota == 0 || (recover(ota, 1) && recover(ota, 2));
        rv_safety_inputs_t in = {
            .left={l, now, (rv_tmp_status_t)left}, .right={r, now, (rv_tmp_status_t)right},
            .ambient_c=38, .speed_kmh=speed, .lux=lux, .self_test_ok=compatible,
            .speed_valid=true, .vision_bad=(flags & 1), .radar_bad=(flags & 2) || telemetry != 0,
            .critical_fault=(flags & 4), .ble_link=(flags & 8), .heavy_rain=(flags & 16)
        };
        if (actions & 1) rv_supervise(&g, now, in);
        if (actions & 2) rv_render_task(&g, now);
        rv_gate_poll(&g, now, (flags & 32) != 0);
        /* The desktop probe polls the independent gate during a scheduler freeze. */
        unsigned cutoff_us = 0;
        if (hud && (flags & 64) && g.gate.enabled) {
            for (unsigned dt = 100; dt <= 15000; dt += 100) {
                rv_gate_poll(&g, now + dt, false);
                if (!g.gate.enabled) {
                    cutoff_us = dt + RV_ENABLE_DELAY_US + RV_LIGHT_DECAY_US;
                    break;
                }
            }
            if (!cutoff_us || cutoff_us >= 15000) return 6;
            last_step = now + cutoff_us;
        }
        unsigned mask = g.chime != RV_SILENT ? 1u : 0u;
        if (g.gate.enabled) {
            for (unsigned i = 0; i < g.frame.count; ++i) {
                unsigned k = g.frame.glyphs[i].kind;
                if (k >= 1 && k <= 4) mask |= 1u << (k - 1);
            }
        }
        unsigned mode = g.hard_shutdown ? 2u : g.ble_only ? 1u : 0u;
        printf("%u %u %u %.10g %u %u %u %u %u", (unsigned)g.state, mask, (unsigned)g.chime,
               g.gate.enabled ? g.frame.green_nits : 0, mode, (unsigned)g.gate.enabled,
               (unsigned)received, (unsigned)compatible, RV_ENABLE_DELAY_US + RV_LIGHT_DECAY_US);
        if (hud) {
            printf(" %u", cutoff_us);
            for (unsigned i = 0; g.gate.enabled && i < g.frame.count; ++i) {
                rv_hud_stroke_t s[4];
                size_t n = rv_frame_strokes(&g.frame, i, s, 4);
                if (!n) return 7;
                for (size_t j = 0; j < n; ++j)
                    printf(" %.4f %.4f %.4f %.4f", s[j].x0, s[j].y0, s[j].x1, s[j].y1);
            }
        }
        if (snr) printf(" %s", telemetry == RADAR_WET_DEGRADED ? "RADAR_WET_DEGRADED" :
                       telemetry ? "RADAR_REFERENCE_INVALID" : "0");
        putchar('\n');
        fflush(stdout);
    }
    return ferror(stdin) ? 5 : 0;
}
