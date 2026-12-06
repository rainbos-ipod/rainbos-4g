/* Extension lists, API 1.3: one list at a time on Apple's list screen 0x2610, the Artists screen, with the rows an
 * extension gives. The installer repository's docs/research/apple-list-screens.md describes the screen; its stub,
 * ticket 0045, and Custom EQ, ticket 0073, opened lists this way before the core did.
 *
 * The browse object answers the screen's rows through its vtable word 0x262fc. The core points that word at
 * list_rows at boot, which answers from the open list and passes everything else to Apple's method. Opening a list
 * sets the next screen's title and the browse object's row count, and binds Select and Menu to the core's own
 * functions, which call the extension. */

#include "rainbos.h"
#include "list.h"

typedef unsigned int u32;

extern int apple_find_global(u32 scope, u32 tagged_id, u32 *slot);
extern int apple_call(u32 scope, u32 function, u32 nargs, u32 *argv, u32 *result);
extern void apple_store_ref(u32 *slot, u32 value);
extern void apple_title_save(u32 controller, u32 element);
extern void apple_title(u32 controller, u32 element, u32 string_id, u32 provider);
extern void apple_on_enter(u32 controller, u32 handler);
extern void apple_on_key(u32 controller, u32 group, u32 code, u32 handler);
extern void apple_on_return(u32 controller, u32 handler);
extern void apple_clear_key(u32 controller, u32 group, u32 code);
extern void apple_list_header(u32 list, u32 view);
extern u32 apple_list_row(u32 list);
extern u32 apple_view_find(u32 view, u32 kind);
extern void apple_list_select(u32 list_view, u32 row);
extern void core_sync_code(void);

#define NIL 0x80000001u
#define SCOPE (*(volatile u32 *)0x1041bab4)
#define NATIVE_OBJECT 0x2c
#define FUNCTION_CODE 0x34
#define TAG_INT(n) ((((u32)(n)) << 1) | 1)
#define RAM_WINDOW 0x10000000u

/* Apple's script globals and functions, as Artists uses them: the screen controller, the list, the browse object
 * that answers the list screen's rows, the default keys, the push and the back handler. */
#define G_CONTROLLER 0x99d
#define G_LIST 0x99e
#define G_BROWSE 0x9ad
#define F_DEFAULT_KEYS 0x79e
#define F_PUSH 0x74a
#define F_BACK 0x744
#define TITLE_ELEMENT 0x261f
#define TITLE_PROVIDER 0x80
#define HEADER_VIEW 0x261d
#define LIST_SCREEN 0x2610
#define GROUP_3 3
/* Select's bit in the buttons the click wheel driver holds. Releasing Select is the key (3, 0x6f), a click on a
 * row; holding it, which can open a list, is (2, 0x6f), and its release is a click too. */
#define BUTTONS (*(volatile u32 *)0x10419c6c)
#define BUTTON_SELECT 0x01
#define KEY_MENU 0x6e
#define KEY_CLICK 0x6f
#define KEY_3_10 0x10
/* The list's screen view, and the kind of the list view in it. */
#define LIST_SCREEN_VIEW 0x24
#define LIST_VIEW_KIND 0x1700

/* The browse object: its vtable, the row text method's word, and the row count the list reads. Vtable words hold
 * offsets from the vtable. */
#define BROWSE_VTABLE 0x26294u
#define BROWSE_ROWS_WORD 0x262fcu
#define BROWSE_ROWS_STOCK 0x48ffcu
#define BROWSE_COUNT 0x150c
#define BROWSE_CHANGED 0x48
#define TYPE_STR 0x53747220u  /* 'Str ' */
#define TYPE_VMAX 0x564d6178u /* 'VMax' */
#define ROW_TEXT 0x336c
#define COUNT_ID 0x3304

typedef int (*rows_method)(u32 self, u32 type, u32 id, u32 index, u32 *out);

/* The open list, or 0. */
static const struct rainbos_list *open;
static u32 installed;
/* The browse object's Artists count before the first list opened. */
static u32 saved_count;

static u32 word(u32 address) { return *(volatile u32 *)address; }

static u32 global(u32 id)
{
    u32 slot = NIL;
    apple_find_global(SCOPE, RAINBOS_TAG_ID(id), &slot);
    return slot;
}

/* The C object of a native global. The lookup adds a reference, which this releases; the global keeps the object. */
static u32 native(u32 id)
{
    u32 slot = global(id), object;
    if (slot == NIL)
        return 0;
    object = word(slot + NATIVE_OBJECT) & ~1u;
    apple_store_ref(&slot, NIL);
    return object;
}

static void call(u32 id, u32 nargs, u32 *argv)
{
    u32 slot = global(id), result = NIL;
    if (slot == NIL)
        return;
    apple_call(SCOPE, word(slot + FUNCTION_CODE), nargs, argv, &result);
    apple_store_ref(&result, NIL);
    apple_store_ref(&slot, NIL);
}

