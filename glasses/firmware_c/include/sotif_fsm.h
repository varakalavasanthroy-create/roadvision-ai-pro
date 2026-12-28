#ifndef RV_SOTIF_FSM_H
#define RV_SOTIF_FSM_H
#include "hazard_packet.h"

enum { RADAR_WET_DEGRADED = 1u, RADAR_REFERENCE_INVALID = 2u };
unsigned rv_radar_telemetry(double dry_db, double current_db);

#define RV_WATCHDOG_US UINT64_C(150000)
#define RV_SAFETY_TICK_US UINT64_C(5000)

typedef enum {
    RV_NOMINAL_FUSION = 0, RV_VISION_DEGRADED = 1,
    RV_RADAR_BLOCKED = 2, RV_CRITICAL_FAULT = 3
} rv_state_t;

typedef struct {
    roadvision_hazard_packet_t latest;
    uint64_t last_rx_us;
    uint64_t observed_us;
    uint32_t session_id;
    bool has_packet;
} rv_receiver_t;

/* Bind only after authenticated pairing. The transport verifies the envelope
   before supplying its authenticated session ID for each frame. */
bool rv_bind_session(rv_receiver_t *receiver, uint32_t session_id);
bool rv_receive(rv_receiver_t *receiver, const uint8_t *wire, size_t size, uint64_t now_us,
                uint32_t authenticated_session);
rv_state_t rv_state(bool vision_bad, bool radar_bad, bool fatal);
rv_state_t rv_receiver_state(const rv_receiver_t *receiver, uint64_t now_us);
bool rv_threat_allowed(rv_state_t state, rv_threat_kind_t kind);

#endif
