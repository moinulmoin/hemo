// Linux renderer checks: measure/paint width parity across faces, weights, sizes and scales
// (including fallback fonts and fixed-strike bitmap emoji), a registered bitmap face, the glyph
// buffer growing for a frame larger than its first allocation, and overlay-only banded text with
// lowered icon runs past the initial glyph capacity. tests/renderer builds the patched
// pkg/ui/linux sources against this file and runs it.
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ft2build.h>
#include FT_FREETYPE_H
#include <hb.h>
#include "ui_linux.h"
#include "ui_clips.h"

static int failures = 0;

// Count every FT_Load_Glyph call made by the renderer (the test links with
// -Wl,--wrap=FT_Load_Glyph) so a warm frame can be checked to load no glyphs.
static unsigned long long ft_load_calls = 0;
extern FT_Error __real_FT_Load_Glyph(FT_Face face, FT_UInt glyph_index, FT_Int32 load_flags);
FT_Error __wrap_FT_Load_Glyph(FT_Face face, FT_UInt glyph_index, FT_Int32 load_flags) {
    ft_load_calls++;
    return __real_FT_Load_Glyph(face, glyph_index, load_flags);
}

// Count HarfBuzz shaping calls too (linked with -Wl,--wrap=hb_shape): a warm pass whose
// fallback cache works shapes only the primary run, once.
static unsigned long long hb_shape_calls = 0;
extern void __real_hb_shape(hb_font_t *font, hb_buffer_t *buffer, const hb_feature_t *features, unsigned int num_features);
void __wrap_hb_shape(hb_font_t *font, hb_buffer_t *buffer, const hb_feature_t *features, unsigned int num_features) {
    hb_shape_calls++;
    __real_hb_shape(font, buffer, features, num_features);
}

#define CHECK(cond, ...) do { \
    if (!(cond)) { \
        failures++; \
        printf("FAIL " __VA_ARGS__); \
        printf("\n"); \
    } \
} while (0)

// Width the painter gives a single-line run, in points. The run's first glyph is shaped at four
// quarter-pixel pen positions and at both ends of the box; the difference between the left- and
// right-aligned first-glyph positions is the box minus the run width.
static float painted_width(UiText *t, float sc, const char *s, float size_pt, uint32_t face) {
    uint32_t len = (uint32_t)strlen(s);
    float box_w = 2000.0f;
    double sum_lead = 0.0, sum_trail = 0.0;
    for (int k = 0; k < 4; k++) {
        GlyphInst gi;
        ClipRect clip;
        uint32_t cn = 0;
        TextRun tr;
        memset(&tr, 0, sizeof(tr));
        tr.rect = (blood_f32x4){ (float)k * 0.25f / sc, 0.0f, box_w, size_pt * 1.5f };
        tr.byte_off = 0;
        tr.byte_len = len;
        tr.size_milli = (uint16_t)llroundf(size_pt * 16.0f);
        tr.face = face;
        tr.align = 0;
        tr.rgba[3] = 255;
        tr.loose = 1.0f;
        uint32_t n = ui_text_shape(t, &tr, 1, (const uint8_t *)s, len, false, &gi, 0, 1, &clip, &cn, 1, 0);
        if (!n) {
            ui_text_begin_frame(t);
            cn = 0;
            n = ui_text_shape(t, &tr, 1, (const uint8_t *)s, len, false, &gi, 0, 1, &clip, &cn, 1, 0);
        }
        if (!n) return -1.0f;
        sum_lead += gi.pos[0];
        tr.align = 2u;
        GlyphInst gr;
        cn = 0;
        if (!ui_text_shape(t, &tr, 1, (const uint8_t *)s, len, false, &gr, 0, 1, &clip, &cn, 1, 0)) return -1.0f;
        sum_trail += gr.pos[0];
    }
    double tw_px = (double)box_w * (double)sc - 0.25 * (sum_trail - sum_lead);
    return (float)(tw_px / (double)sc);
}

static const char *const PARITY_STRINGS[] = {
    "Hello, world!",
    "The quick brown fox jumps over the lazy dog",
    "0123456789",
    "Café naïve résumé",
    "Ελληνικά",
    "Кириллица",
    "日本語",
    "日本語のテキストです。",
    "한국어 텍스트",
    "中文文本",
    "✓ ♻ ⚠",
    "😀 👍",
    "🫠 🤌 🧋",
    "👍🏽",
    "🇯🇵",
    "👨‍👩‍👧",
    "1️⃣",
    "Hi 🫠! mixed 日本語 😀 ✓ end",
    NULL,
};

