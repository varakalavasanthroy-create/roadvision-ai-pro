/* Identical supervisor exercise for Zephyr and the explicitly separate CTest host. */
#include "hud_renderer.h"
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

static int exercise(void) {
    rv_glasses_t g = {0};
    if (!rv_bind_session(&g.receiver, 42)) return 1;
    rv_gate_poll(&g, 0, false);
    if (g.gate.enabled) return 2;
    const double temperatures[] = {38,38,38,41.5,42.3,43,38};
    const char *const labels[] = {"NOMINAL_FUSION","DEGRADED_RADAR_ONLY","RADAR_BLOCKED",
        "THERMAL_BLE_FALLBACK","AUDIO_ONLY","HARD_SHUTDOWN","LATCH_HELD"};
    const rv_state_t states[] = {RV_NOMINAL_FUSION,RV_VISION_DEGRADED,RV_RADAR_BLOCKED,
        RV_NOMINAL_FUSION,RV_NOMINAL_FUSION,RV_CRITICAL_FAULT,RV_CRITICAL_FAULT};
    for (unsigned i=0; i<7; ++i) {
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
            .left={temperatures[i],at,RV_TMP_OK}, .right={temperatures[i],at,RV_TMP_OK},
            .ambient_c=38, .speed_kmh=60, .speed_valid=true, .self_test_ok=true,
            .vision_bad=i==1, .radar_bad=i==2, .ble_link=i>=3, .lux=60
        };
        rv_supervise(&g,at,in);
        rv_render_task(&g,at);
        if (g.state!=states[i] || (i<2 && !g.gate.enabled)) return 4;
        if (i>=3 && !g.ble_only) return 5;
        if (i==3 && (g.thermal.mode!=RV_THERMAL_DIM ||
            (g.gate.enabled && g.frame.green_nits>7.5))) return 6;
        if (i==4 && (g.gate.enabled || g.thermal.mode!=RV_THERMAL_AUDIO ||
            g.thermal.power_limit_w>=.20 || g.chime==RV_SILENT)) return 7;
        if (i>=5 && (!g.hard_shutdown || g.gate.enabled)) return 8;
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
        REPORT("RV9 %s temp_deciC=%u state=%u light=%u ble=%u\n",labels[i],
               (unsigned)(temperatures[i]*10+.5),(unsigned)g.state,
               (unsigned)g.gate.enabled,(unsigned)g.ble_only);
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
