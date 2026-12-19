#include "app.h"
#include "camera.h"
#include "virtual_card.h"

static uint32_t time_ms;
static uint16_t volts=3720;
static bool vga, light, indicator, skip;
static CamStatus cam_error;
static Jpeg small, big;
static App app;
static uint8_t pictures[2][MAX_JPEG];
uint32_t now(void) { return time_ms; }
bool app_card(void) { return inserted; }
uint16_t app_mv(void) { return volts; }
void app_indicator(bool on) { indicator=on; }
void app_light(unsigned percent) { light=percent>0; }
void app_notice(const char *a,const char *b) { assert(a && b); }
void app_log(const char *msg) { assert(msg); }
void app_frame(const Jpeg *j,const char *mode,uint32_t sec,uint32_t count) {
    (void)sec; (void)count;
    assert(j->size && mode);
}
CamStatus camera_start(void) { vga=false; time_ms+=200; return cam_error; }
CamStatus camera_size(bool flag) { vga=flag; time_ms+=160; return CAM_OK; }
void camera_sleep(void) { vga=false; }
CamStatus snapshot(Jpeg *j) {
    time_ms+=100;
    *j=vga?big:small;
    if (skip) { inserted=false; skip=false; }
    return cam_error;
}
const char *camera_error(CamStatus code) { (void)code; return "SENSOR"; }
static void step(unsigned event,Phase phase) {
    app_poll(&app,event);
    if (app.state!=phase) fprintf(stderr,"line state got %u expected %u\n",app.state,phase);
    assert(app.state==phase);
}
static void load(const char *name,Jpeg *j,unsigned index) {
    FILE *src=fopen(name,"rb");
    assert(src);
    size_t n=fread(pictures[index],1,MAX_JPEG,src);
    assert(!fclose(src));
    assert(jpeg_find(pictures[index],n,j));
}
static unsigned key(Button *b,bool down,bool mode,unsigned samples) {
    unsigned count=0,ev=0;
    while (samples--) {
        unsigned e=button_tick(b,down,mode);
        if (e) { count++; ev=e; }
    }
    assert(count<=1);
    return ev;
}
static void key_test(void) {
    Button k={0},m={0};
    assert(!key(&k,true,false,2500));
    assert(!key(&k,false,false,100));
    for (unsigned i=0;i<5;i++) { assert(!key(&k,true,false,17)); assert(!key(&k,false,false,7)); }
    assert(key(&k,true,false,3000)==REC);
    assert(!key(&k,false,false,50));
    assert(!key(&m,false,true,50));
    assert(!key(&m,true,true,500));
    assert(key(&m,false,true,120)==MODE);
    assert(!key(&m,true,true,1220));
    assert(key(&m,false,true,120)==MODE_HOLD);
    puts("PASS boot hold, bounce, REC once, MODE short/long");
}
static uint32_t u32(const uint8_t *p) {
    return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void check_video(const char *name,unsigned frames) {
    FIL f; UINT got;
    uint8_t header[224];
    assert(f_open(&f,name,FA_READ)==FR_OK);
    assert(f_read(&f,header,sizeof header,&got)==FR_OK && got==sizeof header);
    assert(u32(header+4)+8==f_size(&f) && u32(header+48)==frames && u32(header+44)==16);
    assert(f_close(&f)==FR_OK);
}
int main(void) {
    load("QVGA.JPG",&small,0);
    load("VGA.JPG",&big,1);
    key_test();
    new_image(SECTORS-FIRST);
    app_init(&app);
    step(REC,NO_CARD);
    inserted=true;
    step(REC,CHECK);
    step(REC,IDLE);
    assert(writes==0);
    step(MODE,IDLE);
    assert(app.photo);
    step(REC,IDLE);
    FILINFO fi;
    assert(!vga && !indicator && f_stat("TC000000.JPG",&fi)==FR_OK && fi.fsize==big.size);
    step(MODE,IDLE);
    assert(!app.photo);
    time_ms=UINT32_MAX-150;
    step(REC,RECORDING);
    assert(indicator);
    step(MODE,RECORDING);
    assert(!app.photo && app.total==2);
    for (unsigned i=2;i<603;i++) step(0,RECORDING);
    assert(app.total==603 && storage_count()==3);
    step(REC,IDLE);
    check_video("TC000001.AVI",600); check_video("TC000002.AVI",3);
    printf("PASS photo=%lu bytes, 603 frames split 600+3, millis wrap, REC stop\n",
           (unsigned long)fi.fsize);
    new_image(SECTORS-FIRST);
    step(REMOVED,NO_CARD); step(0,CHECK); step(0,IDLE);
    step(REC,RECORDING); step(0,RECORDING);
    volts=3300; step(REC,LOW_SYS);
    assert(!indicator);
    unsigned count=writes;
    volts=3499; step(MODE,LOW_SYS);
    volts=3600; step(REC,LOW_SYS);
    assert(writes==count);
    step(MODE,CHECK); step(0,IDLE);
    check_video("TC000003.AVI",2);
    puts("PASS low SYS closes indexed file, 3.5 V + manual MODE required for retry");
    step(REC,RECORDING);
    cam_error=CAM_TIMEOUT;
    step(0,RECORDING); step(0,RECORDING); step(0,FAULT);
    assert(!indicator);
    cam_error=CAM_OK;
    step(REC,FAULT); step(MODE,CHECK); step(0,IDLE);
    check_video("TC000004.AVI",1);
    step(REC,RECORDING);
    count=writes; skip=true;
    step(0,NO_CARD);
    assert(writes==count && !indicator);
    inserted=true; step(0,CHECK); step(0,IDLE);
    step(MODE_HOLD,STANDBY); assert(!light);
    step(REC,STANDBY); step(MODE,CHECK); step(0,IDLE);
    time_ms+=60000; step(0,STANDBY);
    assert(!light);
    puts("PASS 3 timeouts, removal during capture, no automatic restart, standby");
    new_image(355);
    step(MODE,CHECK); step(0,IDLE);
    step(REC,RECORDING);
    for (unsigned i=0;i<20 && app.state==RECORDING;i++) app_poll(&app,0);
    assert(app.state==FAULT && !indicator && app.total>0 && app.total<20);
    assert(storage_mount()==FS_OK);
    check_video("TC000006.AVI",app.total);
    puts("PASS nearly full card retains readable indexed frames");
    return 0;
}
