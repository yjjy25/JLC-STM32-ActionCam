/* In-memory SD stand-in: never opens a physical volume. */
#include "storage.h"
#include "diskio.h"
#include "ff.h"
#include <stdio.h>
#include <assert.h>
#include <string.h>

enum { SECTORS=16384, FAT=64, ROOT=1+2*FAT, FIRST=ROOT+32 };
static BYTE disk[SECTORS][512];
static bool inserted, broken;
static unsigned writes;
DSTATUS disk_initialize(BYTE p) { return disk_status(p); }
DSTATUS disk_status(BYTE p) { return (p || !inserted)?STA_NODISK|STA_NOINIT:0; }
DRESULT disk_read(BYTE p,BYTE *data,DWORD off,UINT n) {
    if (disk_status(p) || off>=SECTORS || n>SECTORS-off || !n) return RES_ERROR;
    memcpy(data,disk[off],512*n);
    return RES_OK;
}
DRESULT disk_write(BYTE p,const BYTE *data,DWORD off,UINT n) {
    writes++;
    if (broken || disk_status(p) || off>=SECTORS || n>SECTORS-off || !n) return RES_ERROR;
    memcpy(disk[off],data,512*n);
    return RES_OK;
}
DRESULT disk_ioctl(BYTE p,BYTE op,void *dst) {
    (void)dst;
    return !disk_status(p) && op==CTRL_SYNC?RES_OK:RES_ERROR;
}
static void le(BYTE *dst,uint16_t n) { dst[0]=(BYTE)n; dst[1]=(BYTE)(n>>8); }
static void new_image(unsigned free_sectors) {
    memset(disk,0,sizeof disk);
    BYTE *b=disk[0];
    b[0]=0xeb; b[1]=0x3c; b[2]=0x90;
    memcpy(b+3,"TRAIL407",8);
    le(b+11,512); b[13]=1; le(b+14,1); b[16]=2;
    le(b+17,512); le(b+19,SECTORS); b[21]=0xf8; le(b+22,FAT);
    le(b+24,32); le(b+26,2); b[36]=0x80; b[38]=0x29;
    memcpy(b+43,"TRAIL407   FAT16   ",19);
    le(b+510,0xaa55);
    for (unsigned i=0;i<2;i++) {
        unsigned first=1+i*FAT;
        le(disk[first],0xfff8); le(disk[first]+2,0xffff);
        for (unsigned k=2+free_sectors;k<2+SECTORS-FIRST;k++)
            le(&disk[first+k/256][(k%256)*2],0xfff7); /* reserved as bad in this test */
    }
}
static uint8_t jpeg[MAX_JPEG];
int main(void) {
    FILE *src=fopen("F0000.JPG","rb");
    assert(src);
    size_t len=fread(jpeg,1,sizeof jpeg,src);
    fclose(src);
    Jpeg j;
    assert(jpeg_find(jpeg,len,&j));
    assert(storage_mount()==FS_NOCARD);
    inserted=true;
    assert(storage_mount()==FS_FORMAT && writes==0);
    new_image(SECTORS-FIRST);
    assert(storage_mount()==FS_OK);
    assert(storage_photo(&j)==FS_OK && !strcmp(storage_file(),"TC000000.JPG"));
    assert(storage_begin()==FS_OK && !strcmp(storage_file(),"TC000001.AVI"));
    assert(storage_photo(&j)==FS_BUSY && storage_mount()==FS_BUSY);
    for (unsigned i=1;i<=37;i++) assert(storage_append(&j,i*125)==FS_OK);
    assert(storage_count()==37 && storage_end(4625)==FS_OK);
    assert(storage_begin()==FS_OK && storage_end(10)==FS_OK);
    FILINFO info;
    assert(f_stat("TC000002.AVI",&info)==FR_NO_FILE);
    /* Preserve the next filename. FA_CREATE_NEW must skip it. */
    FIL f;
    UINT n;
    assert(f_open(&f,"TC000003.JPG",FA_CREATE_NEW|FA_WRITE)==FR_OK);
    assert(f_write(&f,"keep",4,&n)==FR_OK && n==4 && f_close(&f)==FR_OK);
    assert(storage_photo(&j)==FS_OK && !strcmp(storage_file(),"TC000004.JPG"));
    storage_detach();
    FILE *out=fopen("virtual.img","wb");
    assert(out && fwrite(disk,1,sizeof disk,out)==sizeof disk && !fclose(out));
    puts("PASS FAT16: no card, invalid filesystem, photo, video, empty segment, filename collision");
    assert(storage_mount()==FS_OK && storage_begin()==FS_OK);
    assert(storage_append(&j,100)==FS_OK);
    inserted=false;
    unsigned before=writes;
    assert(storage_append(&j,200)==FS_NOCARD && storage_end(200)==FS_NOCARD);
    assert(before==writes);
    inserted=true;
    new_image(355);
    assert(storage_mount()==FS_OK && storage_begin()==FS_OK);
    unsigned frames=0;
    StoreResult state;
    while ((state=storage_append(&j,100*(frames+1)))==FS_OK && frames<15) frames++;
    assert(frames>0 && frames<15 && state==FS_FULL);
    assert(storage_end(100*frames)==FS_OK && storage_space()==FS_FULL);
    assert(f_stat(storage_file(),&info)==FR_OK && info.fsize>len);
    printf("PASS reserve: stopped at %u frame(s) with space for idx1\n",frames);
    storage_detach();
    new_image(SECTORS-FIRST);
    assert(storage_mount()==FS_OK && storage_begin()==FS_OK);
    broken=true;
    assert(storage_append(&j,100)==FS_IO);
    assert(storage_end(200)==FS_IO);
    storage_detach();
    broken=false;
    assert(storage_mount()==FS_OK && storage_photo(&j)==FS_OK);
    puts("PASS removal: no writes after unplug, fault latch and remount");
    return 0;
}
