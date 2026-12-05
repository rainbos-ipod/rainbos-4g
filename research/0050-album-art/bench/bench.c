/* Ticket 0050: what decoding album art on the player would cost. Decodes a baseline JPEG held in RAM with
 * TJpgDec (fetched by build.sh, not kept here) at the largest 1/2^n scale that still covers the target side,
 * area-averages a centred square to side x side, dithers to the 4G mono's four shades and packs 2 bits a pixel
 * the way 3.1.1 stores bitmaps. fbwatch's call step runs bench() in rainbow-emu and counts its instructions. */
#include <stdint.h>
#include <stddef.h>
#include "tjpgd.h"

void *memset(void *d, int c, size_t n) { uint8_t *p = d; while (n--) *p++ = (uint8_t)c; return d; }
void *memcpy(void *d, const void *s, size_t n) { uint8_t *p = d; const uint8_t *q = s; while (n--) *p++ = *q++; return d; }

/* The ARM7TDMI has no divide instruction. */
unsigned __aeabi_uidiv(unsigned n, unsigned d) {
    unsigned q = 0, r = 0;
    for (int i = 31; i >= 0; i--) { r = r << 1 | ((n >> i) & 1); if (r >= d) { r -= d; q |= 1u << i; } }
    return q;
}
int __aeabi_idiv(int n, int d) {
    unsigned q = __aeabi_uidiv(n < 0 ? -(unsigned)n : (unsigned)n, d < 0 ? -(unsigned)d : (unsigned)d);
    return (n < 0) != (d < 0) ? -(int)q : (int)q;
}

#define MAXG 256
typedef struct { const uint8_t *p; uint32_t len, pos; uint32_t gw, gh; } io_t;
static uint8_t work[4096];
static uint8_t gray[MAXG * MAXG];
static int16_t err[2][MAXG + 2];

static size_t in_func(JDEC *jd, uint8_t *buf, size_t n) {
    io_t *io = jd->device;
    if (n > io->len - io->pos) n = io->len - io->pos;
    if (buf) memcpy(buf, io->p + io->pos, n);
    io->pos += n;
    return n;
}

static int out_func(JDEC *jd, void *bitmap, JRECT *r) {
    io_t *io = jd->device;
    const uint8_t *s = bitmap;
    for (unsigned y = r->top; y <= r->bottom; y++)
        for (unsigned x = r->left; x <= r->right; x++, s++)
            if (y < MAXG && x < MAXG) gray[y * MAXG + x] = *s;
    return 1;
}

/* Returns (scaled width << 16 | scaled height), or a negative TJpgDec error. */
int32_t bench(const uint8_t *jpg, uint32_t len, uint8_t *out, uint32_t side) {
    io_t io = { jpg, len, 0, 0, 0 };
    JDEC jd;
    JRESULT rc = jd_prepare(&jd, in_func, work, sizeof work, &io);
    if (rc != JDR_OK) return -(int32_t)rc;
    uint8_t scale = 0;
    while (scale < 3 && ((jd.width < jd.height ? jd.width : jd.height) >> (scale + 1)) >= side) scale++;
    rc = jd_decomp(&jd, out_func, scale);
    if (rc != JDR_OK) return -100 - (int32_t)rc;
    uint32_t gw = jd.width >> scale, gh = jd.height >> scale;
    if (gw > MAXG) gw = MAXG;
    if (gh > MAXG) gh = MAXG;
    uint32_t sq = gw < gh ? gw : gh, x0 = (gw - sq) / 2, y0 = (gh - sq) / 2;
    uint32_t rb = ((side * 2 + 7) / 8 + 3) & ~3u;
    memset(out, 0, rb * side);
    memset(err, 0, sizeof err);
    for (uint32_t y = 0; y < side; y++) {
        int16_t *cur = err[y & 1] + 1, *nxt = err[(y + 1) & 1] + 1;
        memset(nxt - 1, 0, sizeof err[0]);
        uint32_t sy0 = y0 + y * sq / side, sy1 = y0 + (y + 1) * sq / side;
        for (uint32_t x = 0; x < side; x++) {
            uint32_t sx0 = x0 + x * sq / side, sx1 = x0 + (x + 1) * sq / side, sum = 0, n = 0;
            for (uint32_t yy = sy0; yy < sy1; yy++)
                for (uint32_t xx = sx0; xx < sx1; xx++) { sum += gray[yy * MAXG + xx]; n++; }
            int32_t v = (int32_t)(n ? sum / n : 255) + cur[x];
            int32_t q = v < 43 ? 0 : v < 128 ? 1 : v < 213 ? 2 : 3;
            int32_t e = v - q * 85;
            cur[x + 1] += (int16_t)(e * 7 / 16); nxt[x - 1] += (int16_t)(e * 3 / 16);
            nxt[x] += (int16_t)(e * 5 / 16); nxt[x + 1] += (int16_t)(e / 16);
            out[y * rb + x / 4] |= (uint8_t)((3 - q) << (6 - 2 * (x % 4)));
        }
    }
    return (int32_t)(gw << 16 | gh);
}

__attribute__((naked, section(".text.start"))) void start(void) {
    __asm__ volatile("bl bench\n" "done: b done\n");
}
