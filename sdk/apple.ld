/* The RainbOS 4G symbol file: Apple's RetailOS 3.1.1 functions and the named hook sites, by address in the code
 * alias at 0, where osos runs. Names and addresses only, never Apple's bytes. It is a linker script, so the core and
 * extensions bind to it directly. Each function is described in the installer repository's research notes: the
 * file layer in docs/research/osos-runtime-capabilities.md, the script engine in menu-item-extension-code.md. */

/* Files. Paths are volume-relative, with backslashes and no leading separator. */
apple_current_volume = 0xa2b60; /* () -> the data volume */
apple_open           = 0xa33d4; /* (vol, path, mode) -> fd >= 0 or a negative error; mode 1 reads, 2 writes */
apple_read           = 0xa34a8; /* (fd, buf, len) -> bytes read or a negative error */
apple_write          = 0xa38e4; /* (fd, buf, len) -> bytes written or a negative error */
apple_close          = 0xa2188; /* (fd) */
apple_opendir        = 0xa3790; /* (vol, path, 0, 0, 0) -> handle >= 0 or a negative error */
apple_readdir        = 0xa2970; /* (handle, buf, chars) -> >= 0 and the next name in buf as UTF-8, < 0 at the end */
apple_closedir       = 0xa2a90; /* (handle) */

/* Memory. */
apple_alloc          = 0xd97b8; /* (bytes, 2) -> block or 0; the 2 is what Apple's own malloc passes */
apple_free           = 0xd9a50; /* (block) */

/* The script engine. */
apple_new_function   = 0x12e894; /* (0, C entry, nargs, flags, scope, tagged ID) -> a function object or 0 */
apple_store_ref      = 0xe7658;  /* (slot, value): stores a VM value, releasing the old one and retaining the new */

/* Named hook sites, each the address of one instruction that a hook replaces. */
site_about_version   = 0x766c4; /* the About screen's version text has just been formatted at sp + 4 */
