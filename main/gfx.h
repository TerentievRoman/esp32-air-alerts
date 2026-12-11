#pragma once

/*
 * Small drawing library for the display, without a frame buffer: a screen is
 * first described as a list of rectangles, circles and texts, then rendered
 * a band of rows at a time into a small buffer that goes to the panel.
 * No ESP-IDF dependencies, so it is tested on a PC (test/gfx_test.c).
 * Colours are RGB565; text is UTF-8.
 */

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define GFX_RGB(r, g, b) ((uint16_t)(((r) >> 3) << 11 | ((g) >> 2) << 5 | (b) >> 3))

typedef struct {
    uint32_t cp;  /* Unicode code point */
    uint32_t off; /* into the font's bitmap: 4-bit alpha, rows padded to a byte */
    uint8_t w, h;
    int8_t x, y;  /* top-left of the bitmap from the pen on the baseline */
    uint8_t adv;  /* pen advance */
} gfx_glyph_t;

typedef struct {
    uint8_t line_h; /* height of a line */
    uint8_t ascent; /* from the top of a line to the baseline */
    uint16_t n;
    const gfx_glyph_t *g; /* sorted by cp */
    const uint8_t *bmp;
} gfx_font_t;

enum { GFX_LEFT, GFX_CENTER, GFX_RIGHT };

/* Kept small: the main screen needs about 40 items and 300 bytes of text,
 * the log 17 items and up to 700 bytes when its lines are in Cyrillic */
#define GFX_MAX_ITEMS 64
#define GFX_POOL 768 /* bytes of text per screen */

typedef struct {
    uint8_t kind;
    uint8_t align;
    int16_t x, y, w, h; /* bounding box; for a circle the radius is w / 2 */
    uint16_t color;
    uint16_t text;      /* offset into the pool */
    const gfx_font_t *font;
} gfx_item_t;

typedef struct {
    int w, h;
    uint16_t bg;
    int n;
    bool overflow; /* items or text did not fit and were dropped */
    gfx_item_t item[GFX_MAX_ITEMS];
    size_t pool_len;
    char pool[GFX_POOL];
} gfx_t;

void gfx_begin(gfx_t *g, int w, int h, uint16_t bg);
void gfx_rect(gfx_t *g, int x, int y, int w, int h, uint16_t color);
void gfx_circle(gfx_t *g, int cx, int cy, int r, uint16_t color);
/* Text whose line starts at y (top); x is its left edge, centre or right edge
 * as align says. Returns the width in pixels. */
int gfx_text(gfx_t *g, int x, int y, const gfx_font_t *f, uint16_t color, int align, const char *s);

int gfx_text_width(const gfx_font_t *f, const char *s);
/* Copies s into out, cut and ended with "…" if it is wider than max_w. */
void gfx_ellipsize(const gfx_font_t *f, const char *s, int max_w, char *out, size_t n);

/* Renders rows [y0, y0 + rows) into buf (g->w * rows pixels). */
void gfx_render(const gfx_t *g, uint16_t *buf, int y0, int rows);
/* Changes whenever what would be drawn changes: lets a caller skip redraws. */
uint32_t gfx_hash(const gfx_t *g);
