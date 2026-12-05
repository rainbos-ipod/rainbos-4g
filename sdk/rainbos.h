/* The RainbOS 4G extension interface, API 1.1. An extension includes this header, binds Apple's functions through
 * the symbol file apple.ld, and is packed by core/build_ext.py into a container the core loads at boot. */

#ifndef RAINBOS_H
#define RAINBOS_H

#define RAINBOS_API_MAJOR 1
#define RAINBOS_API_MINOR 1

typedef unsigned int rainbos_u32;

/* A global ID as bytecode and menu action words name it. */
#define RAINBOS_TAG_ID(id) ((((rainbos_u32)(id)) << 2) | 2)

/* A function the script engine calls, as Apple calls its own C functions: the receiver, the argument count, the
 * arguments as VM values, and a slot for the result that holds nil. Integers are (n << 1) | 1, IDs (id << 2) | 2. */
typedef int (*rainbos_function)(rainbos_u32 receiver, rainbos_u32 nargs, rainbos_u32 *argv, rainbos_u32 *result);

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
};

/* The core calls this once, after loading the extension and before installing its hooks. */
void rainbos_init(const struct rainbos_api *api);

/* A hook handler runs before the instruction its site held. It gets the registers at the site, r[0] to r[12] and
 * lr at r[13]; what it writes there takes effect when it returns. The stack pointer at the site is RAINBOS_SP(r). */
typedef void (*rainbos_hook)(rainbos_u32 *r);
#define RAINBOS_SP(r) ((rainbos_u32)&(r)[14])

#endif
