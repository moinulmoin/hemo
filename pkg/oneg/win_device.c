#include "device.h"
#include <stdbool.h>
#include <stdio.h>
#include <shellapi.h>
#include <winhttp.h>

extern bool app_files_dir(wchar_t *, size_t);
extern uint64_t app_session(void);

static int win_error(void) {
    DWORD e = GetLastError();
    if (e == ERROR_FILE_NOT_FOUND) return -3;
    if (e == ERROR_ACCESS_DENIED) return -6;
    return -1;
}

static int scan_open(DeviceScan *s) {
    wchar_t root[1024], pattern[1200];
    if (!app_files_dir(root, 1024) || swprintf(pattern, 1200, L"%ls\\file-*", root) <= 0) return 0;
    s->first = 1;
    s->dir = FindFirstFileW(pattern, &s->entry);
    return s->dir != INVALID_HANDLE_VALUE || GetLastError() == ERROR_FILE_NOT_FOUND;
}

static int scan_key(DeviceScan *s) {
    if (s->dir == INVALID_HANDLE_VALUE) return 0;
    for (;;) {
        if (!s->first && !FindNextFileW(s->dir, &s->entry))
            return GetLastError() == ERROR_NO_MORE_FILES ? 0 : -1;
        s->first = 0;
        if (wcsncmp(s->entry.cFileName, L"file-", 5) ||
            !WideCharToMultiByte(CP_UTF8, 0, s->entry.cFileName + 5, -1, s->file.key, 97, NULL, NULL) ||
            !device_key(s->file.key)) continue;
        return 1;
    }
}

static int list_files(DeviceJob *j, const wchar_t *pattern) {
    WIN32_FIND_DATAW entry;
    HANDLE scan = FindFirstFileW(pattern, &entry);
    j->n = 0;
    if (scan == INVALID_HANDLE_VALUE) return GetLastError() == ERROR_FILE_NOT_FOUND ? 100002 : -1;
    int result = 0;
    do {
        if (entry.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) continue;
        char key[97];
        if (wcsncmp(entry.cFileName, L"file-", 5) ||
            !WideCharToMultiByte(CP_UTF8, 0, entry.cFileName + 5, -1, key, sizeof key, NULL, NULL) ||
            !device_key(key)) continue;
        size_t len = strlen(key);
        if (j->n + len + 1 > 65536) { result = -4; break; }
        memcpy(j->data + j->n, key, len);
        j->n += len;
        j->data[j->n++] = '\n';
    } while (FindNextFileW(scan, &entry));
    if (!result) result = GetLastError() == ERROR_NO_MORE_FILES ? 100002 + (int)j->n : -1;
    FindClose(scan);
    return result;
}

static int device_files(DeviceJob *j) {
    wchar_t root[1024], path[1200], key[100];
    if (!app_files_dir(root, 1024)) return -1;
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, j->key, -1, key, 100)) return -1;
    if (swprintf(path, 1200, L"%ls\\%ls-%ls", root, j->op < 6 ? L"file" : L"setting",
                 j->op == 5 ? L"*" : key) <= 0) return -1;
    if (j->op == 5) return list_files(j, path);
    if (j->op == 4 || j->op == 8) return DeleteFileW(path) ? 1 : win_error();
    DWORD n = 0;
    if (j->op == 2 || j->op == 6) {
        HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING,
                               FILE_FLAG_OPEN_REPARSE_POINT, NULL);
        if (f == INVALID_HANDLE_VALUE) return win_error();
        BY_HANDLE_FILE_INFORMATION info;
        BOOL ok = GetFileInformationByHandle(f, &info) &&
                  !(info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) &&
                  ReadFile(f, j->data, 65537, &n, NULL);
        CloseHandle(f);
        j->n = n;
        if (!ok) return -1;
        return n > 65536 ? -4 : 2 + (int)n;
    }
    wchar_t tmp[1200];
    if (swprintf(tmp, 1200, L"%ls\\.tmp-%lu-%llu", root, GetCurrentProcessId(),
                 (unsigned long long)app_session()) <= 0) return -1;
    HANDLE f = CreateFileW(tmp, GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE) return win_error();
    BOOL ok = WriteFile(f, j->data, (DWORD)j->n, &n, NULL) && n == j->n && FlushFileBuffers(f);
    if (!CloseHandle(f) || !ok || !MoveFileExW(tmp, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileW(tmp);
        return -1;
    }
    return 1;
}

