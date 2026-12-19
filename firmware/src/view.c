#include "view.h"
#include "tjpgd.h"
#include <string.h>
#ifdef STM32F407xx
#define CPU_ONLY __attribute__((section(".ccm"),aligned(8)))
#else
#define CPU_ONLY
#endif

#ifdef TRAIL_VIEW_TEST
uint8_t coverage[78][104];
#endif
static CPU_ONLY uint16_t pixels[LCD_HEIGHT][LCD_WIDTH];
static CPU_ONLY uint32_t scratch[1536];
enum { BG=0x08e4, WHITE=0xffff, MINT=0x66b6, AMBER=0xfe65, RED=0xf248 };
typedef struct { const uint8_t *p; size_t left; } Input;
static size_t input(JDEC *j,uint8_t *data,size_t len) {
    Input *stream=j->device;
    if (len>stream->left) len=stream->left;
    if (data) memcpy(data,stream->p,len);
    stream->p+=len; stream->left-=len;
    return len;
}
static int tile(JDEC *jd,void *data,JRECT *r) {
    (void)jd;
    if (r->right>=160 || r->bottom>=120 || r->right<r->left || r->bottom<r->top) return 0;
    const uint16_t *image=data;
    unsigned stride=r->right+1-r->left;
    /* 160x120 intermediate -> 104x78. Include all four corners, no crop. */
    for (unsigned y=r->top*77u/119u;y<78;y++) {
        unsigned sy=(y*119+38)/77;
        if (sy>r->bottom) break;
        if (sy<r->top) continue;
        for (unsigned x=r->left*103u/159u;x<104;x++) {
            unsigned sx=(x*159+51)/103;
            if (sx>r->right) break;
            if (sx>=r->left) {
                pixels[1+y][1+x]=image[(sy-r->top)*stride+sx-r->left];
#ifdef TRAIL_VIEW_TEST
                coverage[y][x]++;
#endif
            }
        }
    }
    return 1;
}
bool view_image(const Jpeg *frame) {
    if (!frame || !frame->data || !frame->size || frame->size>MAX_JPEG) return false;
    Input src={frame->data,frame->size};
    JDEC jd;
    if (jd_prepare(&jd,input,scratch,sizeof scratch,&src)!=JDR_OK ||
        jd.width!=frame->width || jd.height!=frame->height ||
        !((jd.width==320 && jd.height==240) || (jd.width==640 && jd.height==480))) return false;
    memset(pixels,0,sizeof pixels);
    return jd_decomp(&jd,tile,jd.width==320?1:2)==JDR_OK;
}
const uint16_t *view_pixels(void) { return &pixels[0][0]; }

/* Five-column glyphs. Low bit at top. */
static const uint8_t alphabet[][5]={
    {126,9,9,9,126},{127,73,73,73,54},{62,65,65,65,34},{127,65,65,34,28},
    {127,73,73,73,65},{127,9,9,9,1},{62,65,73,73,122},{127,8,8,8,127},
    {65,65,127,65,65},{32,64,65,63,1},{127,8,20,34,65},{127,64,64,64,64},
    {127,2,12,2,127},{127,2,4,8,127},{62,65,65,65,62},{127,9,9,9,6},
    {62,65,81,33,94},{127,9,25,41,70},{38,73,73,73,50},{1,1,127,1,1},
    {63,64,64,64,63},{31,32,64,32,31},{127,32,24,32,127},{99,20,8,20,99},
    {3,4,120,4,3},{97,81,73,69,67},
    {62,81,73,69,62},{0,66,127,64,0},{98,81,73,73,70},{34,65,73,73,54},
    {24,20,18,127,16},{39,69,69,69,57},{60,74,73,73,48},{1,113,9,5,3},
    {54,73,73,73,54},{6,73,73,41,30},{0,0,54,0,0},{0,0,64,0,0},
    {8,8,8,8,8},{32,16,8,4,2},{0,0,0,0,0}
};
static const char chars[]="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:.-/ ";
static void text(unsigned x,unsigned y,const char *s,uint16_t color) {
    for (;*s && x+5<=LCD_WIDTH && y+7<=LCD_HEIGHT;s++,x+=6) {
        const char *p=strchr(chars,*s);
        if (!p) continue;
        for (unsigned i=0;i<5;i++) for (unsigned j=0;j<7;j++)
            if (alphabet[p-chars][i]&(1u<<j)) pixels[y+j][x+i]=color;
    }
}
static void num(char *s,unsigned value,unsigned n) {
    while (n) { s[--n]=(char)('0'+value%10); value/=10; }
}
void view_status(const char *mode,uint16_t mv,bool usb,uint32_t sec,uint32_t count) {
    char time[]="00:00:00", supply[]="0.00 V", frames[]="000000 F";
    num(time,sec/3600,2); num(time+3,(sec/60)%60,2); num(time+6,sec%60,2);
    num(supply,mv/1000,1); num(supply+2,mv/10%100,2); num(frames,count,6);
    for (unsigned y=0;y<LCD_HEIGHT;y++) for (unsigned x=106;x<LCD_WIDTH;x++) pixels[y][x]=BG;
    text(110,5,mode,strcmp(mode,"REC")==0?RED:MINT);
    text(110,19,time,WHITE); text(110,31,frames,WHITE);
    text(110,48,usb?"SYS USB":"SYS",MINT);
    text(110,61,supply,mv<3400?AMBER:WHITE);
}
void view_notice(const char *title,const char *detail) {
    for (unsigned y=0;y<LCD_HEIGHT;y++) for (unsigned x=0;x<LCD_WIDTH;x++) pixels[y][x]=BG;
    text(8,10,"TRAIL 407",MINT);
    text(8,33,title,AMBER); text(8,55,detail,WHITE);
}
