/* Single producer / single consumer. Never spin waiting for the other process.
 * All cross-process control words are aligned, sequentially consistent and
 * required to be lock-free. Each mapping may have a different base address.
 * A seqlock alone cannot protect borrowed pixels after a successful read.
 * Pin the reader slot until its next poll. The producer can always rotate
 * through the two remaining slots without mutating the current publication.
 */
#include <stdatomic.h>
#include <stdint.h>
#include <stddef.h>

typedef _Atomic(uint64_t) Word;
typedef struct {
    Word published, pinned, consumed;
    uint64_t writing, stride;
    uint64_t reserved[3];
} Ring;
typedef struct {
    Word seq_begin, seq_end;
    uint64_t exposure_us, published_ns, size;
    uint64_t reserved[3];
} Slot;

_Static_assert(sizeof(Ring) == 64 && sizeof(Slot) == 64, "incompatible IPC layout");

static Slot *slot(Ring *r, uint64_t seq) {
    return (Slot *)((unsigned char *)(r + 1) + (seq % 3) * r->stride);
}

int rv_ring_init(Ring *r, uint64_t stride) {
    if (!atomic_is_lock_free(&r->published) || stride < sizeof(Slot) || stride % 64) return 0;
    atomic_init(&r->published, 0);
    atomic_init(&r->pinned, 0);
    atomic_init(&r->consumed, 0);
    r->stride = stride;
    r->writing = 0;
    for (int i = 0; i < 3; ++i) {
        Slot *s = slot(r, (uint64_t)i);
        atomic_init(&s->seq_begin, 0);
        atomic_init(&s->seq_end, 0);
    }
    return 1;
}

int rv_begin(Ring *r) {
    const uint64_t prev = atomic_load(&r->published);
    const uint64_t held = atomic_load(&r->pinned);
    uint64_t next = prev + 2;
    if (held && held % 3 == next % 3) next += 2;
    if (next <= prev) return -1;
    r->writing = next;
    Slot *s = slot(r, next);
    atomic_store(&s->seq_begin, next - 1);
    atomic_store(&s->seq_end, next - 1);
    return (int)(next % 3);
}

int rv_commit(Ring *r, uint64_t exposure, uint64_t ns, uint64_t n) {
    const uint64_t seq = r->writing;
    if (!seq || !n || n > r->stride - sizeof(Slot)) return -1;
    Slot *s = slot(r, seq);
    s->exposure_us = exposure;
    s->published_ns = ns;
    s->size = n;
    atomic_store(&s->seq_end, seq);
    atomic_store(&s->seq_begin, seq);
    r->writing = 0;
    const uint64_t previous = atomic_exchange(&r->published, seq);
    return previous != atomic_load(&r->consumed);
}

int rv_borrow(Ring *r) {
    atomic_store(&r->pinned, 0);
    const uint64_t seq = atomic_load(&r->published);
    if (seq == atomic_load(&r->consumed)) return -1;
    atomic_store(&r->pinned, seq);
    Slot *s = slot(r, seq);
    /* Recheck publication after pinning. No non-atomic access before this. */
    if (seq != atomic_load(&r->published) || (seq & 1) ||
        atomic_load(&s->seq_begin) != seq || atomic_load(&s->seq_end) != seq) {
        atomic_store(&r->pinned, 0);
        return -2;
    }
    atomic_store(&r->consumed, seq);
    return (int)(seq % 3);
}

/* In-place validation of the prediction ABI (=3Q followed by <=100 =Q5d).
 * Read only a pinned publication. No heap allocation, retry or payload copy. */
typedef struct {
    uint64_t label;
    double score, x, y, right, bottom;
} Box;
typedef struct {
    uint64_t exposure_us, completed_us, count;
    Box boxes[100];
} Predictions;

_Static_assert(sizeof(Box) == 48 && sizeof(Predictions) == 4824, "prediction ABI");

int rv_read_predictions(Ring *r) {
    if (r->stride < sizeof(Slot) + sizeof(Predictions)) return -3;
    const int i = rv_borrow(r);
    if (i < 0) return i;
    const Slot *s = slot(r, (uint64_t)i);
    const Predictions *p = (const Predictions *)(s + 1);
    if (s->size < offsetof(Predictions, boxes) ||
        s->exposure_us != p->exposure_us || p->count > 100 ||
        s->size != offsetof(Predictions, boxes) + sizeof(Box) * p->count) return -3;
    for (uint64_t k = 0; k < p->count; ++k) {
        const Box *b = &p->boxes[k];
        if (!(b->label < 6 && b->score >= 0 && b->score <= 1 &&
              0 <= b->x && b->x < b->right && b->right <= 640 &&
              0 <= b->y && b->y < b->bottom && b->bottom <= 640)) return -3;
    }
    return i;
}
