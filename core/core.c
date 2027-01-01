/* RainbOS 4G core. Milestone M1, ticket 0033: the safe-boot check, one file read
 * through Apple's file layer, and a heap report written to the data volume. Milestone M2, ticket 0035: the
 * extension loader, the hook framework and the RainbOS API. */

#include "rainbos.h"
#include "list.h"

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define REG32(a) (*(volatile u32 *)(a))

/* Apple's file layer, bound in apple.ld. Paths are volume-relative, with backslashes and no leading separator. */
extern void *apple_current_volume(void);
extern int apple_open(void *vol, const char *path, int mode);
extern int apple_read(int fd, void *buf, u32 len);
extern int apple_write(int fd, const void *buf, u32 len);
extern int apple_close(int fd);
extern int apple_opendir(void *vol, const char *path, int a, int b, int c);
extern int apple_readdir(int dir, char *buf, u32 chars);
extern int apple_closedir(int dir);
extern void *apple_alloc(u32 bytes, int how);
extern void apple_free(void *block);
extern u32 *apple_new_function(u32 parent, rainbos_function entry, u32 nargs, u32 flags, u32 scope, u32 tagged_id);
extern u32 apple_resource(u32 type, int id);

/* eq.c */
extern int core_eq_fast_init(void);

/* audio.c */
extern int core_add_audio(unsigned order, rainbos_audio stage);

/* crash.c */
extern void crash_boot(void (*log)(const char *));
extern void crash_poll(void);
extern void crash_loaded(u32 base, u32 bytes, const char *file, u32 file_bytes, u32 file_sum);
extern int crash_skipped(const char *file, u32 bytes, u32 sum);
extern u32 crash_sum(const void *data, u32 bytes, u32 sum);
#define CRASH_SUM_START 2166136261u

/* core.c: writes through a temp file, finished or recovered at the next start (ticket 0284). */
int safe_write(const char *path, const void *data, u32 bytes);
int safe_copy(const char *from, const char *to);
void safe_recover(const char *path);

/* hooks.S */
extern void core_sync_code(void);
extern const u32 ext_trampoline[], ext_trampoline_end[], ext_trampoline_displaced[], ext_trampoline_return[],
    ext_trampoline_handler[];

#define OPEN_READ 1
#define OPEN_WRITE 2

/* Apple's allocator: a control block with free bytes at +4, used bytes at +8, allocations at +0xc and the region
 * count at +0x10; up to three regions of {start, size}; and a free list whose head node's next pointer is at +4.
 * A block's first word is its size, with flags in bits 0, 1, 30 and 31. */
#define HEAP_FREE 0x103ca088
#define HEAP_USED 0x103ca08c
#define HEAP_ALLOCS 0x103ca090
#define HEAP_REGIONS 0x103ca094
#define REGION_TABLE 0x103cdca0
#define FREE_HEAD 0x103cdcb8
#define BLOCK_SIZE_MASK 0x3ffffffcu

/* The click wheel driver's held buttons, bits as in the wheel status: Select 1, Next 2, Previous 4, Play 8,
 * Menu 0x10. The wheel's interrupt 0x149638 sets them from the controller's packets, which come only when a button
 * changes, so a button held steadily from the reset never reaches them (ticket 0169). */
#define BUTTONS 0x10419c6c
#define BUTTON_PLAY 0x08
#define BUTTON_MENU 0x10
/* Menu and Play: Menu+Select resets and Select+Play enters disk mode, so this collides with neither. */
#define SAFE_BOOT_COMBO (BUTTON_MENU | BUTTON_PLAY)
/* The click wheel controller, driven as Apple's 0x1556c4 sends a command and its interrupt 0x149638 takes a packet.
 * +0: control, bit 31 sends +0x20, bits 29 and 30 re-arm it after a packet. +4: status, bit 31 busy sending, bit 26
 * a packet waits at +0x40, and writing bits 26 and 27 takes it. Command 0x8000023a asks for the buttons held now;
 * the reply reads 0x8000023a in bit 31 and bits 0 to 15, with the buttons in bits 16 to 20. GPIO B7 and B4 carry
 * the command while it sends. */
#define WHEEL 0x7000c100
#define WHEEL_STATUS 0x7000c104
#define WHEEL_COMMAND 0x7000c120
#define WHEEL_DATA 0x7000c140
#define WHEEL_SEND 0x80000000u
#define WHEEL_REARM 0x60000000u
#define WHEEL_BUSY 0x80000000u
#define WHEEL_READY 0x04000000u
#define WHEEL_TAKE 0x0c000000u
#define WHEEL_ASK_BUTTONS 0x8000023au
#define WHEEL_REPLY_MASK 0x8000ffffu
/* How long the core waits for the command to go and then for the reply, as Apple and Rockbox's boot loader wait. */
#define WHEEL_WAIT_US 1500
#define WHEEL_NO_REPLY 0xffffffffu
#define GPIOB_ENABLE 0x6000d004
#define GPIOB_OUTPUT_EN 0x6000d014
#define GPIOB_OUTPUT_VAL 0x6000d024

/* The ATA device object, which keeps the model and firmware revision from the IDENTIFY reply, NUL-terminated with
 * trailing spaces trimmed. Apple frees the reply itself before the parse driver runs. */
#define ATA_DEVICE 0x1041fb90
#define ATA_MODEL 0x13
#define ATA_MODEL_BYTES 40
#define ATA_FIRMWARE 0x3b
#define ATA_FIRMWARE_BYTES 8
/* The music read-ahead cache: 0x49d40 stores how many 256 KiB blocks it got at +0xc in the cache object, the
 * first word of the parse driver's argument plus 0xb64. The core leaves its size to Apple. */
#define CACHE_OBJECT 0xb64
#define CACHE_GOT 0xc

#define USEC_TIMER 0x60005010
/* A word in fast RAM that the run-time findings tie to the heap's start; the boot loader leaves it. */
#define IRAM_601C 0x4000601c
/* GPIO C2 is low on FireWire power, GPIO D3 high on USB power, as Rockbox reads them on the 4G. */
#define GPIOC_INPUT 0x6000d038
#define GPIOD_INPUT 0x6000d03c
/* Device enable, bit 25 the IDE controller. Apple's disk power switch 0x10ef6c sets it as it powers the disk on and
 * clears it as it powers the disk off, a few seconds after the last access: during playback once the read-ahead
 * cache has filled. */
#define DEV_EN 0x6000600c
#define DEV_IDE 0x02000000
/* The I2S controller's configuration, bit 29 its transmit FIFO: Apple sets it when a song starts and keeps it set
 * through pauses and track changes, until a few seconds after playback ends. */
#define IIS_CONFIG 0x70002800
#define IIS_TX_ON 0x20000000

static const char HELLO_PATH[] = "RainbOS\\hello.txt";
static const char REPORT_PATH[] = "RainbOS\\heap.txt";
static const char EXT_DIR[] = "RainbOS\\ext";
static const char LOAD_PATH[] = "RainbOS\\load.txt";
/* Each boot rewrites heap.txt and load.txt, so before it does, the logs of earlier boots move along a chain:
 * heap1.txt holds the last boot's report, heap2.txt the one before, up to KEPT_BOOTS. */
#define KEPT_BOOTS 4

/* Code runs from the alias at 0; the core writes through the window at 0x10000000, where Apple keeps its data. */
#define RAM_WINDOW 0x10000000u
/* The 4G has 32 MB of RAM. */
#define RAM_END 0x12000000u
#define ALIAS(p) ((u32)(p) & ~RAM_WINDOW)
#define WORD_AT(offset) ((volatile u32 *)((offset) | RAM_WINDOW))

/* The script engine's global scope. A function object whose C entry, +0x38, has flag 0x08 clear at +0x42 is
 * called as fn(receiver, nargs, argv, result). */
#define GLOBAL_SCOPE (*(volatile u32 *)0x1041bab4)
/* Extension functions take global IDs from here, above Apple's last, 0x9e7. The core's list functions follow
 * them, from LIST_FIRST_ID. */
#define FIRST_EXT_ID 0x1000
#define MAX_FUNCTIONS 64
_Static_assert(LIST_FIRST_ID == FIRST_EXT_ID + MAX_FUNCTIONS, "list IDs follow the extensions'");

/* Resource types as the lookup 0x75584 takes them. */
#define TYPE_STR 0x53747220u  /* 'Str ' */
#define TYPE_MENU 0x4d656e75u /* 'Menu' */
/* Extension strings take IDs from here, a block no resource file or code uses (ticket 0054). A menu item holds a
 * label's ID in 16 bits. */
#define FIRST_STRING_ID 0x7a00
#define MAX_STRINGS 256
/* A Menu resource is a count and then items of ten words: a size word of 0x24, the kind, the item class's
 * function, the action, a word, a position code over the label's ID, three words, and the label's ID again.
 * Every menu numbers its items' position codes from 0x307. */
#define ITEM_WORDS 10
#define ITEM_SIZE 0x24
#define ITEM_ACTION 3
#define ITEM_LABEL 5
/* What a Settings item shows on its right: Apple looks 'Str ' up with this ID for the value text (ticket 0046). */
#define ITEM_VALUE 6
#define ITEM_LABEL_AGAIN 8
/* At most 32: edit_menu marks the edits it has applied in one word. */
#define MAX_ITEM_EDITS 32
#define MAX_EDITED_MENUS 4
#define MAX_MENU_ITEMS 24
/* Settings, whose items show a value. */
#define SETTINGS_MENU 0x278d
#define MAX_RESOURCES 32

