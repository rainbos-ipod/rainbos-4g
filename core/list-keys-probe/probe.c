/* Test extension for core/test_list_keys.py, ticket 0094: Music gains a last item, Keys, that opens a two-row list
 * through the core, whose second row opens a second list. Two hooks on Apple's key dispatcher 0xabfbc write each key
 * event and the handler bound to it to a mailbox in fast RAM, which the test's probes read, as the research
 * extension of ticket 0055 does. The sites are research sites that sdk/apple.ld does not name; the test adds them for
 * its build only. Not part of the core. */

#include "rainbos.h"

typedef rainbos_u32 u32;

#define MUSIC_MENU 0x25ee
#define AUDIOBOOKS_ACTION RAINBOS_TAG_ID(0x812)

/* 216 bytes of fast RAM that nothing uses while the core's fast EQ runs (core/README.md). */
#define MB ((volatile u32 *)0x40000588)
#define MB_SEEN 0   /* (phase << 16) | code of the event the dispatcher has just read */
#define MB_ACTION 1 /* the handler bound to it, which it is about to run */

static const struct rainbos_api *rb;

static const char *const rows[] = {"Row one", "Open another list"};
static const char *const rows2[] = {"Second list"};

static const char *row_text(unsigned row) { return rows[row]; }
static const char *row_text2(unsigned row) { return rows2[row]; }
static void choose(unsigned row);
static struct rainbos_list keys_list = {0, 2, row_text, choose, 0};
static struct rainbos_list second_list = {0, 1, row_text2, 0, 0};

static void choose(unsigned row)
{
    if (row == 1)
        rb->open_list(&second_list);
}

static int open_keys(u32 receiver, u32 nargs, u32 *argv, u32 *result)
{
    (void)receiver, (void)nargs, (void)argv, (void)result;
    rb->open_list(&keys_list);
    return 1;
}

/* site_k_seen, 0xac038: the dispatcher has read the key code into r0; r5 is the phase. */
void on_seen(u32 *r)
{
    MB[MB_SEEN] = (r[5] << 16) | (r[0] & 0xff);
    MB[MB_ACTION] = 0;
}

/* site_k_action, 0xac074: r0 is the handler bound to the key's phase. */
void on_action(u32 *r) { MB[MB_ACTION] = r[0]; }

void rainbos_init(const struct rainbos_api *api)
{
    unsigned open_id, label;
    rb = api;
    open_id = api->register_function(open_keys);
    label = api->register_string("Keys");
    keys_list.title = label;
    second_list.title = label;
    if (open_id && label)
        api->add_menu_item(MUSIC_MENU, AUDIOBOOKS_ACTION, RAINBOS_TAG_ID(open_id), label);
}
