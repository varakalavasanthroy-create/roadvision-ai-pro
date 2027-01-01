#include "field_guard.h"
#include "display_hal.h"

/* Preconfigured bank-0 fixture, no sensor wiring assumed on the reference DK. */
static int fifo_burst(void *ctx, uint8_t reg, uint8_t *dst, size_t len) {
    if (reg==0x2e && len==2) {
        dst[0]=0;
        dst[1]=20;
        return 2;
    }
    if (reg!=0x30 || len!=20) return -1;
    memcpy(dst,ctx,len);
    return 20;
}

int rv_register_checks(void) {
    rv_power_t power={0};
    rv_fifo_t v;
    uint8_t fifo[20]={0x78,[1]=0xff,[2]=0xff,[17]=0xc2};
    if (!rv_fifo20(fifo,20,&v) || v.accel[0]!=-1 || v.gyro[0]!=1) return 21;
    rv_fifo_clock_t timing={0};
    if (!rv_fifo_read(fifo_burst,fifo,32000,0,&timing,&v)) return 24;
    fifo[15]=0x13; fifo[16]=0x13;
    if (!rv_fifo_read(fifo_burst,fifo,32000,5000,&timing,&v) ||
        rv_fifo_read(fifo_burst,fifo,32000,10000,&timing,&v)) return 25;
    fifo[17]=1;
    if (rv_fifo20(fifo,20,&v) || !rv_power_step(&power,true,false,false) ||
        rv_power_step(&power,false,false,false) || rv_power_step(&power,true,false,false)) return 22;
    uint8_t empty[40]={2,1,4,3,6,5,8,7,[8]=1,[12]=40,[16]=1};
    rv_points_t view;
    if (!rv_parse_oob(empty,40,&view) || view.interference_known ||
        rv_channel(5900,80,false) || rv_vlp_channel(5900,80,140,10) ||
        rv_vlp_channel(5180,20,141,10)) return 23;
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
    rv_cadence_t audio={0};
    for (unsigned i=0; i<2; ++i) rv_put_le(r.latest.threats[i].ttc_ms_le,2,2500);
    unsigned mask=rv_alert_mask(&r,1000);
    if(mask!=3 || rv_chime_hz(&audio,mask,1000,false)!=1000 ||
       rv_chime_hz(&audio,mask,1001,true)!=0) return 6;
    rv_put_le(r.latest.threats[1].ttc_ms_le,2,2000);
    mask=rv_alert_mask(&r,2000);
    if(mask!=7 || rv_chime_hz(&audio,mask,2000,true)!=2000 ||
       rv_chime_hz(&audio,mask,127000,false) ||
       rv_chime_hz(&audio,mask,252000,true)!=2000) return 7;
    r.latest.weather_flags=8;
    if(rv_chime_hz(&audio,rv_alert_mask(&r,3000),3000,false)) return 8;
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
    /* Exercise an actual ICD-07 encode/decode, both directions and the
     * escalation edge. Measured on the local simulation clock, no RF. */
    for (unsigned i=0;i<2;++i) {
        roadvision_hazard_packet_t pkt = {
            .version=RV_PROTOCOL_VERSION, .session_le={42},
            .control=RV_CONTROL(RV_NOMINAL_FUSION,1), .seq_le={1},
        };
        rv_put_le(pkt.tx_us_le,8,1000);
        pkt.threats[0]=r.latest.threats[i];
        rv_put_le(pkt.threats[0].ttc_ms_le,2,1800);
        rv_put_le(pkt.threats[0].distance_dm_le,2,27);
        rv_receiver_t rx={0};
        rv_cadence_t onset={0};
        uint8_t wire[RV_PACKET_SIZE];
        if (!rv_packet_encode(wire,&pkt) || !rv_bind_session(&rx,42) ||
            !rv_receive(&rx,wire,sizeof wire,5000,42)) return 9;
        const uint64_t render_us = rx.last_rx_us + 1000;
        unsigned pair=rv_alert_mask(&rx,render_us);
        if ((pair&3u)!=(1u<<i) || rv_chime_hz(&onset,pair,render_us,true)!=2000 ||
            rv_chime_hz(&onset,rv_alert_mask(&rx,45000),45000,true)) return 10;
    }
    r.latest.weather_flags=0;
    r.latest.control=RV_CONTROL(RV_RADAR_BLOCKED,0);
    rv_put_le(r.latest.tx_us_le,8,1000);
    for(unsigned code=0;code<2;++code) {
        unsigned status=rv_maintenance_mask(&r,1100,1000,code);
        uint8_t tile[RV_TILE_BYTES];
        if (!status || rv_maintenance_mask(&r,1100,999,code) ||
            rv_maintenance_mask(&r,41000,1000,code) ||
            rv_chime_hz(&audio,status,1100,false)) return 11;
        rv_columns(tile,status,false);
        unsigned lit=0;
        for (unsigned i=0;i<RV_TILE_BYTES;++i) if(tile[i]) {
            if (i%8>1) return 12;
            lit++;
        }
        if(!lit) return 13;
    }
    return 0;
}
