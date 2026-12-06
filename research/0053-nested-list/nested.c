/* Ticket 0053's stub: a three-level list, Shows, Episodes and Chapters, through the core's lists. Shows opens from
 * the last Music item and from holding Select on a row of a browse list, Artists among them, in place of Apple's add
 * to On-The-Go. Choosing a show or an episode opens the next level; choosing a chapter marks it. Each choice is
 * logged to load.txt. */

#include "rainbos.h"

#define MUSIC_MENU 0x25ee
#define AUDIOBOOKS_ACTION RAINBOS_TAG_ID(0x812)

typedef rainbos_u32 u32;
extern int apple_find_global(u32 scope, u32 tagged_id, u32 *slot);
extern void apple_store_ref(u32 *slot, u32 value);
extern u32 apple_view_find(u32 view, u32 kind);

#define NIL 0x80000001u
#define SCOPE (*(volatile u32 *)0x1041bab4)
#define NATIVE_OBJECT 0x2c
#define G_CONTROLLER 0x99d
#define G_LIST 0x99e
#define LIST_VIEW_KIND 0x1700

static const struct rainbos_api *rb;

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

/* Research: logs, at each choice, the list's screen and its ID ([list + 0x20], its + 0x1c), the list view
 * ([list + 0x24]), and the screen controller's level record ([controller + 0x104]) with its next four words: + 4 is
 * the level under it and + 8 its on-enter handler. */
static void log_word(char *q, u32 v)
{
    for (int s = 28; s >= 0; s -= 4)
        *q++ = "0123456789abcdef"[v >> s & 15];
}

static void log_words(const char *what, const u32 *v, unsigned n)
{
    char line[96], *q = line;
    while (*what)
        *q++ = *what++;
    for (unsigned i = 0; i < n; i++, q += 8) {
        *q++ = ' ';
        log_word(q, v[i]);
    }
    *q = 0;
    rb->log(line);
}

static void log_screens(void)
{
    u32 c = native(G_CONTROLLER), l = native(G_LIST), v[4], r[5];
    v[0] = l ? word(l + 0x20) : 0;
    v[1] = v[0] ? word(v[0] + 0x1c) : 0;
    v[2] = l ? word(l + 0x24) : 0;
    v[3] = v[2] ? apple_view_find(v[2], LIST_VIEW_KIND) : 0;
    log_words("nested: screen, ID, list view, its list", v, 4);
    r[0] = c ? word(c + 0x104) : 0;
    for (unsigned i = 1; i < 5; i++)
        r[i] = r[0] ? word(r[0] + 4 * i) : 0;
    log_words("nested: level record +0 to +0x10", r, 5);
}

static char text[32];
static unsigned show, episode, marked = ~0u;

static char *put(char *q, const char *s) { while (*s) *q++ = *s++; return q; }

static void log_choice(const char *level, unsigned row)
{
    char line[32], *q = put(line, "nested: ");
    q = put(q, level);
    *q++ = ' ';
    *q++ = (char)('0' + row);
    *q = 0;
    rb->log(line);
    log_screens();
}

static const char *show_text(unsigned row)
{
    char *q = put(text, "Show ");
    *q++ = (char)('A' + row);
    *q = 0;
    return text;
}

static const char *episode_text(unsigned row)
{
    char *q = text;
    *q++ = (char)('A' + show);
    q = put(q, " episode ");
    *q++ = (char)('1' + row);
    *q = 0;
    return text;
}

static const char *chapter_text(unsigned row)
{
    char *q = text;
    *q++ = (char)('A' + show);
    *q++ = (char)('1' + episode);
    q = put(q, " chapter ");
    *q++ = (char)('1' + row);
    if (row == marked)
        q = put(q, " *");
    *q = 0;
    return text;
}

static void choose_chapter(unsigned row)
{
    log_choice("chapter", row);
    marked = row;
    rb->redraw_row(row);
}

static void choose_episode(unsigned row);
static void choose_show(unsigned row);

static struct rainbos_list shows = {0, 8, show_text, choose_show, 0};
static struct rainbos_list episodes = {0, 4, episode_text, choose_episode, 0};
static struct rainbos_list chapters = {0, 5, chapter_text, choose_chapter, 0};

static void choose_episode(unsigned row)
{
    log_choice("episode", row);
    episode = row;
    marked = ~0u;
    rb->open_list(&chapters);
}

static void choose_show(unsigned row)
{
    log_choice("show", row);
    show = row;
    rb->open_list(&episodes);
}

/* A zeroed stand-in for the browse manager: Apple's hold add finds no On-The-Go list in it and returns at once. */
static u32 no_manager[0x48 / 4 + 1];

/* Holding Select on a row of any browse list, Artists among them, opens Shows over it in place of Apple's add. */
void on_hold_add(u32 *r)
{
    if (!rb->open_list(&shows))
        r[0] = (u32)no_manager;
}

static int open_shows(rainbos_u32 receiver, rainbos_u32 nargs, rainbos_u32 *argv, rainbos_u32 *result)
{
    (void)receiver, (void)nargs, (void)argv, (void)result;
    rb->open_list(&shows);
    return 1;
}

void rainbos_init(const struct rainbos_api *api)
{
    unsigned open_id;
    rb = api;
    shows.title = api->register_string("Shows");
    episodes.title = api->register_string("Episodes");
    chapters.title = api->register_string("Chapters");
    open_id = api->register_function(open_shows);
    if (shows.title && episodes.title && chapters.title && open_id
        && !api->add_menu_item(MUSIC_MENU, AUDIOBOOKS_ACTION, RAINBOS_TAG_ID(open_id), shows.title))
        api->log("nested: Music ends with Shows");
}
