#include <windows.h>
#include <stdint.h>
#include <stdbool.h>

static HWND edit;
static BOOL CALLBACK locate(HWND w, LPARAM p) {
    wchar_t title[64];
    if (GetWindowTextW(w, title, 64) && !wcscmp(title, L"Notes")) {
        *(HWND *)p = w;
        return FALSE;
    }
    return TRUE;
}

bool notes_editor(const uint8_t *p, uint64_t n, uint64_t revision) {
    static uint64_t mounted;
    HWND w = NULL;
    EnumThreadWindows(GetCurrentThreadId(), locate, (LPARAM)&w);
    if (!w || n > 262144) return false;
    if (!edit || mounted != revision) {
        static wchar_t text[131073];
        int len = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, (const char *)p, (int)n, text, 131072);
        if (n && !len) return false;
        text[len] = 0;
        mounted = revision;
        if (edit) return SetWindowTextW(edit, text) != 0;
        edit = CreateWindowExW(WS_EX_LAYERED, L"EDIT", text, WS_CHILD | WS_VISIBLE | WS_TABSTOP |
            WS_VSCROLL | ES_MULTILINE | ES_AUTOVSCROLL | ES_WANTRETURN,
            0, 0, 0, 0, w, NULL, GetModuleHandleW(NULL), NULL);
        if (!edit || !SetLayeredWindowAttributes(edit, 0, 255, LWA_ALPHA)) return false;
        SendMessageW(edit, EM_SETLIMITTEXT, 131072, 0);
        SendMessageW(edit, WM_SETFONT, (WPARAM)GetStockObject(DEFAULT_GUI_FONT), TRUE);
    }
    RECT r;
    GetClientRect(w, &r);
    int pad = MulDiv(20, GetDpiForWindow(w), 96);
    static RECT last;
    if (!EqualRect(&last, &r)) {
        MoveWindow(edit, pad, 3*pad, max(1, r.right-2*pad), max(1, r.bottom-4*pad), TRUE);
        RECT inner;
        GetClientRect(edit, &inner);
        InflateRect(&inner, -pad/2, -pad/2);
        SendMessageW(edit, EM_SETRECT, 0, (LPARAM)&inner);
        last = r;
    }
    return true;
}

bool notes_modified(void) {
    return edit && SendMessageW(edit, EM_GETMODIFY, 0, 0);
}

uint64_t notes_read(uint8_t *out, uint64_t cap) {
    static wchar_t text[131073];
    if (!IsWindow(edit)) return UINT64_MAX;
    int n = GetWindowTextW(edit, text, 131073);
    SendMessageW(edit, EM_SETMODIFY, FALSE, 0);
    if (!n) return 0;
    int len = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, text, n, (char *)out, (int)cap, NULL, NULL);
    return len ? (uint64_t)len : UINT64_MAX;
}
