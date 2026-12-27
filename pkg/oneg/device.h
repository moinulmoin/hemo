#include <stdint.h>
#include <stdlib.h>
#include <stdatomic.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <pthread.h>
#endif

typedef struct {
    atomic_int refs;
    atomic_int result;
    int op;
    size_t n;
    char key[2049];
    uint8_t data[65537];
} DeviceJob;

extern int32_t note_write(const uint8_t *, uint64_t);
static int device_files(DeviceJob *);
static int device_platform(DeviceJob *);

static int device_key(const char *key) {
    size_t n = strlen(key);
    return n && n <= 96 && key[n - 1] != '.' &&
           strspn(key, "abcdefghijklmnopqrstuvwxyz0123456789_.-") == n;
}

typedef struct {
    char prefix[97];
    DeviceJob file;
#ifdef _WIN32
    HANDLE dir;
    WIN32_FIND_DATAW entry;
    int first;
#else
    DIR *dir;
#endif
} DeviceScan;

static int scan_open(DeviceScan *);
static int scan_key(DeviceScan *);

uint64_t device_scan(const uint8_t *prefix, uint64_t len) {
    if (!len || len > 96) return 0;
    DeviceScan *s = calloc(1, sizeof *s);
    if (!s) return 0;
    memcpy(s->prefix, prefix, len);
    s->file.op = 2;
    if (!scan_open(s)) { free(s); return 0; }
    return (uintptr_t)s;
}

int32_t device_next(uint64_t handle, uint8_t *key, uint64_t kcap, uint8_t *data, uint64_t cap) {
    DeviceScan *s = (DeviceScan *)(uintptr_t)handle;
    if (!s) return -1;
    int found;
    do {
        found = scan_key(s);
        if (found <= 0) return found;
    } while (strncmp(s->file.key, s->prefix, strlen(s->prefix)));
    int result = device_files(&s->file);
    if (result < 2) return -1;
    size_t len = strlen(s->file.key);
    if (len > kcap || s->file.n > cap) return -1;
    memcpy(key, s->file.key, len);
    memcpy(data, s->file.data, s->file.n);
    return (int32_t)(len * 100000 + s->file.n);
}

void device_end(uint64_t handle) {
    DeviceScan *s = (DeviceScan *)(uintptr_t)handle;
    if (!s) return;
#ifdef _WIN32
    if (s->dir != INVALID_HANDLE_VALUE) FindClose(s->dir);
#else
    closedir(s->dir);
#endif
    free(s);
}

void device_close(uint64_t handle) {
    DeviceJob *j = (DeviceJob *)(uintptr_t)handle;
    if (j && atomic_fetch_sub(&j->refs, 1) == 1) free(j);
}

static int run_device(DeviceJob *j) {
    if (j->op == 1) return note_write(j->data, j->n) ? 1 : -1;
    if (j->op >= 2 && j->op <= 8) {
        if (j->op != 5 && !device_key(j->key)) return -1;
        return device_files(j);
    }
    if (j->op == 9 || j->op == 10 || j->op == 13) {
        if (strncmp(j->key, "https://", 8) || !j->key[8]) return -7;
    }
    return device_platform(j);
}

#ifdef _WIN32
static DWORD WINAPI device_worker(void *arg)
#else
static void *device_worker(void *arg)
#endif
{
    DeviceJob *j = arg;
    int result = run_device(j);
    atomic_store(&j->result, result);
    device_close((uintptr_t)j);
    return 0;
}

uint64_t device_start(int32_t op, const uint8_t *key, uint64_t k, const uint8_t *data, uint64_t n) {
    if (k > 2048 || n > 65536) return 0;
    DeviceJob *j = calloc(1, sizeof *j);
    if (!j) return 0;
    atomic_store(&j->refs, 2);
    j->op = op;
    j->n = n;
    if (k) memcpy(j->key, key, k);
    if (n) memcpy(j->data, data, n);
#ifdef _WIN32
    HANDLE thread = CreateThread(NULL, 0, device_worker, j, 0, NULL);
    if (!thread) { free(j); return 0; }
    CloseHandle(thread);
#else
    pthread_t thread;
    if (pthread_create(&thread, NULL, device_worker, j)) { free(j); return 0; }
    pthread_detach(thread);
#endif
    return (uintptr_t)j;
}

int32_t device_poll(uint64_t handle, uint8_t *out, uint64_t cap) {
    DeviceJob *j = (DeviceJob *)(uintptr_t)handle;
    if (!j) return -1;
    int result = atomic_load(&j->result);
    if (result >= 2) {
        if (j->n > cap) return -1;
        memcpy(out, j->data, j->n);
    }
    return result;
}
