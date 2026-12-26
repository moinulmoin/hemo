#include <process.h>
#include <stdlib.h>
#include <wchar.h>

static wchar_t *quote(const wchar_t *s) {
    wchar_t *out = calloc(2 * wcslen(s) + 3, sizeof(wchar_t));
    if (!out) exit(1);
    wchar_t *p = out;
    *p++ = L'"';
    while (*s) {
        size_t n = wcsspn(s, L"\\");
        s += n;
        if (!*s || *s == L'"') n *= 2;
        while (n--) *p++ = L'\\';
        if (*s == L'"') *p++ = L'\\';
        if (*s) *p++ = *s++;
    }
    *p = L'"';
    return out;
}

int wmain(int argc, wchar_t **argv) {
    const wchar_t *clang = _wgetenv(L"BLOOD_WIN_CLANG");
    const wchar_t *resource = _wgetenv(L"BLOOD_WIN_RESOURCE");
    const wchar_t **args = calloc(argc + 2, sizeof(*args));
    if (!clang || !resource || !args) return 1;
    int j = 0;
    args[j++] = quote(clang);
    for (int i = 1; i < argc; i++) {
        const wchar_t *a = argv[i];
        if (!wcscmp(a, L"-fms-runtime-lib=dll")) a = L"-fms-runtime-lib=static";
        else if (!wcscmp(a, L"-lmsvcrt")) a = L"-llibcmt";
        else if (!wcscmp(a, L"-lucrt")) a = L"-llibucrt";
        else if (!wcscmp(a, L"-lvcruntime")) a = L"-llibvcruntime";
        else if (!wcscmp(a, L"-Wl,/NODEFAULTLIB:libcmt")) {
            args[j++] = quote(resource);
            a = L"-Wl,/NODEFAULTLIB:msvcrt,/subsystem:windows,/entry:mainCRTStartup";
        }
        args[j++] = quote(a);
    }
    return (int)_wspawnv(_P_WAIT, clang, args);
}