static int parity_group(UiText *t, float sc, uint32_t face, const char *label, const float *sizes, int n_sizes) {
    int cases = 0;
    for (int si = 0; si < n_sizes; si++) {
        float size = sizes[si];
        for (int i = 0; PARITY_STRINGS[i]; i++) {
            const char *s = PARITY_STRINGS[i];
            uint32_t len = (uint32_t)strlen(s);
            float pw = painted_width(t, sc, s, size, face);
            float mw = ui_text_measure(t, sc, (const uint8_t *)s, len, size, face, NULL, 0);
            cases++;
            CHECK(pw > 0.0f, "%s scale=%.1f %gpt \"%s\": nothing painted", label, (double)sc, (double)size, s);
            CHECK(pw > 0.0f && fabsf(mw - pw) <= 0.05f,
                "%s scale=%.1f %gpt \"%s\": painted=%.3f measured=%.3f diff=%+.3f",
                label, (double)sc, (double)size, s, (double)pw, (double)mw, (double)(mw - pw));
        }
    }
    return cases;
}

static void test_parity(void) {
    const float sizes3[] = { 11.0f, 16.0f, 24.0f };
    const float sizes2[] = { 11.0f, 16.0f };
    const float scales[] = { 1.0f, 2.0f };
    int cases = 0;
    for (int i = 0; i < 2; i++) {
        float sc = scales[i];
        UiText *t = ui_text_create(sc);
        CHECK(t != NULL, "ui_text_create(%.1f)", (double)sc);
        if (!t) continue;
        cases += parity_group(t, sc, 0, "regular", sizes3, 3);
        cases += parity_group(t, sc, 3, "bold", sizes2, 2);
        cases += parity_group(t, sc, UI_FACE_MONO, "mono", sizes2, 2);
        ui_text_destroy(t);
    }
    printf("parity: %d cases\n", cases);
}

static void test_fallback_emoji(void) {
    UiText *t = ui_text_create(1.0f);
    CHECK(t != NULL, "ui_text_create");
    if (!t) return;
    // U+1FAE0 is in none of the outline faces: only Noto Color Emoji (a fixed-strike bitmap face)
    // has it, so painting and measuring it both go through the fallback chain and the strike scale.
    const char *s = "🫠";
    uint32_t len = (uint32_t)strlen(s);
    for (int i = 0; i < 2; i++) {
        float size = i ? 24.0f : 16.0f;
        float pw = painted_width(t, 1.0f, s, size, 0);
        float mw = ui_text_measure(t, 1.0f, (const uint8_t *)s, len, size, 0, NULL, 0);
        CHECK(pw > 15.0f, "fallback emoji %gpt: painted width %.3f looks like a notdef, not the emoji", (double)size, (double)pw);
        CHECK(pw > 0.0f && fabsf(mw - pw) <= 0.05f, "fallback emoji %gpt: painted=%.3f measured=%.3f", (double)size, (double)pw, (double)mw);
    }
    const char *mixed = "Hi 🫠! mixed 日本語 😀 ✓ end";
    float pw = painted_width(t, 1.0f, mixed, 16.0f, 0);
    float mw = ui_text_measure(t, 1.0f, (const uint8_t *)mixed, (uint32_t)strlen(mixed), 16.0f, 0, NULL, 0);
    CHECK(pw > 0.0f && fabsf(mw - pw) <= 0.05f, "fallback mixed 16pt: painted=%.3f measured=%.3f", (double)pw, (double)mw);
    ui_text_destroy(t);
}

static uint32_t shape_in_box(UiText *t, float sc, const char *s, float size_pt, uint32_t face,
    float box_w, float box_h, GlyphInst *out, uint32_t cap) {
    ClipRect clip;
    uint32_t cn = 0;
    TextRun tr;
    memset(&tr, 0, sizeof(tr));
    tr.rect = (blood_f32x4){ 10.0f, 10.0f, box_w, box_h };
    tr.byte_off = 0;
    tr.byte_len = (uint32_t)strlen(s);
    tr.size_milli = (uint16_t)llroundf(size_pt * 16.0f);
    tr.face = face;
    tr.align = 0;
    tr.rgba[3] = 255;
    tr.loose = 1.0f;
    uint32_t n = ui_text_shape(t, &tr, 1, (const uint8_t *)s, tr.byte_len, false, out, 0, cap, &clip, &cn, 1, 0);
    (void)sc;
    return n;
}

