/* Ticket 0049's gapless stub for stock 3.1.1, emulator only. It keeps the outgoing track's queued audio playing
 * while the next track starts, instead of draining, fading and stopping, and makes the UI ask for the next track
 * within 20 ms of the end instead of up to 500 ms (or a second, when the Preferences save is running).
 *
 * Every hook has the shape a RainbOS extension hook has (sdk/rainbos.h): a handler gets the registers at the site,
 * may change them, and returns; the trampoline then runs the site's own instruction and continues after it. No
 * site is a branch and no handler changes control flow except through registers or memory, so ticket 0077 can
 * carry these handlers into an extension. Sites and their stock words are in build.py; the handoff, in order:
 *
 *   near:  request_near, tick, defer_save: from 2 s before a track's end the music tick runs every 20 ms, and the
 *          once-per-play Preferences save waits.
 *   EOF:   eof_drain: the end-of-file drain stops waiting at once and arms; stock enters state 2 with the ring full.
 *          tx_mode: while armed, the TX does not read state 2 as stopped, so the ring keeps playing.
 *   UI:    command: play (5) passes, repeated EQ commands become no-ops, anything else drains first and disarms.
 *          no_stop: the play command neither fades, stops nor marks the output stopped.
 *   setup: output_mode, ring_setup, track_start, track_started: the next track's set-up keeps the running output,
 *          its ring and the decoder-output counters; the handoff ends. other_decoder drains before stock stops.
 *   WAV:   wav_left fixes the decoder's lost last slot; wav_short, worker_dsp and worker_bytes send its short last
 *          slot through the DSP and out with only its real frames.
 */
typedef unsigned int u32;

/* r[0] to r[12], then lr at r[13]; the site's sp is &r[14]. */
#define SP(r) ((u32 *)&(r)[14])

#define FAST_MS 20u
#define SLOW_MS 500u
#define HOLD_TICKS 25u /* half a second of fast ticks */

struct state {
    u32 armed;      /* the outgoing track's ring is still playing and the next track will join it */
    u32 near;       /* a request ended within NEAR_MS at the last tick: the UI's music tick runs fast */
    u32 note_buf;   /* the slot the WAV decoder's last, short read went to */
    u32 note_bytes; /* and its real bytes */
    u32 handoffs, drains, shorts;
    u32 saved[6];   /* the engine's decoder-output counters, kept across a handoff */
    u32 pos, len;   /* the last request position and length the tick saw, for the probe */
    u32 near_next;  /* near, gathered over this tick's requests */
    u32 hold;       /* fast ticks still owed to a handoff: a finished request no longer reports its end */
};

#define S (*(volatile struct state *)0x00378000)

/* Apple's functions (stock 3.1.1). */
#define ring_empty ((u32(*)(u32))0x12c970)  /* (queue) -> 1 when the output ring holds nothing */
#define engine_wait ((void (*)(u32))0x129614) /* (engine) the stock drain's wait step */
#define request_position ((int (*)(u32, u32 *))0xdc944) /* (request + 0x14, &ms) -> 0 and the position */

/* The tick looks once per 500 ms, a new period takes effect from the next tick, and the Preferences save runs before
 * the look in the same tick: two ticks ahead and then some. */
#define NEAR_MS 2000u

static inline u32 word(u32 a) { return *(volatile u32 *)a; }
static inline u32 queue_of(u32 engine) { return word(engine + 0x2e80); }

/* Plays the ring out, as the stock drain 0x116e94 does. The TX keeps playing while armed, so drain first. */
static void drain(u32 engine)
{
    while (!ring_empty(queue_of(engine)))
        engine_wait(engine);
    S.drains++;
}

/* 0x4f0a4 `sub r6, r1, r0`, the WAV decoder's bytes left: r1 the data's end, r0 the position plus a slot (r5),
 * which loses the last slot. Take the slot back. */
void wav_left(u32 *r) { r[0] -= r[5]; }

/* 0x4f0d0 `mov r5, r6`: the last read is short; r8 is the slot, r6 its real bytes. */
void wav_short(u32 *r)
{
    S.note_buf = r[8];
    S.note_bytes = r[6];
}

/* 0x15a8c4 `add r1, r4, #0x88`, before the output worker's DSP call: r2 the slot, r3 its bytes. The DSP (the EQ)
 * sees only a short slot's real bytes. */
void worker_dsp(u32 *r)
{
    if (S.note_buf == r[2])
        r[3] = S.note_bytes;
}

/* 0x15a8cc `mov r5, r0`, after the DSP: r0 the bytes to submit, r4 the output queue, its slot at +0xdc. */
void worker_bytes(u32 *r)
{
    if (S.note_buf && S.note_buf == word(r[4] + 0xdc)) {
        r[0] = S.note_bytes;
        S.note_buf = 0;
        S.shorts++;
    }
}

/* 0x116eac `cmp r0, #0`, in the end-of-file drain 0x116e94 after its ring test: r4 the engine. With the output
 * running, stop waiting and arm: stock enters state 2 with the ring still full. */
void eof_drain(u32 *r)
{
    if (word(r[4] + 0x1940)) {
        S.armed = 1;
        S.hold = HOLD_TICKS;
        r[0] = 1;
    }
}