/* The container core/build_ext.py writes. */
#define RBX_MAGIC 0x31584252u
/* "RBXV": the optional trailer after the image that carries the extension's version. */
#define RBX_VERSION_MAGIC 0x56584252u
#define RBX_HEADER_BYTES 0x30
#define RBX_HOOK_BYTES 36
#define RBX_SITE_NAME 24
#define MAX_IMAGE_BYTES 0x100000
#define MAX_BSS_BYTES 0x100000
#define MAX_HOOKS 64
#define RBX_NAME_BYTES 20
/* Loaded extensions the report keeps figures for, and the owners of counted heap: each extension, the core, and
 * anything api_alloc could not tie to an extension. */
#define MAX_EXTENSIONS 24
#define OWNER_CORE MAX_EXTENSIONS
#define OWNER_OTHER (MAX_EXTENSIONS + 1)
#define N_OWNERS (MAX_EXTENSIONS + 2)
/* The first word of a counted block: this tag over its owner, then the bytes asked for. */
#define ALLOC_TAG 0x52424100u
#define ALLOC_HEADER 8
#define LOG_BYTES 4096
/* Apple's readdir takes a length in UTF-16 characters and writes UTF-8, up to three bytes a character. */
#define NAME_CHARS 64
#define NAME_BYTES (3 * NAME_CHARS + 1)

/* A sample carries each extension's heap, so a line has room for about a dozen. */
#define LINE 512
#define REPORT_BYTES (LINE * 72)
/* Sample every 10 s for the first minute, then every minute. */
#define TICK_MS 10000
#define TICKS_EARLY 6
#define TICKS_LATER 6
/* The interface task's stack holds the boot hook's frame; an event hook further than this from it is another
 * task, whose stack may be too small for the file layer. */
#define SAME_TASK_BYTES 0x10000
#define MAX_FREE_BLOCKS 200000

/* Initialised data is reloaded with the image at every boot; .bss is not, so the first hook zeroes it. */
__attribute__((section(".data"))) static u32 bss_ready = 0;
extern u8 __bss_start[], __bss_end[], __image_start[], __image_end[];

/* Set by core_wheel_start before init() zeroes .bss, so it lives in initialised data, which the image reloads. */
__attribute__((section(".data"))) static volatile u32 early_wheel = WHEEL_NO_REPLY;

static struct {
    u32 booted;
    u32 imported;
    u32 ticks;
    u32 countdown;
    u32 last_tick_ms;
    u32 write_due;
    u32 task_sp;
    u32 len;
    u32 header_len;
    u32 last_start;
    u32 dirty;
    u32 write_errors;
    int last_error;
    u32 last_us;
    u32 wraps;
    u32 safe_boot;
    u32 started;
    u32 driver_buttons;
    u32 wheel_buttons;
    u32 early_buttons;
    u32 eq_fast_ok;
    u32 import_ms;
    u32 driver;
} state;
static char report[REPORT_BYTES];
static char line[LINE];
static u32 line_len;

/* The script engine reads these from whatever task looks a global up: each entry is stored before the count that
 * publishes it. */
static rainbos_function functions[MAX_FUNCTIONS];
static u32 n_functions;
/* The resource lookup reads the strings from any task, published the same way. Menu item edits are added while
 * extensions load and used only once menus_ready is set after the loader, so every edit is in before any menu
 * is built. Each menu in menu_ids has the slot of the same index in edited_menus, built at its first lookup. */
static const char *strings[MAX_STRINGS];
/* A string registered with register_value has its function here and no text. */
static rainbos_value values[MAX_STRINGS];
static u32 n_strings;
/* An edit with a value matches its `after` against an item's value ID instead of its action, and sets the value
 * ID of the item it adds. */
static struct {
    u32 menu, after, action, label, value;
} item_edits[MAX_ITEM_EDITS];
static u32 n_item_edits;
static u32 menu_ids[MAX_EDITED_MENUS];
static u32 n_menu_ids;
static struct {
    u32 stock; /* Apple's menu the copy was built from, 0 until built */
    u32 words[1 + MAX_MENU_ITEMS * ITEM_WORDS];
} edited_menus[MAX_EDITED_MENUS];
static u32 menus_ready;
/* Resources extensions replaced or added, published the same way as the strings: what the lookup answered for the
 * type and ID when the extension asked, Apple's resource, an earlier extension's copy or 0 for an ID nothing
 * answered, and what the core answers instead. */
static struct {
    u32 type, id, stock, data;
} resources[MAX_RESOURCES];
static u32 n_resources;
/* Every extension loaded: its file, its ID, where its block is and what the block holds. */
static struct {
    char file[NAME_BYTES];
    char id[RBX_NAME_BYTES + 1];
    u32 base, image, bss, trampolines, block, block_bytes, before_cache;
} exts[MAX_EXTENSIONS];
static u32 n_exts;
/* The heap each owner holds through counted_alloc, and the most it has held. */
static u32 held[N_OWNERS], peak[N_OWNERS];
/* Every site an extension has hooked, and the extension that hooked it, an index into exts. */
static struct {
    u32 address, ext;
} hooked[MAX_HOOKS];
static u32 n_hooked;
static char load_log[LOG_BYTES];
static u32 load_len;
static u32 load_dirty;

/* clang may turn loops into calls to these, and there is no C library. */
void *memset(void *d, int c, unsigned n)
{
    volatile u8 *p = d;
    while (n--)
        *p++ = (u8)c;
    return d;
}

void *memcpy(void *d, const void *src, unsigned n)
{
    volatile u8 *p = d;
    const u8 *q = src;
    while (n--)
        *p++ = *q++;
    return d;
}

/* Whether two runs of bytes are the same. */
static int same_bytes(const void *a, const void *b, u32 n)
{
    const u8 *x = a, *y = b;
    for (u32 i = 0; i < n; i++)
        if (x[i] != y[i])
            return 0;
    return 1;
}

static void init(void)
{
    if (bss_ready)
        return;
    memset(__bss_start, 0, (unsigned)(__bss_end - __bss_start));
    bss_ready = 1;
}

static void put(const char *t)
{
    while (*t && line_len < LINE)
        line[line_len++] = *t++;
}

static void put_char(char c)
{
    if (line_len < LINE)
        line[line_len++] = c;
}

static void put_dec(u32 v)
{
    static const u32 pow10[] = {1000000000, 100000000, 10000000, 1000000, 100000, 10000, 1000, 100, 10, 1};
    int started = 0;
    for (int i = 0; i < 10; i++) {
        char d = '0';
        while (v >= pow10[i]) {
            v -= pow10[i];
            d++;
        }
        if (d != '0' || started || i == 9) {
            put_char(d);
            started = 1;
        }
    }
}

static void put_hex(u32 v)
{
    put("0x");
    int started = 0;
    for (int shift = 28; shift >= 0; shift -= 4) {
        u32 n = (v >> shift) & 0xf;
        if (n || started || shift == 0) {
            put_char("0123456789abcdef"[n]);
            started = 1;
        }
    }
}

static void put_kv(const char *key, u32 v)
{
    put(key);
    put_dec(v);
    put_char(' ');
}

/* Ends the line and adds it to the report. Lines are as long as their text, so a write carries no padding. Once
 * the report has no room for a line of LINE bytes, each new sample replaces the last one, which began where there
 * was that room. */
static void end_line(void)
{
    if (line_len > LINE - 1)
        line_len = LINE - 1;
    line[line_len++] = '\n';
    if (state.len + LINE > REPORT_BYTES && state.last_start >= state.header_len)
        state.len = state.last_start;
    if (state.len + line_len > REPORT_BYTES) {
        line_len = 0;
        return;
    }
    state.last_start = state.len;
    for (u32 i = 0; i < line_len; i++)
        report[state.len++] = line[i];
    line_len = 0;
    state.dirty = 1;
}

/* Milliseconds since reset. The microsecond timer wraps every 71.6 minutes; the interface task calls this several
 * times a second, often enough to count every wrap. */
static u32 uptime_ms(void)
{
    u32 us = REG32(USEC_TIMER), ms = 0;
    if (us < state.last_us)
        state.wraps++;
    state.last_us = us;
    /* No divide instruction on the ARM7TDMI, and no runtime to call. */
    for (int b = 22; b >= 0; b--)
        if (us >= 1000u << b) {
            us -= 1000u << b;
            ms += 1u << b;
        }
    return state.wraps * 4294967u + ms;
}

/* Whether a write would power the disk on during playback. An open while the disk is off makes Apple's file layer
 * power it on and wait for it in the interface task: on a hard disk a spin-up of a second or two, with keys and the
 * music tick waiting, and a spin-up every minute of playback. */
static int write_would_wake_disk_in_playback(void)
{
    return !(REG32(DEV_EN) & DEV_IDE) && (REG32(IIS_CONFIG) & IIS_TX_ON);
}

static int external_power(void)
{
    return !(REG32(GPIOC_INPUT) & 0x04) || (REG32(GPIOD_INPUT) & 0x08);
}

static int in_heap(u32 p, u32 n_regions)
{
    for (u32 i = 0; i < n_regions; i++) {
        u32 start = REG32(REGION_TABLE + 8 * i), size = REG32(REGION_TABLE + 8 * i + 4);
        if (p >= start && p < start + size)
            return 1;
    }
    return 0;
}

/* Walks the free list. Another task may change it meanwhile, so every pointer is checked and the walk is bounded;
 * a walk that fails reports blocks=0 and sum=0. */
