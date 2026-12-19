#include "storage.h"
#include "ff.h"
#include "diskio.h"
#include <string.h>

static FATFS fs;
static FIL file;
static Recorder video;
static bool mounted, busy;
static char path[13];
static unsigned next;
static StoreResult last_io;
/* One frame can cross a cluster boundary. Reserve space for index/metadata. */
#define RESERVE_BYTES (MAX_JPEG+64u*1024u)

const char *storage_label(StoreResult s) {
    static const char *const names[]={"OK","NO CARD","CHECK FAT","CARD FULL","SD ERROR","IN USE",
                                     "NAME LIMIT","FRAME ERROR"};
    return (unsigned)s<sizeof names/sizeof *names?names[s]:"SD ERROR";
}
static StoreResult reason(FRESULT r) {
    if (r==FR_NOT_READY || (disk_status(0)&STA_NODISK)) return FS_NOCARD;
    if (r==FR_NO_FILESYSTEM) return FS_FORMAT;
    if (r==FR_DENIED) return FS_FULL;
    return FS_IO;
}
void storage_detach(void) {
    /* May run after removal. Unregister the volume without touching stale media. */
    f_mount(NULL,"",0);
    busy=mounted=false;
    video=(Recorder){0};
}
StoreResult storage_mount(void) {
    if (busy) return FS_BUSY;
    storage_detach();
    FRESULT r=f_mount(&fs,"",1);
    if (r!=FR_OK) return reason(r);
    mounted=true;
    return FS_OK;
}
StoreResult storage_space(void) {
    if (!mounted || (disk_status(0)&STA_NODISK)) return FS_NOCARD;
    FATFS *vol=NULL;
    DWORD free=0;
    FRESULT r=f_getfree("",&free,&vol);
    if (r!=FR_OK || !vol) return reason(r);
    uint64_t available=(uint64_t)free*vol->csize*512;
    return available>=RESERVE_BYTES?FS_OK:FS_FULL;
}
static StoreResult create(const char *ext) {
    if (busy) return FS_BUSY;
    StoreResult s=storage_space();
    if (s!=FS_OK) return s;
    while (next<1000000u) {
        unsigned n=next++;
        memcpy(path,"TC000000.",9);
        memcpy(path+9,ext,4);
        for (int i=7;i>=2;i--) { path[i]=(char)('0'+n%10); n/=10; }
        FRESULT r=f_open(&file,path,FA_WRITE|FA_CREATE_NEW);
        if (r==FR_EXIST) continue;
        if (r!=FR_OK) return reason(r);
        busy=true;
        last_io=FS_OK;
        return FS_OK;
    }
    return FS_LIMIT;
}
static bool write_bytes(void *ctx,const void *p,uint32_t n) {
    UINT written=0;
    FRESULT r=f_write(ctx,p,n,&written);
    if (r!=FR_OK || written!=n) {
        last_io=r==FR_OK?FS_FULL:reason(r);
        return false;
    }
    return true;
}
static bool seek_offset(void *ctx,uint32_t pos) {
    FIL *fp=ctx;
    FRESULT r=f_lseek(fp,pos);
    if (r!=FR_OK || f_tell(fp)!=pos) { last_io=reason(r); return false; }
    return true;
}
static bool sync_file(void *ctx) {
    FRESULT r=f_sync(ctx);
    if (r!=FR_OK) { last_io=reason(r); return false; }
    return true;
}
static StoreResult close_file(StoreResult state) {
    FRESULT r=f_close(&file);
    busy=false;
    if (r!=FR_OK) { mounted=false; return reason(r); }
    return state;
}
StoreResult storage_photo(const Jpeg *frame) {
    if (!frame || !frame->data || frame->size<4 || frame->size>MAX_JPEG) return FS_DATA;
    StoreResult s=create("JPG");
    if (s!=FS_OK) return s;
    if (!write_bytes(&file,frame->data,frame->size) || !sync_file(&file)) return close_file(last_io);
    return close_file(FS_OK);
}
StoreResult storage_begin(void) {
    StoreResult s=create("AVI");
    if (s!=FS_OK) return s;
    if (!record_begin(&video,(Sink){&file,write_bytes,seek_offset,sync_file},320,240))
        return close_file(last_io==FS_OK?FS_IO:last_io);
    return FS_OK;
}
StoreResult storage_append(const Jpeg *frame,uint32_t elapsed) {
    if (!busy || !video.open || video.failed) return FS_IO;
    StoreResult s=storage_space();
    if (s!=FS_OK) return s;
    if (!record_frame(&video,frame)) return last_io==FS_OK?FS_DATA:last_io;
    if (!(video.frames%10) && !record_checkpoint(&video,elapsed))
        return last_io==FS_OK?FS_IO:last_io;
    return FS_OK;
}
StoreResult storage_end(uint32_t elapsed) {
    if (!busy || !video.open) return FS_IO;
    if (disk_status(0)&STA_NODISK) { storage_detach(); return FS_NOCARD; }
    if (!video.frames && !video.failed) {
        video.open=false;
        StoreResult s=close_file(FS_OK);
        if (s!=FS_OK) return s;
        FRESULT r=f_unlink(path); /* Only a file we just created, without a frame. */
        return r==FR_OK?FS_OK:reason(r);
    }
    if (!record_finish(&video,elapsed?elapsed:1))
        return close_file(last_io==FS_OK?FS_IO:last_io);
    return close_file(FS_OK);
}
uint32_t storage_count(void) { return video.frames; }
const char *storage_file(void) { return path; }
