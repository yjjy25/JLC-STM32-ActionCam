#include "board.h"
#include "camera.h"
#include "tables.h"

static bool large;
static uint32_t capture[MAX_JPEG/4] __attribute__((section(".dma"),aligned(4)));
static void scl(bool high) { pin(GPIOB,10,high); delay_us(4); }
static void sda(bool high) { pin(GPIOB,11,high); delay_us(4); }
static void start(void) { sda(true); scl(true); sda(false); scl(false); }
static void stop(void) { sda(false); scl(true); sda(true); }
static bool send(uint8_t byte) {
    for (unsigned bit=128;bit;bit>>=1) {
        sda((byte & bit)!=0);
        scl(true); scl(false);
    }
    sda(true); scl(true);
    bool ack=!level(GPIOB,11) && level(GPIOB,10);
    scl(false);
    return ack;
}
static bool write_reg(uint8_t reg,uint8_t data) {
    start();
    bool ok=send(0x60) && send(reg) && send(data);
    stop();
    return ok;
}
static bool read_reg(uint8_t reg,uint8_t *data) {
    start();
    bool ok=send(0x60) && send(reg);
    stop();
    if (!ok) return false;
    start();
    if (!send(0x61)) { stop(); return false; }
    uint8_t v=0;
    sda(true);
    for (unsigned i=0;i<8;i++) {
        scl(true); v=(uint8_t)((v<<1)|level(GPIOB,11)); scl(false);
    }
    scl(true); scl(false); stop();
    *data=v;
    return true;
}
static bool list(const uint8_t table[][2]) {
    for (unsigned i=0;table[i][0] || table[i][1];i++)
        if (!write_reg(table[i][0],table[i][1])) return false;
    return true;
}
static bool dsp(uint8_t reg,uint8_t value) {
    return write_reg(BANK_SEL,BANK_DSP) && write_reg(reg,value);
}
CamStatus camera_size(bool vga) {
    /* CIF input is 400x296, SVGA is 800x600. Registers use 4-pixel units. */
    uint8_t w=vga?160:80, h=vga?120:60;
    if (!dsp(R_BYPASS,1) ||
        !list(vga?ov2640_settings_to_svga:ov2640_settings_to_cif) ||
        !dsp(ZMOW,w) || !write_reg(ZMOH,h) || !write_reg(ZMHH,0) ||
        !write_reg(BANK_SEL,BANK_SENSOR) || !write_reg(CLKRC,0) ||
        !dsp(R_DVP_SP,8) || !write_reg(R_BYPASS,0)) return CAM_BUS;
    delay_ms(12);
    if (!list(ov2640_settings_jpeg3) || !dsp(QS,vga?16:14)) return CAM_BUS;
    large=vga;
    delay_ms(160);
    return CAM_OK;
}
void camera_sleep(void) {
    DCMI->CR=0;
    pin(GPIOD,11,false);
    pin(GPIOA,8,false);
    gpio_mode(GPIOA,8,1,0);
}
CamStatus camera_start(void) {
    GPIOD->OTYPER|=BIT(11);
    pin(GPIOD,11,false); gpio_mode(GPIOD,11,1,0);
    GPIOB->OTYPER|=BIT(10)|BIT(11);
    pin(GPIOB,10,true); pin(GPIOB,11,true);
    gpio_mode(GPIOB,10,1,0); gpio_mode(GPIOB,11,1,0);
    gpio_mode(GPIOA,4,2,13); gpio_mode(GPIOA,6,2,13);
    for (unsigned n=6;n<=9;n++) gpio_mode(GPIOB,n,2,13);
    for (unsigned n=6;n<=9;n++) gpio_mode(GPIOC,n,2,13);
    gpio_mode(GPIOC,11,2,13);
    gpio_mode(GPIOA,8,2,0);
    delay_ms(12); pin(GPIOD,11,true); delay_ms(30);
    if (!level(GPIOB,10) || !level(GPIOB,11) ||
        !write_reg(BANK_SEL,BANK_SENSOR) || !write_reg(COM7,COM7_SRST)) return CAM_BUS;
    delay_ms(30);
    uint8_t pid,ver;
    if (!write_reg(BANK_SEL,BANK_SENSOR) || !read_reg(REG_PID,&pid) ||
        !read_reg(REG_VER,&ver)) return CAM_BUS;
    log_text("OV PID decimal "); log_num(pid); log_text("/"); log_num(ver); log_text("\r\n");
    if (pid!=0x26 || (ver!=0x41 && ver!=0x42)) return CAM_ID;
    if (!list(ov2640_settings_cif)) return CAM_BUS;
    return camera_size(false);
}

