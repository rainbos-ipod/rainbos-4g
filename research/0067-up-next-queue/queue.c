/* Ticket 0067: Play Next and Play Later on 3.1.1's playing queue, from Apple's own hold-Select add.
 * Research stub, not part of the core. Linked at 0x380000, the DRAM alias of 0x10380000. See README.md.
 *
 * Holding Select on a browse row runs browse member 0xf0 (0xb200c), which calls 0xb1cd4(manager, row): a row adds
 * one song through 0x472f0, row -1 adds every song of the chosen album or artist through 0x48878. Both end in
 * 0x47ea4(entry, list, position, 0) with the On-The-Go list as the target. While the debug block's mode is 1 or 2
 * the stub sends those calls to the playing queue instead: mode 1 after the playing entry (Play Next), mode 2 at
 * the end (Play Later). Mode 0 leaves Apple's behaviour alone. */
typedef unsigned int u32;
typedef unsigned short u16;
#define W(p, o) (*(volatile u32 *)((u32)(p) + (o)))
#define H(p, o) (*(volatile u16 *)((u32)(p) + (o)))

/* Debug block at 0x10381000, read with break_log's peek step. The first word holds the magic once a hook has run.
 *  [1] mode, poked by the run: 0 stock, 1 Play Next, 2 Play Later
 *  [2] holds seen at 0xb1cd4     [3] entries sent to the queue    [4] calls refused (left to Apple)
 *  [5] manager                   [6] queue (manager + 0x44)        [7] On-The-Go (manager + 0x48)
 *  [8] audio (prefs + 4)         [9] playing entry at the last insert
 *  [10] the queue's count before the last insert, root + 0x2e      [11] caller of the last 0x47ea4
 *  [12] entries sent by the last hold                              [16..31] the tracks of the first 16, in order
 *  A snapshot is taken at each hold and before each entry sent:
 *  [32] queue at the last snapshot, [33] its count, [34] playing entry, [35] its track, [36] the last entry's track, [37] root
 *  [40..55] the tracks of the playing entry and the 15 after it, by the list's next links (+8) */
#define dbg ((volatile u32 *)0x381000)

static u32 first;
static u32 pos[2];

static void snapshot(u32 manager)
{
    u32 queue = W(manager, 0x44), audio = W(W(manager, 0), 4), cur, root, e;
    int i;
    dbg[32] = queue;
    if (!queue || !audio)
        return;
    root = W(queue, 0x24);
    cur = W(audio, 0x2a8);
    dbg[37] = root;
    dbg[33] = root ? H(root, 0x2e) : 0;
    dbg[34] = cur;
    dbg[35] = cur ? W(cur, 0x20) : 0;
    dbg[36] = root && W(root, 0x24) ? W(W(root, 0x24), 0x20) : 0;
    for (i = 0, e = cur; i < 16; i++, e = e ? W(e, 8) : 0)
        dbg[40 + i] = e ? W(e, 0x20) : 0;
}

/* Hook at 0xb1cd4: (manager, row). Runs before Apple's code, which then adds as usual. */
void on_hold(u32 manager, int row)
{
    (void)row;
    dbg[0] = 0x67676767u;
    dbg[2]++;
    dbg[5] = manager;
    snapshot(manager);
    dbg[12] = 0;
    first = 1;
}

/* Hook at 0x47ea4: r[0] the entry to copy, r[1] the target list, r[2] the position or 0 for the end, r[3] flags,
 * r[13] the caller. 0x472f0 keeps the manager in r7 and 0x48878 in r6. Rewrites r[1] and r[2] in place. */
void on_append(u32 *r)
{
    u32 lr = r[13], manager, queue, otg, audio, cur, root;
    if (lr == 0x47370)
        manager = r[7];
    else if (lr == 0x48968)
        manager = r[6];
    else
        return;
    otg = W(manager, 0x48);
    if (!dbg[1] || r[1] != otg)
        return;
    queue = W(manager, 0x44);
    audio = W(W(manager, 0), 4);
    cur = audio ? W(audio, 0x2a8) : 0;
    root = queue ? W(queue, 0x24) : 0;
    dbg[6] = queue;
    dbg[7] = otg;
    dbg[8] = audio;
    dbg[11] = lr;
    /* Only a queue the player is playing from, that is not On-The-Go itself, and a playing entry of that queue. */
    if (!queue || queue == otg || !root || W(audio, 0x2a4) != queue || !cur || W(cur, 0) != queue) {
        dbg[4]++;
        return;
    }
    if (dbg[1] == 1) {
        /* Each later song of one hold goes after the one before it, so an album keeps its order. */
        pos[0] = root;
        pos[1] = first ? cur : W(pos[1], 8);
        r[2] = (u32)pos;
    } else {
        r[2] = 0;
    }
    first = 0;
    snapshot(manager);
    dbg[9] = cur;
    dbg[10] = H(root, 0x2e);
    if (dbg[12] < 16)
        dbg[16 + dbg[12]] = W(r[0], 0x20);
    dbg[12]++;
    dbg[3]++;
    r[1] = queue;
}

/* Trampolines. Each saves the registers, calls C, restores them, runs the instruction its branch replaced and
 * continues after it. */
__asm__(
    ".global tramp_hold\n"
    "tramp_hold:\n"
    "  push {r0-r3, r12, lr}\n"
    "  bl on_hold\n"
    "  pop {r0-r3, r12, lr}\n"
    "  push {r1, r2, r3, r4, r5, r6, r7, lr}\n" /* 0xb1cd4 */
    "  ldr pc, =0xb1cd8\n"
    ".global tramp_append\n"
    "tramp_append:\n"
    "  push {r0-r12, lr}\n"
    "  mov r0, sp\n"
    "  bl on_append\n"
    "  pop {r0-r12, lr}\n"
    "  push {r3, r4, r5, r6, r7, lr}\n" /* 0x47ea4 */
    "  ldr pc, =0x47ea8\n"
    "  .ltorg\n");
