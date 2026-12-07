/* An extension that keeps a file open, for the core's unmount notice of ticket 0125. Never released.
 *
 * It opens RainbOS\hold.txt as it loads and keeps it open. With the file's first word "close" it gives the core's
 * on_unmount a function that closes it, and logs both; with any other word it keeps the file open through a USB
 * connection, which holds disk mode's unmount until the cable comes out. hold-a and hold-b are the same code under
 * two names, so that two extensions each hold the file. */

#include "rainbos.h"

typedef unsigned int u32;

extern void *apple_current_volume(void);
extern int apple_open(void *vol, const char *path, int mode);
extern int apple_read(int fd, void *buf, u32 len);
extern int apple_close(int fd);

#define OPEN_READ 1

static const struct rainbos_api *rb;
static int fd = -1;

static void on_unmount(void)
{
    if (fd < 0)
        return;
    apple_close(fd);
    fd = -1;
    rb->log("hold: closed RainbOS\\hold.txt for the unmount");
}

void rainbos_init(const struct rainbos_api *api)
{
    char word[5] = {0};
    rb = api;
    fd = apple_open(apple_current_volume(), "RainbOS\\hold.txt", OPEN_READ);
    if (fd < 0) {
        api->log("hold: no RainbOS\\hold.txt");
        return;
    }
    if (apple_read(fd, word, 5) == 5 && word[0] == 'c' && word[1] == 'l' && word[2] == 'o' && word[3] == 's' &&
        word[4] == 'e') {
        api->on_unmount(on_unmount);
        api->log("hold: holds RainbOS\\hold.txt open and closes it for the unmount");
    } else {
        api->log("hold: holds RainbOS\\hold.txt open");
    }
}
