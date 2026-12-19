#ifndef TRAIL_CAMERA_H
#define TRAIL_CAMERA_H
#include "recorder.h"
typedef enum {
    CAM_OK, CAM_BUS, CAM_ID, CAM_TIMEOUT, CAM_DMA, CAM_OVERRUN, CAM_SIZE, CAM_JPEG
} CamStatus;
CamStatus camera_start(void);
CamStatus camera_size(bool vga);
CamStatus snapshot(Jpeg *frame);
const char *camera_error(CamStatus code);
void camera_sleep(void);
#endif
