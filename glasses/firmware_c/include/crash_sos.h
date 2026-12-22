#ifndef RV_CRASH_SOS_H
#define RV_CRASH_SOS_H
#include <stdbool.h>
#include <stdint.h>
typedef enum { RV_IDLE, RV_COUNTDOWN, RV_LOCAL_EVENT } rv_sos_state_t;
typedef struct { rv_sos_state_t state; uint64_t start_us; } rv_sos_t;
typedef struct {
    bool chassis_impact, brow_impact, speed_collapse, clipped, glasses_dropped;
    bool pothole, braking_only, synchronized;
} rv_crash_inputs_t;
#define RV_CANCEL_WINDOW_US 30000000u
rv_sos_state_t rv_sos_update(rv_sos_t *s, rv_crash_inputs_t evidence, uint64_t now, bool cancel);
#endif
