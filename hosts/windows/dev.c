#include <windows.h>
#include <stdbool.h>
#include <stdint.h>

bool win_request(void) {
    static int state;
    HANDLE in = GetStdHandle(STD_INPUT_HANDLE);
    DWORD n;
    if (state < 0 || GetFileType(in) != FILE_TYPE_PIPE || !PeekNamedPipe(in, NULL, 0, NULL, &n, NULL)) return false;
    if (!state) {
        char expected[65], actual[64];
        if (n < 65) return false;
        if (GetEnvironmentVariableA("APP_AGENT_TOKEN", expected, 65) != 64 ||
            !ReadFile(in, actual, 64, &n, NULL) || n != 64 || memcmp(actual, expected, 64)) {
            state = -1;
            return false;
        }
        state = 1;
    } else if (!n) return false;
    char op;
    return ReadFile(in, &op, 1, &n, NULL) && n && op == '?';
}

void win_reply(const uint8_t *data, uint64_t n) {
    HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
    DWORD size;
    if (WriteFile(out, data, (DWORD)n, &size, NULL) && size == n)
        WriteFile(out, "\n", 1, &size, NULL);
}
