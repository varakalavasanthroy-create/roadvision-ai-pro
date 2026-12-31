#ifndef RV_THERMAL_GUARD_H
#define RV_THERMAL_GUARD_H
#include <stdbool.h>
#include <stdint.h>

typedef enum { RV_THERMAL_NORMAL, RV_THERMAL_DIM, RV_THERMAL_AUDIO, RV_THERMAL_OFF }
    rv_thermal_mode_t;

typedef enum { RV_TMP_UNKNOWN, RV_TMP_OK, RV_TMP_OPEN, RV_TMP_SHORT } rv_tmp_status_t;
typedef struct { double c; uint64_t at_us; rv_tmp_status_t status; } rv_tmp_t;
typedef struct {
    rv_thermal_mode_t mode;
    bool soaked;
    double power_limit_w;
    struct { double c; uint64_t changed, last; bool seen; } probe[2];
} rv_thermal_t;
#define RV_TMP_MAX_AGE_US 100000u
void rv_thermal_sample(rv_thermal_t *guard, uint64_t now, rv_tmp_t left, rv_tmp_t right,
                       double ambient_c);
bool rv_thermal_reset(rv_thermal_t *guard, uint64_t now, rv_tmp_t left, rv_tmp_t right,
                      double ambient_c, bool pack_and_unit_ok, bool deliberate);

/* Scalar ladder for a bench hotspot. Wearable use still requires rv_thermal_sample. */
rv_thermal_mode_t rv_thermal_hotspot(rv_thermal_t *guard, double hot);
rv_thermal_mode_t rv_thermal_update(rv_thermal_t *guard, double left_c, double right_c);
#endif
