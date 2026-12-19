/* Sensor-only bring-up target. No card writes, LCD or battery control. */
#include "board.h"
#include "camera.h"
int main(void) {
    board_init();
    log_text("TRAIL 407 / PROBE / no media writes\r\n");
    for (;;) {
        uint16_t mv=system_mv();
        log_text("SYS mV "); log_num(mv); log_text(usb_good()?" USB\r\n":" BAT?\r\n");
        if (mv<3300) { log_text("LOW SYS\r\n"); delay_ms(1500); continue; }
        CamStatus status=camera_start();
        for (unsigned i=0;i<8 && status==CAM_OK;i++) {
            if (i==4) status=camera_size(true);
            Jpeg frame;
            if (status==CAM_OK) status=snapshot(&frame);
            if (status==CAM_OK) {
                led(true);
                log_num(frame.width); log_text("x"); log_num(frame.height);
                log_text(" JPEG bytes "); log_num(frame.size); log_text("\r\n");
                delay_ms(60); led(false);
            }
        }
        log_text(camera_error(status)); log_text("\r\n");
        camera_sleep(); delay_ms(2000);
    }
}
