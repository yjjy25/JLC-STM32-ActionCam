#ifndef TRAIL_BOARD_H
#define TRAIL_BOARD_H
#include <stdint.h>
#include <stdbool.h>
#include "stm32f4xx.h"

#define BIT(n) (1u << (n))
#define CPU_HZ 96000000u
#ifndef VDDA_MV
#define VDDA_MV 3300u
#endif
#ifndef CARD_INSERTED_LEVEL
#define CARD_INSERTED_LEVEL 0
#endif
#ifndef VSYNC_HIGH
#define VSYNC_HIGH 1
#endif
#ifndef PCLK_RISING
#define PCLK_RISING 1
#endif
void board_init(void);
void gpio_mode(GPIO_TypeDef *port,unsigned n,unsigned mode,unsigned af);
static inline void pin(GPIO_TypeDef *g,unsigned n,bool high) {
    g->BSRR = high ? BIT(n) : BIT(n+16u);
}
static inline bool level(GPIO_TypeDef *g,unsigned n) { return !!(g->IDR & BIT(n)); }
static inline void led(bool on) { pin(GPIOD,13,on); }
static inline bool card_present(void) { return level(GPIOD,8)==CARD_INSERTED_LEVEL; }
static inline bool usb_good(void) { return !level(GPIOC,1); }
static inline bool key_rec(void) { return !level(GPIOD,14); }
static inline bool key_mode(void) { return !level(GPIOD,15); }
uint32_t now(void);
void delay_ms(uint32_t ms);
void delay_us(uint32_t us);
void log_text(const char *s);
void log_num(uint32_t v);
uint16_t system_mv(void);
#endif