static void free_list(u32 *blocks, u32 *sum, u32 *largest)
{
    u32 n_regions = REG32(HEAP_REGIONS);
    if (n_regions > 3)
        n_regions = 3;
    *blocks = *sum = *largest = 0;
    u32 p = REG32(FREE_HEAD + 4);
    for (u32 n = 0; p; n++) {
        if (n == MAX_FREE_BLOCKS || (p & 3) || !in_heap(p, n_regions)) {
            *blocks = *sum = *largest = 0;
            return;
        }
        u32 size = REG32(p) & BLOCK_SIZE_MASK;
        *blocks += 1;
        *sum += size;
        if (size > *largest)
            *largest = size;
        p = REG32(p + 4);
    }
}

/* Apple's RAM, which holds its data and heap. */
static int ram_word(u32 p)
{
    return !(p & 3) && p >= RAM_WINDOW && p < RAM_END;
}

static u32 cache_blocks(void)
{
    u32 owner = ram_word(state.driver) ? REG32(state.driver) : 0;
    u32 got = owner + CACHE_OBJECT + CACHE_GOT;
    return ram_word(owner) && ram_word(got) ? REG32(got) : 0;
}

static void put_held(u32 owner)
{
    put_dec(held[owner]);
    put_char('/');
    put_dec(peak[owner]);
    put_char(' ');
}

/* The heap RainbOS holds: the core's counted blocks, the extensions' loader blocks and what each extension holds
 * through the API, as held/most. */
static void put_rainbos_heap(void)
{
    u32 total = held[OWNER_CORE] + held[OWNER_OTHER];
    for (u32 i = 0; i < n_exts; i++)
        total += exts[i].block_bytes + held[i];
    put_kv("rainbos_heap=", total);
    put("core_heap=");
    put_held(OWNER_CORE);
    for (u32 i = 0; i < n_exts; i++) {
        put("ext.");
        put(exts[i].id);
        put_char('=');
        put_held(i);
    }
    if (peak[OWNER_OTHER]) {
        put("other=");
        put_held(OWNER_OTHER);
    }
}

static void sample(const char *event)
{
    u32 blocks, sum, largest;
    free_list(&blocks, &sum, &largest);
    put("event=");
    put(event);
    put_char(' ');
    put_kv("ms=", uptime_ms());
    put_kv("free=", REG32(HEAP_FREE));
    put_kv("used=", REG32(HEAP_USED));
    put_kv("allocs=", REG32(HEAP_ALLOCS));
    put_kv("free_blocks=", blocks);
    put_kv("free_sum=", sum);
    put_kv("largest=", largest);
    put_kv("cache_blocks=", cache_blocks());
    put_kv("write_errors=", state.write_errors);
    put("last_error=");
    if (state.last_error < 0)
        put_char('-');
    put_dec(state.last_error < 0 ? -(u32)state.last_error : (u32)state.last_error);
    put_char(' ');
    put_rainbos_heap();
    u32 n_regions = REG32(HEAP_REGIONS);
    put_kv("regions=", n_regions);
    for (u32 i = 0; i < n_regions && i < 3; i++) {
        put_hex(REG32(REGION_TABLE + 8 * i));
        put_char('+');
        put_hex(REG32(REGION_TABLE + 8 * i + 4));
        put_char(' ');
    }
    end_line();
}

static void write_report(void)
{
    if (!state.dirty || external_power())
        return;
    int err = safe_write(REPORT_PATH, report, state.len);
    if (err == 0) {
        state.dirty = 0;
    } else {
        state.write_errors++;
        state.last_error = err;
    }
}

static void read_hello(void)
{
    static char buf[64];
    put("read ");
    put(HELLO_PATH);
    put(": ");
    int fd = apple_open(apple_current_volume(), HELLO_PATH, OPEN_READ);
    if (fd < 0) {
        put("open error ");
        put_dec(-fd);
        end_line();
        return;
    }
    int n = apple_read(fd, buf, sizeof buf);
    apple_close(fd);
    if (n < 0) {
        put("read error ");
        put_dec(-n);
        end_line();
        return;
    }
    put_dec(n);
    put(" bytes \"");
    for (int i = 0; i < n && i < 48; i++)
        put_char(buf[i] >= 0x20 && buf[i] < 0x7f ? buf[i] : '.');
    put_char('"');
    end_line();
}

static u32 stack_here(void)
{
    u32 sp;
    __asm__ volatile("mov %0, sp" : "=r"(sp));
    return sp;
}

static int api_patch_word(u32 offset, u32 expect, u32 value);

/* Copies an IDENTIFY string the device object keeps, at most n bytes, and NUL-terminates it. */
static void ata_text(u32 device, u32 offset, u32 n, char *out)
{
    u32 i = 0;
    if (ram_word(device)) {
        for (; i < n; i++) {
            char c = *(volatile char *)(device + offset + i);
            if (!c)
                break;
            out[i] = c;
        }
    }
    out[i] = 0;
}

/* The length of prefix when text starts with it, otherwise 0. */
static u32 starts_with(const char *text, const char *prefix)
{
    u32 i = 0;
    while (prefix[i] && text[i] == prefix[i])
        i++;
    return prefix[i] ? 0 : i;
}

static int contains(const char *text, const char *needle)
{
    for (; *text; text++)
        if (starts_with(text, needle))
            return 1;
    return 0;
}

static int is_digit(char c)
{
    return c >= '0' && c <= '9';
}

/* Toshiba made the 4G's drives, and the Classic's came from Toshiba and Samsung. Their models start MK or HS and a
 * digit, sometimes after the maker's name. Hitachi's 1.8-inch drives are here in case a 4G shipped with one. */
static int hard_disk_model(const char *model)
{
    static const char *const makers[] = {"TOSHIBA", "SAMSUNG", "HITACHI"};
    static const char *const prefixes[] = {"MK", "HS", "HTC", "HTS", "HMS"};
    for (u32 i = 0; i < sizeof makers / sizeof *makers; i++)
        if (contains(model, makers[i]))
            return 1;
    for (const char *p = model; *p; p++) {
        if (p != model && p[-1] != ' ')
            continue;
        for (u32 i = 0; i < sizeof prefixes / sizeof *prefixes; i++) {
            u32 n = starts_with(p, prefixes[i]);
            if (n && is_digit(p[n]))
                return 1;
        }
    }
    return 0;
}

enum disk_kind { DISK_UNKNOWN, DISK_HARD, DISK_FLASH };

/* RepriseOS's rule on the Classic: flash adapters report themselves too many ways to recognise, and Apple fitted a
 * short list of hard disks, so any disk that is not one of those is flash. iFlash adapters name themselves. */
static enum disk_kind classify_disk(const char *model, const char *firmware)
{
    if (!model[0])
        return DISK_UNKNOWN;
    if (contains(model, "iFlash") || contains(firmware, "iFlash"))
        return DISK_FLASH;
    return hard_disk_model(model) ? DISK_HARD : DISK_FLASH;
}

/* Names the disk in the report. */
static void report_disk(void)
{
    char model[ATA_MODEL_BYTES + 1], firmware[ATA_FIRMWARE_BYTES + 1];
    u32 device = REG32(ATA_DEVICE);
    ata_text(device, ATA_MODEL, ATA_MODEL_BYTES, model);
    ata_text(device, ATA_FIRMWARE, ATA_FIRMWARE_BYTES, firmware);
    enum disk_kind kind = classify_disk(model, firmware);
    put("disk: ");
    put(kind == DISK_FLASH ? "flash" : kind == DISK_HARD ? "hard disk" : "unknown");
    if (kind != DISK_UNKNOWN) {
        put(", model \"");
        put(model);
        put("\", firmware \"");
        put(firmware);
        put("\"");
    }
    end_line();
}

static u32 irq_off(void);
static void irq_restore(u32 cpsr);

static int waited(u32 start) { return REG32(USEC_TIMER) - start >= WHEEL_WAIT_US; }

/* Asks the click wheel for the buttons held now, or returns WHEEL_NO_REPLY. With interrupts off, it sends
 * 0x8000023a as Apple's 0x1556c4 does, waits at most 1.5 ms for the command to go and 1.5 ms for the reply, and
 * takes the reply as Apple's interrupt would. A packet that is not the reply stays waiting for Apple's interrupt,
 * which takes it once interrupts are back on. */
static u32 wheel_buttons_now(void)
{
    u32 cpsr = irq_off(), buttons = WHEEL_NO_REPLY;
    REG32(GPIOB_ENABLE) &= ~0x80u;
    REG32(WHEEL_STATUS) |= WHEEL_TAKE;
    REG32(WHEEL_COMMAND) = WHEEL_ASK_BUTTONS;
    REG32(WHEEL) |= WHEEL_SEND;
    REG32(GPIOB_OUTPUT_VAL) &= ~0x10u;
    REG32(GPIOB_OUTPUT_EN) |= 0x10u;
    u32 start = REG32(USEC_TIMER);
    while ((REG32(WHEEL_STATUS) & WHEEL_BUSY) && !waited(start))
        ;
    REG32(WHEEL) &= ~WHEEL_SEND;
    REG32(GPIOB_ENABLE) |= 0x80u;
    REG32(GPIOB_OUTPUT_VAL) |= 0x10u;
    REG32(GPIOB_OUTPUT_EN) &= ~0x10u;
    /* Apple takes whatever waits here as it finishes sending; a reply that came during the send is kept. */
    if (!(REG32(WHEEL_STATUS) & WHEEL_READY))
        REG32(WHEEL_STATUS) |= WHEEL_TAKE;
    REG32(WHEEL) |= WHEEL_REARM;
    start = REG32(USEC_TIMER);
    while (!(REG32(WHEEL_STATUS) & WHEEL_READY) && !waited(start))
        ;
    if (REG32(WHEEL_STATUS) & WHEEL_READY) {
        u32 data = REG32(WHEEL_DATA);
        if ((data & WHEEL_REPLY_MASK) == WHEEL_ASK_BUTTONS) {
            buttons = (data >> 16) & 0x1f;
            REG32(WHEEL_STATUS) |= WHEEL_READY;
            REG32(WHEEL) |= WHEEL_REARM;
        }
    }
    irq_restore(cpsr);
    return buttons;
}