static int win_http(DeviceJob *j, wchar_t *url) {
    wchar_t host[2049], path[2049], extra[2049];
    URL_COMPONENTS parts = {0};
    parts.dwStructSize = sizeof parts;
    parts.lpszHostName = host; parts.dwHostNameLength = 2049;
    parts.lpszUrlPath = path; parts.dwUrlPathLength = 2049;
    parts.lpszExtraInfo = extra; parts.dwExtraInfoLength = 2049;
    if (!WinHttpCrackUrl(url, 0, 0, &parts) || parts.nScheme != INTERNET_SCHEME_HTTPS) return -7;
    if (!parts.dwUrlPathLength) wcscpy(path, L"/");
    if (parts.dwExtraInfoLength) wcscat(path, extra);
    wchar_t *fragment = wcschr(path, L'#');
    if (fragment) *fragment = 0;
    HINTERNET s = WinHttpOpen(NULL, WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, NULL, NULL, 0);
    if (!s) return -5;
    WinHttpSetTimeouts(s, 15000, 15000, 15000, 15000);
    HINTERNET c = WinHttpConnect(s, host, parts.nPort, 0);
    HINTERNET req = c ? WinHttpOpenRequest(c, j->op == 9 ? L"GET" : L"POST", path, NULL,
                                          NULL, NULL, WINHTTP_FLAG_SECURE) : NULL;
    int result = -5;
    DWORD disable = WINHTTP_DISABLE_REDIRECTS | WINHTTP_DISABLE_COOKIES;
    DWORD status, size = sizeof status;
    LPCWSTR header = j->op == 10 ? L"Content-Type: text/plain; charset=utf-8\r\n" : NULL;
    if (!req || !WinHttpSetOption(req, WINHTTP_OPTION_DISABLE_FEATURE, &disable, sizeof disable) ||
        !WinHttpSendRequest(req, header, header ? (DWORD)-1 : 0, j->n ? j->data : NULL,
                            (DWORD)j->n, (DWORD)j->n, 0) || !WinHttpReceiveResponse(req, NULL) ||
        !WinHttpQueryHeaders(req, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             NULL, &status, &size, NULL) || status < 100 || status > 599) goto done;
    j->n = 0;
    while (j->n <= 65536) {
        DWORD n;
        if (!WinHttpReadData(req, j->data + j->n, 65537 - (DWORD)j->n, &n)) goto done;
        if (!n) { result = (int)status * 100000 + 2 + (int)j->n; goto done; }
        j->n += n;
    }
    result = -4;
done:
    if (req) WinHttpCloseHandle(req);
    if (c) WinHttpCloseHandle(c);
    WinHttpCloseHandle(s);
    return result;
}

static int win_clipboard(DeviceJob *j) {
    HWND owner = CreateWindowExW(0, L"STATIC", NULL, 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, NULL, NULL);
    if (!owner) return -1;
    if (!OpenClipboard(owner)) { DestroyWindow(owner); return -6; }
    int result = -1;
    if (j->op == 12) {
        HGLOBAL block = GlobalAlloc(GMEM_MOVEABLE, (j->n + 1) * sizeof(wchar_t));
        wchar_t *p = block ? GlobalLock(block) : NULL;
        int n = p ? MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, (char *)j->data, -1, p, (int)j->n + 1) : 0;
        if (p) GlobalUnlock(block);
        if (n && EmptyClipboard() && SetClipboardData(CF_UNICODETEXT, block)) result = 1;
        else if (block) GlobalFree(block);
    } else {
        HGLOBAL block = GetClipboardData(CF_UNICODETEXT);
        wchar_t *p = block ? GlobalLock(block) : NULL;
        result = -3;
        if (p) {
            size_t cap = GlobalSize(block) / sizeof(wchar_t);
            size_t len = wcsnlen(p, cap);
            if (len == cap) result = -1;
            else if (len > 65536) result = -4;
            else {
                int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, p, -1, (char *)j->data, 65537, NULL, NULL);
                if (n) { j->n = n - 1; result = n + 1; }
                else result = GetLastError() == ERROR_INSUFFICIENT_BUFFER ? -4 : -1;
            }
            GlobalUnlock(block);
        }
    }
    CloseClipboard();
    DestroyWindow(owner);
    return result;
}

static int device_platform(DeviceJob *j) {
    if (j->op == 11 || j->op == 12) return win_clipboard(j);
    wchar_t url[2049];
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, j->key, -1, url, 2049)) return -7;
    if (j->op == 13) return (INT_PTR)ShellExecuteW(NULL, L"open", url, NULL, NULL, SW_SHOWNORMAL) > 32 ? 1 : -1;
    return j->op == 9 || j->op == 10 ? win_http(j, url) : -2;
}
