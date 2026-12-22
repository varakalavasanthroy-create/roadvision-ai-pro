#include "ota.h"

static uint32_t version(const rv_package_t *p) {
    return (uint32_t)p->bytes[2] | (uint32_t)p->bytes[3] << 8 |
           (uint32_t)p->bytes[4] << 16 | (uint32_t)p->bytes[5] << 24;
}

static bool valid(const rv_ota_t *o, const rv_package_t *p) {
    return p && o->verify && p->length > 6 && p->length <= sizeof p->bytes &&
           p->signature_length == sizeof p->signature && o->hardware && o->peer_abi &&
           p->bytes[0] == o->hardware && p->bytes[1] == o->peer_abi &&
           version(p) >= o->floor &&
           o->verify(p->bytes, p->length, p->signature, p->signature_length);
}

bool rv_ota_stage(rv_ota_t *o, const rv_package_t *p) {
    if (!o || o->active > 1 || o->pending || !valid(o, &o->slot[o->active]) ||
        !valid(o, p) || version(p) <= version(&o->slot[o->active])) return false;
    o->slot[1 - o->active] = *p;
    o->pending = true;
    return true;
}

bool rv_ota_finish(rv_ota_t *o, bool healthy) {
    if (!o || o->active > 1 || !o->pending) return false;
    o->pending = false;
    rv_package_t *next = &o->slot[1 - o->active];
    if (!healthy || !valid(o, next) || version(next) <= version(&o->slot[o->active]))
        return false;
    /* SIL models a single protected commit record. Verify flash atomicity on hardware. */
    o->active = 1 - o->active;
    o->floor = version(next);
    return true;
}

bool rv_ota_recover(rv_ota_t *o) {
    if (!o || o->active > 1) return false;
    /* A partial inactive slot cannot change the committed boot selection. */
    o->pending = false;
    return valid(o, &o->slot[o->active]);
}