// A fallback must shape the whole multi-codepoint cluster with one chosen face: 👍🏽 is one
// modified thumb, 🇯🇵 one flag, the family one ligature, and the keycap one glyph.
static void test_cluster_fallback(void) {
    const char *clusters[] = { "👍🏽", "🇯🇵", "👨‍👩‍👧", "1️⃣", NULL };
    const float scales[] = { 1.0f, 2.0f };
    for (int si = 0; si < 2; si++) {
        float sc = scales[si];
        UiText *t = ui_text_create(sc);
        CHECK(t != NULL, "ui_text_create(%.1f)", (double)sc);
        if (!t) continue;
        for (int i = 0; clusters[i]; i++) {
            const char *s = clusters[i];
            GlyphInst gi[16];
            uint32_t n = shape_in_box(t, sc, s, 16.0f, 0, 200.0f, 24.0f, gi, 16);
            CHECK(n == 1, "cluster fallback scale=%.1f \"%s\": %u glyphs (expected one whole cluster glyph)", (double)sc, s, n);
            if (n == 1) {
                CHECK((double)gi[0].size[0] > 10.0 * (double)sc && (double)gi[0].size[1] > 10.0 * (double)sc,
                    "cluster fallback scale=%.1f \"%s\": glyph size %.1fx%.1f looks like a partial piece",
                    (double)sc, s, (double)gi[0].size[0], (double)gi[0].size[1]);
            }
            float pw = painted_width(t, sc, s, 16.0f, 0);
            float mw = ui_text_measure(t, sc, (const uint8_t *)s, (uint32_t)strlen(s), 16.0f, 0, NULL, 0);
            CHECK(pw > 0.0f && fabsf(mw - pw) <= 0.05f,
                "cluster parity scale=%.1f \"%s\": painted=%.3f measured=%.3f", (double)sc, s, (double)pw, (double)mw);
        }
        ui_text_destroy(t);

        UiText *tb = ui_text_create(sc);
        CHECK(tb != NULL, "ui_text_create bitmap scale=%.1f", (double)sc);
        if (tb) {
            const char *fam = "Noto Color Emoji";
            bool ok = ui_text_register_face(tb, 16, (const uint8_t *)fam, (uint64_t)strlen(fam), 0);
            CHECK(ok, "register bitmap face for cluster scale=%.1f", (double)sc);
            if (ok) {
                for (int i = 0; clusters[i]; i++) {
                    const char *s = clusters[i];
                    GlyphInst gi[16];
                    uint32_t n = shape_in_box(tb, sc, s, 16.0f, 16, 200.0f, 24.0f, gi, 16);
                    CHECK(n == 1, "bitmap cluster scale=%.1f \"%s\": %u glyphs (expected one)", (double)sc, s, n);
                    float pw = painted_width(tb, sc, s, 16.0f, 16);
                    float mw = ui_text_measure(tb, sc, (const uint8_t *)s, (uint32_t)strlen(s), 16.0f, 0, (const uint8_t *)fam, (uint64_t)strlen(fam));
                    CHECK(pw > 0.0f && fabsf(mw - pw) <= 0.05f,
                        "bitmap cluster parity scale=%.1f \"%s\": painted=%.3f measured=%.3f", (double)sc, s, (double)pw, (double)mw);
                }
            }
            ui_text_destroy(tb);
        }
    }
}

static void make_run(TextRun *tr, float x, float y, float w, float h, uint32_t len, float size_pt, uint8_t align);
static uint8_t *render_headless(UiGpu *g, uint32_t w, uint32_t h, const TextRun *runs, uint32_t rn, const char *text);

