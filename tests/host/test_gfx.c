/* Host tests of the display drawing library (ported from jk-bms-web). */
#include <stdint.h>
#include <string.h>
#include "minitest.h"
#include "fonts.h"
#include "gfx.h"

#define W 172
#define H 320
static gfx_t g;
static uint16_t screen[W * H];

static void render_all(void)
{
    /* In bands of 10 rows, as on the device */
    for (int y = 0; y < H; y += 10) gfx_render(&g, &screen[y * W], y, 10);
}
#define PX(x, y) screen[(y) * W + (x)]

/* Bounding box of non-background pixels; 0 if there are none. */
static int ink_box(int *x0, int *y0, int *x1, int *y1)
{
    *x0 = W, *y0 = H, *x1 = -1, *y1 = -1;
    for (int y = 0; y < H; y++) {
        for (int x = 0; x < W; x++) {
            if (PX(x, y) != 0x0000) {
                if (x < *x0) *x0 = x;
                if (y < *y0) *y0 = y;
                if (x > *x1) *x1 = x;
                if (y > *y1) *y1 = y;
            }
        }
    }
    return *x1 >= 0;
}

TEST(rect_across_bands) {
    gfx_begin(&g, W, H, 0x0000);
    gfx_rect(&g, 10, 35, 4, 10, 0xF800); /* crosses the band border at y = 40 */
    render_all();
    ASSERT_EQ_INT(PX(10, 35), 0xF800);
    ASSERT_EQ_INT(PX(13, 44), 0xF800);
    ASSERT_EQ_INT(PX(10, 39), 0xF800);
    ASSERT_EQ_INT(PX(10, 40), 0xF800);
    ASSERT_EQ_INT(PX(9, 35), 0x0000);
    ASSERT_EQ_INT(PX(14, 35), 0x0000);
    ASSERT_EQ_INT(PX(10, 34), 0x0000);
    ASSERT_EQ_INT(PX(10, 45), 0x0000);
}

TEST(rect_clipped) {
    gfx_begin(&g, W, H, 0x0000);
    gfx_rect(&g, -5, 310, 20, 30, 0x07E0); /* sticks out left and bottom */
    render_all();
    ASSERT_EQ_INT(PX(0, 319), 0x07E0);
    ASSERT_EQ_INT(PX(14, 310), 0x07E0);
    ASSERT_EQ_INT(PX(15, 310), 0x0000);
}

TEST(text_width) {
    ASSERT_EQ_INT(gfx_text_width(&font_s, ""), 0);
    int a = gfx_text_width(&font_s, "A");
    ASSERT_TRUE(a > 0);
    ASSERT_EQ_INT(gfx_text_width(&font_s, "AA"), 2 * a);
    ASSERT_TRUE(gfx_text_width(&font_s, "Ї") > 0);
    ASSERT_TRUE(gfx_text_width(&font_s, "Ї") != gfx_text_width(&font_s, "?"));
    /* a character not in the font is drawn as '?' */
    ASSERT_EQ_INT(gfx_text_width(&font_s, "€"), gfx_text_width(&font_s, "?"));
    ASSERT_TRUE(gfx_text_width(&font_m, "A") > a);
}

TEST(text_inside_its_box) {
    const char *s = "Відбій з 19:02";
    gfx_begin(&g, W, H, 0x0000);
    int w = gfx_text(&g, 20, 50, &font_m, 0xFFFF, GFX_LEFT, s);
    ASSERT_EQ_INT(w, gfx_text_width(&font_m, s));
    render_all();
    int x0, y0, x1, y1;
    ASSERT_TRUE(ink_box(&x0, &y0, &x1, &y1));
    ASSERT_TRUE(x0 >= 20 && x1 < 20 + w);
    ASSERT_TRUE(y0 >= 50 && y1 < 50 + font_m.line_h);
}

