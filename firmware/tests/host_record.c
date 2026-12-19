/* Build the very same recorder that runs on the STM32. */
#include "recorder.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { FILE *f; unsigned op, fail_at; } File;
static bool allowed(File *f) { return ++f->op != f->fail_at; }
static bool write_bytes(void *ctx,const void *p,uint32_t n) {
    File *f=ctx;
    return allowed(f) && (!f->f || fwrite(p,1,n,f->f)==n);
}
static bool seek_abs(void *ctx,uint32_t offset) {
    File *f=ctx;
    return allowed(f) && (!f->f || !fseek(f->f,(long)offset,SEEK_SET));
}
static bool flush(void *ctx) {
    File *f=ctx;
    return allowed(f) && (!f->f || !fflush(f->f));
}
static Sink sink(File *f) { return (Sink){f,write_bytes,seek_abs,flush}; }
static uint8_t storage[MAX_JPEG];
static void validate(const Jpeg *j) {
    Recorder r;
    File f={0};
    assert(!record_begin(NULL,sink(&f),320,240));
    assert(!record_begin(&r,(Sink){0},320,240));
    assert(!record_begin(&r,sink(&f),0,0));
    assert(record_begin(&r,sink(&f),320,240));
    assert(!record_finish(&r,100));
    Jpeg bad=*j;
    bad.width=640;
    assert(!record_frame(&r,&bad));
    assert(!record_frame(&r,NULL));
    for(unsigned k=0;k<SEGMENT_FRAMES;k++) assert(record_frame(&r,j));
    assert(!record_frame(&r,j));
    assert(record_finish(&r,60001));
    assert(!record_finish(&r,60001));
    assert(!record_frame(&r,j));
    /* Fail every single sink operation in turn, including header patch and sync. */
    unsigned ops=0;
    for(unsigned i=0;i==0 || i<=ops;i++) {
        f=(File){.fail_at=i};
        bool ok=record_begin(&r,sink(&f),320,240) && record_frame(&r,j) &&
                record_checkpoint(&r,100) && record_frame(&r,j) && record_finish(&r,200);
        if (!i) { assert(ok); ops=f.op; continue; }
        assert(!ok && r.failed && f.op==i);
        assert(!record_frame(&r,j) && !record_checkpoint(&r,200) && !record_finish(&r,200));
        assert(f.op==i);
    }
    printf("PASS segment=600, injected sink failures=%u\n",ops);
}
static void framing(const uint8_t *p,size_t n) {
    Jpeg j;
    assert(!jpeg_find(NULL,n,&j));
    assert(!jpeg_find(p,MAX_JPEG+1,&j));
    assert(!jpeg_find(p,n,NULL));
    for(size_t cut=0;cut<n;cut++) assert(!jpeg_find(p,cut,&j));
    uint8_t scratch[MAX_JPEG]={0};
    assert(n+32<MAX_JPEG);
    memcpy(scratch+32,p,n);
    assert(!jpeg_find(scratch,n+32,&j));
    assert(jpeg_find(scratch+1,n+31,&j));
    memcpy(scratch,p,n);
    scratch[4]=0xff; scratch[5]=0xff;
    assert(!jpeg_find(scratch,n,&j));
    const uint8_t empty[]={0xff,0xd8,0xff,0xd9};
    assert(!jpeg_find(empty,sizeof empty,&j));
    printf("PASS truncated prefixes rejected=%zu, SOI offset and bad lengths\n",n);
}
int main(int argc,char **argv) {
    assert(argc==3);
    unsigned n=(unsigned)strtoul(argv[1],NULL,10);
    unsigned ms=(unsigned)strtoul(argv[2],NULL,10);
    assert(n && n<=SEGMENT_FRAMES && ms>=n);
    File f={.f=fopen("SYNTH.AVI","wb+")};
    assert(f.f);
    Recorder rec;
    assert(record_begin(&rec,sink(&f),320,240));
    for(unsigned i=0;i<n;i++) {
        char path[32];
        snprintf(path,sizeof path,"F%04u.JPG",i);
        FILE *in=fopen(path,"rb");
        assert(in);
        memset(storage,0x3a,4);
        size_t len=fread(storage+4,1,MAX_JPEG-8,in);
        assert(feof(in) && !ferror(in));
        fclose(in);
        memset(storage+4+len,0,4);
        Jpeg j;
        assert(jpeg_find(storage,len+8,&j));
        assert(j.data==storage+4 && j.size==len && j.width==320 && j.height==240);
        if (i==0) { framing(j.data,j.size); validate(&j); }
        assert(record_frame(&rec,&j));
        if ((i+1)%10==0) assert(record_checkpoint(&rec,ms*(i+1)/n));
    }
    assert(record_finish(&rec,ms));
    assert(!fclose(f.f));
    printf("PASS AVI frames=%u, peak JPEG=%u bytes, simulated duration=%u ms\n",
           (unsigned)rec.frames,(unsigned)rec.peak,ms);
    return 0;
}
