/* Ticket 0045 demo: an extension-supplied list on Apple's list screen 0x2610.
 * Research stub, not part of the core. Linked at 0x380000, the DRAM alias of 0x10380000. See README.md. */
typedef unsigned int u32;
#define TAGI(n) ((((u32)(n)) << 1) | 1)
#define TAGID(id) ((((u32)(id)) << 2) | 2)
#define NIL 0x80000001u
#define STR 0x53747220u  /* 'Str ' */
#define VMAX 0x564d6178u /* 'VMax' */

extern int lookup_global(u32 scope, u32 tagged, u32 *slot);
extern int vm_call(u32 recv, u32 callee, u32 nargs, u32 *argv, u32 *result);
extern void n_title_save(void *c, int elem);
extern void n_title(void *c, int elem, int str, int prov);
extern void n_clear(void *c, int a, int b);
extern void n_handler(void *c, int a, int b, u32 fnid);
extern void n_onenter(void *c, u32 fnid);
extern void n_onreturn(void *c, u32 fnid);
extern void n_header(void *c, int view);
extern int n_selrow(void *c);
extern int orig50(void *o, u32 type, int id, u32 *out);
extern int orig68(void *o, u32 type, int id, int index, u32 *out);
extern u32 make_fn(u32 index);
extern void store_ref(u32 *slot, u32 value);

/* Extension function IDs, above Apple's last global ID 0x9e7. */
#define EXT_OPEN 0x1000
#define EXT_ENTER 0x1001
#define EXT_CHOOSE 0x1002
#define EXT_BACK 0x1003

int f1_open(u32 recv, u32 nargs, u32 *argv, u32 *result);
int f2_enter(u32 recv, u32 nargs, u32 *argv, u32 *result);
int f3_choose(u32 recv, u32 nargs, u32 *argv, u32 *result);
int f4_back(u32 recv, u32 nargs, u32 *argv, u32 *result);

/* Debug block at 0x10381000, read with break_log's peek step: magic, active, c99d, c99e, chosen row, choose count, enter count, back count */
#define dbg ((volatile u32 *)0x381000)
static const char *const rows[] = {"Flat", "Rock", "Spoken Word", "Treble Booster"};
#define NROWS 4
static char chosen[40];
static const char title[] = "RainbOS list";

#define SCOPE (*(u32 *)(0x1041ba30 + 0x84))

static u32 global(u32 id)
{
    u32 slot = NIL;
    lookup_global(SCOPE, TAGID(id), &slot);
    return slot;
}

static void *cobj(u32 id) { return (void *)(*(u32 *)(global(id) + 0x2c) & ~1u); }

typedef int (*extfn)(u32, u32, u32 *, u32 *);
static const extfn ext_table[] = {f1_open, f2_enter, f3_choose, f4_back};

/* Called from the hook at 0x949d0's not-found exit. Builds a fresh function object the way Apple does for its own
 * IDs, from the empty function 0x7d9 (index 0xa2), and points it at the extension's C function. */
u32 ext_function(u32 id)
{
    u32 *f;
    if (id < EXT_OPEN || id > EXT_BACK)
        return 0;
    f = (u32 *)*(u32 *)(make_fn(0x7d9 - 0x737) + 0x34);
    f[0x38 / 4] = (u32)ext_table[id - EXT_OPEN];
    f[0x44 / 4] = TAGID(id);
    f[0x48 / 4] = 0;
    return (u32)f;
}

/* Replaces the not-found exit at 0x94b7c: r4 = out slot, r5 = found flag, r6 = 0, and the ID is either tagged in
 * r7 (when 0x12f410 rejected it) or untagged in r0 with r7 = 1. */
__asm__(
    ".global nf_tramp\n"
    "nf_tramp:\n"
    "  cmp r7, #1\n"
    "  movne r0, r7, asr #2\n"
    "  bl ext_function\n"
    "  movs r1, r0\n"
    "  movne r6, #1\n"
    "  ldreq r1, =0x80000001\n"
    "  mov r0, r4\n"
    "  bl store_ref\n"
    "  str r6, [r5]\n"
    "  mov r0, #1\n"
    "  pop {r4, r5, r6, r7, r8, pc}\n"
    "  .ltorg\n");