// A warm frame must load no glyphs: the long mixed page (past the shaped-run cache) and a
// registered bitmap face with an overflowing ellipsis both hit the atlas and shaped-cluster caches.
static void test_warm_frame_loads(void) {
    uint32_t w = 600, h = 400;
    UiSurface surf = { .kind = UI_SURFACE_HEADLESS };
    UiGpu *g = ui_gpu_create(&surf, w, h, 1.0f);
    CHECK(g != NULL, "headless ui_gpu_create %ux%u", w, h);
    if (!g) return;
    ui_gpu_set_theme(g, true);
    size_t cap = 4000, n = 0;
    char *text = malloc(cap);
    if (text) {
        for (int i = 0; i < 120; i++) n += (size_t)snprintf(text + n, cap - n, "A日中한🫠B ");
        TextRun tr;
        make_run(&tr, 10.0f, 10.0f, 580.0f, 380.0f, (uint32_t)n, 8.0f, 0);
        ft_load_calls = 0;
        uint8_t *px = render_headless(g, w, h, &tr, 1, text);
        if (px) free(px);
        unsigned long long cold = ft_load_calls;
        CHECK(cold > 0, "mixed frame cold load count %llu", cold);
        ft_load_calls = 0;
        px = render_headless(g, w, h, &tr, 1, text);
        if (px) free(px);
        CHECK(ft_load_calls == 0, "mixed warm frame loaded %llu glyphs (expected 0)", ft_load_calls);
        printf("warm_mixed_frame: cold=%llu warm=%llu\n", cold, ft_load_calls);
        free(text);
    }
    ui_gpu_destroy(g);

    UiGpu *g2 = ui_gpu_create(&surf, 300, 120, 1.0f);
    CHECK(g2 != NULL, "headless ui_gpu_create 300x120");
    if (!g2) return;
    ui_gpu_set_theme(g2, true);
    const char *fam = "Noto Color Emoji";
    bool ok = ui_gpu_register_face(g2, 16, (const uint8_t *)fam, (uint64_t)strlen(fam), 0);
    CHECK(ok, "gpu register bitmap face");
    if (ok) {
        size_t bcap = 2000, bn = 0;
        char *btext = malloc(bcap);
        if (btext) {
            for (int i = 0; i < 200; i++) bn += (size_t)snprintf(btext + bn, bcap - bn, "🫠");
            TextRun tr;
            make_run(&tr, 10.0f, 10.0f, 65.0f, 24.0f, (uint32_t)bn, 16.0f, 0);
            tr.face = 16;
            ft_load_calls = 0;
            uint8_t *px = render_headless(g2, 300, 120, &tr, 1, btext);
            if (px) free(px);
            unsigned long long cold = ft_load_calls;
            CHECK(cold > 0, "bitmap frame cold load count %llu", cold);
            ft_load_calls = 0;
            px = render_headless(g2, 300, 120, &tr, 1, btext);
            if (px) free(px);
            CHECK(ft_load_calls == 0, "bitmap warm frame loaded %llu glyphs (expected 0)", ft_load_calls);
            printf("warm_bitmap_frame: cold=%llu warm=%llu\n", cold, ft_load_calls);
            free(btext);
        }
    }
    ui_gpu_destroy(g2);

    UiText *t = ui_text_create(1.0f);
    CHECK(t != NULL, "ui_text_create for long measure");
    if (t) {
        char mtext[400];
        size_t mn = 0;
        for (int i = 0; i < 20; i++) mn += (size_t)snprintf(mtext + mn, sizeof(mtext) - mn, "A日中한🫠B ");
        float w1 = ui_text_measure(t, 1.0f, (const uint8_t *)mtext, (uint32_t)mn, 16.0f, 0, NULL, 0);
        CHECK(w1 > 0.0f, "long mixed measure width %.3f", (double)w1);
        ft_load_calls = 0;
        float w2 = ui_text_measure(t, 1.0f, (const uint8_t *)mtext, (uint32_t)mn, 16.0f, 0, NULL, 0);
        CHECK(fabsf(w1 - w2) <= 0.001f, "long mixed measure repeat %.3f vs %.3f", (double)w1, (double)w2);
        CHECK(ft_load_calls == 0, "warm long measure loaded %llu glyphs (expected 0)", ft_load_calls);
        ui_text_destroy(t);
    }
}

// An overflowing run on a registered bitmap face that lacks U+2026 must take the ellipsis from
// the fallback chain and draw it after the emoji that fit.
static void test_bitmap_ellipsis(void) {
    const float scales[] = { 1.0f, 2.0f };
    for (int si = 0; si < 2; si++) {
        float sc = scales[si];
        UiText *t = ui_text_create(sc);
        CHECK(t != NULL, "ui_text_create(%.1f)", (double)sc);
        if (!t) continue;
        const char *fam = "Noto Color Emoji";
        bool ok = ui_text_register_face(t, 16, (const uint8_t *)fam, (uint64_t)strlen(fam), 0);
        CHECK(ok, "register bitmap face as face 16");
        if (ok) {
            const char *six = "🫠🫠🫠🫠🫠🫠";
            GlyphInst gi[16];
            uint32_t n = shape_in_box(t, sc, six, 16.0f, 16, 65.0f, 24.0f, gi, 16);
            CHECK(n == 3, "bitmap ellipsis scale=%.1f: %u glyphs (expected two emoji and an ellipsis)", (double)sc, n);
            if (n == 3) {
                CHECK((double)gi[2].size[1] < (double)gi[0].size[1] * 0.5,
                    "bitmap ellipsis scale=%.1f: last glyph is %.1fx%.1f, not an ellipsis after %.1fx%.1f emoji",
                    (double)sc, (double)gi[2].size[0], (double)gi[2].size[1], (double)gi[0].size[0], (double)gi[0].size[1]);
            }
            const char *three = "🫠🫠🫠";
            GlyphInst ref[16];
            uint32_t rn = shape_in_box(t, sc, three, 16.0f, 16, 200.0f, 24.0f, ref, 16);
            CHECK(rn == 3, "bitmap reference three emoji: %u glyphs", rn);
        }
        ui_text_destroy(t);
    }
}

