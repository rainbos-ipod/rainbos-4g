/* Ticket 0035 research extension: Music > Composers runs an extension function. Not part of the core. It registers
 * one function, points the Composers item's action word at its ID, and counts calls in a debug block that
 * break_log's peek step reads. */

#include "rainbos.h"

/* Free RAM above the core, below Apple's statics: magic, calls, the value to return, nargs, argv[0], receiver. */
#define dbg ((volatile rainbos_u32 *)0x10381000)
#define COMPOSERS_ACTION 0x1b1b9c
#define TAG_ID(id) (((rainbos_u32)(id) << 2) | 2)

static int choose(rainbos_u32 receiver, rainbos_u32 nargs, rainbos_u32 *argv, rainbos_u32 *result)
{
    (void)result;
    dbg[1]++;
    dbg[3] = nargs;
    dbg[4] = nargs ? argv[0] : 0;
    dbg[5] = receiver;
    return (int)dbg[2];
}

void rainbos_init(const struct rainbos_api *api)
{
    unsigned id = api->register_function(choose);
    dbg[0] = 0x35353535;
    dbg[1] = 0;
    dbg[2] = 1;
    if (!id || api->patch_word(COMPOSERS_ACTION, TAG_ID(0x824), TAG_ID(id)))
        return;
    api->log("menu: Composers runs an extension function");
}
