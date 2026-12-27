#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    void *handle;
    int32_t (*run)(uint64_t *, uint64_t);
    int32_t (*probe)(uint64_t);
} Module;

static Module next;

static int load(Module *module, const char *path) {
    module->handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (module->handle) {
        module->run = dlsym(module->handle, "oneg_run");
        module->probe = dlsym(module->handle, "oneg_probe");
        if (module->run && module->probe) return 1;
    }
    fprintf(stderr, "reload: %s\n", dlerror());
    if (module->handle) dlclose(module->handle);
    return 0;
}

int32_t reload_check(const uint8_t *bytes, uint64_t n, uint64_t state) {
    char path[4096];
    if (!n || n >= sizeof path || bytes[0] != '/' || memchr(bytes, 0, n)) return -1;
    memcpy(path, bytes, n);
    path[n] = 0;
    if (!load(&next, path)) return -1;
    if (next.probe(state)) return 1;
    dlclose(next.handle);
    return 0;
}

int32_t reload_main(void) {
    Module current;
    uint64_t carry[4] = {0};
    const char *initial = getenv("APP_HOT_LIBRARY");
    if (!initial || !load(&current, initial)) return 1;
    while (current.run(carry, 4)) {
        current = next;
    }
    return 0;
}
