#ifndef RV_THERMAL_GUARD_H
#define RV_THERMAL_GUARD_H
#include <stdbool.h>

typedef enum { RV_THERMAL_NORMAL, RV_THERMAL_DIM, RV_THERMAL_AUDIO, RV_THERMAL_OFF }
    rv_thermal_mode_t;

typedef struct { rv_thermal_mode_t mode; } rv_thermal_t;

rv_thermal_mode_t rv_thermal_update(rv_thermal_t *guard, double left_c, double right_c);
#endif
