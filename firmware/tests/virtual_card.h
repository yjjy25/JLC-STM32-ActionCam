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
