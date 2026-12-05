/* Ticket 0068 research stub: holding Menu returns to the main menu. Not the shipped extension; ticket 0081 builds
 * that. Holding Menu for about a second sends the key event kHld for key 0x6e, which runs script 2120. Stock 2120
 * toggles the backlight. This rewrites its body to call 1868(1855): 1855 unwinds the screen history to the main
 * menu's node (command 1882), or builds the main menu when none is on the stack, and 1868 runs it with screen
 * animations off. */

#include "rainbos.h"

/* The four words that hold script 2120's code: its code-length half-word, then 14 of its 16 code bytes. */
#define SCRIPT_2120_WORDS 0x1bb168

static const rainbos_u32 stock_words[4] = {
    0x093b0010, /* code length 0x10; 3b 09 ...   push G[0x9ac] */
    0xcd0035ac, /* ... ac; 35 00 cd              member 0xcd, the hardware-key backlight action */
    0x00005439, /* 39; 54 00 00                  receiver; argument 0, the key event */
    0x0201003a, /* 3a 00 01; 02                  call with 1 argument; pop (43 05 return follows) */
};

static const rainbos_u32 home_words[4] = {
    0x073b0010, /* code length 0x10; 3b 07 ...   push G[0x74c], script 1868 */
    0x073b394c, /* ... 4c; 39; 3b 07 ...         receiver; push G[0x73f], script 1855 */
    0x01003a3f, /* ... 3f; 3a 00 01              call 1868 with 1855 */
    0x02054302, /* 02; 43; 05; 02                pop; return true; the last byte is never reached */
};

void rainbos_init(const struct rainbos_api *api)
{
    for (unsigned i = 0; i < 4; i++)
        if (api->patch_word(SCRIPT_2120_WORDS + 4 * i, stock_words[i], stock_words[i])) {
            api->log("hold-menu: script 2120 is not stock; Hold Menu left alone");
            return;
        }
    for (unsigned i = 0; i < 4; i++)
        api->patch_word(SCRIPT_2120_WORDS + 4 * i, stock_words[i], home_words[i]);
    api->log("hold-menu: Hold Menu goes to the main menu");
}
