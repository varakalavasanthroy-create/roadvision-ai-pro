#include "sotif_fsm.h"
#include <math.h>
#include <string.h>

static bool fresh(uint64_t now, uint64_t then) {
    return now >= then && now - then <= RV_WATCHDOG_US;
}

bool rv_bind_session(rv_receiver_t *receiver, uint32_t session_id) {
    if (!receiver || !session_id || receiver->session_id == session_id) return false;
    *receiver = (rv_receiver_t){.session_id = session_id};
    return true;
}

bool rv_receive(rv_receiver_t *receiver, const uint8_t *wire, size_t size, uint64_t now_us,
                uint32_t authenticated_session) {
    roadvision_hazard_packet_t next;
    if (!receiver || !rv_packet_decode(&next, wire, size)) return false;
    const uint64_t tx = rv_get_le(next.tx_us_le, 8);
    const uint64_t observed = tx - next.observation_age_ms * 1000u;
    if (!authenticated_session || authenticated_session != receiver->session_id ||
        authenticated_session != rv_get_le(next.session_le, 4) ||
        !fresh(now_us, tx) || !fresh(now_us, observed)) return false;
    if (receiver->has_packet) {
        const roadvision_hazard_packet_t *prev = &receiver->latest;
        if (rv_get_le(next.seq_le, 4) <= rv_get_le(prev->seq_le, 4) ||
            now_us < receiver->last_rx_us || tx <= rv_get_le(prev->tx_us_le, 8) ||
            observed < receiver->observed_us ||
            (observed == receiver->observed_us && rv_threat_count(&next) &&
             memcmp(next.threats, prev->threats, sizeof next.threats))) return false;
    }
    receiver->observed_us = observed;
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
        !fresh(now_us, receiver->observed_us)) return RV_CRITICAL_FAULT;
    return (rv_state_t)rv_packet_state(&receiver->latest);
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

/* Host sideband only. Preserve the authenticated ICD-07 state and wire ABI.
   Match pod/radar_fmcw.py wet onset even without a rain indication. */
unsigned rv_radar_telemetry(double dry_db, double current_db) {
    if (!isfinite(dry_db) || !isfinite(current_db)) return RADAR_REFERENCE_INVALID;
    return dry_db - current_db >= 2.0 ? RADAR_WET_DEGRADED : 0u;
}
