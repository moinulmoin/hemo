#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <stdatomic.h>
#include <dirent.h>
#include <string.h>
#include <sys/stat.h>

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

static int read_file(const char *name, uint8_t *out, size_t cap) {
    int d = directory();
    if (d < 0) return -1;
    int fd = openat(d, name, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    int error = errno;
    close(d);
    if (fd < 0) return error == ENOENT ? -3 : -1;
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode)) { close(fd); return -1; }
    FILE *f = fdopen(fd, "rb");
    if (!f) { close(fd); return -1; }
    int n = (int)fread(out, 1, cap, f);
    if (fgetc(f) != EOF) n = -4;
    if (ferror(f)) n = -1;
    fclose(f);
    return n;
}

uint64_t note_read(uint8_t *out, uint64_t cap) {
    int n = read_file("note.txt", out, cap);
    if (n == -3) return 0;
    return n < 0 ? cap + 1 : (uint64_t)n;
}

static int write_file(const char *name, const uint8_t *data, uint64_t n) {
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
    if (close(fd) || !ok || renameat(d, tmp, d, name)) {
        unlinkat(d, tmp, 0);
        ok = 0;
    } else ok = !fsync(d);
    close(d);
    return ok;
}

int32_t note_write(const uint8_t *data, uint64_t n) {
    return write_file("note.txt", data, n);
}

#include "device.h"

static int scan_open(DeviceScan *s) {
    int d = directory();
    if (d < 0) return 0;
    s->dir = fdopendir(d);
    if (!s->dir) close(d);
    return s->dir != NULL;
}

static int scan_key(DeviceScan *s) {
    for (;;) {
        errno = 0;
        struct dirent *entry = readdir(s->dir);
        if (!entry) return errno ? -1 : 0;
        if (strncmp(entry->d_name, "file-", 5) || !device_key(entry->d_name + 5)) continue;
        strcpy(s->file.key, entry->d_name + 5);
        return 1;
    }
}

static int device_files(DeviceJob *j) {
    char name[112];
    snprintf(name, sizeof name, "%s%.96s", j->op < 6 ? "file-" : "setting-", j->key);
    if (j->op == 2 || j->op == 6) {
        int n = read_file(name, j->data, 65536);
        if (n < 0) return n;
        j->n = n;
        return 2 + n;
    }
    if (j->op == 3 || j->op == 7) return write_file(name, j->data, j->n) ? 1 : -1;
    int d = directory();
    if (d < 0) return -1;
    if (j->op != 5) {
        int result = unlinkat(d, name, 0) ? (errno == ENOENT ? -3 : -1) : (fsync(d) ? -1 : 1);
        close(d);
        return result;
    }
    DIR *dir = fdopendir(d);
    if (!dir) { close(d); return -1; }
    j->n = 0;
    int result;
    for (;;) {
        errno = 0;
        struct dirent *entry = readdir(dir);
        if (!entry) { result = errno ? -1 : 100002 + (int)j->n; break; }
        if (strncmp(entry->d_name, "file-", 5) || !device_key(entry->d_name + 5)) continue;
        struct stat st;
        if (fstatat(d, entry->d_name, &st, AT_SYMLINK_NOFOLLOW) || !S_ISREG(st.st_mode)) continue;
        size_t len = strlen(entry->d_name + 5);
        if (j->n + len + 1 > 65536) { result = -4; break; }
        memcpy(j->data + j->n, entry->d_name + 5, len);
        j->n += len;
        j->data[j->n++] = '\n';
    }
    closedir(dir);
    return result;
}

#if defined(__ANDROID__)
#include "android_device.h"
#elif defined(__APPLE__)
extern int apple_device(int, const char *, uint8_t *, size_t *);
static int device_platform(DeviceJob *j) { return apple_device(j->op, j->key, j->data, &j->n); }
#else
#include "linux_device.h"
#endif