// Chinese, Japanese and Korean fallback cache hits: shape and measure each long run twice. The
// second pass reads the cached clusters; under UBSan (e.g. GCC -fsanitize=undefined) the old
// bytes-then-Shaped cache layout reports a misaligned Shaped load here.
static void test_cjk_cache_hits(void) {
    UiText *t = ui_text_create(1.0f);
    CHECK(t != NULL, "ui_text_create for CJK cache hits");
    if (!t) return;
    const char *units[] = { "中文文本", "日本語のテキストです。", "한국어 텍스트", NULL };
    for (int i = 0; units[i]; i++) {
        char buf[2048];
        size_t n = 0;
        while (n < 600u && n + strlen(units[i]) + 1u < sizeof(buf)) {
            n += (size_t)snprintf(buf + n, sizeof(buf) - n, "%s", units[i]);
        }
        GlyphInst g1[16], g2[16];
        uint32_t n1 = shape_in_box(t, 1.0f, buf, 16.0f, 0, 200.0f, 24.0f, g1, 16);
        uint32_t n2 = shape_in_box(t, 1.0f, buf, 16.0f, 0, 200.0f, 24.0f, g2, 16);
        CHECK(n1 > 0 && n2 == n1, "CJK cache hit shape \"%s\": first=%u second=%u", units[i], n1, n2);
        if (n1 > 0 && n2 == n1) {
            for (uint32_t k = 0; k < n1; k++) {
                CHECK(g1[k].pos[0] == g2[k].pos[0] && g1[k].pos[1] == g2[k].pos[1] &&
                      (double)g1[k].size[0] == (double)g2[k].size[0] && (double)g1[k].size[1] == (double)g2[k].size[1],
                    "CJK cache hit shape \"%s\" glyph %u differs on the second pass", units[i], k);
            }
        }
        float m1 = ui_text_measure(t, 1.0f, (const uint8_t *)buf, (uint32_t)n, 16.0f, 0, NULL, 0);
        float m2 = ui_text_measure(t, 1.0f, (const uint8_t *)buf, (uint32_t)n, 16.0f, 0, NULL, 0);
        CHECK(m1 > 0.0f && fabsf(m1 - m2) <= 0.001f, "CJK cache hit measure \"%s\": %.3f vs %.3f", units[i], (double)m1, (double)m2);
    }
    ui_text_destroy(t);
}