static int combo(u32 buttons) { return (buttons & SAFE_BOOT_COMBO) == SAFE_BOOT_COMBO; }

/* Called from Apple's wheel task just after its setup; it writes only early_wheel, so it can run before init(). */
void core_wheel_start(void)
{
    early_wheel = wheel_buttons_now();
}

static void boot(void)
{
    u32 driver = state.driver_buttons, wheel = state.wheel_buttons, early = state.early_buttons;
    int replied = wheel != WHEEL_NO_REPLY, early_replied = early != WHEEL_NO_REPLY;
    state.booted = 1;
    state.task_sp = stack_here();
    put("RainbOS 4G core heap report, format 3");
    end_line();
    put(state.safe_boot ? "safe boot: held" : "safe boot: not held");
    put(" (buttons ");
    put_hex(replied ? driver | wheel : driver);
    put(", wheel ");
    if (replied)
        put_hex(wheel);
    else
        put("no reply");
    put(", driver ");
    put_hex(driver);
    put(", early ");
    if (early_replied)
        put_hex(early);
    else
        put("no reply");
    put(", Menu+Play, read at parse)");
    end_line();
    put("iram 0x4000601c: ");
    put_hex(REG32(IRAM_601C));
    end_line();
    put("power: ");
    put(external_power() ? "external" : "battery");
    put(" (gpio c ");
    put_hex(REG32(GPIOC_INPUT));
    put(", d ");
    put_hex(REG32(GPIOD_INPUT));
    put(")");
    end_line();
    report_disk();
    read_hello();
    if (state.imported) {
        put("import: ");
        put_dec(state.import_ms);
        put(" ms");
        end_line();
    }
    state.header_len = state.len;
}

static void put_version(u32 major, u32 minor)
{
    put_dec(major);
    put_char('.');
    put_dec(minor);
}

/* The load log, RainbOS\load.txt: what the loader loaded or refused, and what extensions log. */
static void log_text(const char *t)
{
    while (*t && load_len < LOG_BYTES - 1)
        load_log[load_len++] = *t++;
    load_dirty = 1;
}

static void end_log(void)
{
    line[line_len < LINE ? line_len : LINE - 1] = 0;
    log_text(line);
    log_text("\n");
    line_len = 0;
}

static void write_load_log(void)
{
    if (!load_dirty || external_power())
        return;
    if (safe_write(LOAD_PATH, load_log, load_len) == 0)
        load_dirty = 0;
}

static void api_log(const char *text)
{
    log_text(text);
    log_text("\n");
}

static unsigned api_register_function(rainbos_function fn)
{
    u32 n = n_functions;
    if (n == MAX_FUNCTIONS)
        return 0;
    functions[n] = fn;
    __asm__ volatile("" ::: "memory");
    n_functions = n + 1;
    return FIRST_EXT_ID + n;
}

static int api_patch_word(u32 offset, u32 expect, u32 value)
{
    volatile u32 *w = WORD_AT(offset);
    if (*w != expect) {
        put("refuse patch at ");
        put_hex(offset);
        put(": holds ");
        put_hex(*w);
        put(", not ");
        put_hex(expect);
        end_log();
        return -1;
    }
    *w = value;
    core_sync_code();
    return 0;
}

static unsigned api_register_string(const char *text)
{
    u32 n = n_strings;
    if (n == MAX_STRINGS || !text)
        return 0;
    strings[n] = text;
    __asm__ volatile("" ::: "memory");
    n_strings = n + 1;
    return FIRST_STRING_ID + n;
}

static unsigned api_register_value(rainbos_value value)
{
    u32 n = n_strings;
    if (n == MAX_STRINGS || !value)
        return 0;
    strings[n] = 0;
    values[n] = value;
    __asm__ volatile("" ::: "memory");
    n_strings = n + 1;
    return FIRST_STRING_ID + n;
}

static int add_item(unsigned menu, u32 after, u32 action, unsigned label, unsigned value)
{
    u32 n = n_item_edits, slot = 0;
    while (slot < n_menu_ids && menu_ids[slot] != menu)
        slot++;
    if (n == MAX_ITEM_EDITS || slot == MAX_EDITED_MENUS) {
        put("refuse menu item for ");
        put_hex(menu);
        put(": the core's table is full");
        end_log();
        return -1;
    }
    if (slot == n_menu_ids)
        menu_ids[n_menu_ids++] = menu;
    item_edits[n].menu = menu;
    item_edits[n].after = after;
    item_edits[n].action = action;
    item_edits[n].label = label & 0xffff;
    item_edits[n].value = value & 0xffff;
    n_item_edits = n + 1;
    return 0;
}

static int api_add_menu_item(unsigned menu, u32 after, u32 action, unsigned label)
{
    return add_item(menu, after, action, label, 0);
}

static int api_add_setting(unsigned after, u32 action, unsigned label, unsigned value)
{
    return value ? add_item(SETTINGS_MENU, after, action, label, value) : -1;
}

/* The ID as the lookup takes it in r6: the resource files keep IDs in 16 bits and callers sign-extend them. */
static int api_replace_resource(u32 type, int id, const void *stock, const void *data)
{
    u32 n = n_resources, now = apple_resource(type, id);
    if (n < MAX_RESOURCES && now == (u32)stock && data) {
        resources[n].type = type;
        resources[n].id = (u32)id;
        resources[n].stock = (u32)stock;
        resources[n].data = (u32)data;
        __asm__ volatile("" ::: "memory");
        n_resources = n + 1;
        return 0;
    }
    put("refuse resource ");
    put_hex(type);
    put(" ");
    put_hex((u32)id);
    if (n == MAX_RESOURCES || !data) {
        put(n == MAX_RESOURCES ? ": the core's table is full" : ": no data");
    } else {
        put(": the lookup answers ");
        put_hex(now);
        put(", not ");
        put_hex((u32)stock);
    }
    end_log();
    return -1;
}

/* Ticket 0125. The functions extensions gave on_unmount, in the order they gave them, which is load order. */
#define MAX_UNMOUNT 16
static void (*unmount_fns[MAX_UNMOUNT])(void);
static u32 n_unmount;

static int api_on_unmount(void (*fn)(void))
{
    if (!fn || n_unmount == MAX_UNMOUNT)
        return -1;
    unmount_fns[n_unmount++] = fn;
    return 0;
}

/* Called from hook_unmount at 0xbb804, in the interface task, as disk mode is about to unmount the data volume:
 * 0xbb7fc retries every millisecond while any file on it is open, and the computer gets the disk only after that.
 * Each extension that asked closes what it holds. The core keeps no file open between events, so it has nothing of
 * its own to close; on external power it writes no report either. */
void core_unmount(void)
{
    init();
    for (u32 i = 0; i < n_unmount; i++)
        unmount_fns[i]();
}

static void *api_alloc(u32 bytes);
static void counted_free(void *block);

/* Options' title is registered with the first option, so that a boot with none registers nothing. */
static int api_add_option(unsigned order, const struct rainbos_option *option)
{
    static unsigned title;
    if (!title && option && !(title = api_register_string("Options")))
        return -1;
    list_options_title(title);
    return list_add_option(order, option);
}

static const struct rainbos_api api = {
    RAINBOS_API_MAJOR, RAINBOS_API_MINOR, api_log, api_register_function, api_patch_word,
    api_register_string, api_add_menu_item, api_register_value, api_add_setting,
    list_open, list_redraw, list_close, api_alloc, counted_free, api_replace_resource, core_add_audio,
    api_on_unmount, api_add_option,
};

/* Formats v at p, for log lines written outside the boot task, which must not share `line`. */
static char *hex_at(char *p, u32 v)
{
    int shift = 28;
    *p++ = '0';
    *p++ = 'x';
    while (shift > 0 && !(v >> shift))
        shift -= 4;
    for (; shift >= 0; shift -= 4)
        *p++ = "0123456789abcdef"[(v >> shift) & 15];
    return p;
}

static char *dec_at(char *p, u32 v)
{
    char digits[10];
    u32 n = 0;
    do
        digits[n++] = (char)('0' + v % 10);
    while (v /= 10);
    while (n)
        *p++ = digits[--n];
    return p;
}

static char *text_at(char *p, const char *t)
{
    while (*t)
        *p++ = *t++;
    return p;
}

/* Turns IRQ and FIQ off and returns the flags to give irq_restore. */
static u32 irq_off(void)
{
    u32 cpsr, off;
    __asm__ volatile("mrs %0, cpsr\n\torr %1, %0, #0xc0\n\tmsr cpsr_c, %1" : "=r"(cpsr), "=r"(off)::"memory");
    return cpsr;
}

static void irq_restore(u32 cpsr) { __asm__ volatile("msr cpsr_c, %0" ::"r"(cpsr) : "memory"); }

/* Allocates from Apple's heap and counts the bytes against owner. Any task may call it, so the counts change with
 * interrupts off. */
static void *counted_alloc(u32 owner, u32 bytes)
{
    if (bytes > 0x7fffff00u)
        return 0;
    u32 *block = apple_alloc(bytes + ALLOC_HEADER, 2);
    if (!block)
        return 0;
    block[0] = ALLOC_TAG | owner;
    block[1] = bytes;
    u32 cpsr = irq_off();
    held[owner] += bytes;
    if (held[owner] > peak[owner])
        peak[owner] = held[owner];
    irq_restore(cpsr);
    return block + 2;
}

