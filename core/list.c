/* Extension lists, API 1.3: lists on Apple's browse list screens, with the rows an extension gives, each opened from
 * a menu item, a key's hook, or the list before it. The installer repository's docs/research/apple-list-screens.md
 * describes the screens and docs/research/nested-lists.md how a list opens from a list; its stubs, tickets 0045 and
 * 0053, and Custom EQ, ticket 0073, opened lists this way before the core did.
 *
 * The browse object answers the screens' rows through its vtable word 0x262fc. The core points that word at
 * list_rows at boot, which answers from the open lists and passes everything else to Apple's method. Opening a list
 * picks a screen that is not showing, sets the next screen's title and the browse object's row count for that
 * screen, and binds Select and Menu to the core's own functions, which call the extension. Apple keeps a record of
 * each level it enters and runs the level's on-enter handler again when Menu comes back to it; the core's handler
 * then shows that level's list again, with its count and highlight. */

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

/* The browse object: its vtable, the row text method's word, and its method that tells a list a value changed.
 * Vtable words hold offsets from the vtable. */
#define BROWSE_VTABLE 0x26294u
#define BROWSE_ROWS_WORD 0x262fcu
#define BROWSE_ROWS_STOCK 0x48ffcu
#define BROWSE_CHANGED 0x48
#define TYPE_STR 0x53747220u  /* 'Str ' */
#define TYPE_VMAX 0x564d6178u /* 'VMax' */

/* The screen controller's current level, a record Apple makes when a screen is entered: +4 is the level under it, +8
 * its on-enter handler, which Apple runs again when Menu comes back to the level. */
#define CONTROLLER_LEVEL 0x104
#define LEVEL_UNDER 4
#define LEVEL_ON_ENTER 8
#define LEVEL_WALK 32
/* The list's current screen, whose ID is at +0x1c. */
#define LIST_SCREEN 0x20
#define VIEW_ID 0x1c

/* Apple's list screens that the browse object answers, each with its count's value ID and field in the browse
 * object, its rows' string ID, and the on-enter handler of Apple's own level on it. Pushing a screen that is already
 * showing leaves the wheel dead, so a list opened from a list goes on another screen; and a screen Apple's own level
 * under it uses keeps Apple's rows. */
static const struct screen {
    unsigned short view, count_id, count, rows, apple_enter;
} screens[] = {
    {0x2610, 0x3304, 0x150c, 0x336c, 0x83c}, /* Artists */
    {0x260f, 0x3302, 0x1504, 0x336a, 0x82c}, /* Albums */
    {0x2612, 0x3305, 0x1510, 0x336d, 0x842}, /* Genres */
    {0x260d, 0x3306, 0x1514, 0x336e, 0x807}, /* Playlists */
};
#define SCREENS (sizeof screens / sizeof screens[0])
#define NO_SCREEN SCREENS

typedef int (*rows_method)(u32 self, u32 type, u32 id, u32 index, u32 *out);

/* The open lists, each opened from the one before it: the list, Apple's record of its level once entered, the
 * screen it shows on, and its highlighted row when the next list opened. */
static struct level {
    const struct rainbos_list *list;
    u32 record, screen, row;
} levels[LIST_DEPTH];
static u32 depth;
static u32 installed;
/* The screen controller's C object, once a list has opened. */
static u32 controller_object;
/* Each screen's count in the browse object before a list used it. */
static u32 saved_count[SCREENS];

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

static u32 current_level(void)
{
    return controller_object ? word(controller_object + CONTROLLER_LEVEL) : 0;
}

/* Whether a level is still on the screens' way back: not yet shown, or Menu has not gone back past it. A list left
 * another way, Hold Menu's jump home for one, stays in levels until the next list opens. */
static int live(const struct level *v)
{
    u32 r = current_level(), n;
    if (!v->record)
        return 1;
    for (n = 0; r && n < LEVEL_WALK; n++, r = word(r + LEVEL_UNDER))
        if (r == v->record)
            return 1;
    return 0;
}

/* The list screen showing, or NO_SCREEN. */
static u32 showing(void)
{
    u32 list = native(G_LIST), view = list ? word(list + LIST_SCREEN) : 0, i;
    for (i = 0; view && i < SCREENS; i++)
        if ((word(view + VIEW_ID) & 0xffff) == screens[i].view)
            return i;
    return NO_SCREEN;
}

