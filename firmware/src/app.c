#include "app.h"
#include "camera.h"
#include "storage.h"
#define LOW_MV 3300u
#define RESTART_MV 3500u

/* Called at 1 kHz even during blocking card writes. Held-at-reset keys are
   inhibited until a debounced release. MODE changes state only on release. */
unsigned button_tick(Button *k,bool down,bool mode) {
    if (down!=k->last) { k->last=down; k->samples=0; }
    if (k->samples<25) k->samples++;
    if (k->samples==25) {
        if (!down && !k->armed) { k->armed=true; k->stable=false; k->held=0; }
        if (k->armed && k->stable!=down) {
            k->stable=down;
            if (down) {
                k->held=0;
                if (!mode) return REC;
            } else if (mode) {
                return k->held>=1000?MODE_HOLD:MODE;
            }
        }
    }
    if (k->stable && k->held<60000) k->held++;
    return 0;
}
void app_init(App *a) { *a=(App){.state=CHECK}; }

static StoreResult finish(App *a) {
    StoreResult s=FS_OK;
    if (a->state==RECORDING) {
        s=storage_end(now()-a->segment);
        app_indicator(false);
        app_log(s==FS_OK?"SEGMENT CLOSED":storage_label(s));
        a->state=IDLE;
    }
    return s;
}
static void park(App *a,Phase state,const char *why) {
    /* The previous card may already be gone. Never sync onto a replacement. */
    StoreResult r=FS_OK;
    if (state!=NO_CARD && app_card()) r=finish(a);
    storage_detach();
    camera_sleep();
    app_indicator(false);
    a->state=state;
    if (r!=FS_OK) app_log("LAST SEGMENT UNSAVED");
    if (state==STANDBY) {
        app_notice("STANDBY","MODE TO WAKE");
        app_light(0);
    } else {
        app_light(state==LOW_SYS?10:35);
        app_notice(why,r!=FS_OK?"CHECK LAST FILE":state==LOW_SYS?"POWER THEN MODE":
                   state==NO_CARD?"INSERT FAT32 CARD":"MODE TO RETRY");
    }
}
static bool guard(App *a) {
    if (!app_card()) { park(a,NO_CARD,"CARD REMOVED"); return false; }
    if (app_mv()<=LOW_MV) { park(a,LOW_SYS,"LOW SYS"); return false; }
    return true;
}
static bool ok(App *a,StoreResult s) {
    if (s==FS_OK) return true;
    park(a,s==FS_NOCARD?NO_CARD:FAULT,storage_label(s));
    return false;
}
static void check(App *a) {
    app_light(45);
    app_notice("STARTING","CHECKING CARD");
    if (!guard(a) || !ok(a,storage_mount()) || !ok(a,storage_space()) || !guard(a)) return;
    app_notice("STARTING","CHECKING SENSOR");
    CamStatus status=camera_start();
    if (status!=CAM_OK) { park(a,FAULT,camera_error(status)); return; }
    if (!guard(a)) return;
    a->state=IDLE; a->bad=0; a->total=0;
    a->last_action=now(); a->preview=now()-500;
    app_log("READY");
}
static void photo(App *a) {
    app_indicator(true);
    app_notice("PHOTO","640 X 480");
    CamStatus status=camera_size(true);
    Jpeg frame;
    if (status==CAM_OK) {
        for (unsigned i=0;i<3;i++) {
            if (!guard(a)) return;
            status=snapshot(&frame);
            if (status==CAM_OK) break;
        }
    }
    if (status!=CAM_OK) { park(a,FAULT,camera_error(status)); return; }
    if (!guard(a) || !ok(a,storage_photo(&frame))) return;
    app_log(storage_file());
    app_frame(&frame,"SAVED",0,1);
    app_indicator(false);
    status=camera_size(false);
    if (status!=CAM_OK) { park(a,FAULT,camera_error(status)); return; }
    a->preview=now(); a->last_action=now();
}
static bool begin(App *a) {
    if (!guard(a) || !ok(a,storage_begin())) return false;
    a->state=RECORDING;
    a->segment=now(); a->bad=0;
    app_log(storage_file()); app_indicator(true);
    return true;
}
static void capture(App *a) {
    Jpeg j;
    CamStatus status=snapshot(&j);
    if (!guard(a)) return;
    if (status!=CAM_OK) {
        app_log(camera_error(status));
        if (++a->bad>=3) park(a,FAULT,camera_error(status));
        return;
    }
    a->bad=0;
    if (a->state==RECORDING) {
        if (!ok(a,storage_append(&j,now()-a->segment))) return;
        a->total++;
        if (now()-a->preview>=500 || a->total==1) {
            a->preview=now();
            app_frame(&j,"REC",(now()-a->started)/1000,a->total);
        }
        if (storage_count()>=SEGMENT_FRAMES) {
            if (ok(a,finish(a))) begin(a);
        }
    } else {
        app_frame(&j,a->photo?"PHOTO":"VIDEO",0,0);
        a->preview=now();
    }
}
void app_poll(App *a,unsigned e) {
    if (a->state==LOW_SYS) {
        if ((e&(MODE|MODE_HOLD)) && app_mv()>=RESTART_MV) a->state=CHECK;
        return;
    }
    if (a->state==STANDBY) {
        if (e&(MODE|MODE_HOLD)) a->state=CHECK;
        return;
    }
    if (!app_card() || (e&REMOVED)) {
        if (a->state!=NO_CARD) park(a,NO_CARD,"NO CARD");
        if (app_mv()<=LOW_MV) park(a,LOW_SYS,"LOW SYS");
        return;
    }
    if (app_mv()<=LOW_MV) { park(a,LOW_SYS,"LOW SYS"); return; }
    if (a->state==NO_CARD) { a->state=CHECK; return; }
    if (a->state==FAULT) {
        if (e&(MODE|MODE_HOLD)) a->state=CHECK;
        return;
    }
    if (a->state==CHECK) { check(a); return; }
    if (a->state==RECORDING) {
        if (e&REC) {
            if (!ok(a,finish(a))) return;
            a->last_action=now(); a->preview=now();
            app_notice(a->total?"SAVED":"CANCELED",a->total?storage_file():"NO FRAMES");
            return;
        }
        if (now()-a->started>=24u*3600u*1000u) {
            park(a,STANDBY,"TIME LIMIT"); return;
        }
        capture(a);
        return;
    }
    if ((e&MODE_HOLD) || (!e && now()-a->last_action>=60000)) {
        park(a,STANDBY,"STANDBY"); return;
    }
    if (e) { a->last_action=now(); app_light(45); }
    if (e&MODE) {
        a->photo=!a->photo;
        a->preview=now()-500;
    } else if (e&REC) {
        if (a->photo) photo(a);
        else if (begin(a)) { a->started=now(); a->total=0; capture(a); }
        return;
    }
    if (now()-a->last_action>=15000) app_light(12);
    if (now()-a->preview>=250) capture(a);
}
