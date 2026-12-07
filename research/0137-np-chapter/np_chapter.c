/* Research stub for ticket 0137: Now Playing's album line shows the playing chapter's name. Not for release: it
 * reads the audio object at its fixed address in rainbow-emu, and only a database list's names (0xa8114 answers an
 * AAC chapter's name with 0 units). */

#include "rainbos.h"

typedef rainbos_u32 u32;
typedef unsigned short u16;

extern void apple_view_invalidate(u32 view);
#define apple_current_chapter ((int (*)(u32, u32 *, u32 *))0xa81a8)
#define apple_chapter_info ((int (*)(u32, u32, u32 *))0xa8114)

#define AUDIO 0x11f377d4u
#define TYPE_STR 0x53747220
#define STR_ALBUM 0x3322
#define STR_ELAPSED 0x3323
#define PROVIDER_ALBUM 0x628
#define VIEW_STRING 0x1c

static const struct rainbos_api *rb;
static u32 album_view, shown = ~0u, lookups, redraws;
static u32 info[1 + 0x200 / 4];

static void put_chapter(u32 provider)
{
    u16 *units = (u16 *)&info[1], *album = (u16 *)(provider + PROVIDER_ALBUM);
    for (u32 i = 0; i <= units[0] && i < 255; i++)
        album[i] = units[i];
}

void on_np_string(u32 *r)
{
    u32 index, start;
    if (r[1] != TYPE_STR)
        return;
    if (r[2] == STR_ALBUM)
        lookups++;
    if (r[2] != STR_ELAPSED && r[2] != STR_ALBUM)
        return;
    if (apple_current_chapter(AUDIO, &index, &start) || apple_chapter_info(AUDIO, index, info)
        || !((u16 *)&info[1])[0])
        return;
    if (r[2] == STR_ALBUM) {
        put_chapter(r[0]);
        shown = index;
    } else if (index != shown && album_view) {
        put_chapter(r[0]);
        shown = index;
        redraws++;
        apple_view_invalidate(album_view);
    }
}

void on_view_draw(u32 *r)
{
    if (*(volatile u16 *)(r[0] + VIEW_STRING) == STR_ALBUM)
        album_view = r[0];
}

void rainbos_init(const struct rainbos_api *api)
{
    rb = api;
}
