/* Identical supervisor exercise for Zephyr and the explicitly separate CTest host. */
#include "hud_renderer.h"
#include "field_guard.h"
#include <math.h>
#ifdef __ZEPHYR__
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <nsi_main.h>
#define REPORT printk
#else
#include <stdio.h>
#define REPORT printf
#endif

_Static_assert(RV_PACKET_SIZE == 64 && RV_PROTOCOL_VERSION == 2, "ICD-07 v2");
_Static_assert(RV_PROGRESS_LIMIT_US + RV_ENABLE_DELAY_US + RV_LIGHT_DECAY_US <= 8000,
               "D2 model exceeds budget");

static bool exercise_handover(void) {
    rv_central_t central = {0};
    rv_glasses_t g = {0};
    if (!rv_bind_session(&g.receiver, 42)) return false;
    const unsigned surface[] = {GLYPH_POTHOLE_D40, GLYPH_SPEED_BREAKER, GLYPH_SURFACE_CRACK_D20};
    for (unsigned i=0; i<9; ++i) {
        const bool urgent = i >= 3;
        const bool outage = i == 4 || i == 5;
        const rv_route_t route = rv_central_route(&central, 5745, !outage, true, false);
        if (route != ((i >= 4 && i < 8) ? RV_USE_BLE : RV_USE_WIFI)) return false;
        const uint64_t at = (i+1)*40000u;
        const uint64_t now = at + (route == RV_USE_BLE ? 9000u : 4000u);
        roadvision_hazard_packet_t p = {
            .session_le={42}, .version=RV_PROTOCOL_VERSION, .control=RV_CONTROL(0,urgent ? 2 : 1)
        };
        rv_put_le(p.seq_le,4,i+1);
        rv_put_le(p.tx_us_le,8,at);
        p.threats[0].kind = (uint8_t)surface[i%3];
        p.threats[0].confidence_pct = 92;
        if (urgent) {
            p.threats[1].kind = RV_FCW;
            p.threats[1].confidence_pct = 99;
            rv_put_le(p.threats[1].azimuth_cdeg_le,2,65535);
            rv_put_le(p.threats[1].ttc_ms_le,2,1200);
        }
        uint8_t wire[64];
        if (!rv_packet_encode(wire,&p) || !rv_receive(&g.receiver,wire,sizeof wire,now,42))
            return false;
        rv_safety_inputs_t in = {
            .left={38,now,RV_TMP_OK}, .right={38,now,RV_TMP_OK}, .ambient_c=38,
            .speed_kmh=35, .speed_valid=true, .self_test_ok=true,
            .ble_link=route==RV_USE_BLE, .lux=60
        };
        rv_supervise(&g,now,in);
        rv_render_task(&g,now);
        if (!g.gate.enabled || g.frame.count != 1 || g.frame.surface_soft == urgent ||
            g.chime != (urgent ? RV_CHIME_LEFT : RV_SILENT) ||
            (unsigned)g.frame.glyphs[0].kind != (urgent ? RV_CHEVRON : surface[i%3])) return false;
        rv_hud_stroke_t strokes[4];
        const size_t n = rv_frame_strokes(&g.frame,0,strokes,4);
        if (!n) return false;
        for (size_t j=0; j<n; ++j)
            if (fabs(strokes[j].x0)<6 || fabs(strokes[j].x1)<6 ||
                strokes[j].x0*strokes[j].x1<=0) return false;
    }
    return rv_central_route(&central,5745,true,false,true)==RV_NO_ROUTE &&
           rv_central_route(&central,0,true,true,false)==RV_NO_ROUTE;
}

