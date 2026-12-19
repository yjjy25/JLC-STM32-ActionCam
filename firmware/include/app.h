#ifndef TRAIL_APP_H
#define TRAIL_APP_H
#include "recorder.h"
enum { REC=1u, MODE=2u, MODE_HOLD=4u, REMOVED=8u };
typedef struct {
    uint16_t held;
    uint8_t samples;
    bool last, stable, armed;
} Button;
typedef enum { CHECK, IDLE, RECORDING, NO_CARD, LOW_SYS, STANDBY, FAULT } Phase;
typedef struct {
    Phase state;
    bool photo;
    uint8_t bad;
    uint32_t last_action, segment, started, preview, total;
} App;
unsigned button_tick(Button *key,bool down,bool mode);
void app_init(App *app);
void app_poll(App *app,unsigned events);
/* Hardware boundary. Shared with the deterministic host test. */
uint32_t now(void);
bool app_card(void);
uint16_t app_mv(void);
void app_indicator(bool on);
void app_light(unsigned percent);
void app_notice(const char *msg,const char *detail);
void app_log(const char *msg);
void app_frame(const Jpeg *frame,const char *mode,uint32_t sec,uint32_t count);
#endif
