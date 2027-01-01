/* Architecture C. No peripheral access, vendor register map or RF enable. */
#ifndef RV_FIELD_GUARD_H
#define RV_FIELD_GUARD_H
#include "hazard_packet.h"
#include <string.h>

/* Integer MHz and tenths of dBm. Evaluate all occupied edges, not the centre. */
#define RV_INDIA_MASK(lo, hi, mean, peak, oob) \
    ((lo)>=77000 && (hi)<=81000 && (hi)>(lo) && ((hi)-(lo))<=4000 && \
     (mean)<=500 && (mean)<=(peak) && (peak)<=550 && (oob)<=-300)
/* Defaults apply only when no board profile was supplied. Never replace
 * a partial (possibly illegal) build override with a passing example. */
#if defined(RV_START_MHZ) || defined(RV_END_MHZ) || defined(RV_MEAN_DBM10) || \
    defined(RV_PEAK_DBM10) || defined(RV_OOB_DBM10)
#if !defined(RV_START_MHZ) || !defined(RV_END_MHZ) || !defined(RV_MEAN_DBM10) || \
    !defined(RV_PEAK_DBM10) || !defined(RV_OOB_DBM10)
#error "RF-001 incomplete sweep and power evidence"
#endif
#else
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
/* RF-002 excludes lower 6 GHz even at VLP power. Units are tenths of
 * dBm EIRP and tenths of dBm/MHz spectral density respectively. */
static inline bool rv_vlp_channel(unsigned mhz, unsigned width, int eirp10, int psd10) {
    return rv_channel(mhz,width,false) && eirp10<=140 && psd10<=10;
}
/* Same hot-standby contract as BleCentral. The pod supplies one qualified
 * observation per due snapshot. This does not enable a second radio role. */
typedef struct { unsigned losses, recovery; bool on_ble; } rv_central_t;
typedef enum { RV_NO_ROUTE, RV_USE_WIFI, RV_USE_BLE } rv_route_t;
static inline rv_route_t rv_central_route(rv_central_t *s, unsigned mhz, bool wifi_ok,
                                          bool ble_ready, bool ble_only) {
    if (!s || !rv_channel(mhz, 20, false)) return RV_NO_ROUTE;
    if (ble_only) {
        s->recovery = 0;
        return ble_ready ? RV_USE_BLE : RV_NO_ROUTE;
    }
    if (!ble_ready) {
        *s = (rv_central_t){0};
        return wifi_ok ? RV_USE_WIFI : RV_NO_ROUTE;
    }
    if (!wifi_ok) {
        s->recovery = 0;
        if (s->losses < 2) ++s->losses;
        if (s->losses == 2) s->on_ble = true;
        return RV_USE_BLE;
    }
    s->losses = 0;
    if (s->on_ble && ++s->recovery < 3) return RV_USE_BLE;
    s->on_ble = false;
    s->recovery = 0;
    return RV_USE_WIFI;
}

static inline bool rv_hydro_risk(double kmh, double psi, bool wet) {
    const double edge=0.8*10.35*1.609344;
    return wet && psi>0 && kmh>0 && kmh*kmh > edge*edge*psi;
}

/* Borrowed views, valid only while the complete frame remains immutable. */
typedef struct {
    const uint8_t *points, *side;
    uint32_t count, frame;
    bool interference_known, interference;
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
            view.interference_known=true;
            view.interference=(rv_u32(p+pos)&abi->mask)!=0;
        }
        pos+=size;
    }
    if (abi && !view.interference_known) return false;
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

/* DS-000347 §§12.7 and 14.22–24. The caller provides a bank-0 burst
 * reader returning the number of bytes read, or a negative driver error.
 * No cached sample may survive a transfer, timestamp or cadence fault. */
typedef int (*rv_burst_t)(void *bus, uint8_t reg, uint8_t *dst, size_t len);
typedef struct { bool valid; uint16_t ticks; uint64_t edge_us; } rv_fifo_clock_t;
static inline bool rv_fifo_read(rv_burst_t read_reg, void *bus, uint32_t clock_hz,
                                uint64_t edge_us, rv_fifo_clock_t *clock, rv_fifo_t *out) {
    if (!out || !clock) return false;
    *out=(rv_fifo_t){0};
    uint8_t count[2], packet[20];
    rv_fifo_t next;
    if (!read_reg || clock_hz<31000 || clock_hz>50000 ||
        read_reg(bus,0x2e,count,2)!=2 || count[0]!=0 || count[1]!=20 ||
        read_reg(bus,0x30,packet,20)!=20 || !rv_fifo20(packet,20,&next)) return false;
    if (clock->valid) {
        uint16_t delta=(uint16_t)(next.ticks-clock->ticks);
        /* 200 Hz at 32 kHz CLKIN. Check the same two-us tolerance as the Pi. */
        int64_t residual=(int64_t)delta*32768 - 5000LL*32000;
        int64_t tolerance=2LL*clock_hz;
        if (edge_us<=clock->edge_us || residual < -tolerance || residual>tolerance)
            return false;
        uint64_t span=edge_us-clock->edge_us;
        if (span>10000) return false;
        int64_t drift=(int64_t)(span*clock_hz)-(int64_t)delta*32768;
        if (drift<=-1000LL*clock_hz || drift>=1000LL*clock_hz) return false;
    }
    *clock=(rv_fifo_clock_t){true,next.ticks,edge_us};
    *out=next;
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