int rv_register_checks(void);
static int exercise(void) {
    if (rv_register_checks()) return 80;
    if (!exercise_handover()) return 81;
    rv_glasses_t g = {0};
    if (!rv_bind_session(&g.receiver, 42)) return 1;
    rv_gate_poll(&g, 0, false);
    if (g.gate.enabled) return 2;
    /* Sideband SNR is never inserted into the authenticated 64-byte frame. */
    static const struct {
        const char *label;
        double temp, observed;
        unsigned flag;
        rv_state_t state;
        bool blind, blocked;
    } samples[] = {
        {"NOMINAL_FUSION",38,20,0,RV_NOMINAL_FUSION,false,false},
        {"DEGRADED_RADAR_ONLY",38,20,0,RV_VISION_DEGRADED,true,false},
        {"RADAR_BLOCKED",38,20,0,RV_RADAR_BLOCKED,false,true},
        {"BELOW_ONSET",38,18.01,0,RV_NOMINAL_FUSION,false,false},
        {"WET_ONSET",38,18,RADAR_WET_DEGRADED,RV_RADAR_BLOCKED,false,false},
        {"WET_BLIND",38,-0.763,RADAR_WET_DEGRADED,RV_CRITICAL_FAULT,true,false},
        {"INVALID_SNR",38,NAN,RADAR_REFERENCE_INVALID,RV_RADAR_BLOCKED,false,false},
        {"DRY_RECOVERY",38,20,0,RV_NOMINAL_FUSION,false,false},
        {"THERMAL_BLE_FALLBACK",41.5,20,0,RV_NOMINAL_FUSION,false,false},
        {"WET_BLE",41.5,17,RADAR_WET_DEGRADED,RV_RADAR_BLOCKED,false,false},
        {"AUDIO_ONLY",42.3,20,0,RV_NOMINAL_FUSION,false,false},
        {"HARD_SHUTDOWN",43,20,0,RV_CRITICAL_FAULT,false,false},
        {"WET_LATCH",38,18,RADAR_WET_DEGRADED,RV_CRITICAL_FAULT,false,false},
        {"LATCH_HELD",38,20,0,RV_CRITICAL_FAULT,false,false},
    };
    bool latched = false;
    for (unsigned i=0; i<sizeof samples / sizeof samples[0]; ++i) {
        const double temp = samples[i].temp;
        const unsigned telemetry = rv_radar_telemetry(20.0, samples[i].observed);
        if (telemetry != samples[i].flag) return 13;
        uint64_t at=(i+1)*25000u;
        roadvision_hazard_packet_t frame = {
            .session_le={42}, .version=RV_PROTOCOL_VERSION, .control=RV_CONTROL(0,1)
        };
        rv_put_le(frame.seq_le,4,i+1);
        rv_put_le(frame.tx_us_le,8,at);
        frame.threats[0].kind=RV_FCW;
        frame.threats[0].confidence_pct=99;
        rv_put_le(frame.threats[0].ttc_ms_le,2,1800);
        uint8_t wire[RV_PACKET_SIZE];
        if (!rv_packet_encode(wire,&frame) ||
            !rv_receive(&g.receiver,wire,sizeof wire,at,42)) return 3;
        rv_safety_inputs_t in = {
            .left={temp,at,RV_TMP_OK}, .right={temp,at,RV_TMP_OK},
            .ambient_c=38, .speed_kmh=60, .speed_valid=true, .self_test_ok=true,
            .vision_bad=samples[i].blind, .radar_bad=samples[i].blocked || telemetry != 0,
            .ble_link=temp>=41.5, .lux=60
        };
        rv_supervise(&g,at,in);
        rv_render_task(&g,at);
        if (g.state!=samples[i].state) return 4;
        if (temp>=41.5 && !g.ble_only) return 5;
        if (temp==41.5 && (g.thermal.mode!=RV_THERMAL_DIM ||
            (g.gate.enabled && g.frame.green_nits>7.5))) return 6;
        if (temp==42.3 && (g.gate.enabled || g.thermal.mode!=RV_THERMAL_AUDIO ||
            g.thermal.power_limit_w>=.20 || g.chime==RV_SILENT)) return 7;
        latched = latched || temp>=43;
        if (latched) {
            if (!g.hard_shutdown || g.gate.enabled) return 8;
        }
        if (telemetry && (g.gate.enabled || g.frame.count || g.chime!=RV_SILENT)) return 14;
        if (temp==38 && (g.state==RV_NOMINAL_FUSION || g.state==RV_VISION_DEGRADED)
            && !g.gate.enabled) return 15;
        for (unsigned j=0; j<g.frame.count; ++j) {
            rv_hud_stroke_t s[4];
            size_t n=rv_frame_strokes(&g.frame,j,s,4);
            if (!n) return 9;
            for (size_t k=0;k<n;k++) {
                double dx=s[k].x1-s[k].x0, dy=s[k].y1-s[k].y0;
                double norm=dx*dx+dy*dy;
                double r=norm ? fmax(0,fmin(1,-(dx*s[k].x0+dy*s[k].y0)/norm)) : 0;
                if (!(hypot(s[k].x0+r*dx,s[k].y0+r*dy)>=6.1)) return 10;
            }
        }
        if (telemetry || (i>0 && temp==38 && g.state==RV_NOMINAL_FUSION)) {
            const char *flag=telemetry==RADAR_WET_DEGRADED ? "RADAR_WET_DEGRADED" :
                telemetry==RADAR_REFERENCE_INVALID ? "RADAR_REFERENCE_INVALID" : "NONE";
            REPORT("RV10 %s flag=%s state=%u light=%u ble=%u shutdown=%u\n",
                   samples[i].label,flag,(unsigned)g.state,(unsigned)g.gate.enabled,
                   (unsigned)g.ble_only,(unsigned)g.hard_shutdown);
        } else {
            REPORT("RV9 %s temp_deciC=%u state=%u light=%u ble=%u\n",samples[i].label,
                   (unsigned)(temp*10+.5),(unsigned)g.state,
                   (unsigned)g.gate.enabled,(unsigned)g.ble_only);
        }
        if (i==0) {
            rv_gate_poll(&g,at+RV_PROGRESS_LIMIT_US-1,false);
            if (!g.gate.enabled) return 11;
            rv_gate_poll(&g,at+RV_PROGRESS_LIMIT_US,false);
            if (g.gate.enabled || g.state!=RV_CRITICAL_FAULT) return 12;
            REPORT("RV9 FAULT_BLANKED watchdog_us=%u modeled_cutoff_us=%u\n",
                   RV_PROGRESS_LIMIT_US,RV_PROGRESS_LIMIT_US+RV_ENABLE_DELAY_US+RV_LIGHT_DECAY_US);
        }
    }
    REPORT("RV9 PASS bytes=64 foveal_pixels=0\n");
    return 0;
}

int main(void) {
    int rc=exercise();
#ifdef __ZEPHYR__
    nsi_exit(rc);
#endif
    return rc;
}
