/* Read-only board bring-up. Mount and count free clusters, never create a file. */
#include "board.h"
#include "storage.h"
int main(void) {
    board_init();
    log_text("TRAIL 407 / SD PROBE / no media writes\r\n");
    for (;;) {
        log_text("PD8="); log_num(level(GPIOD,8)); log_text(" ");
        StoreResult s=FS_NOCARD;
        if (system_mv()<3300) { log_text("LOW SYS\r\n"); delay_ms(2000); continue; }
        if (card_present()) {
            s=storage_mount();
            if (s==FS_OK) s=storage_space();
            storage_detach();
        }
        log_text(storage_label(s)); log_text("\r\n");
        led(s==FS_OK); delay_ms(2000); led(false);
    }
}