// Fill both fallback caches with unrelated Han text, then switch to a new mixed working set. The
// first pass admits the new clusters by evicting cold entries; the next warm pass shapes only the
// primary run (one hb_shape call for painting, one for measuring).
static void test_cache_eviction(void) {
    UiSurface surf = { .kind = UI_SURFACE_HEADLESS };
    UiGpu *g = ui_gpu_create(&surf, 600, 300, 1.0f);
    CHECK(g != NULL, "headless ui_gpu_create for painter cache eviction");
    if (!g) return;
    ui_gpu_set_theme(g, true);
    char *fill = malloc(4100u * 3u + 1u);
    if (fill) {
        size_t fn = 0;
        for (uint32_t i = 0; i < 4100u; i++) {
            uint32_t cp = 0x4E00u + i;
            fill[fn++] = (char)(0xE0u | (cp >> 12));
            fill[fn++] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
            fill[fn++] = (char)(0x80u | (cp & 0x3Fu));
        }
        fill[fn] = 0;
        TextRun tr;
        make_run(&tr, 10.0f, 10.0f, 580.0f, 40.0f, (uint32_t)fn, 8.0f, 0);
        uint8_t *px = render_headless(g, 600, 300, &tr, 1, fill);
        if (px) free(px);
        free(fill);

        char mixed[4096];
        size_t mn = 0;
        for (int i = 0; i < 120; i++) mn += (size_t)snprintf(mixed + mn, sizeof(mixed) - mn, "A日中한🫠B ");
        make_run(&tr, 10.0f, 10.0f, 580.0f, 280.0f, (uint32_t)mn, 8.0f, 0);
        hb_shape_calls = 0;
        px = render_headless(g, 600, 300, &tr, 1, mixed);
        if (px) free(px);
        unsigned long long admit = hb_shape_calls;
        hb_shape_calls = 0;
        px = render_headless(g, 600, 300, &tr, 1, mixed);
        if (px) free(px);
        unsigned long long warm = hb_shape_calls;
        CHECK(admit > 0, "saturated painter cache: first mixed pass made %llu hb_shape calls", admit);
        CHECK(warm == 1, "saturated painter cache: warm pass made %llu hb_shape calls (expected 1 primary)", warm);
        printf("saturated_painter: admit=%llu warm=%llu\n", admit, warm);
    }
    ui_gpu_destroy(g);

    UiText *t = ui_text_create(1.0f);
    CHECK(t != NULL, "ui_text_create for measure cache eviction");
    if (!t) return;
    char *mfill = malloc(1100u * 3u + 1u);
    if (mfill) {
        size_t fn = 0;
        for (uint32_t i = 0; i < 1100u; i++) {
            uint32_t cp = 0x5E00u + i;
            mfill[fn++] = (char)(0xE0u | (cp >> 12));
            mfill[fn++] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
            mfill[fn++] = (char)(0x80u | (cp & 0x3Fu));
        }
        mfill[fn] = 0;
        float fw = ui_text_measure(t, 1.0f, (const uint8_t *)mfill, (uint32_t)fn, 16.0f, 0, NULL, 0);
        CHECK(fw > 0.0f, "saturated measure fill width %.3f", (double)fw);
        free(mfill);

        const char *unit = "龍漢글🫡Q ";
        char mm[2048];
        size_t mmn = 0;
        for (int i = 0; i < 25; i++) mmn += (size_t)snprintf(mm + mmn, sizeof(mm) - mmn, "%s", unit);
        float w1 = ui_text_measure(t, 1.0f, (const uint8_t *)mm, (uint32_t)mmn, 16.0f, 0, NULL, 0);
        CHECK(w1 > 0.0f, "saturated measure new working set width %.3f", (double)w1);
        hb_shape_calls = 0;
        float w2 = ui_text_measure(t, 1.0f, (const uint8_t *)mm, (uint32_t)mmn, 16.0f, 0, NULL, 0);
        unsigned long long mwarm = hb_shape_calls;
        CHECK(fabsf(w1 - w2) <= 0.001f, "saturated measure repeat width %.3f vs %.3f", (double)w1, (double)w2);
        CHECK(mwarm == 1, "saturated measure cache: warm pass made %llu hb_shape calls (expected 1 primary)", mwarm);
        printf("saturated_measure: warm=%llu\n", mwarm);
    }
    ui_text_destroy(t);
}

