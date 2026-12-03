/* RainbOS 4G core, milestone M1: the safe-boot check, one file read through Apple's file layer, and a heap report
 * written to the data volume. Ticket 0033 in the installer repository. */

typedef unsigned int u32;
typedef unsigned char u8;

#define REG32(a) (*(volatile u32 *)(a))

/* Apple's file layer, bound in apple.ld. Paths are volume-relative, with backslashes and no leading separator. */
extern void *apple_current_volume(void);
extern int apple_open(void *vol, const char *path, int mode);
extern int apple_read(int fd, void *buf, u32 len);
extern int apple_write(int fd, const void *buf, u32 len);
extern int apple_close(int fd);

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
 * Menu 0x10. The wheel's interrupt sets them before the parse driver runs. */
#define BUTTONS 0x10419c6c
#define BUTTON_PLAY 0x08
#define BUTTON_MENU 0x10
/* Menu and Play: Menu+Select resets and Select+Play enters disk mode, so this collides with neither. */
#define SAFE_BOOT_COMBO (BUTTON_MENU | BUTTON_PLAY)

#define USEC_TIMER 0x60005010
/* A word in fast RAM that the run-time findings tie to the heap's start; the boot loader leaves it. */
#define IRAM_601C 0x4000601c
/* GPIO C2 is low on FireWire power, GPIO D3 high on USB power, as Rockbox reads them on the 4G. */
#define GPIOC_INPUT 0x6000d038
#define GPIOD_INPUT 0x6000d03c

static const char HELLO_PATH[] = "RainbOS\\hello.txt";
static const char REPORT_PATH[] = "RainbOS\\heap.txt";

#define LINE 200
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
extern u8 __bss_start[], __bss_end[];

static struct {
    u32 booted;
    u32 imported;
    u32 ticks;
    u32 countdown;
    u32 last_tick_ms;
    u32 task_sp;
    u32 len;
    u32 header_len;
    u32 dirty;
    u32 write_errors;
    int last_error;
    u32 last_us;
    u32 wraps;
} state;
static char report[REPORT_BYTES];
static char line[LINE];
static u32 line_len;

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

/* Ends the line and adds it to the report, padded to a fixed width so that a line can be replaced in place. Once
 * the report is full, each new sample replaces the last one. */
static void end_line(int pad)
{
    if (line_len > LINE - 1)
        line_len = LINE - 1;
    if (pad)
        while (line_len < LINE - 1)
            line[line_len++] = ' ';
    line[line_len++] = '\n';
    if (state.len + line_len > REPORT_BYTES)
        state.len = state.len - LINE >= state.header_len ? state.len - LINE : state.header_len;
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
    put_kv("write_errors=", state.write_errors);
    put("last_error=");
    if (state.last_error < 0)
        put_char('-');
    put_dec(state.last_error < 0 ? -(u32)state.last_error : (u32)state.last_error);
    put_char(' ');
    u32 n_regions = REG32(HEAP_REGIONS);
    put_kv("regions=", n_regions);
    for (u32 i = 0; i < n_regions && i < 3; i++) {
        put_hex(REG32(REGION_TABLE + 8 * i));
        put_char('+');
        put_hex(REG32(REGION_TABLE + 8 * i + 4));
        put_char(' ');
    }
    end_line(1);
}

static void write_report(void)
{
    if (!state.dirty || external_power())
        return;
    int fd = apple_open(apple_current_volume(), REPORT_PATH, OPEN_WRITE);
    if (fd < 0) {
        state.write_errors++;
        state.last_error = fd;
        return;
    }
    int n = apple_write(fd, report, state.len);
    if (n == (int)state.len) {
        state.dirty = 0;
    } else {
        state.write_errors++;
        state.last_error = n;
    }
    apple_close(fd);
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
        end_line(0);
        return;
    }
    int n = apple_read(fd, buf, sizeof buf);
    apple_close(fd);
    if (n < 0) {
        put("read error ");
        put_dec(-n);
        end_line(0);
        return;
    }
    put_dec(n);
    put(" bytes \"");
    for (int i = 0; i < n && i < 48; i++)
        put_char(buf[i] >= 0x20 && buf[i] < 0x7f ? buf[i] : '.');
    put_char('"');
    end_line(0);
}

static u32 stack_here(void)
{
    u32 sp;
    __asm__ volatile("mov %0, sp" : "=r"(sp));
    return sp;
}

static void boot(void)
{
    u32 buttons = REG32(BUTTONS) & 0x1f;
    state.booted = 1;
    state.task_sp = stack_here();
    put("RainbOS 4G core M1 heap report, format 1");
    end_line(0);
    put((buttons & SAFE_BOOT_COMBO) == SAFE_BOOT_COMBO ? "safe boot: held" : "safe boot: not held");
    put(" (buttons ");
    put_hex(buttons);
    put(", Menu+Play, read at parse)");
    end_line(0);
    put("iram 0x4000601c: ");
    put_hex(REG32(IRAM_601C));
    end_line(0);
    put("power: ");
    put(external_power() ? "external" : "battery");
    put(" (gpio c ");
    put_hex(REG32(GPIOC_INPUT));
    put(", d ");
    put_hex(REG32(GPIOD_INPUT));
    put(")");
    end_line(0);
    read_hello();
    state.header_len = state.len;
}

/* The database parse driver starts: the volume is mounted. Runs once a boot, though the driver runs again after
 * a sync. */
void core_boot(void)
{
    init();
    if (state.booted)
        return;
    boot();
    sample("boot");
    write_report();
}

void core_import(void)
{
    init();
    if (state.imported)
        return;
    state.imported = 1;
    sample("import");
}

/* Every event the interface task receives. Samples and writes every TICK_MS, only from the task whose stack the
 * parse driver ran on: without that reference there is no way to tell this task from another, so if the parse
 * driver never ran, nothing is written. */
void core_event(void)
{
    init();
    if (!state.booted)
        return;
    u32 sp = stack_here();
    if (sp > state.task_sp + SAME_TASK_BYTES || sp + SAME_TASK_BYTES < state.task_sp)
        return;
    u32 now = uptime_ms();
    if (now - state.last_tick_ms < TICK_MS)
        return;
    state.last_tick_ms = now;
    state.ticks++;
    if (state.ticks <= TICKS_EARLY || ++state.countdown == TICKS_LATER) {
        state.countdown = 0;
        sample("tick");
    }
    write_report();
}
