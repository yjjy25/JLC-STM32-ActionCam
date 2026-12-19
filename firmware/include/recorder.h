#ifndef TRAIL_RECORDER_H
#define TRAIL_RECORDER_H
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>

/* One segment fits inside FAT32 even at the maximum JPEG size. */
enum { SEGMENT_FRAMES = 600, MAX_JPEG = 96 * 1024, AVI_HEADER = 224 };

typedef struct {
    void *ctx;
    bool (*write)(void *ctx, const void *bytes, uint32_t count);
    bool (*seek)(void *ctx, uint32_t offset);
    bool (*sync)(void *ctx);
} Sink;

typedef struct {
    Sink io;
    uint16_t width, height;
    uint32_t frames, peak, end, sizes[SEGMENT_FRAMES];
    bool open, failed;
} Recorder;

typedef struct {
    const uint8_t *data;
    uint32_t size;
    uint16_t width, height;
} Jpeg;

/* Locate one complete 8-bit baseline scan within a word-aligned DCMI buffer.
   This is a framing check. Only a decoder can verify the whole image. */
bool jpeg_find(const uint8_t *src, size_t bytes, Jpeg *out);
bool record_begin(Recorder *r, Sink io, uint16_t w, uint16_t h);
bool record_frame(Recorder *r, const Jpeg *frame);
bool record_checkpoint(Recorder *r, uint32_t elapsed_ms);
bool record_finish(Recorder *r, uint32_t elapsed_ms);
#endif