/* 0x123f9c `cmp r0, #0`, in the TX play-mode query after its state-2 test: armed, state 2 is not stopped. */
void tx_mode(u32 *r)
{
    if (S.armed)
        r[0] = 0;
}

/* 0x116774 `ldrb r0, [r4, #0x314]`, the engine command: r6 the engine, r4 the engine + 0x1000. */
void command(u32 *r)
{
    if (!S.armed)
        return;
    volatile unsigned char *cmd = (volatile unsigned char *)(r[4] + 0x314);
    u32 queue = queue_of(r[6]);
    if (*cmd == 5)
        return;
    if (*cmd == 0x1f) { /* the EQ preset the UI resends before each track: a no-op when it is the one loaded */
        volatile unsigned char *now = (volatile unsigned char *)(queue + 0x678);
        volatile unsigned char *want = (volatile unsigned char *)(r[4] + 0x318);
        int same = 1;
        for (int k = 0; k < 5; k++)
            same &= now[k] == want[k];
        if (same)
            *cmd = 3; /* the dispatch's default: nothing */
        return;
    }
    if (*cmd == 0x1a) { /* the EQ flags, likewise */
        u32 flags = word(queue + 0xe8), bits = *(volatile unsigned char *)(r[4] + 0x318);
        u32 next = word(r[4] + 0x31c) ? flags | bits : flags & ~bits;
        if (next == flags)
            *cmd = 3;
        return;
    }
    drain(r[6]);
    S.armed = 0;
}

/* 0x116e30 `cmp r0, #0` in 0x116e0c, the play command's stop: r0 is the running flag. Zero takes stock's path for
 * a stopped output, which in state 2 neither fades, stops nor clears the flag. */
void no_stop(u32 *r)
{
    if (S.armed)
        r[0] = 0;
}

/* 0x116000 `ldr r0, [r4, #0xe80]`, before the track set-up calls 0x113090(output, r1 = 0, 2). An r1 outside 0 to 2
 * takes 0x113090's early exit, past the output-pointer reset and the driver message that clears the FIFO. */
void output_mode(u32 *r)
{
    if (S.armed)
        r[1] = 3;
}

/* 0x14ceec `mov r3, r5`, before 0x14ce68 calls the ring set-up 0x14dcd4 with the slot stride r5: a stride above
 * the ring's maximum makes it return 8, the caller's "skip the rest" exit, so the ring keeps its slots. Only for
 * the engine's own track set-up (0x14ce68's caller, at [sp, #28], is 0x11640c); r5 is restored on that exit. */
void ring_setup(u32 *r)
{
    if (S.armed && SP(r)[7] == 0x11640c)
        r[5] = 0x7fffffff;
}

/* 0x116480 `mov r0, r5`, before the decoder-output counters are reset (0x129874): a track starts. */
void track_start(u32 *r)
{
    if (S.armed)
        for (int k = 0; k < 6; k++)
            S.saved[k] = word(r[5] + 0x1948 + 4 * (k < 5 ? k : 6));
}

/* 0x11648c `str r0, [r8, #0x940]` (r0 = 0), which marks the output stopped. The handoff ends here. */
void track_started(u32 *r)
{
    if (!S.armed)
        return;
    for (int k = 0; k < 6; k++)
        *(volatile u32 *)(r[8] + 0x948 + 4 * (k < 5 ? k : 6)) = S.saved[k];
    r[0] = word(r[8] + 0x940);
    S.armed = 0;
    S.hold = HOLD_TICKS;
    S.handoffs++;
}

/* 0x115f60 `ldr r0, [r4, #0xe80]`, where the next track needs another decoder and stock stops the output: play
 * the ring out first. r5 is the engine. */
void other_decoder(u32 *r)
{
    if (S.armed) {
        drain(r[5]);
        S.armed = 0;
    }
}

/* 0x89d80 `mov r0, r6`, in the music tick's look at each request r4 (r6 = r4 + 0x14): its length in ms is
 * at +0x294 and 0xdc944 gives its position in ms, as the tick's own checks at 0x89d9c and 0x89e98 call it. This
 * works for every format. */
void request_near(u32 *r)
{
    u32 pos = 0, len = word(r[4] + 0x294);
    int bad = request_position(r[6], &pos);
    S.pos = bad ? 0xffffffff : pos;
    S.len = len;
    if (len && !bad && pos + NEAR_MS >= len)
        S.near_next = 1;
}

/* 0x81050 `mov r0, r1`, before the music tick restarts its timer r1, whose period in ms is the word at +4. */
void tick(u32 *r)
{
    S.near = S.near_next || S.hold;
    S.near_next = 0;
    if (S.hold)
        S.hold--;
    *(volatile u32 *)(r[1] + 4) = S.near ? FAST_MS : SLOW_MS;
}

/* 0xa79e8 `cmpne r1, #0`, in the once-per-play Preferences save (0xa79d8): r1 is its flag. Near a track's end,
 * read it as clear; it stays set, so the save runs on a tick after the next track starts. */
void defer_save(u32 *r)
{
    if (S.near)
        r[1] = 0;
}
