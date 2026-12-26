#include <stdint.h>

void linux_editor_show(uint64_t id, float x, float y, float w, float h) {}
void linux_editor_present(void) {}
int32_t linux_editor_dark(void) { return 0; }
uint64_t linux_editor_sync(uint64_t id, uint64_t generation, uint64_t revision, const uint8_t *data,
                           uint64_t length, uint64_t anchor, uint64_t caret, uint64_t focus) {
    return 0;
}
uint64_t linux_editor_take(uint64_t id, uint8_t *out, uint64_t cap) { return 0; }
