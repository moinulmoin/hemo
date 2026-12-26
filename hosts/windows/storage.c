#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <stdbool.h>
#include "identity.h"

bool app_files_dir(wchar_t *path, size_t cap) {
    DWORD n = GetEnvironmentVariableW(L"APP_FILES_DIR", path, (DWORD)cap);
    if (n) return n < cap;
    n = GetEnvironmentVariableW(L"LOCALAPPDATA", path, (DWORD)cap);
    if (!n || n >= cap || wcscat_s(path, cap, L"\\" APP_ID)) return false;
    return CreateDirectoryW(path, NULL) || GetLastError() == ERROR_ALREADY_EXISTS;
}

static bool document(wchar_t *path) {
    return app_files_dir(path, MAX_PATH) && !wcscat_s(path, MAX_PATH, L"\\note.txt");
}

uint64_t app_session(void) {
    static LONG64 next;
    return (uint64_t)InterlockedIncrement64(&next);
}

uint64_t note_read(uint8_t *out, uint64_t cap) {
    wchar_t path[MAX_PATH];
    if (!document(path)) return cap + 1;
    HANDLE file = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (file == INVALID_HANDLE_VALUE) return GetLastError() == ERROR_FILE_NOT_FOUND ? 0 : cap + 1;
    LARGE_INTEGER size;
    DWORD n = 0;
    BOOL ok = GetFileSizeEx(file, &size) && size.QuadPart <= (LONGLONG)cap &&
              ReadFile(file, out, (DWORD)cap, &n, NULL) && n == size.QuadPart;
    CloseHandle(file);
    return ok ? n : cap + 1;
}

int32_t note_write(const uint8_t *data, uint64_t n) {
    if (n > 65536) return 0;
    wchar_t path[MAX_PATH], tmp[MAX_PATH];
    if (!document(path) || swprintf(tmp, MAX_PATH, L"%ls-%lu-%llu.tmp", path, GetCurrentProcessId(), app_session()) < 0)
        return 0;
    HANDLE file = CreateFileW(tmp, GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file == INVALID_HANDLE_VALUE) return 0;
    DWORD written;
    BOOL ok = WriteFile(file, data, (DWORD)n, &written, NULL) && written == n && FlushFileBuffers(file);
    if (!CloseHandle(file) || !ok || !MoveFileExW(tmp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(tmp);
        return 0;
    }
    return 1;
}
