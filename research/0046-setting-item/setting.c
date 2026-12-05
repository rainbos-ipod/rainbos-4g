/* Ticket 0046's stub: one On/Off item in Settings, after Sound Check, that shows its value, changes it on Select
 * and keeps it in its own file, RainbOS\setting.set. Not part of the build. */

#include "rainbos.h"

typedef unsigned int u32;

extern void *apple_current_volume(void);
extern int apple_open(void *vol, const char *path, int mode);
extern int apple_read(int fd, void *buf, u32 len);
extern int apple_write(int fd, const void *buf, u32 len);
extern int apple_close(int fd);

#define OPEN_READ 1
#define OPEN_WRITE 2
/* GPIO C2 is low on FireWire power and D3 high on USB power; the core writes nothing then, and nor does this. */
#define GPIOC_INPUT (*(volatile u32 *)0x6000d038)
#define GPIOD_INPUT (*(volatile u32 *)0x6000d03c)

/* The file: a magic word, then the value and its complement, so a torn or foreign file reads as the default. */
#define MAGIC 0x31534252u /* "RBS1" */
static const char PATH[] = "RainbOS\\setting.set";
static const char LABEL[] = "Stub Setting";

static const struct rainbos_api *rb;
static u32 on;
static u32 unsaved;

static unsigned value(void)
{
    return on ? RAINBOS_STR_ON : RAINBOS_STR_OFF;
}

static void load(void)
{
    u32 file[3];
    int fd = apple_open(apple_current_volume(), PATH, OPEN_READ);
    if (fd < 0)
        return;
    if (apple_read(fd, file, sizeof file) == (int)sizeof file && file[0] == MAGIC && file[1] == ~file[2])
        on = file[1] & 1;
    apple_close(fd);
}

static void save(void)
{
    u32 file[3] = {MAGIC, on, ~on};
    unsaved = 1;
    if (!(GPIOC_INPUT & 0x04) || (GPIOD_INPUT & 0x08))
        return;
    int fd = apple_open(apple_current_volume(), PATH, OPEN_WRITE);
    if (fd < 0)
        return;
    if (apple_write(fd, file, sizeof file) == (int)sizeof file)
        unsaved = 0;
    apple_close(fd);
}

static int choose(rainbos_u32 receiver, rainbos_u32 nargs, rainbos_u32 *argv, rainbos_u32 *result)
{
    (void)receiver, (void)nargs, (void)argv, (void)result;
    on = !on;
    save();
    rb->log(on ? (unsaved ? "setting: On, not saved" : "setting: On, saved")
               : (unsaved ? "setting: Off, not saved" : "setting: Off, saved"));
    return 1;
}

void rainbos_init(const struct rainbos_api *api)
{
    unsigned fn, label, id;
    rb = api;
    load();
    fn = api->register_function(choose);
    label = api->register_string(LABEL);
    id = api->register_value(value);
    if (fn && label && id && !api->add_setting(RAINBOS_SETTING_SOUND_CHECK, RAINBOS_TAG_ID(fn), label, id))
        api->log(on ? "setting: Stub Setting after Sound Check, On" : "setting: Stub Setting after Sound Check, Off");
}
