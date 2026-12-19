#include "app.h"
#include "board.h"
#include "view.h"
#include "storage.h"

static volatile unsigned pending;
static volatile bool listening;
static volatile uint16_t inserted_time;
static Button rec, mode;
static uint16_t supply;
static uint32_t last_voltage;

/* Only sample digital inputs here. All SPI, file and camera work is in main. */
void app_irq(void) {
    if (!listening) return;
    pending|=button_tick(&rec,key_rec(),false);
    pending|=button_tick(&mode,key_mode(),true);
    if (card_present()) {
        if (inserted_time<250) inserted_time++;
    } else {
        if (inserted_time) pending|=REMOVED;
        inserted_time=0;
    }
}
bool app_card(void) { return inserted_time>=250 && !(pending&REMOVED); }
uint16_t app_mv(void) {
    if (now()-last_voltage>=40 || !supply) {
        supply=system_mv();
        last_voltage=now();
    }
    return supply;
}
void app_indicator(bool on) { led(on); }
void app_light(unsigned percent) { lcd_brightness(percent); }
void app_log(const char *msg) { log_text(msg); log_text("\r\n"); }
void app_notice(const char *msg,const char *detail) {
    log_text(msg); log_text(" / "); app_log(detail);
    view_notice(msg,detail); lcd_show();
}
void app_frame(const Jpeg *frame,const char *mode_name,uint32_t sec,uint32_t count) {
    if (view_image(frame)) view_status(mode_name,app_mv(),usb_good(),sec,count);
    else { view_notice("PREVIEW FAILED",mode_name); app_log("THUMBNAIL ERROR"); }
    lcd_show();
}
int main(void) {
    board_init();
    app_log("TRAIL 407 R1 / NO AUDIO / FAT");
    App app;
    app_init(&app);
    listening=true;
    lcd_init();
    for (;;) {
        __disable_irq();
        unsigned events=pending;
        pending=0;
        __enable_irq();
        app_poll(&app,events);
        if (app.state!=RECORDING) __WFI();
    }
}