/* Gives a counted block back. A block without the tag did not come from counted_alloc: it goes back to Apple's
 * allocator as it is, uncounted. */
static void counted_free(void *p)
{
    if (!p)
        return;
    u32 *block = (u32 *)p - 2, owner = block[0] - ALLOC_TAG;
    if ((block[0] & ~0xffu) != ALLOC_TAG || owner >= N_OWNERS) {
        apple_free(p);
        return;
    }
    u32 cpsr = irq_off();
    held[owner] -= block[1] <= held[owner] ? block[1] : held[owner];
    irq_restore(cpsr);
    block[0] = 0;
    apple_free(block);
}

/* The extension whose image holds code address `at`, or OWNER_OTHER. */
static u32 owner_at(u32 at)
{
    for (u32 i = 0; i < n_exts; i++)
        if (at - exts[i].base < exts[i].image)
            return i;
    return OWNER_OTHER;
}

/* The API's alloc: the caller's return address says which extension asked. */
__attribute__((noinline)) static void *api_alloc(u32 bytes)
{
    return counted_alloc(owner_at(ALIAS(__builtin_return_address(0))), bytes);
}

/* Builds slot's menu from Apple's `stock` with every edit for it, each after the first item with its `after`
 * action, and logs the outcome. A menu whose items are not the shape the edits expect, or that would grow past
 * MAX_MENU_ITEMS, is left as Apple's: its copy's count stays 0. */
static void edit_menu(u32 slot, const u32 *stock)
{
    u32 id = menu_ids[slot], count = stock[0], edits = 0, code = 0, added = 0, used = 0, fits = 1;
    u32 *out = edited_menus[slot].words, *at = out + 1;
    char note[112], *p;
    for (u32 e = 0; e < n_item_edits; e++)
        edits += item_edits[e].menu == id;
    if (count > MAX_MENU_ITEMS || count + edits > MAX_MENU_ITEMS)
        fits = 0;
    for (u32 i = 0; fits && i < count; i++) {
        const u32 *item = stock + 1 + i * ITEM_WORDS;
        if (item[0] != ITEM_SIZE)
            fits = 0;
        else if (item[ITEM_LABEL] >> 16 > code)
            code = item[ITEM_LABEL] >> 16;
    }
    for (u32 i = 0; fits && i < count; i++) {
        const u32 *item = stock + 1 + i * ITEM_WORDS;
        memcpy(at, item, ITEM_WORDS * 4);
        at += ITEM_WORDS;
        for (u32 e = 0; e < n_item_edits; e++) {
            u32 key = item_edits[e].value ? item[ITEM_VALUE] : item[ITEM_ACTION];
            if (item_edits[e].menu != id || item_edits[e].after != key || (used >> e & 1))
                continue;
            used |= 1u << e;
            memcpy(at, item, ITEM_WORDS * 4);
            at[ITEM_ACTION] = item_edits[e].action;
            at[ITEM_LABEL] = (++code << 16) | item_edits[e].label;
            at[ITEM_LABEL_AGAIN] = item_edits[e].label;
            if (item_edits[e].value)
                at[ITEM_VALUE] = item_edits[e].value;
            at += ITEM_WORDS;
            added++;
        }
    }
    out[0] = fits ? count + added : 0;
    edited_menus[slot].stock = (u32)stock;

    p = hex_at(text_at(note, "menu "), id);
    if (!fits) {
        p = text_at(p, ": left as Apple's; its ");
        p = dec_at(p, count);
        p = text_at(p, " items and ");
        p = dec_at(p, edits);
        p = text_at(p, " added are not a menu the core can edit\n");
    } else {
        p = text_at(p, ": ");
        p = dec_at(p, added);
        p = text_at(p, " of ");
        p = dec_at(p, edits);
        p = text_at(p, edits == 1 ? " item added, " : " items added, ");
        p = dec_at(p, count + added);
        p = text_at(p, added == edits ? " items\n" : " items; the rest name an item the menu lacks\n");
    }
    *p = 0;
    log_text(note);
}

/* The text of a value string: the string its function names, Apple's or a registered one, looked up again so
 * that Apple's are in the chosen language. A value naming another value string gets no text, so lookups can't
 * nest further. */
static u32 value_text(u32 n)
{
    u32 id = values[n]() & 0xffff, m = id - FIRST_STRING_ID;
    if (m < *(volatile u32 *)&n_strings)
        return values[m] ? 0 : (u32)strings[m];
    return id ? apple_resource(TYPE_STR, (short)id) : 0;
}

/* Called from hook_resource at the exit of Apple's resource lookup, 0x75584, before it returns *result: 0 if
 * nothing in the chain answered. Answers the resources extensions replaced or added and the strings they
 * registered, and swaps in edited menus. Apple looks resources up from early in boot, before the parse driver, and
 * from several tasks; a menu is built with interrupts off, so two tasks can't build one slot at once. */
void core_resource(u32 type, u32 id, u32 *result)
{
    init();
    /* In the order they were made, so a replacement of another extension's copy applies after it. */
    u32 replaced = 0;
    for (u32 n = 0, count = *(volatile u32 *)&n_resources; n < count; n++)
        if (resources[n].id == id && resources[n].type == type && resources[n].stock == *result) {
            *result = resources[n].data;
            replaced = 1;
        }
    if (replaced)
        return;
    if (type == TYPE_STR) {
        u32 n = id - FIRST_STRING_ID;
        if (!*result && n < *(volatile u32 *)&n_strings)
            *result = values[n] ? value_text(n) : (u32)strings[n];
    } else if (type == TYPE_MENU && *result && *(volatile u32 *)&menus_ready) {
        for (u32 slot = 0; slot < n_menu_ids; slot++) {
            if (menu_ids[slot] != id)
                continue;
            u32 flags = irq_off();
            if (!edited_menus[slot].stock)
                edit_menu(slot, (const u32 *)*result);
            irq_restore(flags);
            if (edited_menus[slot].stock == *result && edited_menus[slot].words[0])
                *result = (u32)edited_menus[slot].words;
            return;
        }
    }
}

/* Called from hook_lookup for every global ID the script engine does not know. Apple builds a new function object
 * on every lookup of its own functions, and the caller releases it, so this builds one per lookup too, with the
 * constructor Apple's lookup uses for its native functions (0x94978). The script engine looks globals up from early
 * in boot, before the parse driver, so this may be the first hook to run. */
u32 core_function_object(u32 id)
{
    init();
    u32 n = id - FIRST_EXT_ID;
    rainbos_function fn;
    if (n < *(volatile u32 *)&n_functions)
        fn = functions[n];
    else if (id - LIST_FIRST_ID < LIST_FUNCTIONS)
        fn = list_functions[id - LIST_FIRST_ID];
    else
        return 0;
    return (u32)apple_new_function(0, fn, 0, 0, GLOBAL_SCOPE, RAINBOS_TAG_ID(id));
}

struct rbx_header {
    u32 magic;
    u16 major, minor;
    u32 image, bss, init, n_hooks, n_relocs;
    char name[20];
};

/* The version trailer. A container built before versions has none, and loads as before. */
struct rbx_version {
    u32 magic;
    u16 major, minor;
};

struct rbx_hook {
    char site[RBX_SITE_NAME];
    u32 address, expect, handler;
};

static void put_site(const struct rbx_hook *h)
{
    char site[RBX_SITE_NAME + 1];
    memcpy(site, h->site, RBX_SITE_NAME);
    site[RBX_SITE_NAME] = 0;
    put(site);
    put(" at ");
    put_hex(h->address);
}

/* Starts a refusal's log line with its reason, one of a fixed list: damaged, api, duplicate, taken, differs,
 * memory or crashed. The detail follows. */
static void refuse(const char *name, const char *reason)
{
    put("refuse ");
    put(name);
    put(": ");
    put(reason);
    put(": ");
}

static void put_read_sums(u32 first_sum, int first_ok, u32 file_sum, u32 read)
{
    put(", sum ");
    if (read > 1 && first_ok) {
        put_hex(first_sum);
        put(" then ");
        put_hex(file_sum);
        put(" on two reads");
    } else {
        put_hex(file_sum);
    }
}

/* Whether word, at site, is a branch, with or without link, into the core's image: a site the core holds. */
static int core_branch(u32 site, u32 word)
{
    if ((word & 0xfe000000u) != 0xea000000u)
        return 0;
    u32 target = site + 8 + ((u32)((int)(word << 8) >> 6));
    return target >= (u32)__image_start && target < (u32)__image_end;
}

static int in_image(u32 offset, u32 image)
{
    return !(offset & 3) && offset < image && image - offset >= 4;
}

/* Whether the header's sizes are ones the loader can work with, without any sum of them overflowing. */
static int sane_header(const struct rbx_header *h)
{
    return h->n_hooks <= MAX_HOOKS && h->image <= MAX_IMAGE_BYTES && !(h->image & 3) && h->bss <= MAX_BSS_BYTES &&
           h->n_relocs <= h->image / 4 && in_image(h->init, h->image);
}

/* Whether the container's tables are unusable: a relocation or handler outside the image, or two hooks at one
 * site. Puts the reason on the log line when report, so a first, private check stays off the log (ticket 0290). */
