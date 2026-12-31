#include "field_guard.h"
#include <assert.h>
static int burst(void *bus, uint8_t reg, uint8_t *dst, size_t len) {
    uint8_t *src=bus;
    if ((reg!=0x2e || len!=2) && (reg!=0x30 || len!=20)) return -1;
    memcpy(dst,src+(reg-0x2e),len);
    return (int)len;
}

int main(void) {
    uint8_t bank[22]={0,20,0x78,[7]=8,[17]=0xf6,[18]=0x18};
    rv_fifo_t sample;
    rv_fifo_clock_t clock={0};
    assert(rv_fifo_read(burst,bank,32000,0,&clock,&sample));
    assert(sample.ticks==63000 && sample.accel[2]==8192);
    bank[17]=9; bank[18]=43; /* 2347, after rollover */
    assert(rv_fifo_read(burst,bank,32000,5000,&clock,&sample));
    assert(!rv_fifo_read(burst,bank,32000,10000,&clock,&sample));
    assert(!sample.accel[2] && clock.edge_us==5000);
    bank[1]=40;
    assert(!rv_fifo_read(burst,bank,32000,10000,&clock,&sample));
    assert(rv_vlp_channel(5180,20,140,10));
    assert(!rv_vlp_channel(5180,20,141,10) && !rv_vlp_channel(5180,20,140,11));
    /* Sweep every uint16 centre above the final listed WLAN channel, even at zero power. */
    for (uint32_t center=5826; center<=UINT16_MAX; ++center) {
        assert(!rv_vlp_channel(center,20,0,0));
    }
    uint8_t frame[76]={2,1,4,3,6,5,8,7,[8]=1,[12]=76,[16]=1,[28]=1,[32]=2,
        [40]=1,[44]=16,[50]=128,[51]=63,[64]=7,[68]=4,[72]=182,[74]=255,[75]=255};
    rv_points_t p;
    assert(rv_parse_oob(frame,sizeof frame,&p) && p.count==1 && !p.interference_known);
    assert(rv_side_db10(p.side)==182 && rv_side_db10(p.side+2)==-1);
    for (size_t n=0;n<sizeof frame;n++) assert(!rv_parse_oob(frame,n,&p) && !p.side);
    frame[64]=1; assert(!rv_parse_oob(frame,76,&p));
    frame[64]=7; frame[68]=5; assert(!rv_parse_oob(frame,76,&p));
    frame[68]=4; frame[51]=127; assert(!rv_parse_oob(frame,76,&p));
    frame[51]=63; frame[47]=255; assert(!rv_parse_oob(frame,76,&p));
    uint8_t diag[52]={2,1,4,3,6,5,8,7,[8]=1,[12]=52,[16]=1,[32]=1,
                      [40]=90,[44]=4,[48]=2};
    const rv_diagnostic_t abi={1,1,90,2};
    assert(rv_parse_diagnostics(diag,sizeof diag,&p,&abi) && p.interference);
    diag[48]=1;
    assert(rv_parse_diagnostics(diag,sizeof diag,&p,&abi) && p.interference_known && !p.interference);
    diag[40]=91;
    assert(!rv_parse_diagnostics(diag,sizeof diag,&p,&abi));
    assert(rv_hydro_risk(80,32,true) && !rv_hydro_risk(80,32,false));
    assert(!rv_hydro_risk(70,32,true));
    assert(!RV_INDIA_MASK(76999,79000,500,550,-300));
    assert(!RV_INDIA_MASK(77000,81001,500,550,-300));
    assert(!RV_INDIA_MASK(77000,81000,501,550,-300));
    assert(rv_channel(5180,20,false) && !rv_channel(5900,80,false));
    assert(rv_channel(0,0,true) && !rv_channel(5180,20,true));
    return 0;
}