TEST(text_align_right) {
    gfx_begin(&g, W, H, 0x0000);
    int w = gfx_text(&g, 160, 10, &font_s, 0xFFFF, GFX_RIGHT, "192.168.0.86");
    render_all();
    int x0, y0, x1, y1;
    ASSERT_TRUE(ink_box(&x0, &y0, &x1, &y1));
    ASSERT_TRUE(x1 < 160 && x1 >= 160 - 3);
    ASSERT_TRUE(x0 >= 160 - w);
}

TEST(text_colour_blends) {
    /* solid glyph pixels take the text colour; edges are in between */
    gfx_begin(&g, W, H, 0x0000);
    gfx_text(&g, 10, 10, &font_l, 0xFFFF, GFX_LEFT, "Т");
    render_all();
    int full = 0, part = 0;
    for (int i = 0; i < W * H; i++) {
        full += screen[i] == 0xFFFF;
        part += screen[i] != 0xFFFF && screen[i] != 0x0000;
    }
    ASSERT_TRUE(full > 50);
    ASSERT_TRUE(part > 10);
}

TEST(ellipsize) {
    char out[64];
    gfx_ellipsize(&font_s, "Home", 100, out, sizeof out);
    ASSERT_EQ_STR(out, "Home");
    gfx_ellipsize(&font_s, "Дуже_довга_назва_мережі_Wi-Fi", 80, out, sizeof out);
    ASSERT_TRUE(gfx_text_width(&font_s, out) <= 80);
    size_t n = strlen(out);
    ASSERT_TRUE(n > 3 && strcmp(out + n - 3, "…") == 0);
    ASSERT_TRUE(strncmp(out, "Дуже", strlen("Дуже")) == 0);
}

TEST(circle) {
    gfx_begin(&g, W, H, 0x0000);
    gfx_circle(&g, 50, 50, 5, 0x07E0);
    render_all();
    ASSERT_EQ_INT(PX(50, 50), 0x07E0);
    ASSERT_EQ_INT(PX(54, 50), 0x07E0);
    ASSERT_EQ_INT(PX(45, 45), 0x0000);
    ASSERT_EQ_INT(PX(56, 50), 0x0000);
}

TEST(hash_follows_content) {
    gfx_begin(&g, W, H, 0x0000);
    gfx_text(&g, 0, 0, &font_s, 0xFFFF, GFX_LEFT, "12:30");
    uint32_t a = gfx_hash(&g);
    gfx_begin(&g, W, H, 0x0000);
    gfx_text(&g, 0, 0, &font_s, 0xFFFF, GFX_LEFT, "12:30");
    ASSERT_EQ_INT(gfx_hash(&g), a);
    gfx_begin(&g, W, H, 0x0000);
    gfx_text(&g, 0, 0, &font_s, 0xFFFF, GFX_LEFT, "12:31");
    ASSERT_TRUE(gfx_hash(&g) != a);
}

TEST(overflow_drops_items) {
    gfx_begin(&g, W, H, 0x0000);
    for (int i = 0; i < GFX_MAX_ITEMS + 5; i++) gfx_rect(&g, 0, 0, 1, 1, 0xFFFF);
    ASSERT_EQ_INT(g.n, GFX_MAX_ITEMS);
    ASSERT_TRUE(g.overflow);
}

TEST(state_words_fit) {
    const char *w[] = { "ТРИВОГА", "ЗАГРОЗА", "ВІДБІЙ", "НЕМАЄ", "ДАНИХ" };
    for (int i = 0; i < 5; i++) ASSERT_TRUE(gfx_text_width(&font_l, w[i]) <= 164);
}

int main(void) {
    RUN(rect_across_bands); RUN(rect_clipped); RUN(text_width);
    RUN(text_inside_its_box); RUN(text_align_right); RUN(text_colour_blends);
    RUN(ellipsize); RUN(circle); RUN(hash_follows_content); RUN(overflow_drops_items);
    RUN(state_words_fit);
    return MT_RESULT();
}
