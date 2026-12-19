#ifndef TRAIL_STORAGE_H
#define TRAIL_STORAGE_H
#include "recorder.h"
typedef enum { FS_OK, FS_NOCARD, FS_FORMAT, FS_FULL, FS_IO, FS_BUSY, FS_LIMIT, FS_DATA } StoreResult;
StoreResult storage_mount(void);
void storage_detach(void);
StoreResult storage_space(void);
StoreResult storage_photo(const Jpeg *frame);
StoreResult storage_begin(void);
StoreResult storage_append(const Jpeg *frame,uint32_t elapsed);
StoreResult storage_end(uint32_t elapsed);
uint32_t storage_count(void);
const char *storage_file(void);
const char *storage_label(StoreResult status);
#endif