static void test_bitmap_face(void) {
    UiText *t = ui_text_create(1.0f);
    CHECK(t != NULL, "ui_text_create");
    if (!t) return;
    const char *fam = "Noto Color Emoji";
    uint64_t fam_len = (uint64_t)strlen(fam);
    bool ok = ui_text_register_face(t, 16, (const uint8_t *)fam, fam_len, 0);
    CHECK(ok, "register bitmap face \"Noto Color Emoji\" as face 16");
    if (!ok) { ui_text_destroy(t); return; }

    // A bitmap face has no HarfBuzz font: shaping it must use its own cmap and fall back for the
    // characters it lacks, without crashing or returning nothing.
    const char *hi = "hi";
    GlyphInst gi[8];
    ClipRect clip;
    uint32_t cn = 0;
    TextRun tr;
    memset(&tr, 0, sizeof(tr));
    tr.rect = (blood_f32x4){ 10.0f, 20.0f, 200.0f, 40.0f };
    tr.byte_off = 0;
    tr.byte_len = 2;
    tr.size_milli = 256;
    tr.face = 16;
    tr.rgba[3] = 255;
    tr.loose = 1.0f;
    uint32_t n = ui_text_shape(t, &tr, 1, (const uint8_t *)hi, 2, false, gi, 0, 8, &clip, &cn, 1, 0);
    CHECK(n == 2, "bitmap face shapes \"hi\" through fallback: %u glyphs", n);

    // Its own glyphs draw from the fixed strike at this size.
    const char *two = "🫠🫠";
    uint32_t len = (uint32_t)strlen(two);
    ui_text_begin_frame(t);
    cn = 0;
    tr.byte_len = len;
    n = ui_text_shape(t, &tr, 1, (const uint8_t *)two, len, false, gi, 0, 8, &clip, &cn, 1, 0);
    CHECK(n == 2, "bitmap face shapes two emoji: %u glyphs", n);
    if (n == 2) {
        for (uint32_t i = 0; i < n; i++) {
            CHECK(gi[i].pos[0] >= tr.rect[0] - 1.0f && gi[i].pos[0] < tr.rect[0] + tr.rect[2],
                "bitmap glyph %u x=%.2f inside run rect", i, (double)gi[i].pos[0]);
            CHECK(gi[i].pos[1] >= tr.rect[1] - 1.0f && gi[i].pos[1] < tr.rect[1] + tr.rect[3],
                "bitmap glyph %u y=%.2f inside run rect", i, (double)gi[i].pos[1]);
            CHECK(gi[i].size[0] > 0.0f && gi[i].size[0] <= 24.0f && gi[i].size[1] > 0.0f && gi[i].size[1] <= 24.0f,
                "bitmap glyph %u size=%.1fx%.1f at 16pt", i, (double)gi[i].size[0], (double)gi[i].size[1]);
        }
        CHECK(gi[1].pos[0] > gi[0].pos[0], "bitmap glyphs advance left to right");
    }
    float m[4];
    bool got_metrics = ui_text_font_metrics(t, 16.0f, 16, m);
    CHECK(got_metrics && m[0] > 0.0f && m[1] >= 0.0f && m[0] + m[1] > 0.0f && m[0] + m[1] <= 40.0f,
        "bitmap face metrics at 16pt: %s asc=%.2f desc=%.2f", got_metrics ? "" : "missing", got_metrics ? (double)m[0] : 0.0, got_metrics ? (double)m[1] : 0.0);

    const char *bitmap_strings[] = { "🫠", "🫡 🫵 🫢", "Hi 🫠!", "hi", "👍🏽", "🇯🇵", "👨‍👩‍👧", "1️⃣", NULL };
    const float sizes[] = { 16.0f, 24.0f, 140.0f };
    for (int si = 0; si < 3; si++) {
        float size = sizes[si];
        for (int i = 0; bitmap_strings[i]; i++) {
            const char *s = bitmap_strings[i];
            uint32_t slen = (uint32_t)strlen(s);
            float pw = painted_width(t, 1.0f, s, size, 16);
            float mw = ui_text_measure(t, 1.0f, (const uint8_t *)s, slen, size, 0, (const uint8_t *)fam, fam_len);
            CHECK(pw > 0.0f, "bitmap face %gpt \"%s\": nothing painted", (double)size, s);
            CHECK(pw > 0.0f && fabsf(mw - pw) <= 0.05f,
                "bitmap face %gpt \"%s\": painted=%.3f measured=%.3f diff=%+.3f",
                (double)size, s, (double)pw, (double)mw, (double)(mw - pw));
        }
    }
    // 140pt grows the 109px strike; its advance scales with the size.
    float pw16 = painted_width(t, 1.0f, "🫠", 16.0f, 16);
    float pw140 = painted_width(t, 1.0f, "🫠", 140.0f, 16);
    float ratio = pw16 > 0.0f ? pw140 / pw16 : 0.0f;
    CHECK(pw16 > 0.0f && fabsf(ratio - 140.0f / 16.0f) < 0.05f, "bitmap face upscale ratio 140/16: got %.4f", (double)ratio);
    ui_text_destroy(t);
}

static void make_run(TextRun *tr, float x, float y, float w, float h, uint32_t len, float size_pt, uint8_t align) {
    memset(tr, 0, sizeof(*tr));
    tr->rect = (blood_f32x4){ x, y, w, h };
    tr->byte_off = 0;
    tr->byte_len = len;
    tr->size_milli = (uint16_t)(size_pt * 16.0f);
    tr->face = 0;
    tr->align = align;
    tr->rgba[3] = 255;
    tr->loose = 1.0f;
}

static uint8_t *render_headless(UiGpu *g, uint32_t w, uint32_t h, const TextRun *runs, uint32_t rn, const char *text) {
    uint64_t us = ui_gpu_render_scene(g, NULL, 0, NULL, 0, runs, rn, (const uint8_t *)text, (uint64_t)strlen(text),
        NULL, 0, NULL, 0, NULL, 0, 0.0f);
    CHECK(us > 0, "ui_gpu_render_scene returned %llu us", (unsigned long long)us);
    uint8_t *px = malloc((size_t)w * h * 4);
    if (!px) return NULL;
    uint64_t got = ui_gpu_read_pixels(g, px, (uint64_t)w * h * 4);
    CHECK(got == (uint64_t)w * h * 4, "ui_gpu_read_pixels read %llu of %u", (unsigned long long)got, w * h * 4);
    return px;
}

static int max_dark_row(const uint8_t *px, uint32_t w, uint32_t h) {
    int maxr = -1;
    for (uint32_t y = 0; y < h; y++) {
        for (uint32_t x = 0; x < w; x++) {
            const uint8_t *p = px + ((size_t)y * w + x) * 4;
            if (p[0] < 128 && p[1] < 128 && p[2] < 128) { maxr = (int)y; break; }
        }
    }
    return maxr;
}

