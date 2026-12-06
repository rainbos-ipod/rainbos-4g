/* Ticket 0055 research: which handler the list controller runs for each key. Music gains a last item, Keys, that
 * opens a four-row list through the core, as the 0045 stub opened its list, then binds a logger to every phase of
 * every key code below and sets a logger as the list's member 0x7a handler. Three hooks write what Apple's key
 * dispatcher and push do to a mailbox in fast RAM, which run.py's probes read. Not part of the core. */

#include "rainbos.h"

typedef rainbos_u32 u32;

extern int apple_find_global(u32 scope, u32 tagged_id, u32 *slot);
extern void apple_store_ref(u32 *slot, u32 value);
extern void apple_on_key(u32 controller, u32 group, u32 code, u32 handler);
extern void apple_on_return(u32 controller, u32 handler);

#define NIL 0x80000001u
#define SCOPE (*(volatile u32 *)0x1041bab4)
#define NATIVE_OBJECT 0x2c
#define G_CONTROLLER 0x99d
#define MUSIC_MENU 0x25ee
#define AUDIOBOOKS_ACTION RAINBOS_TAG_ID(0x812)

/* 216 bytes of fast RAM that nothing uses while the core's fast EQ runs (core/README.md). */
#define MB ((volatile u32 *)0x40000588)
#define MB_SEEN 0   /* (phase << 16) | code of the event the dispatcher has just read */
#define MB_TYPE 1   /* its FourCC */
#define MB_ACTION 2 /* the bound handler it is about to run */
#define MB_MARK 3   /* which logger ran: 0x4c000000 | (phase << 16) | code, or 'RET'; 0 if none */
#define MB_PUSH 4   /* the handler a push runs from the top node's + 0x14 */
#define MB_ROW 5    /* 0xc0000000 | the row chosen */

/* The codes the click wheel's buttons send, as the first run's dispatcher log found them. */
static const unsigned char codes[] = {RAINBOS_KEY_SELECT, RAINBOS_KEY_MENU, RAINBOS_KEY_PLAY, RAINBOS_KEY_NEXT,
                                      RAINBOS_KEY_PREVIOUS};
static const struct rainbos_api *rb;
static unsigned logger_id[4], ret_id, open_id;

static u32 word(u32 address) { return *(volatile u32 *)address; }

static u32 native(u32 id)
{
    u32 slot = NIL, object;
    apple_find_global(SCOPE, RAINBOS_TAG_ID(id), &slot);
    if (slot == NIL)
        return 0;
    object = word(slot + NATIVE_OBJECT) & ~1u;
    apple_store_ref(&slot, NIL);
    return object;
}

#define LOGGER(g)                                                                                                    \
    static int logger_##g(u32 receiver, u32 nargs, u32 *argv, u32 *result)                                          \
    {                                                                                                                \
        (void)receiver, (void)nargs, (void)argv, (void)result;                                                       \
        MB[MB_MARK] = 0x4c000000u | ((u32)(g) << 16) | (MB[MB_SEEN] & 0xff);                                          \
        return 1;                                                                                                    \
    }
LOGGER(0)
LOGGER(1)
LOGGER(2)
LOGGER(3)

static int on_return_logger(u32 receiver, u32 nargs, u32 *argv, u32 *result)
{
    (void)receiver, (void)nargs, (void)argv, (void)result;
    MB[MB_MARK] = 0x52455400u; /* 'RET\0' */
    return 1;
}

static const char *const rows[] = {"Row one", "Row two", "Row three", "Open another list"};
static const char *const rows2[] = {"Second list"};

static const char *row_text(unsigned row) { return rows[row]; }
static const char *row_text2(unsigned row) { return rows2[row]; }
static void choose(unsigned row);
static struct rainbos_list keys_list = {0, 4, row_text, choose, 0};
static struct rainbos_list second_list = {0, 1, row_text2, 0, 0};

static void bind_all(void)
{
    u32 controller = native(G_CONTROLLER);
    if (!controller)
        return;
    for (unsigned i = 0; i < sizeof codes; i++)
        for (unsigned g = RAINBOS_KEY_DOWN; g <= RAINBOS_KEY_UP; g++)
            if (!(g == RAINBOS_KEY_UP && (codes[i] == RAINBOS_KEY_MENU || codes[i] == RAINBOS_KEY_SELECT)))
                apple_on_key(controller, g, codes[i], RAINBOS_TAG_ID(logger_id[g]));
    apple_on_return(controller, RAINBOS_TAG_ID(ret_id));
}

static void choose(unsigned row)
{
    MB[MB_ROW] = 0xc0000000u | row;
    if (row == 3)
        rb->open_list(&second_list);
}

static int open_keys(u32 receiver, u32 nargs, u32 *argv, u32 *result)
{
    (void)receiver, (void)nargs, (void)argv, (void)result;
    if (!rb->open_list(&keys_list))
        bind_all();
    return 1;
}

/* site_k_seen, 0xac038: the dispatcher has read the key code into r0; r5 is the phase, r4 the event. */
void on_seen(u32 *r)
{
    MB[MB_SEEN] = (r[5] << 16) | (r[0] & 0xff);
    MB[MB_TYPE] = word(r[4] + 4);
    MB[MB_ACTION] = 0;
    MB[MB_MARK] = 0;
}

/* site_k_action, 0xac074: r0 is the handler bound to the key's phase. */
void on_action(u32 *r) { MB[MB_ACTION] = r[0]; }

/* site_k_push, 0xb14a8: the push 0xb146c is about to run the top node's + 0x14; r0 is the node. */
void on_push(u32 *r) { MB[MB_PUSH] = word(r[0] + 0x14); }

void rainbos_init(const struct rainbos_api *api)
{
    static const rainbos_function loggers[4] = {logger_0, logger_1, logger_2, logger_3};
    unsigned label;
    rb = api;
    for (unsigned g = 0; g < 4; g++)
        logger_id[g] = api->register_function(loggers[g]);
    ret_id = api->register_function(on_return_logger);
    open_id = api->register_function(open_keys);
    label = api->register_string("Keys");
    keys_list.title = label;
    second_list.title = label;
    if (open_id && label && !api->add_menu_item(MUSIC_MENU, AUDIOBOOKS_ACTION, RAINBOS_TAG_ID(open_id), label))
        api->log("keys: Music ends with Keys");
}