static int bad_tables(const struct rbx_header *h, const struct rbx_hook *hooks, const u32 *relocs, int report)
{
    for (u32 i = 0; i < h->n_relocs; i++)
        if (!in_image(relocs[i], h->image)) {
            if (report)
                put("a relocation outside the image");
            return 1;
        }
    for (u32 i = 0; i < h->n_hooks; i++) {
        if (!in_image(hooks[i].handler, h->image)) {
            if (report)
                put("a hook handler outside the image");
            return 1;
        }
        for (u32 j = 0; j < i; j++)
            if (hooks[j].address == hooks[i].address) {
                if (report) {
                    put("two hooks at ");
                    put_site(&hooks[i]);
                }
                return 1;
            }
    }
    return 0;
}

static const char *owner_of(u32 address)
{
    for (u32 i = 0; i < n_hooked; i++)
        if (hooked[i].address == address)
            return exts[hooked[i].ext].file;
    return 0;
}

/* The extension already loaded with this ID, or -1. */
static int loaded_id(const char *id)
{
    for (u32 i = 0; i < n_exts; i++) {
        u32 c = 0;
        while (c < RBX_NAME_BYTES && exts[i].id[c] == id[c] && id[c])
            c++;
        if (c == RBX_NAME_BYTES || exts[i].id[c] == id[c])
            return (int)i;
    }
    return -1;
}

/* Loads one container: checks its header, its tables, its API version, and that every hook site is free and holds
 * the instruction it expects; copies the image into the heap and relocates it, builds a trampoline for each hook,
 * calls the extension's init, and then points each site at its trampoline. A refused extension changes nothing.
 * The file comes from a volume any computer can write, so nothing in it is trusted. */
static void load_extension(const char *name)
{
    static char path[sizeof EXT_DIR + NAME_BYTES];
    struct rbx_header h;
    u32 n = 0;
    for (const char *p = EXT_DIR; *p;)
        path[n++] = *p++;
    path[n++] = '\\';
    for (const char *p = name; *p && n < sizeof path - 1;)
        path[n++] = *p++;
    path[n] = 0;

    int fd = apple_open(apple_current_volume(), path, OPEN_READ);
    if (fd < 0) {
        refuse(name, "damaged");
        put("open error ");
        put_dec(-fd);
        end_log();
        return;
    }
    if (apple_read(fd, &h, sizeof h) != (int)sizeof h || h.magic != RBX_MAGIC) {
        apple_close(fd);
        refuse(name, "damaged");
        put("not a RainbOS extension");
        end_log();
        return;
    }
    if (h.major != RAINBOS_API_MAJOR || h.minor > RAINBOS_API_MINOR) {
        apple_close(fd);
        refuse(name, "api");
        put("built for API ");
        put_version(h.major, h.minor);
        put(", the core has ");
        put_version(RAINBOS_API_MAJOR, RAINBOS_API_MINOR);
        end_log();
        return;
    }
    if (!sane_header(&h)) {
        apple_close(fd);
        refuse(name, "damaged");
        put("its header gives sizes the loader does not accept");
        end_log();
        return;
    }
    char id[RBX_NAME_BYTES + 1];
    memcpy(id, h.name, RBX_NAME_BYTES);
    id[RBX_NAME_BYTES] = 0;
    int twin = loaded_id(id);
    if (twin >= 0) {
        apple_close(fd);
        refuse(name, "duplicate");
        put(id);
        put(" is loaded from ");
        put(exts[twin].file);
        end_log();
        return;
    }
    if (h.n_hooks > MAX_HOOKS - n_hooked || n_exts == MAX_EXTENSIONS) {
        apple_close(fd);
        refuse(name, "memory");
        if (n_exts == MAX_EXTENSIONS) {
            put("the core's table of ");
            put_dec(MAX_EXTENSIONS);
            put(" extensions is full");
        } else {
            put_dec(h.n_hooks);
            put(" hooks, and the core's table has ");
            put_dec(MAX_HOOKS - n_hooked);
            put(" left");
        }
        end_log();
        return;
    }

    /* The body reaches the core through Apple's disk code, whose boot window spoiled the first read of a sound
     * file on the owner's Mac-formatted player (tickets 0290, 0202). A body that does not read whole, or whose
     * tables fail the checks, is read once more before the file is refused. A file is never read a third time.
     * Every load and every refusal of a whole body names the sum of the bytes that reached the core, so the
     * load log says what arrived. The first read keeps its open file; a second read opens again, and its header
     * must match the checked one. Refusals of another API, a duplicate, a full table or a file marked as
     * crashed stay with the first read: those bodies read whole. */
    u32 rest = h.n_hooks * RBX_HOOK_BYTES + h.n_relocs * 4 + h.image;
    u32 file_bytes = 0, file_sum = 0, first_sum = 0;
    int first_ok = 0;
    struct rbx_version version = {0};
    u8 scratch[sizeof h], *file;
    const struct rbx_hook *hooks;
    const u32 *relocs;
    const u8 *image;
    u32 read = 0;
    for (;;) {
        read++;
        version.magic = 0;
        int bfd = fd;
        int ok = 1;
        if (read > 1) {
            bfd = apple_open(apple_current_volume(), path, OPEN_READ);
            if (bfd < 0) {
                refuse(name, "damaged");
                put("open error ");
                put_dec(-bfd);
                end_log();
                return;
            }
            ok = apple_read(bfd, scratch, sizeof scratch) == (int)sizeof scratch &&
                 same_bytes(scratch, &h, sizeof h);
        }
        file = counted_alloc(OWNER_CORE, rest);
        if (!file) {
            apple_close(bfd);
            refuse(name, "memory");
            put("out of memory for ");
            put_dec(rest);
            put(" bytes");
            end_log();
            return;
        }
        int got = ok ? apple_read(bfd, file, rest) : 0;
        if (got != (int)rest || apple_read(bfd, &version, sizeof version) != (int)sizeof version)
            version.magic = 0;
        apple_close(bfd);
        if (got != (int)rest) {
            counted_free(file);
            if (read < 2)
                continue;
            refuse(name, "damaged");
            put(ok ? "the file is shorter than its header says, " : "its header did not read the same twice, ");
            put_dec(rest + sizeof h);
            put(" bytes");
            if (first_ok) {
                put(", the first read summed ");
                put_hex(first_sum);
            }
            end_log();
            return;
        }
        file_bytes = sizeof h + rest;
        file_sum = crash_sum(file, rest, crash_sum(&h, sizeof h, CRASH_SUM_START));
        if (version.magic == RBX_VERSION_MAGIC) {
            file_bytes += sizeof version;
            file_sum = crash_sum(&version, sizeof version, file_sum);
        }
        if (read == 1) {
            first_sum = file_sum;
            first_ok = 1;
        }
        if (crash_skipped(name, file_bytes, file_sum)) {
            counted_free(file);
            refuse(name, "crashed");
            put("it crashed the player (RainbOS\\crash.txt); a changed file loads again");
            put_read_sums(first_sum, first_ok, file_sum, read);
            end_log();
            return;
        }
        hooks = (const struct rbx_hook *)file;
        relocs = (const u32 *)(file + h.n_hooks * RBX_HOOK_BYTES);
        image = file + h.n_hooks * RBX_HOOK_BYTES + h.n_relocs * 4;
        if (!bad_tables(&h, hooks, relocs, 0))
            break;
        if (read == 1) {
            counted_free(file);
            continue;
        }
        refuse(name, "damaged");
        bad_tables(&h, hooks, relocs, 1);
        put(", sum ");
        if (first_ok) {
            put_hex(first_sum);
            put(" then ");
            put_hex(file_sum);
            put(" on two reads");
        } else {
            put_hex(file_sum);
            put(" after a first read that did not complete");
        }
        end_log();
        counted_free(file);
        return;
    }
    line_len = 0;
    for (u32 i = 0; i < h.n_hooks; i++) {
        const char *owner = owner_of(hooks[i].address);
        u32 now = *WORD_AT(hooks[i].address);
        int core = !owner && now != hooks[i].expect && core_branch(hooks[i].address, now);
        if (owner || core || now != hooks[i].expect) {
            refuse(name, owner || core ? "taken" : "differs");
            put_site(&hooks[i]);
            if (owner || core) {
                put(" is taken by ");
                put(owner ? owner : "the core");
            } else {
                put(" holds ");
                put_hex(now);
                put(", not ");
                put_hex(hooks[i].expect);
            }
            put_read_sums(first_sum, first_ok, file_sum, read);
            end_log();
            counted_free(file);
            return;
        }
    }

    u32 tramp_words = (u32)(ext_trampoline_end - ext_trampoline);
    u32 bytes = h.image + h.bss + h.n_hooks * tramp_words * 4;
    u8 *block = apple_alloc(bytes, 2);
    if (!block) {
        counted_free(file);
        refuse(name, "memory");
        put("out of memory for ");
        put_dec(bytes);
        put(" bytes");
        put_read_sums(first_sum, first_ok, file_sum, read);
        end_log();
        return;
    }
    u32 base = ALIAS(block);
    memcpy(block, image, h.image);
    memset(block + h.image, 0, h.bss);
    for (u32 i = 0; i < h.n_relocs; i++)
        *(u32 *)(block + relocs[i]) += base;
    u32 *tramps = (u32 *)(block + h.image + h.bss);
    for (u32 i = 0; i < h.n_hooks; i++) {
        u32 *t = tramps + i * tramp_words;
        memcpy(t, ext_trampoline, tramp_words * 4);
        t[ext_trampoline_displaced - ext_trampoline] = hooks[i].expect;
        t[ext_trampoline_return - ext_trampoline] = hooks[i].address + 4;
        t[ext_trampoline_handler - ext_trampoline] = base + hooks[i].handler;
    }
    put("load ");
    put(name);
    if (version.magic == RBX_VERSION_MAGIC) {
        put(" version ");
        put_version(version.major, version.minor);
    }
    put(": API ");
    put_version(h.major, h.minor);
    put(", ");
    put_dec(h.n_hooks);
    put(h.n_hooks == 1 ? " hook, " : " hooks, ");
    put_dec(bytes);
    put(" bytes at ");
    put_hex((u32)block);
    put(", sum ");
    put_hex(file_sum);
    if (read > 1) {
        put(", recovered on the second read");
        if (first_ok) {
            put("; the first read summed ");
            put_hex(first_sum);
        }
    }
    end_log();

    u32 me = n_exts;
    for (u32 c = 0; c < NAME_BYTES; c++)
        if (!(exts[me].file[c] = name[c]))
            break;
    memcpy(exts[me].id, id, sizeof id);
    exts[me].base = base;
    exts[me].image = h.image;
    exts[me].bss = h.bss;
    exts[me].trampolines = bytes - h.image - h.bss;
    exts[me].block = (u32)block;
    exts[me].block_bytes = bytes;
    exts[me].before_cache = !cache_blocks();
    n_exts = me + 1;
    crash_loaded(base, bytes, exts[me].file, file_bytes, file_sum);

    core_sync_code();
    ((void (*)(const struct rainbos_api *))(base + h.init))(&api);
    for (u32 i = 0; i < h.n_hooks; i++) {
        u32 site = hooks[i].address, tramp = ALIAS(tramps + i * tramp_words);
        *WORD_AT(site) = 0xea000000 | (((tramp - (site + 8)) >> 2) & 0xffffff);
        hooked[n_hooked].address = site;
        hooked[n_hooked].ext = me;
        n_hooked++;
        put("hook ");
        put_site(&hooks[i]);
        end_log();
    }
    counted_free(file);
    core_sync_code();
}

