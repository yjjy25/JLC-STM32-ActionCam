#include "recorder.h"
#include <string.h>

static uint16_t be16(const uint8_t *p) { return (uint16_t)((p[0]<<8) | p[1]); }
static void put16(uint8_t *p, uint16_t v) { p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8); }
static void put32(uint8_t *p, uint32_t v) {
    put16(p, (uint16_t)v);
    put16(p+2, (uint16_t)(v>>16));
}

bool jpeg_find(const uint8_t *s, size_t n, Jpeg *out) {
    if (!out) return false;
    *out=(Jpeg){0};
    if (!s || n<4 || n>MAX_JPEG) return false;
    size_t start=0;
    while (start+1<n && start<=31 && (s[start]!=0xff || s[start+1]!=0xd8)) ++start;
    if (start>31 || start+1>=n) return false;
    size_t i=start+2;
    uint16_t w=0, h=0;
    bool sos=false;
    while (i<n) {
        if (s[i++]!=0xff) {
            if (!sos) return false;
            continue;
        }
        while (i<n && s[i]==0xff) ++i;
        if (i==n) return false;
        unsigned m=s[i++];
        if (m==0xd9) {
            if (!sos || !w || !h) return false;
            *out=(Jpeg){s+start,(uint32_t)(i-start),w,h};
            return true;
        }
        if (sos) {
            if (m==0 || (m>=0xd0 && m<=0xd7)) continue;
            return false;
        }
        if (m==0 || m==0xd8 || i+2>n) return false;
        size_t len=be16(s+i);
        if (len<2 || len>n-i) return false;
        if (m==0xc0) {
            if (w || len<11 || s[i+2]!=8 || !s[i+7] || len!=8u+3u*s[i+7]) return false;
            h=be16(s+i+3); w=be16(s+i+5);
            if (!w || !h) return false;
        }
        if (m==0xda) {
            if (!w || len<8 || len!=6u+2u*s[i+2]) return false;
            sos=true;
        }
        i+=len;
    }
    return false;
}

static bool fail(Recorder *r) { r->failed=true; return false; }
static bool wr(Recorder *r,const void *p,uint32_t n) {
    if (r->failed || !r->io.write(r->io.ctx,p,n)) return fail(r);
    return true;
}
static bool seek(Recorder *r,uint32_t n) {
    if (r->failed || !r->io.seek(r->io.ctx,n)) return fail(r);
    return true;
}
static bool sync_file(Recorder *r) {
    if (r->failed || !r->io.sync(r->io.ctx)) return fail(r);
    return true;
}
static uint32_t gcd(uint32_t a,uint32_t b) {
    while (b) { uint32_t rem=a%b; a=b; b=rem; }
    return a;
}

/* AVI 1.0, one MJPG video stream. The average rate is derived from elapsed
   time and accepted frames. No audio stream or simulated frame duplication. */
static bool header(Recorder *r,uint32_t ms,bool indexed) {
    uint8_t b[AVI_HEADER]={0};
    uint32_t n=r->frames;
    if (!n) ms=100;
    if (ms==0 || ms>3600000u) return fail(r);
    uint32_t rate=n ? n*1000u : 1000u;
    uint32_t scale=ms, g=gcd(rate,scale);
    rate/=g; scale/=g;
    uint32_t bytes=r->end+(indexed ? 8+16*n : 0);
    uint32_t period=(uint32_t)(((uint64_t)scale*1000000u+rate/2)/rate);
    uint64_t bps=(uint64_t)(r->peak+9u)*rate/scale;
    memcpy(b,"RIFF",4); put32(b+4,bytes-8); memcpy(b+8,"AVI LIST",8);
    put32(b+16,192); memcpy(b+20,"hdrlavih",8); put32(b+28,56);
    put32(b+32,period); put32(b+36,bps>UINT32_MAX?UINT32_MAX:(uint32_t)bps);
    put32(b+44,indexed?0x10:0); put32(b+48,n); put32(b+56,1);
    put32(b+60,r->peak); put32(b+64,r->width); put32(b+68,r->height);
    memcpy(b+88,"LIST",4); put32(b+92,116); memcpy(b+96,"strlstrh",8);
    put32(b+104,56); memcpy(b+108,"vidsMJPG",8);
    put32(b+128,scale); put32(b+132,rate); put32(b+140,n);
    put32(b+144,r->peak); put32(b+148,UINT32_MAX);
    put16(b+160,r->width); put16(b+162,r->height);
    memcpy(b+164,"strf",4); put32(b+168,40); put32(b+172,40);
    put32(b+176,r->width); put32(b+180,r->height);
    put16(b+184,1); put16(b+186,24); memcpy(b+188,"MJPG",4);
    put32(b+192,(uint32_t)r->width*r->height*3u);
    memcpy(b+212,"LIST",4); put32(b+216,r->end-220); memcpy(b+220,"movi",4);
    return seek(r,0) && wr(r,b,sizeof b) && seek(r,bytes) && sync_file(r);
}

bool record_begin(Recorder *r,Sink io,uint16_t w,uint16_t h) {
    if (!r || !io.write || !io.seek || !io.sync || !w || !h || w>1600 || h>1200) return false;
    memset(r,0,sizeof *r);
    r->io=io; r->width=w; r->height=h; r->end=AVI_HEADER;
    r->open=header(r,0,false);
    return r->open;
}
bool record_frame(Recorder *r,const Jpeg *j) {
    if (!r || !r->open || r->failed || r->frames>=SEGMENT_FRAMES || !j ||
        !j->data || j->size<4 || j->size>MAX_JPEG || j->height!=r->height ||
        j->width!=r->width) return false;
    uint8_t chunk[8]={'0','0','d','c'};
    put32(chunk+4,j->size);
    if (!wr(r,chunk,8) || !wr(r,j->data,j->size) || ((j->size&1u) && !wr(r,"\0",1))) return false;
    r->sizes[r->frames++]=j->size;
    r->end+=8+j->size+(j->size&1u);
    if (j->size>r->peak) r->peak=j->size;
    return true;
}
bool record_checkpoint(Recorder *r,uint32_t ms) {
    return r && r->open && r->frames && !r->failed && header(r,ms,false);
}
bool record_finish(Recorder *r,uint32_t ms) {
    if (!r || !r->open || r->failed || !r->frames || !ms) return false;
    uint8_t buf[512]={'i','d','x','1'};
    put32(buf+4,r->frames*16);
    if (!wr(r,buf,8)) return false;
    uint32_t offset=4, used=0;
    for (uint32_t i=0;i<r->frames;++i) {
        uint8_t *e=buf+used;
        memcpy(e,"00dc",4); put32(e+4,0x10);
        put32(e+8,offset); put32(e+12,r->sizes[i]);
        offset+=8+r->sizes[i]+(r->sizes[i]&1u);
        used+=16;
        if (used==sizeof buf || i+1==r->frames) {
            if (!wr(r,buf,used)) return false;
            used=0;
        }
    }
    if (!header(r,ms,true)) return false;
    r->open=false;
    return true;
}
