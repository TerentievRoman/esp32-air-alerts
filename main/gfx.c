#include "gfx.h"

#include <string.h>

enum { K_RECT, K_CIRCLE, K_TEXT };

/* Next code point of a UTF-8 string; advances *s. Invalid bytes become '?'. */
static uint32_t utf8_next(const char **s)
{
    const uint8_t *p = (const uint8_t *)*s;
    uint32_t c = p[0];
    int len = c < 0x80 ? 1 : (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
    if (len == 0) {
        *s += 1;
        return '?';
    }
    if (len > 1) {
        c &= 0x3F >> (len - 1);
        for (int i = 1; i < len; i++) {
            if ((p[i] & 0xC0) != 0x80) {
                *s += i;
                return '?';
            }
            c = c << 6 | (p[i] & 0x3F);
        }
    }
    *s += len;
    return c;
}

static const gfx_glyph_t *find(const gfx_font_t *f, uint32_t cp)
{
    int lo = 0, hi = f->n - 1;
    while (lo <= hi) {
        int mid = (lo + hi) / 2;
        if (f->g[mid].cp == cp) {
            return &f->g[mid];
        }
        if (f->g[mid].cp < cp) {
            lo = mid + 1;
        } else {
            hi = mid - 1;
        }
    }
    return cp == '?' ? NULL : find(f, '?');
}

int gfx_text_width(const gfx_font_t *f, const char *s)
{
    int w = 0;
    while (*s) {
        const gfx_glyph_t *gl = find(f, utf8_next(&s));
        w += gl ? gl->adv : 0;
    }
    return w;
}

void gfx_ellipsize(const gfx_font_t *f, const char *s, int max_w, char *out, size_t n)
{
    static const char dots[] = "…";
    if (n == 0) {
        return;
    }
    if (gfx_text_width(f, s) <= max_w) {
        strncpy(out, s, n - 1);
        out[n - 1] = '\0';
        return;
    }
    int limit = max_w - gfx_text_width(f, dots), w = 0;
    size_t len = 0;
    const char *p = s;
    while (*p) {
        const char *q = p;
        const gfx_glyph_t *gl = find(f, utf8_next(&q));
        int adv = gl ? gl->adv : 0;
        if (w + adv > limit || (size_t)(q - s) + sizeof dots > n) {
            break;
        }
        w += adv;
        p = q;
        len = (size_t)(p - s);
    }
    memcpy(out, s, len);
    memcpy(out + len, dots, sizeof dots);
}

void gfx_begin(gfx_t *g, int w, int h, uint16_t bg)
{
    g->w = w;
    g->h = h;
    g->bg = bg;
    g->n = 0;
    g->overflow = false;
    g->pool_len = 0;
}

static gfx_item_t *add(gfx_t *g, int kind, int x, int y, int w, int h, uint16_t color)
{
    if (g->n >= GFX_MAX_ITEMS) {
        g->overflow = true;
        return NULL;
    }
    gfx_item_t *it = &g->item[g->n++];
    memset(it, 0, sizeof *it);
    it->kind = kind;
    it->x = x;
    it->y = y;
    it->w = w;
    it->h = h;
    it->color = color;
    return it;
}

void gfx_rect(gfx_t *g, int x, int y, int w, int h, uint16_t color)
{
    if (w > 0 && h > 0) {
        add(g, K_RECT, x, y, w, h, color);
    }
}

void gfx_circle(gfx_t *g, int cx, int cy, int r, uint16_t color)
{
    add(g, K_CIRCLE, cx - r, cy - r, 2 * r + 1, 2 * r + 1, color);
}

int gfx_text(gfx_t *g, int x, int y, const gfx_font_t *f, uint16_t color, int align, const char *s)
{
    int w = gfx_text_width(f, s);
    size_t len = strlen(s) + 1;
    if (g->pool_len + len > GFX_POOL) {
        g->overflow = true;
        return w;
    }
    int left = align == GFX_RIGHT ? x - w : align == GFX_CENTER ? x - w / 2 : x;
    gfx_item_t *it = add(g, K_TEXT, left, y, w, f->line_h, color);
    if (it) {
        it->font = f;
        it->align = align;
        it->text = g->pool_len;
        memcpy(&g->pool[g->pool_len], s, len);
        g->pool_len += len;
    }
    return w;
}

/* a: 0..15 */
static uint16_t blend(uint16_t bg, uint16_t fg, int a)
{
    if (a == 0) {
        return bg;
    }
    if (a == 15) {
        return fg;
    }
    int r = ((fg >> 11) * a + (bg >> 11) * (15 - a)) / 15;
    int gr = (((fg >> 5) & 0x3F) * a + ((bg >> 5) & 0x3F) * (15 - a)) / 15;
    int b = ((fg & 0x1F) * a + (bg & 0x1F) * (15 - a)) / 15;
    return r << 11 | gr << 5 | b;
}

static void draw_text(const gfx_t *g, const gfx_item_t *it, uint16_t *buf, int y0, int rows)
{
    const gfx_font_t *f = it->font;
    const char *s = &g->pool[it->text];
    int pen = it->x, base = it->y + f->ascent;
    while (*s) {
        const gfx_glyph_t *gl = find(f, utf8_next(&s));
        if (!gl) {
            continue;
        }
        int stride = (gl->w + 1) / 2;
        for (int gy = 0; gy < gl->h; gy++) {
            int y = base + gl->y + gy;
            if (y < y0 || y >= y0 + rows || y >= g->h) {
                continue;
            }
            const uint8_t *row = &f->bmp[gl->off + gy * stride];
            uint16_t *line = &buf[(y - y0) * g->w];
            for (int gx = 0; gx < gl->w; gx++) {
                int x = pen + gl->x + gx;
                if (x < 0 || x >= g->w) {
                    continue;
                }
                int a = gx & 1 ? row[gx / 2] & 0x0F : row[gx / 2] >> 4;
                line[x] = blend(line[x], it->color, a);
            }
        }
        pen += gl->adv;
    }
}

void gfx_render(const gfx_t *g, uint16_t *buf, int y0, int rows)
{
    for (int i = 0; i < g->w * rows; i++) {
        buf[i] = g->bg;
    }
    for (int i = 0; i < g->n; i++) {
        const gfx_item_t *it = &g->item[i];
        int top = it->y > y0 ? it->y : y0;
        int bot = it->y + it->h < y0 + rows ? it->y + it->h : y0 + rows;
        if (top >= bot) {
            continue;
        }
        if (it->kind == K_TEXT) {
            draw_text(g, it, buf, y0, rows);
            continue;
        }
        int left = it->x > 0 ? it->x : 0;
        int right = it->x + it->w < g->w ? it->x + it->w : g->w;
        int r = it->w / 2, cx = it->x + r, cy = it->y + r;
        for (int y = top; y < bot; y++) {
            uint16_t *line = &buf[(y - y0) * g->w];
            for (int x = left; x < right; x++) {
                if (it->kind == K_CIRCLE && (x - cx) * (x - cx) + (y - cy) * (y - cy) > r * r) {
                    continue;
                }
                line[x] = it->color;
            }
        }
    }
}

static uint32_t fnv(uint32_t h, const void *p, size_t n)
{
    const uint8_t *b = p;
    for (size_t i = 0; i < n; i++) {
        h = (h ^ b[i]) * 16777619u;
    }
    return h;
}

uint32_t gfx_hash(const gfx_t *g)
{
    uint32_t h = fnv(2166136261u, &g->bg, sizeof g->bg);
    for (int i = 0; i < g->n; i++) {
        const gfx_item_t *it = &g->item[i];
        int16_t v[5] = {it->kind, it->x, it->y, it->w, it->h};
        h = fnv(h, v, sizeof v);
        h = fnv(h, &it->color, sizeof it->color);
        if (it->kind == K_TEXT) {
            h = fnv(h, &it->font, sizeof it->font);
            h = fnv(h, &g->pool[it->text], strlen(&g->pool[it->text]));
        }
    }
    return h;
}