static int is_extension(const char *name)
{
    u32 n = 0;
    while (name[n])
        n++;
    if (n < 5)
        return 0;
    const char *ext = name + n - 4;
    return ext[0] == '.' && (ext[1] | 0x20) == 'r' && (ext[2] | 0x20) == 'b' && (ext[3] | 0x20) == 'x';
}

/* Loads every .rbx file in RainbOS\ext, in the order the directory lists them. */
static void load_extensions(void)
{
    static char name[NAME_BYTES];
    put("RainbOS 4G loader, API ");
    put_version(RAINBOS_API_MAJOR, RAINBOS_API_MINOR);
    end_log();
    if (state.safe_boot) {
        put("safe boot: held, no extensions loaded");
        end_log();
        return;
    }
    list_install();
    int dir = apple_opendir(apple_current_volume(), EXT_DIR, 0, 0, 0);
    if (dir < 0) {
        put("no ");
        put(EXT_DIR);
        put(" folder (error ");
        put_dec(-dir);
        put(")");
        end_log();
        return;
    }
    while (apple_readdir(dir, name, NAME_CHARS) >= 0)
        if (is_extension(name))
            load_extension(name);
    apple_closedir(dir);
}

/* The report's lines on where RainbOS's code and data are: the core's, outside the heap, and each loaded
 * extension's block. A block taken before Apple's read-ahead cache took its blocks says `where=cache`; one taken
 * after says `where=heap`. The label names a time, not a place. Part of the header, so a full report keeps them. */
static void report_memory(void)
{
    put("core: image=");
    put_dec((u32)(__image_end - __image_start));
    put(" bss=");
    put_dec((u32)(__bss_end - __bss_start));
    put(" at=");
    put_hex((u32)__image_start);
    put(" where=static, after Apple's image, outside the heap");
    end_line();
    for (u32 i = 0; i < n_exts; i++) {
        put("ext ");
        put(exts[i].file);
        put(": id=");
        put(exts[i].id);
        put(" image=");
        put_dec(exts[i].image);
        put(" bss=");
        put_dec(exts[i].bss);
        put(" trampolines=");
        put_dec(exts[i].trampolines);
        put(" block=");
        put_dec(exts[i].block_bytes);
        put(" at=");
        put_hex(exts[i].block);
        put(exts[i].before_cache ? " where=cache" : " where=heap");
        end_line();
    }
    state.header_len = state.len;
}

/* RainbOS\<stem><n>.txt, or RainbOS\<stem>.txt for 0. */
static const char *kept_path(char *path, const char *stem, u32 n)
{
    u32 at = 0;
    for (const char *p = "RainbOS\\"; *p;)
        path[at++] = *p++;
    for (const char *p = stem; *p;)
        path[at++] = *p++;
    if (n)
        path[at++] = (char)('0' + n);
    for (const char *p = ".txt"; *p;)
        path[at++] = *p++;
    path[at] = 0;
    return path;
}

/* Writing files so a reset never loses their last good copy (ticket 0284).
 *
 * Apple's file layer has no rename or delete, and apple_open mode 2 creates or truncates. A write goes first to
 * <path>.new: the bytes then a 12-byte tail of magic, length and FNV-1a sum. Only a complete temp is copied over
 * <path>, and then the temp is emptied. A reset while the temp is being written leaves <path> as it was; a reset
 * during the copy leaves the complete temp, which the next start copies over again. The copy's own open truncates
 * <path> briefly; the temp holds the new bytes until the copy is done, so recovery never needs the old file. */
#define FROM_START (-1)
#define FROM_END 1
#define SAFE_PATH 32
#define SAFE_MAGIC 0x31425752u /* "RBW1" */
#define SAFE_SECTOR 512
struct safe_tail {
    u32 magic, bytes, sum;
};
_Static_assert(sizeof(struct safe_tail) == 12, "the safe-write tail is three words");

extern int apple_seek(int fd, int offset, int whence);

static void safe_temp_path(char *out, const char *path)
{
    u32 at = 0;
    while (path[at] && at < SAFE_PATH - 5) {
        out[at] = path[at];
        at++;
    }
    out[at++] = '.';
    out[at++] = 'n';
    out[at++] = 'e';
    out[at++] = 'w';
    out[at] = 0;
}

static int write_all(int fd, const void *data, u32 bytes)
{
    const u8 *p = data;
    while (bytes) {
        int n = apple_write(fd, p, bytes);
        if (n <= 0)
            return -1;
        p += n;
        bytes -= (u32)n;
    }
    return 0;
}

static int read_all(int fd, void *data, u32 bytes)
{
    u8 *p = data;
    while (bytes) {
        int n = apple_read(fd, p, bytes);
        if (n <= 0)
            return -1;
        p += n;
        bytes -= (u32)n;
    }
    return 0;
}

/* Where a seek to n sectors lands: -1 short of the end, 0 at it, 1 past it, or 2 for an answer HFS+ never gives. */
static int sectors_vs_end(int fd, u32 n)
{
    u32 at = n * SAFE_SECTOR;
    int to = apple_seek(fd, (int)at, FROM_START);
    return to == (int)at ? -1 : to == 1 ? 0 : to < 0 ? 1 : 2;
}

/* The file's size. HFS+'s seek to the end answers 1 for empty files and files of whole blocks, so find the end by
 * seeking in sectors; album_art.c uses the same workaround. */
static int safe_file_size(int fd)
{
    u32 byte, below, above;
    int size = apple_seek(fd, 0, FROM_END), at;
    if (size != 1)
        return size;
    if (apple_seek(fd, 0, FROM_START) == 1)
        return 0;
    if (apple_seek(fd, 1, FROM_START) != 1 || apple_read(fd, &byte, 1) != 1)
        return 1;
    for (below = 0, above = 1; (at = sectors_vs_end(fd, above)) < 0; below = above, above *= 2)
        if (above >= 0x200000u)
            return -1;
    while (at == 1 && above - below > 1) {
        u32 mid = below + (above - below) / 2;
        int m = sectors_vs_end(fd, mid);
        if (m < 0) {
            below = mid;
        } else {
            above = mid;
            at = m;
        }
    }
    return at == 0 ? (int)(above * SAFE_SECTOR) : -1;
}

/* A temp file whose tail holds its length and sum: 1 if it is complete, with its data bytes in *bytes. */
static int temp_ok(int fd, u32 *bytes)
{
    int size = safe_file_size(fd);
    if (size < (int)sizeof(struct safe_tail))
        return 0;
    u32 data = (u32)size - sizeof(struct safe_tail);
    if (apple_seek(fd, 0, FROM_START) != 0)
        return 0;
    u8 chunk[128];
    u32 at = 0, sum = CRASH_SUM_START;
    while (at < data) {
        u32 want = data - at < sizeof chunk ? data - at : sizeof chunk;
        int got = apple_read(fd, chunk, want);
        if (got <= 0 || (u32)got > want)
            return 0;
        sum = crash_sum(chunk, (u32)got, sum);
        at += (u32)got;
    }
    struct safe_tail tail;
    if (read_all(fd, &tail, sizeof tail) != 0)
        return 0;
    if (tail.magic != SAFE_MAGIC || tail.bytes != data || tail.sum != sum)
        return 0;
    *bytes = data;
    return 1;
}

/* Copies the temp's data to the open destination. The destination is opened before this call, which is what
 * truncates it; the temp still holds every byte if a reset comes now. */
__attribute__((noinline)) static int write_stream(int out, int in, u32 bytes)
{
    u8 chunk[128];
    u32 at = 0;
    while (at < bytes) {
        u32 want = bytes - at < sizeof chunk ? bytes - at : sizeof chunk;
        int got = apple_read(in, chunk, want);
        if (got <= 0 || (u32)got > want || write_all(out, chunk, (u32)got) != 0)
            return -1;
        at += (u32)got;
    }
    return 0;
}

