#ifndef RV_ALS_DIMMER_H
#define RV_ALS_DIMMER_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool day;
    bool pending;
    bool high_beam, beam_pending;
    uint64_t beam_since_us;
    double baseline_lux;
    uint64_t since_us;
    uint64_t last_us;
} rv_als_t;

double rv_als_update(rv_als_t *dimmer, double lux, uint64_t now_us);
#endif
