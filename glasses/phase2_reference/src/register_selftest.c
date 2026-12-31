#include "display_hal.h"

int rv_register_checks(void) {
    double t;
    if (!rv_tmp_code(0xfff0,&t) || t!=-0.0625 || rv_tmp_code(0xffff,&t) ||
        !rv_tmp_code(0x2b00,&t) || t!=43) return 1;
    rv_receiver_t r={.has_packet=true,.last_rx_us=1000,.observed_us=950};
    r.latest.control=RV_CONTROL(RV_NOMINAL_FUSION,2);
    for (unsigned i=0; i<2; ++i) {
        rv_threat_t *p=&r.latest.threats[i];
        p->kind=RV_FCW;
        p->confidence_pct=95;
        rv_put_le(p->closing_cms_le,2,150);
        rv_put_le(p->azimuth_cdeg_le,2,i ? 1 : 65535);
    }
    if (rv_display_mask(&r,40999)!=3 || rv_display_mask(&r,41000)) return 2;
    r.latest.weather_flags=8;
    if (rv_display_mask(&r,1050)) return 3;
    for (unsigned mask=0; mask<4; ++mask) {
        uint8_t tile[RV_TILE_BYTES];
        rv_columns(tile,mask,false);
        unsigned lit=0;
        for (unsigned i=0;i<RV_TILE_BYTES*8;++i) if(tile[i/8] & (128u>>(i%8))) {
            unsigned x=i%64;
            if (x>=16 && x<48) return 4;
            lit++;
        }
        if(lit!=32*((mask&1)+(mask>>1))) return 5;
    }
    return 0;
}
