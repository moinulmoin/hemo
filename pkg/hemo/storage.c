#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <stdatomic.h>

uint64_t app_session(void) {
    static _Atomic uint64_t next = 1;
    return atomic_fetch_add(&next, 1);
}

static int directory(void) {
    const char *path = getenv("APP_FILES_DIR");
#ifndef __ANDROID__
    if (!path) path = ".";
#endif
    return path ? open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC) : -1;
}

uint64_t note_read(uint8_t *out, uint64_t cap) {
    int d = directory();
    if (d < 0) return cap + 1;
    int fd = openat(d, "note.txt", O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    int error = errno;
    close(d);
    if (fd < 0) return error == ENOENT ? 0 : cap + 1;
    FILE *f = fdopen(fd, "rb");
    if (!f) { close(fd); return cap + 1; }
    size_t n = fread(out, 1, cap, f);
    if (fgetc(f) != EOF || ferror(f)) n = cap + 1;
    fclose(f);
    return n;
}

int32_t note_write(const uint8_t *data, uint64_t n) {
    if (n > 65536) return 0;
    int d = directory();
    if (d < 0) return 0;
    char tmp[64];
    snprintf(tmp, sizeof tmp, ".note-%ld-%llu", (long)getpid(), (unsigned long long)app_session());
    int fd = openat(d, tmp, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    if (fd < 0) { close(d); return 0; }
    size_t pos = 0;
    while (pos < n) {
        ssize_t wrote = write(fd, data + pos, n - pos);
        if (wrote < 0 && errno == EINTR) continue;
        if (wrote <= 0) break;
        pos += wrote;
    }
    int ok = pos == n && !fsync(fd);
    if (close(fd) || !ok || renameat(d, tmp, d, "note.txt")) {
        unlinkat(d, tmp, 0);
        ok = 0;
    } else ok = !fsync(d);
    close(d);
    return ok;
}

#include "device.h"