/* Copies a complete temp over its canonical file, then empties it. A reset during the copy leaves the temp. */
static int commit_temp(const char *path, const char *tmp, u32 bytes)
{
    void *vol = apple_current_volume();
    int in = apple_open(vol, tmp, OPEN_READ);
    if (in < 0)
        return -1;
    if (bytes > 0 && apple_seek(in, 0, FROM_START) != 0) {
        apple_close(in);
        return -1;
    }
    int out = apple_open(vol, path, OPEN_WRITE);
    if (out < 0) {
        apple_close(in);
        return out;
    }
    int ok = write_stream(out, in, bytes) == 0;
    apple_close(in);
    apple_close(out);
    if (!ok)
        return -1;
    int empty = apple_open(vol, tmp, OPEN_WRITE);
    if (empty >= 0)
        apple_close(empty);
    return 0;
}

/* Finishes an interrupted write of path: 1 if a complete temp was copied, 0 if none or not valid, or < 0 on an
 * error. No write happens when there is no complete temp. */
__attribute__((noinline)) static int finish_temp(const char *path)
{
    char tmp[SAFE_PATH];
    safe_temp_path(tmp, path);
    int fd = apple_open(apple_current_volume(), tmp, OPEN_READ);
    if (fd < 0)
        return fd;
    u32 bytes;
    int ok = temp_ok(fd, &bytes);
    apple_close(fd);
    if (!ok)
        return 0;
    return commit_temp(path, tmp, bytes) == 0 ? 1 : -1;
}

/* Empties a temp whose data is already in place; the file stays as a marker that nothing is waiting. */
static void empty_temp(const char *tmp)
{
    int fd = apple_open(apple_current_volume(), tmp, OPEN_WRITE);
    if (fd >= 0)
        apple_close(fd);
}

/* A stop point for tests: the temp is complete and the canonical file has just been truncated for the copy. */
static volatile int canonical_mark;
__attribute__((noinline)) static void canonical_started(void)
{
    canonical_mark++;
}

/* Writes path through its temp, then writes path from the same bytes. The temp is not read back: Apple's read cache
 * can still hold the previous contents of a cluster the temp has just reused. A reset during the second write leaves
 * the complete temp for the next boot. Returns 0 or a negative error, as apple_open does. */
int safe_write(const char *path, const void *data, u32 bytes)
{
    char tmp[SAFE_PATH];
    safe_temp_path(tmp, path);
    int fd = apple_open(apple_current_volume(), tmp, OPEN_WRITE);
    if (fd < 0)
        return fd;
    struct safe_tail tail = {SAFE_MAGIC, bytes, crash_sum(data, bytes, CRASH_SUM_START)};
    int ok = write_all(fd, data, bytes) == 0 && write_all(fd, &tail, sizeof tail) == 0;
    apple_close(fd);
    if (!ok)
        return -1;
    int out = apple_open(apple_current_volume(), path, OPEN_WRITE);
    if (out < 0)
        return out;
    canonical_started();
    ok = write_all(out, data, bytes) == 0;
    apple_close(out);
    if (!ok)
        return -1;
    empty_temp(tmp);
    return 0;
}

/* Copies a file through to's temp and over to. A missing source leaves to as it is. Like safe_write, the copy to
 * to comes from the source, not from a read back of the temp. */
int safe_copy(const char *from, const char *to)
{
    void *vol = apple_current_volume();
    int in = apple_open(vol, from, OPEN_READ);
    if (in < 0)
        return in;
    int size = safe_file_size(in);
    if (size < 0) {
        apple_close(in);
        return -1;
    }
    if (size > 0 && apple_seek(in, 0, FROM_START) != 0) {
        apple_close(in);
        return -1;
    }
    char tmp[SAFE_PATH];
    safe_temp_path(tmp, to);
    int fd = apple_open(vol, tmp, OPEN_WRITE);
    if (fd < 0) {
        apple_close(in);
        return fd;
    }
    u8 chunk[128];
    u32 at = 0, sum = CRASH_SUM_START;
    int ok = 1;
    while (ok && at < (u32)size) {
        u32 want = (u32)size - at < sizeof chunk ? (u32)size - at : sizeof chunk;
        int got = apple_read(in, chunk, want);
        if (got <= 0 || (u32)got > want || write_all(fd, chunk, (u32)got) != 0) {
            ok = 0;
        } else {
            sum = crash_sum(chunk, (u32)got, sum);
            at += (u32)got;
        }
    }
    struct safe_tail tail = {SAFE_MAGIC, (u32)size, sum};
    if (ok)
        ok = write_all(fd, &tail, sizeof tail) == 0;
    apple_close(fd);
    if (!ok || at != (u32)size) {
        apple_close(in);
        return -1;
    }
    if (size > 0 && apple_seek(in, 0, FROM_START) != 0) {
        apple_close(in);
        return -1;
    }
    int out = apple_open(vol, to, OPEN_WRITE);
    if (out < 0) {
        apple_close(in);
        return out;
    }
    canonical_started();
    ok = write_stream(out, in, (u32)size) == 0;
    apple_close(in);
    apple_close(out);
    if (!ok)
        return -1;
    empty_temp(tmp);
    return 0;
}

/* Copies any complete temp for path over path; no-op when there is none. */
void safe_recover(const char *path)
{
    finish_temp(path);
}

/* Moves the earlier boots' logs one step along the chain before this boot rewrites heap.txt and load.txt. A try
 * at disk mode that boots the menus instead would otherwise replace the logs of the session before it. */
static void keep_earlier_boots(void)
{
    static const char *const stems[] = {"heap", "load"};
    char from[24], to[24];
    for (u32 s = 0; s < 2; s++)
        for (u32 n = 0; n <= KEPT_BOOTS; n++)
            safe_recover(kept_path(from, stems[s], n));
    if (external_power())
        return;
    for (u32 s = 0; s < 2; s++)
        for (u32 n = KEPT_BOOTS; n > 0; n--)
            safe_copy(kept_path(from, stems[s], n - 1), kept_path(to, stems[s], n));
}

/* The database parse driver starts: capture the driver pointer, safe-boot buttons, and fast EQ without touching
 * the disk, so the loader and log writes wait until Apple's import and read-ahead cache fill finish (ticket 0292). */
void core_boot(u32 driver)
{
    init();
    state.driver = driver;
    if (state.started)
        return;
    state.started = 1;
    state.driver_buttons = REG32(BUTTONS) & 0x1f;
    state.wheel_buttons = wheel_buttons_now();
    state.early_buttons = early_wheel;
    state.safe_boot = (state.early_buttons != WHEEL_NO_REPLY && combo(state.early_buttons))
        || combo(state.driver_buttons)
        || (state.wheel_buttons != WHEEL_NO_REPLY && combo(state.wheel_buttons));
    state.eq_fast_ok = core_eq_fast_init();
}

/* The database parse driver exits, after Apple's import and read-ahead cache fill (ticket 0292). Runs once a boot,
 * though the driver runs again after a sync. */
void core_load(void)
{
    init();
    if (state.booted)
        return;
    boot();
    if (!state.eq_fast_ok)
        api_log("eq: fast RAM at 0x40000434 does not hold the core's filter passes; the EQ runs them from SDRAM");
    crash_boot(api_log);
    load_extensions();
    menus_ready = 1;
    report_memory();
    sample("boot");
    keep_earlier_boots();
    write_report();
    write_load_log();
}

/* About's Version row (ticket 0115). build.py passes the release's version, or "dev". */
#ifndef RAINBOS_VERSION
#define RAINBOS_VERSION "dev"
#endif

/* Called from hook_about_version with Apple's version, "3.1.1", formatted in its buffer of 100 bytes; replaces it
 * with "RainbOS <version>", or "RainbOS safe" after a safe boot (ticket 0138), short enough that Apple's "Version"
 * label stays whole beside it. */
void core_about_version(char *text)
{
    static const char version[] = "RainbOS " RAINBOS_VERSION;
    static const char safe[] = "RainbOS safe";
    init();
    const char *row = state.safe_boot ? safe : version;
    u32 i = 0;
    do
        text[i] = row[i];
    while (row[i++]);
}

/* Apple's Artists count, 0xe0498, as an Artists list opens: no extension list shows from here on. */
void core_artists_recount(void)
{
    init();
    list_left();
}

void core_import(void)
{
    init();
    if (state.imported)
        return;
    state.imported = 1;
    state.import_ms = uptime_ms();
}

/* Every event the interface task receives. Samples every TICK_MS and writes then, or during playback with the disk
 * off at the first event after that finds the disk on or the music stopped. Only from the task whose stack the
 * parse driver ran on: without that reference there is no way to tell this task from another, so if the parse
 * driver never ran, nothing is written. */
void core_event(void)
{
    crash_poll();
    init();
    if (!state.booted)
        return;
    u32 sp = stack_here();
    if (sp > state.task_sp + SAME_TASK_BYTES || sp + SAME_TASK_BYTES < state.task_sp)
        return;
    u32 now = uptime_ms();
    if (now - state.last_tick_ms >= TICK_MS) {
        state.last_tick_ms = now;
        state.ticks++;
        if (state.ticks <= TICKS_EARLY || ++state.countdown == TICKS_LATER) {
            state.countdown = 0;
            sample("tick");
        }
        state.write_due = 1;
    }
    /* During playback with the disk off, the write waits for the first event that finds the disk on or the music
     * stopped. */
    if (!state.write_due || write_would_wake_disk_in_playback())
        return;
    state.write_due = 0;
    write_report();
    write_load_log();
}
