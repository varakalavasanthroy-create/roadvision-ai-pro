/* Architecture C. No peripheral access, vendor register map or RF enable. */
#ifndef RV_FIELD_GUARD_H
#define RV_FIELD_GUARD_H
#include "hazard_packet.h"
#include <string.h>

/* Integer MHz and tenths of dBm. Evaluate all occupied edges, not the centre. */
#define RV_INDIA_MASK(lo, hi, mean, peak, oob) \
    ((lo)>=77000 && (hi)<=81000 && (hi)>(lo) && ((hi)-(lo))<=4000 && \
     (mean)<=500 && (mean)<=(peak) && (peak)<=550 && (oob)<=-300)
#ifndef RV_START_MHZ
#define RV_START_MHZ 77100
#define RV_END_MHZ 78700
#define RV_MEAN_DBM10 350
#define RV_PEAK_DBM10 400
#define RV_OOB_DBM10 (-350)
#endif
_Static_assert(RV_INDIA_MASK(RV_START_MHZ,RV_END_MHZ,RV_MEAN_DBM10,
                             RV_PEAK_DBM10,RV_OOB_DBM10), "RF-001 prohibited sweep");
_Static_assert(RV_PACKET_SIZE==64, "ICD-07");
enum { RV_CFG_BAUD=115200, RV_FAST_DATA_BAUD=3125000 };
static inline bool rv_channel(unsigned mhz, unsigned width, bool ble) {
    if (ble) return !mhz && !width; /* controller-managed, no WLAN overrides */
    if (width!=20) return false;
    switch (mhz) {
        case 5180: case 5200: case 5220: case 5240:
        case 5745: case 5765: case 5785: case 5805: case 5825: return true;
        default: return false;
    }
}
static inline bool rv_hydro_risk(double kmh, double psi, bool wet) {
    const double edge=0.8*10.35*1.609344;
    return wet && psi>0 && kmh>0 && kmh*kmh > edge*edge*psi;
}

/* Borrowed views, valid only while the complete frame remains immutable. */
typedef struct {
    const uint8_t *points, *side;
    uint32_t count, frame;
    bool interference;
} rv_points_t;

static inline uint32_t rv_u32(const uint8_t *p) {
    return p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
}
static inline int rv_side_db10(const uint8_t *p) {
    int v=p[0]+256*p[1];
    return v>=32768 ? v-65536 : v;
}
typedef struct { uint32_t platform, version, tag, mask; } rv_diagnostic_t;

static inline bool rv_parse_diagnostics(const uint8_t *p, size_t len, rv_points_t *out,
                                        const rv_diagnostic_t *abi) {
    static const uint8_t magic[]={2,1,4,3,6,5,8,7};
    if (!out) return false;
    *out=(rv_points_t){0};
    if (!p || len<40 || len>65536 || memcmp(p,magic,8) ||
        !rv_u32(p+8) || rv_u32(p+12)!=len || !rv_u32(p+16) || rv_u32(p+36)) return false;
    if (abi && (!abi->mask || !abi->tag || abi->tag==1 || abi->tag==7 ||
                abi->platform!=rv_u32(p+16) || abi->version!=rv_u32(p+8))) return false;
    bool found=false;
    rv_points_t view={.count=rv_u32(p+28),.frame=rv_u32(p+20)};
    uint32_t tags[64], n=rv_u32(p+32);
    if (view.count>2048 || n>64) return false;
    size_t pos=40;
    for (uint32_t i=0; i<n; i++) {
        if (len-pos<8) return false;
        uint32_t tag=rv_u32(p+pos), size=rv_u32(p+pos+4);
        pos+=8;
        if (!tag || size>len-pos) return false;
        for (uint32_t j=0; j<i; j++) if (tags[j]==tag) return false;
        tags[i]=tag;
        if (tag==1) {
            if (size!=16*view.count) return false;
            view.points=p+pos;
            for (size_t k=0;k<size;k+=16) {
                uint32_t magnitude=0;
                for (size_t off=0;off<16;off+=4) {
                    uint32_t bits=rv_u32(p+pos+k+off)&0x7fffffffU;
                    if (bits>=0x7f800000U) return false;
                    if (off<12) magnitude|=bits;
                }
                if (!magnitude) return false;
            }
        } else if (tag==7) {
            if (size!=4*view.count) return false;
            view.side=p+pos;
        } else if (abi && tag==abi->tag) {
            if (size!=4) return false;
            found=true;
            view.interference=(rv_u32(p+pos)&abi->mask)!=0;
        }
        pos+=size;
    }
    if (abi && !found) return false;
    if (view.count && (!view.points || !view.side)) return false;
    if (pos<len) {
        if (len%32 || len-pos>=32 || (p[pos]!=0 && p[pos]!=255)) return false;
        for (size_t i=pos+1;i<len;i++) if (p[i]!=p[pos]) return false;
    }
    *out=view;
    return true;
}

static inline bool rv_parse_oob(const uint8_t *p, size_t len, rv_points_t *out) {
    return rv_parse_diagnostics(p,len,out,NULL);
}

/* DS-000347 packet 4, big endian, ODR timestamps and invalid sentinel mode. */
typedef struct { int32_t accel[3], gyro[3]; uint16_t ticks; } rv_fifo_t;
static inline bool rv_fifo20(const uint8_t *p, size_t len, rv_fifo_t *out) {
    if (!out || !p || len!=20 || p[0]!=0x78 || (p[13]==128 && !p[14])) return false;
    rv_fifo_t v={.ticks=(uint16_t)(p[15]*256+p[16])};
    for (unsigned i=0;i<6;i++) {
        unsigned packed=p[17+i%3];
        int32_t raw=4096*p[1+i*2]+16*p[2+i*2]+(int)(i<3 ? packed>>4 : packed&15);
        if (raw>=524288) raw-=1048576;
        if (raw < -524256 || raw%(i<3 ? 4 : 2)) return false;
        if (i<3) v.accel[i]=raw/4;
        else v.gyro[i-3]=raw/2;
    }
    *out=v;
    return true;
}

/* NORMALIZED power-good / fault inputs from the board-specific sequencer.
 * A fault latches until a new boot. Never confirm a pending image in shutdown. */
typedef struct { bool running, trip; } rv_power_t;
static inline bool rv_power_step(rv_power_t *s, bool rails_good, bool fault, bool stopping) {
    s->trip |= fault || stopping || (s->running && !rails_good);
    s->running = rails_good && !s->trip;
    return s->running;
}
#endif
