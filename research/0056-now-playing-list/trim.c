/* Ticket 0056: the playing list's order caches, trimmed. Research stub, not part of the core.
 * Linked at 0x380000, the DRAM alias of 0x10380000, or where run.py says. See README.md.
 *
 * A list keeps four arrays of order caches, each slot an order (0x9afbc resolves 0x27 to the play order):
 *   +0x12c[o] every entry in order o (0x3a63c)   +0x1c8[o] its (entry, position) pairs sorted by entry (0x3a590)
 *   +0x264[o] the tracks in order o (0x3a768)    +0x300[o] its pairs, the same way
 * Playing builds +0x264 and +0x300 of the play order, and +0x12c[1] and +0x12c[4] (by entry ID) for 0x65394.
 *
 * pos_scan replaces 0x7205c, entry -> position in an order, by a scan of +0x264[o] instead of a binary search of
 * +0x300[o], so +0x300 is never built. id_walk replaces 0x65394, list and ID -> entry, by a scan of the play
 * order's +0x264 and then a walk of the list's tree, instead of a binary search of +0x12c[4], so +0x12c is never
 * built for a list without groups. Both try the positions they answered last before scanning. order_trim
 * wraps 0x3a768 and, once an order other than 1 is built, frees +0x264[1], which Apple rebuilds from the tree
 * when asked. run.py installs any of the three. */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#define W(p, o) (*(volatile u32 *)((u32)(p) + (o)))
#define H(p, o) (*(volatile u16 *)((u32)(p) + (o)))
#define B(p, o) (*(volatile u8 *)((u32)(p) + (o)))

/* Debug block at 0x10381000, read with break_log's peek step.
 *  [0] magic once a hook ran   [1] pos_scan calls   [2] of them answered by a scan   [3] id_find calls
 *  [4] of them answered by a scan   [5] arrays freed by order_trim   [6] the last list seen
 *  [7] entries read by scans, in all   [8] lookups that found nothing   [9] tree walks */
#ifndef DBG
#define DBG 0x381000
#endif
#define dbg ((volatile u32 *)DBG)

typedef void (*resolve_fn)(u32 list, u32 *order, u8 *reverse);
typedef int (*build_fn)(u32 list, u32 order);
typedef int (*valid_fn)(u32 list);
typedef void (*free_fn)(u32 p);
#define apple_resolve_order ((resolve_fn)0x9afbc)
#define apple_build_order ((build_fn)0x3a768)
#define apple_list_valid ((valid_fn)0xaa4f4)
#define apple_free_array ((free_fn)0x53a4c)
#define PLAY_ORDER 0x27

int orig_order(u32 list, u32 order);

/* The track array of an order, built if missing: count at +0xc, entries from +0x10. */
static u32 tracks(u32 list, u32 *order, u8 *rev)
{
    u32 arr;
    apple_resolve_order(list, order, rev);
    if (*order == 0 || *order >= 0x27)
        return 0;
    arr = W(list, 0x264 + 4 * *order);
    if (!arr) {
        apple_build_order(list, *order);
        arr = W(list, 0x264 + 4 * *order);
    }
    return arr;
}

/* Apple asks about the same few entries about 60 times a second, so each lookup first tries the positions it
 * answered last. A hint is only trusted after reading the array, which is current while its slot points at it:
 * Apple frees the caches whenever the list changes. */
#define HINTS 4
static u32 hint[HINTS], next_hint;

static int find(u32 arr, u32 entry, u32 id)
{
    u32 n = W(arr, 0xc), i, k, e;
    for (k = 0; k < HINTS; k++) {
        for (i = hint[k] ? hint[k] - 1 : 0; i <= hint[k] + 1 && i < n; i++) {
            e = W(arr, 0x10 + 4 * i);
            if (entry ? e == entry : W(e, 0x10) == id)
                return (int)i;
        }
    }
    dbg[entry ? 2 : 4]++;
    for (i = 0; i < n; i++) {
        e = W(arr, 0x10 + 4 * i);
        if (entry ? e == entry : W(e, 0x10) == id)
            break;
    }
    dbg[7] += i;
    if (i == n)
        return -1;
    hint[next_hint] = i;
    next_hint = (next_hint + 1) % HINTS;
    return (int)i;
}

/* 0x7205c(entry, order): the entry's position in the order, counted from the end when the order is reversed,
 * or -1. Apple's checks first: the entry, its list and its parent, and an order. */
int pos_scan(u32 entry, u32 order)
{
    u32 list, arr;
    u8 rev = 0;
    int i;
    dbg[0] = 0x56565656u;
    dbg[1]++;
    if (!entry || !(list = W(entry, 0)) || !W(entry, 4) || !order)
        return -1;
    dbg[6] = list;
    if (!(arr = tracks(list, &order, &rev)) || (i = find(arr, entry, 0)) < 0) {
        dbg[8]++;
        return -1;
    }
    return rev ? (int)W(arr, 4) - 1 - i : i;
}

/* A walk of the list's tree, for an ID the play order doesn't hold, such as a group's: a group (+0x1d bit 0)
 * holds its first child at +0x20; entries link to the next at +8 and to the parent at +4. */
static u32 walk(u32 root, u32 id)
{
    u32 e = root;
    dbg[9]++;
    while (e) {
        if (W(e, 0x10) == id)
            return e;
        if ((B(e, 0x1d) & 1) && W(e, 0x20)) {
            e = W(e, 0x20);
            continue;
        }
        while (e && e != root && !W(e, 8))
            e = W(e, 4);
        e = (e && e != root) ? W(e, 8) : 0;
    }
    return 0;
}

/* 0x65394(list, id): the entry with that ID (+0x10), the root included, or 0. Looks in the play order's track
 * array, then walks the tree. */
u32 id_walk(u32 list, u32 id)
{
    u32 root, arr, order = PLAY_ORDER, e;
    u8 rev;
    int i;
    dbg[0] = 0x56565656u;
    dbg[3]++;
    if (!apple_list_valid(list) || !id || !(root = W(list, 0x24)))
        return 0;
    dbg[6] = list;
    if (W(root, 0x10) == id)
        return root;
    if ((arr = tracks(list, &order, &rev)) && (i = find(arr, 0, id)) >= 0)
        return W(arr, 0x10 + 4 * i);
    if (!(e = walk(root, id)))
        dbg[8]++;
    return e;
}

/* 0x3a768(list, order): builds +0x264[order]. On a shuffled list (+0xe4 bit 0), once the shuffle order is built
 * +0x264[1] is only a source for it. */
int order_trim(u32 list, u32 order)
{
    int r = orig_order(list, order);
    dbg[0] = 0x56565656u;
    if (r == 0 && order != 1 && list && (B(list, 0xe4) & 1) && W(list, 0x264 + 4 * order) && W(list, 0x268)) {
        apple_free_array(W(list, 0x268));
        W(list, 0x268) = 0;
        dbg[5]++;
    }
    return r;
}

__asm__(
    ".global orig_order\n"
    "orig_order:\n"
    "  push {r4, r5, r6, r7, r8, lr}\n" /* 0x3a768 */
    "  ldr pc, =0x3a76c\n"
    "  .ltorg\n");