/* The browse object's row text method, in place of Apple's: the open list's rows. */
static int list_rows(u32 self, u32 type, u32 id, u32 index, u32 *out)
{
    const struct rainbos_list *l = open;
    if (l && type == TYPE_STR && id == ROW_TEXT) {
        const char *text = index < l->rows ? l->row_text(index) : 0;
        *out = (u32)(text ? text : "");
        return 1;
    }
    return ((rows_method)(BROWSE_VTABLE + BROWSE_ROWS_STOCK))(self, type, id, index, out);
}

void list_install(void)
{
    volatile u32 *w = (volatile u32 *)(BROWSE_ROWS_WORD | RAM_WINDOW);
    if (installed || *w != BROWSE_ROWS_STOCK)
        return;
    *w = (u32)list_rows - BROWSE_VTABLE;
    core_sync_code();
    installed = 1;
}

/* The list has gone. */
void list_left(void)
{
    const struct rainbos_list *l = open;
    open = 0;
    if (l && l->closed)
        l->closed();
}

/* Tells the list that the browse object's row count has changed, so that it asks again. */
static void count_changed(u32 browse, u32 id)
{
    u32 vtable = word(browse);
    ((void (*)(u32, u32, u32))(vtable + word(vtable + BROWSE_CHANGED)))(browse, TYPE_VMAX, id);
}

/* After the list's screen has gone: the browse object's count as it was. */
static void refresh_under(void)
{
    u32 browse = native(G_BROWSE);
    if (browse)
        *(volatile u32 *)(browse + BROWSE_COUNT) = saved_count;
}

static int enter_list(u32 receiver, u32 nargs, u32 *argv, u32 *result)
{
    u32 controller = native(G_CONTROLLER), list = native(G_LIST), screen = TAG_INT(LIST_SCREEN);
    (void)receiver, (void)nargs, (void)argv, (void)result;
    if (!controller || !list)
        return 1;
    apple_list_header(list, HEADER_VIEW);
    call(F_PUSH, 1, &screen);
    apple_on_key(controller, GROUP_3, KEY_MENU, RAINBOS_TAG_ID(LIST_BACK_ID));
    apple_on_key(controller, GROUP_3, KEY_CLICK,
                 RAINBOS_TAG_ID(BUTTONS & BUTTON_SELECT ? LIST_RELEASE_ID : LIST_CHOOSE_ID));
    return 1;
}

/* Releasing the Select that a hold opened the list with: Select chooses from the next press on. */
static int release(u32 receiver, u32 nargs, u32 *argv, u32 *result)
{
    u32 controller = native(G_CONTROLLER);
    (void)receiver, (void)nargs, (void)argv, (void)result;
    if (controller)
        apple_on_key(controller, GROUP_3, KEY_CLICK, RAINBOS_TAG_ID(LIST_CHOOSE_ID));
    return 1;
}

static int choose_row(u32 receiver, u32 nargs, u32 *argv, u32 *result)
{
    const struct rainbos_list *l = open;
    u32 list = native(G_LIST), row;
    (void)receiver, (void)nargs, (void)argv, (void)result;
    if (!l || !list || (row = apple_list_row(list)) >= l->rows)
        return 1;
    if (l->choose)
        l->choose(row);
    return 1;
}

static int leave_list(u32 receiver, u32 nargs, u32 *argv, u32 *result)
{
    (void)receiver, (void)result;
    list_left();
    call(F_BACK, nargs, argv);
    refresh_under();
    return 1;
}

const rainbos_function list_functions[LIST_FUNCTIONS] = {enter_list, choose_row, leave_list, release};

int list_open(const struct rainbos_list *l)
{
    u32 controller = native(G_CONTROLLER), browse = native(G_BROWSE);
    if (!installed || !l || !controller || !browse)
        return -1;
    if (!open)
        saved_count = word(browse + BROWSE_COUNT);
    list_left();
    open = l;
    apple_title_save(controller, TITLE_ELEMENT);
    apple_title(controller, TITLE_ELEMENT, l->title, TITLE_PROVIDER);
    apple_clear_key(controller, GROUP_3, KEY_3_10);
    *(volatile u32 *)(browse + BROWSE_COUNT) = l->rows;
    count_changed(browse, COUNT_ID);
    apple_on_enter(controller, RAINBOS_TAG_ID(LIST_ENTER_ID));
    apple_on_return(controller, RAINBOS_TAG_ID(F_DEFAULT_KEYS));
    return 0;
}

/* Highlighting the row again asks for its text and redraws it, and keeps the highlight where it is. */
void list_redraw(unsigned row)
{
    u32 list = native(G_LIST), view;
    if (open && list && (view = apple_view_find(word(list + LIST_SCREEN_VIEW), LIST_VIEW_KIND)))
        apple_list_select(view, row);
}

void list_close(void)
{
    if (!open)
        return;
    list_left();
    call(F_BACK, 0, 0);
    refresh_under();
}
