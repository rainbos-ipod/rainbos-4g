/* Extension lists, list.c. The core's own script functions take the global IDs after the extensions' 64. */

#ifndef LIST_H
#define LIST_H

#define LIST_FIRST_ID 0x1040
#define LIST_FUNCTIONS 4
#define LIST_ENTER_ID (LIST_FIRST_ID + 0)
#define LIST_CHOOSE_ID (LIST_FIRST_ID + 1)
#define LIST_BACK_ID (LIST_FIRST_ID + 2)
#define LIST_RELEASE_ID (LIST_FIRST_ID + 3)
/* Lists open at once, each opened from the one before it. */
#define LIST_DEPTH 8

extern const rainbos_function list_functions[LIST_FUNCTIONS];

/* Points the browse object's row text word at the core, once, if it still holds Apple's. */
void list_install(void);
int list_open(const struct rainbos_list *list);
void list_redraw(unsigned row);
void list_close(void);
/* Options, API 1.8: an option, and the string ID of Options' title, which the core registers at boot. */
int list_add_option(unsigned order, const struct rainbos_option *option);
void list_options_title(unsigned title);
/* An Artists list is opening, so no extension list shows. */
void list_left(void);

#endif
