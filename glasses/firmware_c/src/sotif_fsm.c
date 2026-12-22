#include "sotif_fsm.h"

static bool fresh(uint64_t now, uint64_t then) {
    return now >= then && now - then <= RV_WATCHDOG_US;
}

bool rv_receive(rv_receiver_t *receiver, const uint8_t *wire, size_t size, uint64_t now_us) {
    roadvision_hazard_packet_t next;
    if (!receiver || !rv_packet_decode(&next, wire, size)) return false;
    const uint64_t tx = rv_get_le(next.tx_us_le, 8);
    if (!fresh(now_us, tx)) return false;
    if (receiver->has_packet) {
        const uint32_t delta = (uint32_t)rv_get_le(next.seq_le, 4) -
                               (uint32_t)rv_get_le(receiver->latest.seq_le, 4);
        if (!delta || delta >= UINT32_C(0x80000000) || now_us < receiver->last_rx_us ||
            tx <= rv_get_le(receiver->latest.tx_us_le, 8)) return false;
    }
    receiver->latest = next;
    receiver->last_rx_us = now_us;
    receiver->has_packet = true;
    return true;
}

rv_state_t rv_state(bool vision_bad, bool radar_bad, bool fatal) {
    if (fatal || (vision_bad && radar_bad)) return RV_CRITICAL_FAULT;
    if (vision_bad) return RV_VISION_DEGRADED;
    return radar_bad ? RV_RADAR_BLOCKED : RV_NOMINAL_FUSION;
}

rv_state_t rv_receiver_state(const rv_receiver_t *receiver, uint64_t now_us) {
    if (!receiver || !receiver->has_packet || !fresh(now_us, receiver->last_rx_us) ||
        !fresh(now_us, rv_get_le(receiver->latest.tx_us_le, 8))) return RV_CRITICAL_FAULT;
    return (rv_state_t)receiver->latest.fsm_state;
}

bool rv_threat_allowed(rv_state_t state, rv_threat_kind_t kind) {
    if (kind < RV_FCW || kind > RV_SIGN) return false;
    switch (state) {
    case RV_NOMINAL_FUSION: return true;
    case RV_VISION_DEGRADED: return kind == RV_FCW;
    case RV_RADAR_BLOCKED: return kind == RV_LANE || kind == RV_SIGN;
    default: return false;
    }
}