static bool stop_dma(void) {
    DMA2_Stream1->CR&=~DMA_SxCR_EN;
    uint32_t t=now();
    while (DMA2_Stream1->CR&DMA_SxCR_EN) if (now()-t>4) return false;
    __DSB();
    return true;
}
CamStatus snapshot(Jpeg *j) {
    if (!j) return CAM_JPEG;
    *j=(Jpeg){0};
    DMA_Stream_TypeDef *d=DMA2_Stream1;
    DCMI->CR=0;
    if (!stop_dma()) return CAM_DMA;
    RCC->AHB2RSTR|=RCC_AHB2RSTR_DCMIRST;
    RCC->AHB2RSTR&=~RCC_AHB2RSTR_DCMIRST;
    DMA2->LIFCR=DMA_LIFCR_CFEIF1|DMA_LIFCR_CDMEIF1|DMA_LIFCR_CTEIF1|
                DMA_LIFCR_CHTIF1|DMA_LIFCR_CTCIF1;
    d->PAR=(uint32_t)&DCMI->DR;
    d->M0AR=(uint32_t)capture;
    d->NDTR=MAX_JPEG/4;
    d->FCR=0;
    d->CR=DMA_SxCR_CHSEL_0|DMA_SxCR_PL|DMA_SxCR_MSIZE_1|DMA_SxCR_PSIZE_1|DMA_SxCR_MINC;
    DCMI->CR=DCMI_CR_CM|DCMI_CR_JPEG|(PCLK_RISING?DCMI_CR_PCKPOL:0u)|
             (VSYNC_HIGH?DCMI_CR_VSPOL:0u);
    __DSB();
    d->CR|=DMA_SxCR_EN;
    DCMI->CR|=DCMI_CR_ENABLE;
    DCMI->CR|=DCMI_CR_CAPTURE;
    uint32_t t=now();
    CamStatus result=CAM_TIMEOUT;
    while (now()-t<750) {
        uint32_t ris=DCMI->RISR;
        if (ris&(DCMI_RIS_OVR_RIS|DCMI_RIS_ERR_RIS)) { result=CAM_OVERRUN; break; }
        if (DMA2->LISR&(DMA_LISR_TEIF1|DMA_LISR_DMEIF1)) { result=CAM_DMA; break; }
        if (!d->NDTR) { result=CAM_SIZE; break; }
        if ((ris&DCMI_RIS_FRAME_RIS) && !(DCMI->SR&DCMI_SR_FNE)) {
            /* In snapshot/JPEG mode the DC block can pad the last word. */
            delay_us(4);
            result=CAM_OK;
            break;
        }
    }
    DCMI->CR=0;
    if (!stop_dma()) return CAM_DMA;
    if (result!=CAM_OK) return result;
    if (!d->NDTR) return CAM_SIZE;
    size_t n=MAX_JPEG-4*d->NDTR;
    if (!jpeg_find((uint8_t *)capture,n,j)) return CAM_JPEG;
    if (j->width!=(large?640:320) || j->height!=(large?480:240)) return CAM_SIZE;
    return CAM_OK;
}
const char *camera_error(CamStatus code) {
    static const char *const msg[]={"OK","SCCB","SENSOR ID","FRAME TIMEOUT","DMA",
                                   "DCMI OVERRUN","FRAME SIZE","BAD JPEG"};
    return (unsigned)code<sizeof msg/sizeof *msg?msg[code]:"CAMERA";
}
