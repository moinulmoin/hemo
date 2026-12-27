#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

static void (*real_hb_shape)(void *, void *, const void *, unsigned int);
static volatile uint64_t *counter;

__attribute__((constructor)) static void init_count(void) {
    const char *path = getenv("HB_COUNT_FILE");
    if (path) {
        int fd = open(path, O_RDWR | O_CREAT, 0600);
        if (fd >= 0) {
            if (ftruncate(fd, sizeof(uint64_t)) == 0) {
                void *p = mmap(NULL, sizeof(uint64_t), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
                if (p != MAP_FAILED) counter = p;
            }
            close(fd);
        }
    }
    real_hb_shape = dlsym(RTLD_NEXT, "hb_shape");
}

void hb_shape(void *font, void *buffer, const void *features, unsigned int num_features) {
    if (counter) __atomic_fetch_add(counter, 1, __ATOMIC_RELAXED);
    if (real_hb_shape) {
        ((void (*)(void *, void *, const void *, unsigned int))real_hb_shape)(font, buffer, features, num_features);
    }
}
