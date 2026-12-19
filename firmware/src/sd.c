/* SPI2 SD v2, 512-byte logical sectors. No formatting or erase command. */
#include "board.h"
#include "diskio.h"
#ifdef TRAIL_APP
#include "app.h"
#define media_present app_card
#else
#define media_present card_present
#endif

static bool online, high_capacity, fault;
static void rate(uint32_t prescaler) {
    SPI2->CR1=0;
    SPI2->CR1=SPI_CR1_MSTR|SPI_CR1_SSM|SPI_CR1_SSI|prescaler;
    SPI2->CR1|=SPI_CR1_SPE;
}
static uint8_t transfer(uint8_t byte) {
    if (fault) return 0xff;
    unsigned guard=50000;
    while (!(SPI2->SR&SPI_SR_TXE)) if (!--guard) { fault=true; return 0xff; }
    *(__IO uint8_t *)&SPI2->DR=byte;
    while (!(SPI2->SR&SPI_SR_RXNE)) if (!--guard) { fault=true; return 0xff; }
    return *(__IO uint8_t *)&SPI2->DR;
}
static uint8_t read8(void) { return transfer(0xff); }
static void deselect(void) { pin(GPIOB,12,true); read8(); }
static bool ready(uint32_t limit) {
    uint32_t t=now();
    do {
        uint8_t b=read8();
        if (!media_present() || fault) return false;
        if (b==0xff) return true;
    } while (now()-t<limit);
    return false;
}
static bool select_card(void) {
    pin(GPIOB,12,false);
    read8();
    return ready(750);
}
static uint8_t command(uint8_t cmd,uint32_t arg) {
    deselect();
    if (!select_card()) return 0xff;
    transfer(0x40|cmd);
    for (int i=24;i>=0;i-=8) transfer((uint8_t)(arg>>i));
    transfer(cmd==0?0x95:cmd==8?0x87:1);
    for (unsigned i=0;i<12;i++) {
        uint8_t b=read8();
        if (!(b&0x80)) return b;
    }
    return 0xff;
}
DSTATUS disk_status(BYTE drv) {
    if (drv) return STA_NOINIT;
    if (!media_present()) { online=false; return STA_NODISK|STA_NOINIT; }
    return online && !fault ? 0 : STA_NOINIT;
}
DSTATUS disk_initialize(BYTE drv) {
    if (drv || !media_present()) return disk_status(drv);
    online=false; fault=false; high_capacity=false;
    gpio_mode(GPIOB,13,2,5); gpio_mode(GPIOB,14,2,5); gpio_mode(GPIOB,15,2,5);
    RCC->APB1RSTR|=RCC_APB1RSTR_SPI2RST;
    RCC->APB1RSTR&=~RCC_APB1RSTR_SPI2RST;
    rate(SPI_CR1_BR_2|SPI_CR1_BR_0); /* 24 MHz / 64 = 375 kHz */
    deselect(); delay_ms(5);
    for (unsigned i=0;i<12;i++) read8();
    uint32_t t=now();
    while (command(0,0)!=1) {
        if (fault || !media_present() || now()-t>200) goto end;
        delay_ms(4);
    }
    if (command(8,0x1aa)!=1) goto end;
    read8(); read8();
    if ((read8()&15)!=1 || read8()!=0xaa) goto end;
    t=now();
    for (;;) {
        if (command(55,0)>1) goto end;
        uint8_t r=command(41,1u<<30);
        if (!r) break;
        if (r!=1 || now()-t>2000) goto end;
        delay_ms(4);
    }
    if (command(58,0)) goto end;
    uint8_t ocr=read8(); read8(); read8(); read8();
    if (!(ocr&0x80)) goto end;
    high_capacity=!!(ocr&0x40);
    if (!high_capacity && command(16,512)) goto end;
    online=true;
end:
    deselect();
    if (online && !fault) rate(0); /* 12 MHz, SPI mode 0 */
    return disk_status(drv);
}
static uint32_t address(DWORD sector) { return high_capacity?sector:sector*512u; }
static DRESULT done(bool ok) {
    deselect();
    if (!ok || fault || !media_present()) {
        online=false;
        return media_present()?RES_ERROR:RES_NOTRDY;
    }
    return RES_OK;
}
DRESULT disk_read(BYTE drv,BYTE *buf,DWORD sector,UINT n) {
    if (drv || !buf || !n) return RES_PARERR;
    if (disk_status(drv)) return RES_NOTRDY;
    while (n--) {
        if (command(17,address(sector++))) return done(false);
        uint8_t token;
        uint32_t t=now();
        do {
            token=read8();
            if (fault || !media_present() || now()-t>300) return done(false);
        } while (token==0xff);
        if (token!=0xfe) return done(false);
        for (unsigned i=0;i<512;i++) *buf++=read8();
        read8(); read8(); /* SPI CRC is disabled after CMD0 */
    }
    return done(true);
}
DRESULT disk_write(BYTE drv,const BYTE *buf,DWORD sector,UINT n) {
    if (drv || !buf || !n) return RES_PARERR;
    if (disk_status(drv)) return RES_NOTRDY;
    bool multi=n>1;
    if (command(multi?25:24,address(sector))) return done(false);
    bool ok=true;
    while (n-- && ok) {
        if (!ready(750)) { ok=false; break; }
        transfer(multi?0xfc:0xfe);
        for (unsigned i=0;i<512;i++) transfer(*buf++);
        read8(); read8();
        uint8_t response=read8();
        ok=(response&0x1f)==5 && ready(750);
    }
    if (multi && media_present() && !fault) {
        if (!ready(750)) return done(false);
        transfer(0xfd);
        read8();
        if (!ready(750)) return done(false);
    }
    if (ok) ok=!command(13,0) && read8()==0; /* R2 status */
    return done(ok);
}
DRESULT disk_ioctl(BYTE drv,BYTE cmd,void *buf) {
    (void)buf;
    if (drv || cmd!=CTRL_SYNC) return RES_PARERR;
    if (disk_status(drv)) return RES_NOTRDY;
    return done(select_card());
}
