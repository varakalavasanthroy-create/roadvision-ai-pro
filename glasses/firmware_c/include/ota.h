#ifndef RV_OTA_H
#define RV_OTA_H
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

/* Bounded SIL package fixture. Signed bytes: hardware, peer ABI, version LE32, payload. */
typedef struct {
    uint8_t bytes[128], signature[64];
    size_t length, signature_length;
} rv_package_t;

/* Provisioned trusted verifier, never provided by the incoming package. */
typedef bool (*rv_verify_fn)(const uint8_t *, size_t, const uint8_t *, size_t);
typedef struct {
    rv_package_t slot[2];
    unsigned active;
    uint32_t floor;
    uint8_t hardware, peer_abi;
    bool pending;
    rv_verify_fn verify;
} rv_ota_t;

bool rv_ota_stage(rv_ota_t *ota, const rv_package_t *incoming);
bool rv_ota_finish(rv_ota_t *ota, bool healthy);
bool rv_ota_recover(rv_ota_t *ota);
#endif
