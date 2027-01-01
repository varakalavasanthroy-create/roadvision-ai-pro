/* Linux AArch64 single producer. No torn payload reads, no waiting, no RGB.
 * File creation and zero initialization precede both service starts. */
#include <stdatomic.h>
#include <stdint.h>
#include <string.h>
#define WORDS 520
typedef _Atomic uint64_t word;
struct slot { word version; word data[WORDS]; };
_Static_assert(sizeof(struct slot)==4168, "unexpected ABI");
_Static_assert(ATOMIC_LLONG_LOCK_FREE==2 && ATOMIC_LONG_LOCK_FREE==2, "lock-free target required");
void offer(struct slot *s, const uint8_t *src) {
    uint64_t v=atomic_load(&s->version);
    v=(v | 1);
    atomic_store(&s->version,v);
    for (int i=0;i<WORDS;++i) {
        uint64_t value;
        memcpy(&value,src+i*8,8);
        atomic_store(&s->data[i],value);
    }
    atomic_store(&s->version,v+1);
}
uint64_t take(struct slot *s, uint64_t last, uint8_t *out) {
    uint64_t v=atomic_load(&s->version);
    if (!v || (v & 1) || v==last) return 0;
    for (int i=0;i<WORDS;++i) {
        uint64_t value=atomic_load(&s->data[i]);
        memcpy(out+i*8,&value,8);
    }
    return atomic_load(&s->version)==v ? v : 0;
}
