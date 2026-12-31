#pragma once
#include <stdbool.h>
#include <stdint.h>
/* Board provisioning supplies a fresh HMAC key, session and synchronized
 * monotonic clock offset. No baked-in key or trust-on-first-use mode. */
int rv_load_pairing(uint32_t *id, uint8_t key[32], int64_t *offset_us);
int rv_link_start(bool (*blank)(void));
unsigned rv_link_mask(void);
