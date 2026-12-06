/* The EQ pre-cut, ticket 0069 in the installer repository.
 *
 * Apple's EQ scales each 16-bit sample up by 2^9, runs it through up to five Q24 biquads and clamps it back to 16
 * bits at IRAM 0x40000598 with no pre-cut, so a preset that boosts clips any loud content at its boost. R & B
 * gives +7.4 dB at 100 Hz and clips everything there above -7.4 dBFS. The fix lowers the preset's software stages
 * by their peak gain as the loader fills the EQ block: the loader 0x105884, on the COP, copies the records of the
 * preset's filter numbers into the block, and hook_eq_precut runs just before it marks the block ready, at
 * 0x1059bc. The core sweeps the cascade of the stages the block flags as software biquads over the whole band,
 * finds the peak power gain, and scales b0, b1 and b2 of the first flagged stage by 1/peak, a little more, for each
 * of the two rate sets. A preset that only cuts is left exactly as Apple made it, and with EQ off the loader skips
 * the block and this never runs. The codec's bass and treble records are not touched.
 *
 * Because the sweep reads the block, not Apple's table, it covers any record the loader copies, including records
 * an extension appends to the table (ticket 0073). */

typedef unsigned int u32;
typedef int s32;
typedef long long s64;
typedef unsigned long long u64;

/* The EQ block in fast RAM: lock, ready, one flag per stage (1 for a software biquad), then the coefficients of
 * the five stages at 44.1 kHz and at 48 kHz, each b0 b1 b2 -a1 -a2 in Q24. */
#define EQ_BLOCK 0x40000f54
#define EQ_STAGES 5
#define EQ_FLAGS (EQ_BLOCK + 0x08)
#define EQ_44K (EQ_BLOCK + 0x1c)
#define EQ_48K (EQ_BLOCK + 0x80)

#define ONE_Q16 (1LL << 16)
#define ONE_Q24 (1 << 24)
#define ONE_Q30 (1 << 30)
/* A power gain beyond 2^15, 45 dB, is no filter anyone asks for; capping there in Q16 keeps the products of two
 * gains in 64 bits. */
#define POWER_CAP (1LL << 31)

/* The sweep: from 20 Hz at 44.1 kHz up to half the rate, in octaves of 24 even steps. Each octave starts where
 * the last ended and its step is twice the last's, so only the first angle and step are constants: cos and sin of
 * 2 pi 20 / 44100 and of a 24th of it, in Q30. */
#define SWEEP_COS 0x3fffeef9
#define SWEEP_SIN 0x2eafba
#define STEP_COS 0x3ffffff8
#define STEP_SIN 0x1f1fd
#define STEPS_PER_OCTAVE 24
#define OCTAVES 11

/* 1/64 more cut than the peak, about 0.14 dB, for a peak that falls between the sweep's steps. */
#define MARGIN_SHIFT 6

static u64 udiv64(u64 n, u64 d)
{
    u64 q = 0, r = 0;
    for (int i = 63; i >= 0; i--) {
        r = r << 1 | (n >> i & 1);
        if (r >= d) {
            r -= d;
            q |= 1ULL << i;
        }
    }
    return q;
}

static u64 isqrt64(u64 x)
{
    u64 r = 0, bit = 1ULL << 62;
    while (bit > x)
        bit >>= 2;
    while (bit) {
        if (x >= r + bit) {
            x -= r + bit;
            r = (r >> 1) + bit;
        } else {
            r >>= 1;
        }
        bit >>= 2;
    }
    return r;
}

static s64 q30(s64 a, s32 b)
{
    return a * b >> 30;
}

/* |p0 + p1 e^-jw + p2 e^-2jw|^2 in Q48, from Q24 coefficients and cos and sin of w and 2w in Q30. */
static u64 power(s32 p0, s32 p1, s32 p2, s32 c1, s32 s1, s32 c2, s32 s2)
{
    s64 re = p0 + q30(p1, c1) + q30(p2, c2);
    s64 im = q30(p1, s1) + q30(p2, s2);
    return (u64)(re * re) + (u64)(im * im);
}

/* The power gain of the flagged stages at angle w, in Q16. */
static s64 cascade(const s32 *coef, const u32 *flags, s32 c1, s32 s1)
{
    s32 c2 = (s32)(((s64)c1 * c1 >> 29) - ONE_Q30), s2 = (s32)((s64)s1 * c1 >> 29);
    s64 gain = ONE_Q16;
    for (int i = 0; i < EQ_STAGES; i++, coef += 5) {
        if (flags[i] != 1)
            continue;
        u64 num = power(coef[0], coef[1], coef[2], c1, s1, c2, s2);
        u64 den = power(ONE_Q24, -coef[3], -coef[4], c1, s1, c2, s2);
        while (num >> 46) {
            num >>= 1;
            den >>= 1;
        }
        s64 r = den ? (s64)udiv64(num << 16, den) : POWER_CAP;
        gain = gain * (r < POWER_CAP ? r : POWER_CAP) >> 16;
        if (gain > POWER_CAP)
            gain = POWER_CAP;
    }
    return gain;
}

static s64 peak_gain(const s32 *coef, const u32 *flags)
{
    s64 peak = cascade(coef, flags, ONE_Q30, 0), g;
    s32 c = SWEEP_COS, s = SWEEP_SIN, dc = STEP_COS, ds = STEP_SIN;
    for (int o = 0; o < OCTAVES; o++) {
        for (int k = 0; k < STEPS_PER_OCTAVE && s >= 0; k++) {
            if ((g = cascade(coef, flags, c, s)) > peak)
                peak = g;
            s32 nc = (s32)(q30(c, dc) - q30(s, ds));
            s = (s32)(q30(s, dc) + q30(c, ds));
            c = nc;
        }
        s32 ndc = (s32)(((s64)dc * dc >> 29) - ONE_Q30);
        ds = (s32)((s64)ds * dc >> 29);
        dc = ndc;
    }
    if ((g = cascade(coef, flags, -ONE_Q30, 0)) > peak)
        peak = g;
    return peak;
}

static void precut(s32 *coef, const u32 *flags)
{
    int first = 0;
    while (first < EQ_STAGES && flags[first] != 1)
        first++;
    if (first == EQ_STAGES)
        return;
    s64 peak = peak_gain(coef, flags);
    if (peak <= ONE_Q16)
        return;
    /* The amplitude cut in Q24 is sqrt(2^48 / (peak / 2^16)) = 2 sqrt(2^62 / peak). */
    s64 cut = (s64)isqrt64(udiv64(1ULL << 62, (u64)peak)) * 2;
    cut -= cut >> MARGIN_SHIFT;
    s32 *b = coef + 5 * first;
    for (int i = 0; i < 3; i++)
        b[i] = (s32)((s64)b[i] * cut >> 24);
}

/* hook_eq_precut, on the COP, inside Apple's EQ loader with the block filled and not yet ready. */
void core_eq_precut(void)
{
    const u32 *flags = (const u32 *)EQ_FLAGS;
    precut((s32 *)EQ_44K, flags);
    precut((s32 *)EQ_48K, flags);
}
