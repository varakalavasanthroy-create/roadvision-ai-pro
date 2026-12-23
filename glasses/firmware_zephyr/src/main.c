/* One native_sim application cycle. Also compiled against the host DLL in CTest. */
#include "hud_renderer.h"
#ifdef __ZEPHYR__
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#define REPORT printk
#else
#include <stdio.h>
#define REPORT printf
#endif

int main(void) {
    rv_glasses_t device = {0};
    if (!rv_bind_session(&device.receiver, 42)) return 1;
    rv_gate_poll(&device, 0, false);
    if (device.gate.enabled) return 2;

    const uint64_t at = 10000;
    roadvision_hazard_packet_t frame = {
        .session_le = {42}, .version = RV_PROTOCOL_VERSION, .control = RV_CONTROL(0, 1)
    };
    rv_put_le(frame.seq_le, 4, 1);
    rv_put_le(frame.tx_us_le, 8, at);
    frame.threats[0].kind = RV_FCW;
    frame.threats[0].confidence_pct = 99;
    rv_put_le(frame.threats[0].ttc_ms_le, 2, 1800);
    uint8_t wire[RV_PACKET_SIZE];
    if (!rv_packet_encode(wire, &frame) ||
        !rv_receive(&device.receiver, wire, sizeof wire, at, 42)) return 3;
    rv_safety_inputs_t inputs = {
        .left = {38, at, RV_TMP_OK}, .right = {38, at, RV_TMP_OK},
        .ambient_c = 38, .speed_kmh = 60, .speed_valid = true,
        .self_test_ok = true, .lux = 60
    };
    rv_supervise(&device, at, inputs);
    rv_render_task(&device, at);
    if (!device.gate.enabled || device.frame.count != 1) return 4;
    rv_gate_poll(&device, at + RV_PROGRESS_LIMIT_US - 1, false);
    if (!device.gate.enabled) return 5;
    rv_gate_poll(&device, at + RV_PROGRESS_LIMIT_US, false);
    if (device.gate.enabled || device.state != RV_CRITICAL_FAULT) return 6;
    REPORT("RoadVision | boot blank, warning, independent cutoff | SIL only\n");
    return 0;
}