static void call_apple(u32 id, u32 nargs, u32 *argv)
{
    u32 res = NIL;
    u32 f = global(id);
    vm_call(SCOPE, *(u32 *)(f + 0x34), nargs, argv, &res);
}

/* What Artists' native 0xe0498 does after changing the count: the browse commander's virtual +0x48 with
 * ('VMax', 0x3304), which makes the list ask for the count again. */
static void notify_count(void *browse)
{
    u32 vt = *(u32 *)browse;
    ((void (*)(void *, u32, int))(vt + *(u32 *)(vt + 0x48)))(browse, VMAX, 0x3304);
}

/* The menu item's action, EXT_OPEN: what Artists' 0x83a and 0x83b do, with our IDs. */
int f1_open(u32 recv, u32 nargs, u32 *argv, u32 *result)
{
    void *c99d = cobj(0x99d);
    dbg[0] = 0x45454545u;
    dbg[4] = 0xffffffffu;
    dbg[5] = dbg[6] = dbg[7] = 0;
    dbg[1] = 1;
    dbg[2] = (u32)c99d;
    dbg[3] = (u32)cobj(0x99e);
    n_title_save(c99d, 0x261f);
    n_title(c99d, 0x261f, 0x33e0, 0x3300);
    *(u32 *)((u32)cobj(0x9ad) + 0x150c) = NROWS;
    notify_count(cobj(0x9ad));
    n_clear(c99d, 3, 0x10);
    n_onenter(c99d, TAGID(EXT_ENTER));
    n_onreturn(c99d, TAGID(0x79e));
    return 1;
}

/* On-enter: what Artists' 0x83c does, with our row handler and back handler. */
int f2_enter(u32 recv, u32 nargs, u32 *argv, u32 *result)
{
    void *c99d = (void *)dbg[2];
    u32 view = TAGI(0x2610);
    dbg[6]++;
    n_handler(c99d, 3, 0x6e, TAGID(EXT_BACK));
    n_handler(c99d, 3, 0x6f, TAGID(EXT_CHOOSE));
    n_header((void *)dbg[3], 0x261d);
    call_apple(0x74a, 1, &view);
    return 1;
}

int f3_choose(u32 recv, u32 nargs, u32 *argv, u32 *result)
{
    int row = n_selrow((void *)dbg[3]);
    const char *p;
    char *q = chosen;
    dbg[4] = (u32)row;
    dbg[5]++;
    p = (row >= 0 && row < NROWS) ? rows[row] : "?";
    while (*p && q < chosen + sizeof chosen - 3) *q++ = *p++;
    *q++ = ' ';
    *q++ = '*';
    *q = 0;
    notify_count(cobj(0x9ad));
    return 1;
}

/* Menu: leave the extension's mode, then Apple's back handler 0x744 with the same argument. */
int f4_back(u32 recv, u32 nargs, u32 *argv, u32 *result)
{
    dbg[1] = 0;
    dbg[7]++;
    call_apple(0x744, nargs, argv);
    return 1;
}

/* Hooks: the browse commander's vtable 0x26294, words +0x50 and +0x68. */
int h50(void *o, u32 type, int id, u32 *out)
{
    if (dbg[1]) {
        if (type == STR && id == 0x33e0) { *out = (u32)title; return 1; }
    }
    return orig50(o, type, id, out);
}

int h68(void *o, u32 type, int id, int index, u32 *out)
{
    if (dbg[1] && type == STR && id == 0x336c) {
        if (index == (int)dbg[4]) *out = (u32)chosen;
        else *out = (u32)((index >= 0 && index < NROWS) ? rows[index] : "");
        return 1;
    }
    return orig68(o, type, id, index, out);
}
