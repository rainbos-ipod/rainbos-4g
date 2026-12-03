/* Apple's RetailOS 3.1.1 functions the core calls, at their addresses in the code alias at 0, where osos runs.
 * Addresses only, never Apple's bytes. Each is described in the installer repository's
 * docs/research/osos-runtime-capabilities.md, where the file layer was read. */

apple_current_volume = 0xa2b60; /* () -> the data volume */
apple_open           = 0xa33d4; /* (vol, path, mode) -> fd >= 0 or a negative error; mode 1 reads, 2 writes */
apple_read           = 0xa34a8; /* (fd, buf, len) -> bytes read or a negative error */
apple_write          = 0xa38e4; /* (fd, buf, len) -> bytes written or a negative error */
apple_close          = 0xa2188; /* (fd) */
