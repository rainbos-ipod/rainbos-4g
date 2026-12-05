/* The RainbOS 4G extension interface, API 1.2. An extension includes this header, binds Apple's functions through
 * the symbol file apple.ld, and is packed by core/build_ext.py into a container the core loads at boot. */

#ifndef RAINBOS_H
#define RAINBOS_H

#define RAINBOS_API_MAJOR 1
#define RAINBOS_API_MINOR 2

typedef unsigned int rainbos_u32;

/* A global ID as bytecode and menu action words name it. */
#define RAINBOS_TAG_ID(id) ((((rainbos_u32)(id)) << 2) | 2)

/* A function the script engine calls, as Apple calls its own C functions: the receiver, the argument count, the
 * arguments as VM values, and a slot for the result that holds nil. Integers are (n << 1) | 1, IDs (id << 2) | 2. */
typedef int (*rainbos_function)(rainbos_u32 receiver, rainbos_u32 nargs, rainbos_u32 *argv, rainbos_u32 *result);

/* A setting's value, as the ID of the string to show for it: one of Apple's, such as RAINBOS_STR_ON, or one the
 * extension registered. 0 shows nothing. */
typedef unsigned (*rainbos_value)(void);

/* Apple's On and Off, translated in every language. */
#define RAINBOS_STR_ON 0x27a1
#define RAINBOS_STR_OFF 0x27a2

/* The value IDs of Apple's Settings items, which add_setting's `after` names. */
#define RAINBOS_SETTING_SHUFFLE 0x27b5
#define RAINBOS_SETTING_REPEAT 0x27b9
#define RAINBOS_SETTING_BACKLIGHT 0x27a3
#define RAINBOS_SETTING_AUDIOBOOKS 0x27ab
#define RAINBOS_SETTING_EQ 0x27bd
#define RAINBOS_SETTING_SOUND_CHECK 0x283e
#define RAINBOS_SETTING_CONTRAST 0x27b3
#define RAINBOS_SETTING_CLICKER 0x27e0

/* The services the core gives an extension. Within a major version entries are only ever added at the end. */
struct rainbos_api {
    unsigned short major, minor;
    /* Adds a line to RainbOS\load.txt. */
    void (*log)(const char *line);
    /* Gives fn a global ID that bytecode and menu action words can name, as RAINBOS_TAG_ID(id). Returns the ID, or 0
     * when the core's table is full. */
    unsigned (*register_function)(rainbos_function fn);
    /* Replaces the word at an image offset if it holds expect. Returns 0, or -1 and logs if it does not. */
    int (*patch_word)(rainbos_u32 offset, rainbos_u32 expect, rainbos_u32 value);
    /* API 1.1. Gives text, zero-terminated UTF-8 as Apple's own strings are, a string ID that menu items and screen
     * titles can name; Apple's resource lookup then answers 'Str ' for the ID with text, in every language. The
     * core keeps the pointer, so text must not change or go away. Returns the ID, or 0 when the core's table is
     * full. */
    unsigned (*register_string)(const char *text);
    /* API 1.1. Adds an item to the Menu resource `menu` when boot builds that menu: a copy of the first item whose
     * action word is `after`, placed after it, with the action word `action` and the label string `label`. Items
     * added after the same item keep the order they were added in. Call it from rainbos_init. Returns 0, or -1 and
     * logs when the core's table is full. */
    int (*add_menu_item)(unsigned menu, rainbos_u32 after, rainbos_u32 action, unsigned label);
    /* API 1.2. Gives a string ID whose text changes: at every lookup the core calls value and answers with the
     * text of the string ID it returns, in the chosen language if it is Apple's. A Settings item shows its value
     * this way. Returns the ID, or 0 when the core's table is full. */
    unsigned (*register_value)(rainbos_value value);
    /* API 1.2. Adds a Settings item when boot builds Settings: a copy of the item whose value ID is `after`, one of
     * the RAINBOS_SETTING_ IDs, placed after it, with the action word `action`, the label string `label`, and the
     * value ID `value` from register_value, whose text the item shows on its right. Selecting the item runs the
     * action; Apple then redraws the row, so the new value shows. Call it from rainbos_init. Returns 0, or -1 and
     * logs when the core's table is full. */
    int (*add_setting)(unsigned after, rainbos_u32 action, unsigned label, unsigned value);
};

/* The core calls this once, after loading the extension and before installing its hooks. */
void rainbos_init(const struct rainbos_api *api);

/* A hook handler runs before the instruction its site held. It gets the registers at the site, r[0] to r[12] and
 * lr at r[13]; what it writes there takes effect when it returns. The stack pointer at the site is RAINBOS_SP(r). */
typedef void (*rainbos_hook)(rainbos_u32 *r);
#define RAINBOS_SP(r) ((rainbos_u32)&(r)[14])

#endif