/* The browse object's row text method, in place of Apple's: on each screen, the rows of the latest list on it. */
static int list_rows(u32 self, u32 type, u32 id, u32 index, u32 *out)
{
    if (type == TYPE_STR)
        for (u32 d = depth; d--;)
            if (screens[levels[d].screen].rows == id && live(&levels[d])) {
                const struct rainbos_list *l = levels[d].list;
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

/* Tells the lists that the browse object's count with this value ID has changed, so that they ask again. */
static void count_changed(u32 browse, u32 id)
{
    u32 vtable = word(browse);
    ((void (*)(u32, u32, u32))(vtable + word(vtable + BROWSE_CHANGED)))(browse, TYPE_VMAX, id);
}

/* Shows a level's list on its screen: its row count, which also sends the highlight to the top. */
static void show_count(u32 browse, const struct level *v)
{
    const struct screen *s = &screens[v->screen];
    *(volatile u32 *)(browse + s->count) = v->list->rows;
    count_changed(browse, s->count_id);
}

/* The top list has gone. When no list is left on its screen, the browse object's count for it is Apple's again. */
static void drop(void)
{
    struct level *v = &levels[--depth];
    const struct rainbos_list *l = v->list;
    u32 browse = native(G_BROWSE), d;
    for (d = 0; d < depth && levels[d].screen != v->screen; d++)
        ;
    if (d == depth && browse)
        *(volatile u32 *)(browse + screens[v->screen].count) = saved_count[v->screen];
    if (l->closed)
        l->closed();
}

/* Every list has gone. */
void list_left(void)
{
    while (depth)
        drop();
}

/* Whether a screen is in use: showing, or under Apple's own level on it, which needs its rows when Menu comes back. */
static int in_use(u32 i, u32 shown)
{
    u32 r = current_level(), n;
    if (i == shown)
        return 1;
    for (n = 0; r && n < LEVEL_WALK; n++, r = word(r + LEVEL_UNDER))
        if (word(r + LEVEL_ON_ENTER) == RAINBOS_TAG_ID(screens[i].apple_enter))
            return 1;
    return 0;
}

static u32 free_screen(void)
{
    u32 shown = showing(), i;
    for (i = 0; i < SCREENS; i++)
        if (!in_use(i, shown))
            return i;
    /* Every screen is in use: any other than the one showing. */
    return shown == 0 ? 1 : 0;
}

static int enter_list(u32 receiver, u32 nargs, u32 *argv, u32 *result)
{
    u32 controller = native(G_CONTROLLER), list = native(G_LIST), browse = native(G_BROWSE), record, d, back = 0;
    u32 screen, view;
    (void)receiver, (void)nargs, (void)argv, (void)result;
    if (!controller || !list || !browse || !depth)
        return 1;
    record = word(controller + CONTROLLER_LEVEL);
    /* Menu came back to a list's level: the lists above it have gone. */
    for (d = 0; d < depth; d++)
        if (levels[d].record == record) {
            while (depth > d + 1)
                drop();
            show_count(browse, &levels[d]);
            back = 1;
        }
    if (!back)
        levels[depth - 1].record = record;
    screen = TAG_INT(screens[levels[depth - 1].screen].view);
    apple_list_header(list, HEADER_VIEW);
    call(F_PUSH, 1, &screen);
    if (back && (view = apple_view_find(word(list + LIST_SCREEN_VIEW), LIST_VIEW_KIND)))
        apple_list_select(view, levels[depth - 1].row);
    apple_on_key(controller, GROUP_3, KEY_MENU, RAINBOS_TAG_ID(LIST_BACK_ID));
    apple_on_key(controller, GROUP_3, KEY_CLICK,
                 RAINBOS_TAG_ID(!back && BUTTONS & BUTTON_SELECT ? LIST_RELEASE_ID : LIST_CHOOSE_ID));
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
    const struct rainbos_list *l = depth ? levels[depth - 1].list : 0;
    u32 list = native(G_LIST), row;
    (void)receiver, (void)nargs, (void)argv, (void)result;
    if (!l || !list || (row = apple_list_row(list)) >= l->rows)
        return 1;
    if (l->choose)
        l->choose(row);
    return 1;
}

/* Back a level, as Menu goes: the top list goes, and Apple's back runs the on-enter handler of the level under it,
 * which shows that list again if it is one. */
static void back(u32 nargs, u32 *argv)
{
    drop();
    call(F_BACK, nargs, argv);
    if (depth && levels[depth - 1].record != current_level())
        list_left();
}

static int leave_list(u32 receiver, u32 nargs, u32 *argv, u32 *result)
{
    (void)receiver, (void)result;
    if (depth)
        back(nargs, argv);
    else
        call(F_BACK, nargs, argv);
    return 1;
}

const rainbos_function list_functions[LIST_FUNCTIONS] = {enter_list, choose_row, leave_list, release};

int list_open(const struct rainbos_list *l)
{
    u32 controller = native(G_CONTROLLER), browse = native(G_BROWSE), list = native(G_LIST), d;
    struct level *v;
    if (!installed || !l || !controller || !browse || !list)
        return -1;
    controller_object = controller;
    /* A list opened but not yet shown gives way to this one. */
    if (depth && !levels[depth - 1].record)
        drop();
    /* Opened from the list showing, it goes over it; otherwise every list has gone. */
    if (depth && levels[depth - 1].record != word(controller + CONTROLLER_LEVEL))
        list_left();
    if (depth == LIST_DEPTH)
        return -1;
    if (depth)
        levels[depth - 1].row = apple_list_row(list);
    v = &levels[depth];
    v->list = l;
    v->record = 0;
    v->screen = free_screen();
    for (d = 0; d < depth && levels[d].screen != v->screen; d++)
        ;
    if (d == depth)
        saved_count[v->screen] = word(browse + screens[v->screen].count);
    depth++;
    apple_title_save(controller, TITLE_ELEMENT);
    apple_title(controller, TITLE_ELEMENT, l->title, TITLE_PROVIDER);
    /* Saved on the screen showing, as Apple's lists save Play/Pause: Menu back to it binds them as they were. */
    apple_clear_key(controller, GROUP_3, KEY_3_10);
    apple_clear_key(controller, GROUP_3, KEY_MENU);
    apple_clear_key(controller, GROUP_3, KEY_CLICK);
    show_count(browse, v);
    apple_on_enter(controller, RAINBOS_TAG_ID(LIST_ENTER_ID));
    apple_on_return(controller, RAINBOS_TAG_ID(F_DEFAULT_KEYS));
    return 0;
}

/* Highlighting the row again asks for its text and redraws it, and keeps the highlight where it is. */
void list_redraw(unsigned row)
{
    u32 list = native(G_LIST), view;
    if (depth && list && (view = apple_view_find(word(list + LIST_SCREEN_VIEW), LIST_VIEW_KIND)))
        apple_list_select(view, row);
}

void list_close(void)
{
    if (depth)
        back(0, 0);
}

/* Options, API 1.8 (ticket 0133): holding Select on a row of a music list runs Apple's add to On-The-Go, 0xb1cd4,
 * with the manager and the row; the core's hook there opens Options with the extensions' options that apply to the
 * row, and cancels Apple's add by pointing r0 at a zeroed stand-in, whose On-The-Go at + 0x48 is 0, so 0xb1cd4
 * returns at once. With no option that applies, Apple's add runs as stock. */
#define MAX_OPTIONS 8
#define MANAGER_OTG 0x48

static struct {
    unsigned order;
    const struct rainbos_option *option;
} options[MAX_OPTIONS];
static u32 n_options;
/* The options that apply to the held row, in order; the row whose choice failed, or MAX_OPTIONS; the hold. */
static const struct rainbos_option *shown[MAX_OPTIONS];
static u32 failed;
static u32 held_manager;
static int held_row;
/* Set while an option's choose runs, so that its call to Apple's add adds. */
static u32 passing;
static u32 no_manager[MANAGER_OTG / 4 + 1];

int list_add_option(unsigned order, const struct rainbos_option *option)
{
    u32 i;
    if (!option || n_options == MAX_OPTIONS)
        return -1;
    for (i = n_options; i && options[i - 1].order > order; i--)
        options[i] = options[i - 1];
    options[i].order = order;
    options[i].option = option;
    n_options++;
    return 0;
}

static const char *option_text(unsigned row)
{
    const char *text;
    if (row == failed)
        return "Unavailable";
    text = shown[row]->text(held_manager, held_row);
    return text ? text : "";
}

static void option_choose(unsigned row)
{
    int result;
    passing = 1;
    result = shown[row]->choose ? shown[row]->choose(held_manager, held_row) : 0;
    passing = 0;
    if (result) {
        failed = row;
        list_redraw(row);
    }
}

static struct rainbos_list options_list = {0, 0, option_text, option_choose, 0};

void list_options_title(unsigned title)
{
    options_list.title = title;
}

/* r points at the saved r0 and r1: the manager and the row. */
void core_hold(u32 *r)
{
    u32 n = 0, i;
    if (passing || !installed || !n_options || !options_list.title)
        return;
    for (i = 0; i < n_options; i++)
        if (options[i].option->text && options[i].option->text(r[0], (int)r[1]))
            shown[n++] = options[i].option;
    if (!n)
        return;
    held_manager = r[0];
    held_row = (int)r[1];
    failed = MAX_OPTIONS;
    options_list.rows = n;
    if (!list_open(&options_list))
        r[0] = (u32)no_manager;
}
