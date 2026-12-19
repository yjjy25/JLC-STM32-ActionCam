#ifndef TRAIL_VIEW_H
#define TRAIL_VIEW_H
#include "recorder.h"
enum { LCD_WIDTH=160, LCD_HEIGHT=80 };
bool view_image(const Jpeg *frame);
void view_status(const char *mode, uint16_t mv, bool usb, uint32_t seconds, uint32_t count);
void view_notice(const char *title, const char *detail);
const uint16_t *view_pixels(void);
void lcd_init(void);
void lcd_brightness(unsigned percent);
void lcd_show(void);
#endif
