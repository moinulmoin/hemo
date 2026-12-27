#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <poll.h>
#include <unistd.h>
#endif

int32_t agent_attached(void) {
    return getenv("APP_AGENT_TOKEN") != NULL;
}

uint64_t agent_draft(uint8_t *out, uint64_t cap) {
    const char *path = getenv("APP_DRAFT_FILE");
    if (!path || path[0] != '/') return 0;
    FILE *file = fopen(path, "rb");
    if (!file) return 0;
    size_t n = fread(out, 1, cap, file);
    int valid = fgetc(file) == EOF && !ferror(file);
    fclose(file);
    return valid ? n : 0;
}

uint64_t agent_read(uint8_t *out, uint64_t cap, int32_t block) {
    static int authenticated;
    if (!authenticated) {
        setvbuf(stdin, NULL, _IONBF, 0);
        const char *token = getenv("APP_AGENT_TOKEN");
        char buf[128];
        if (!token) {
            fputs("Headless dev builds require an agent. Run ui see --on headless through the CLI.\n", stderr);
            return cap + 1;
        }
        if (strlen(token) != 64 || !fgets(buf, sizeof buf, stdin)
                || strlen(buf) != 65 || memcmp(buf, token, 64)) return cap + 1;
        authenticated = 1;
    }
#ifdef _WIN32
    DWORD available;
    if (!block && PeekNamedPipe(GetStdHandle(STD_INPUT_HANDLE), NULL, 0, NULL, &available, NULL) && !available) return 0;
#else
    struct pollfd fd = {STDIN_FILENO, POLLIN, 0};
    if (!block && poll(&fd, 1, 0) == 0) return 0;
#endif
    if (!fgets((char *)out, cap, stdin)) return cap + 1;
    size_t n = strlen((char *)out);
    return n && out[n-1] == '\n' ? n : cap + 1;
}

void agent_write(const uint8_t *data, uint64_t n) {
    fwrite(data, 1, n, stdout);
    putchar('\n');
    fflush(stdout);
}
