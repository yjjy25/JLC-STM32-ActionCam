/* Waveshare 0.96" ST7735S parameters. See third_party/Waveshare-LCD.txt. */
#include "board.h"
#include "view.h"

static bool fault;
static void byte(uint8_t v) {
    if (fault) return;
    unsigned t=30000;
    while (!(SPI1->SR&SPI_SR_TXE)) if (!--t) { fault=true; return; }
    *(__IO uint8_t *)&SPI1->DR=v;
}
static void drain(void) {
    unsigned t=30000;
    while (!(SPI1->SR&SPI_SR_TXE) || (SPI1->SR&SPI_SR_BSY))
        if (!--t) { fault=true; return; }
}
static void command(uint8_t cmd,const uint8_t *data,unsigned n) {
    pin(GPIOA,3,false); pin(GPIOA,1,false);
    byte(cmd); drain(); pin(GPIOA,1,true);
    for (unsigned i=0;i<n;i++) byte(data[i]);
    drain(); pin(GPIOA,3,true);
}
void lcd_brightness(unsigned percent) {
    TIM3->CCR3=(percent>100?100:percent)*10u;
}
void lcd_init(void) {
    gpio_mode(GPIOA,0,1,0); gpio_mode(GPIOA,1,1,0);
    gpio_mode(GPIOA,5,2,5); gpio_mode(GPIOA,7,2,5);
    /* One-line TX only. PA6 remains DCMI_PCLK. 48 MHz / 4 = 12 MHz. */
    SPI1->CR1=SPI_CR1_MSTR|SPI_CR1_SSM|SPI_CR1_SSI|SPI_CR1_BIDIMODE|
              SPI_CR1_BIDIOE|SPI_CR1_BR_0;
    SPI1->CR1|=SPI_CR1_SPE;
    TIM3->PSC=1; TIM3->ARR=999;
    TIM3->CCMR2=TIM_CCMR2_OC3M_1|TIM_CCMR2_OC3M_2|TIM_CCMR2_OC3PE;
    TIM3->CCR3=0; TIM3->CCER=TIM_CCER_CC3E;
    TIM3->EGR=TIM_EGR_UG; TIM3->CR1=TIM_CR1_CEN;
    gpio_mode(GPIOB,0,2,2);
    pin(GPIOA,0,false); delay_ms(20); pin(GPIOA,0,true); delay_ms(120);
    command(0x11,NULL,0); delay_ms(120);
    static const uint8_t init[]={
        0x21,0, 0xb1,3,5,0x3a,0x3a, 0xb2,3,5,0x3a,0x3a,
        0xb3,6,5,0x3a,0x3a,5,0x3a,0x3a, 0xb4,1,3,
        0xc0,3,0x62,2,4, 0xc1,1,0xc0, 0xc2,2,0x0d,0,
        0xc3,2,0x8d,0x6a, 0xc4,2,0x8d,0xee, 0xc5,1,0x0e,
        0xe0,16,16,14,2,3,14,7,2,7,10,18,39,55,0,13,14,16,
        0xe1,16,16,14,3,3,15,6,2,8,10,19,38,54,0,13,14,16,
        0x3a,1,5, 0x36,1,0xa8, 0x29,0
    };
    for (size_t i=0;i<sizeof init;) {
        unsigned n=init[i+1];
        command(init[i],init+i+2,n); i+=2+n;
    }
    view_notice("STARTING","CHECK SYS AND CARD"); lcd_show(); lcd_brightness(45);
}
void lcd_show(void) {
    if (fault) return;
    const uint8_t col[]={0,1,0,160}, row[]={0,26,0,105};
    command(0x2a,col,4); command(0x2b,row,4);
    pin(GPIOA,3,false); pin(GPIOA,1,false);
    byte(0x2c); drain(); pin(GPIOA,1,true);
    const uint16_t *p=view_pixels();
    for (unsigned i=0;i<LCD_WIDTH*LCD_HEIGHT;i++) { byte(p[i]>>8); byte((uint8_t)p[i]); }
    drain(); pin(GPIOA,3,true);
    if (fault) log_text("LCD SPI TIMEOUT\r\n");
}
