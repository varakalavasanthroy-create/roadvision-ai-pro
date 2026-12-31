/* One-use volatile staging via an isolated, access-controlled debugger fixture.
 * No console, flash, advertised provisioning service or compiled-in credentials.
 * Provision while halted at rv_load_pairing, never on an uncontrolled device. */
#include <zephyr/kernel.h>
#include "link.h"
static volatile struct {
    uint32_t session_id;
    uint8_t key[32];
    int64_t peer_minus_local_us;
} rv_staging;

int rv_load_pairing(uint32_t *id, uint8_t key[32], int64_t *offset_us) {
    *id = rv_staging.session_id;
    *offset_us = rv_staging.peer_minus_local_us;
    rv_staging.session_id = 0;
    rv_staging.peer_minus_local_us = 0;
    unsigned present = 0;
    for (unsigned i=0; i<32; ++i) {
        key[i] = rv_staging.key[i];
        present |= key[i];
        rv_staging.key[i] = 0;
    }
    return present && *id ? 0 : -EACCES;
}