// A frame far larger than the glyph buffer's first allocation: every wrapped line must draw, so
// the buffer grows until the whole frame fits instead of clipping at the first size.
static void test_large_text_frame(void) {
    uint32_t w = 1000, h = 700;
    UiSurface surf = { .kind = UI_SURFACE_HEADLESS };
    UiGpu *g = ui_gpu_create(&surf, w, h, 1.0f);
    CHECK(g != NULL, "headless ui_gpu_create %ux%u", w, h);
    if (!g) return;
    ui_gpu_set_theme(g, true);
    size_t cap = 40000, n = 0;
    char *text = malloc(cap);
    if (!text) { ui_gpu_destroy(g); return; }
    for (int i = 0; i < 2880; i++) n += (size_t)snprintf(text + n, cap - n, "w%03d ", i % 1000);
    TextRun tr;
    make_run(&tr, 10.0f, 10.0f, 980.0f, 680.0f, (uint32_t)n, 8.0f, 0);
    uint8_t *px = render_headless(g, w, h, &tr, 1, text);
    if (px) {
        int maxr = max_dark_row(px, w, h);
        CHECK(maxr >= 400, "large text frame: text stops at row %d of %u (expected the whole frame)", maxr, h);
        printf("large_text_frame: max dark row %d\n", maxr);
        free(px);
    }
    free(text);
    ui_gpu_destroy(g);
}

// Overlay-only banded text (no base bands at all) with a lowered icon run, and more glyphs than
// the buffer starts with: the growth pass must shape every layer again without a NULL band table.
static void test_overlay_icon_overflow(void) {
    uint32_t w = 400, h = 1200;
    UiSurface surf = { .kind = UI_SURFACE_HEADLESS };
    UiGpu *g = ui_gpu_create(&surf, w, h, 1.0f);
    CHECK(g != NULL, "headless ui_gpu_create %ux%u", w, h);
    if (!g) return;
    ui_gpu_set_theme(g, true);
    size_t cap = 20000, n = 0;
    char *text = malloc(cap);
    if (!text) { ui_gpu_destroy(g); return; }
    for (int i = 0; i < 840; i++) n += (size_t)snprintf(text + n, cap - n, "w%03d ", i % 1000);
    uint8_t align = (uint8_t)(UI_RUN_OVERLAY | UI_RUN_BANDED | UI_RUN_CLIP_INDEX);
    uint32_t lanes[4] = { UI_NO_CLIP, 1u, 0u, 0u };
    TextRun runs[2];
    make_run(&runs[0], 10.0f, 10.0f, 380.0f, 30.0f, 4, 8.0f, align);
    memcpy(&runs[0].clip, lanes, sizeof(lanes));
    runs[0].rgba[0] = 255; runs[0].rgba[1] = 0; runs[0].rgba[2] = 0;
    make_run(&runs[1], 10.0f, 40.0f, 380.0f, 1150.0f, (uint32_t)n, 8.0f, align);
    memcpy(&runs[1].clip, lanes, sizeof(lanes));
    runs[1].rgba[0] = 0; runs[1].rgba[1] = 0; runs[1].rgba[2] = 0;
    ui_gpu_set_icon_run_prefix(g, 1);
    uint8_t *px = render_headless(g, w, h, runs, 2, text);
    if (px) {
        int maxr = max_dark_row(px, w, h);
        int red = 0;
        // ui_gpu_read_pixels returns BGRA texels.
        for (uint32_t y = 0; y < 60; y++) {
            for (uint32_t x = 0; x < w; x++) {
                const uint8_t *p = px + ((size_t)y * w + x) * 4;
                if ((int)p[2] - (int)p[0] > 30) red++;
            }
        }
        CHECK(red > 0, "overlay icon run drew %d red pixels", red);
        CHECK(maxr > 200, "overlay caller run stops at row %d (expected wrapped text down the frame)", maxr);
        printf("overlay_icon_overflow: red=%d max dark row=%d\n", red, maxr);
        free(px);
    }
    free(text);
    ui_gpu_destroy(g);
}

int main(void) {
    test_parity();
    test_fallback_emoji();
    test_cluster_fallback();
    test_cjk_cache_hits();
    test_warm_frame_loads();
    test_cache_eviction();
    test_bitmap_ellipsis();
    test_bitmap_face();
    test_large_text_frame();
    test_overlay_icon_overflow();
    if (failures) {
        printf("renderer: %d check(s) failed\n", failures);
        return 1;
    }
    printf("renderer: all checks passed\n");
    return 0;
}
