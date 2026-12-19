#include "board.h"
static volatile uint32_t tick;
void SysTick_Handler(void) {
    ++tick;
#ifdef TRAIL_APP
    extern void app_irq(void);
    app_irq();
#endif
}
uint32_t now(void) { return tick; }
void delay_ms(uint32_t ms) {
    uint32_t start=now();
    while ((now()-start)<ms) __WFI();
}
void delay_us(uint32_t us) {
    uint32_t start=DWT->CYCCNT, cycles=us*(CPU_HZ/1000000);
    while (DWT->CYCCNT-start<cycles) {}
}

void gpio_mode(GPIO_TypeDef *g,unsigned n,unsigned mode,unsigned af) {
    unsigned sh=(n&7)*4;
    g->AFR[n/8]=(g->AFR[n/8]&~(15u<<sh))|(af<<sh);
    g->OSPEEDR=(g->OSPEEDR&~(3u<<(n*2)))|(2u<<(n*2));
    g->MODER=(g->MODER&~(3u<<(n*2)))|(mode<<(n*2));
}

static void clocks(void) {
    /* Reset default HSI 16 MHz, PLL M16 N192 P2 Q4. MCO1 stays on HSI. */
    RCC->APB1ENR|=RCC_APB1ENR_PWREN;
    (void)RCC->APB1ENR;
    PWR->CR|=PWR_CR_VOS;
    FLASH->ACR=FLASH_ACR_ICEN|FLASH_ACR_DCEN|FLASH_ACR_LATENCY_3WS;
    while ((FLASH->ACR&FLASH_ACR_LATENCY)!=FLASH_ACR_LATENCY_3WS) {}
    RCC->PLLCFGR=16u|(192u<<6)|(4u<<24);
    RCC->CR|=RCC_CR_PLLON;
    while (!(RCC->CR&RCC_CR_PLLRDY)) {}
    RCC->CFGR=RCC_CFGR_PPRE1_DIV4|RCC_CFGR_PPRE2_DIV2|RCC_CFGR_SW_PLL;
    while ((RCC->CFGR&RCC_CFGR_SWS)!=RCC_CFGR_SWS_PLL) {}
    SystemCoreClockUpdate();
    CoreDebug->DEMCR|=CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT=0;
    DWT->CTRL|=DWT_CTRL_CYCCNTENA_Msk;
    if (SystemCoreClock!=CPU_HZ || SysTick_Config(CPU_HZ/1000)) for (;;) {}
}
void board_init(void) {
    clocks();
    RCC->AHB1ENR|=RCC_AHB1ENR_GPIOAEN|RCC_AHB1ENR_GPIOBEN|RCC_AHB1ENR_GPIOCEN|
                   RCC_AHB1ENR_GPIODEN|RCC_AHB1ENR_DMA2EN;
    RCC->AHB2ENR|=RCC_AHB2ENR_DCMIEN;
    RCC->APB1ENR|=RCC_APB1ENR_USART2EN|RCC_APB1ENR_SPI2EN|RCC_APB1ENR_TIM3EN;
    RCC->APB2ENR|=RCC_APB2ENR_ADC1EN|RCC_APB2ENR_SPI1EN;
    (void)RCC->APB2ENR;
    /* Never touch SWD or the I2S header. Keep both SPI targets deselected. */
    pin(GPIOA,3,true); gpio_mode(GPIOA,3,1,0);
    pin(GPIOB,12,true); gpio_mode(GPIOB,12,1,0);
    pin(GPIOB,0,false); gpio_mode(GPIOB,0,1,0);
    led(false); gpio_mode(GPIOD,13,1,0);
    gpio_mode(GPIOD,14,0,0); gpio_mode(GPIOD,15,0,0);
    gpio_mode(GPIOD,8,0,0); gpio_mode(GPIOC,1,0,0);
    gpio_mode(GPIOA,2,2,7);
    USART2->BRR=(24000000u+57600)/115200;
    USART2->CR1=USART_CR1_UE|USART_CR1_TE;
    gpio_mode(GPIOC,0,3,0);
    ADC->CCR=ADC_CCR_ADCPRE_0; /* 48 MHz / 4 = 12 MHz */
    ADC1->SMPR1=7u;            /* PC0, sample for 480 cycles */
    ADC1->SQR1=0;
    ADC1->SQR3=10;
    ADC1->CR2=ADC_CR2_ADON;
    delay_ms(8);
}
void log_text(const char *s) {
    while (*s) {
        uint32_t start=now();
        while (!(USART2->SR&USART_SR_TXE)) if (now()-start>2) return;
        USART2->DR=(uint8_t)*s++;
    }
}
void log_num(uint32_t n) {
    char buf[11];
    unsigned i=10;
    buf[i]=0;
    do { buf[--i]=(char)('0'+n%10); n/=10; } while (n);
    log_text(buf+i);
}
/* R10/R11 = 100k/100k on switched SYS. Zero also denotes an ADC failure. */
uint16_t system_mv(void) {
    uint32_t sum=0;
    for (unsigned i=0;i<9;i++) {
        uint32_t start=now();
        ADC1->CR2|=ADC_CR2_SWSTART;
        while (!(ADC1->SR&ADC_SR_EOC)) if (now()-start>2) return 0;
        uint32_t v=ADC1->DR;
        if (i) sum+=v;
    }
    return (uint16_t)((sum*2u*VDDA_MV+16380u)/(4095u*8u));
}

/* No constructors. newlib calls this symbol from the CMSIS reset handler. */
void _init(void) {}
