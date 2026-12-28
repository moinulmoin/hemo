#include <windows.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <dwmapi.h>
#include <math.h>

typedef struct {
    HWND edit;
    uint64_t id, generation;
    DWORD lo, hi;
    RECT bounds, clip;
    bool seen, composing, backwards;
    HBRUSH brush;
    COLORREF ink, page;
} Field;

static Field *fields;
static size_t count;
static HWND host;
static WNDPROC parent_proc, edit_proc;
static HFONT font;
static UINT dpi;
static BOOL dark, refresh = TRUE;
static wchar_t wide[131073];
static MSG deferred[2];
static size_t pending;

static Field *find(HWND child) {
    if (!child) return NULL;
    for (size_t i = 0; i < count; i++)
        if (fields[i].edit == child) return &fields[i];
    return NULL;
}

static LRESULT CALLBACK parent(HWND w, UINT msg, WPARAM a, LPARAM b) {
    if (msg == WM_KILLFOCUS && a && find((HWND)a)) return 0;
    if (msg == WM_CTLCOLOREDIT) {
        Field *f = find((HWND)b);
        if (f && f->brush) {
            SetTextColor((HDC)a, f->ink);
            SetBkColor((HDC)a, f->page);
            return (LRESULT)f->brush;
        }
    }
    if (msg == WM_SETTINGCHANGE || msg == WM_THEMECHANGED) refresh = TRUE;
    if (msg == WM_LBUTTONDOWN && !pending) {
        if (find(GetFocus())) SetFocus(w);
        for (size_t i = 0; i < count; i++) {
            if (fields[i].edit && SendMessageW(fields[i].edit, EM_GETMODIFY, 0, 0)) {
                deferred[pending++] = (MSG){w, msg, a, b};
                PostMessageW(w, WM_NULL, 0, 0);
                return 0;
            }
        }
    }
    if (msg == WM_LBUTTONUP && pending == 1) {
        deferred[pending++] = (MSG){w, msg, a, b};
        return 0;
    }
    return CallWindowProcW(parent_proc, w, msg, a, b);
}

static LRESULT CALLBACK child(HWND w, UINT msg, WPARAM a, LPARAM b) {
    Field *f = find(w);
    if (f) {
        if ((msg == WM_SETFOCUS || msg == WM_KILLFOCUS) && (HWND)a != host && (!a || !find((HWND)a)))
            SendMessageW(host, msg, a, b);
        if (msg == WM_IME_STARTCOMPOSITION) f->composing = true;
        if (msg == WM_IME_ENDCOMPOSITION) f->composing = false;
        bool command = (GetKeyState(VK_CONTROL) & 0x8000) && !(GetKeyState(VK_MENU) & 0x8000) &&
                       a >= 'A' && a <= 'Z' && !wcschr(L"ACVXYZ", (wchar_t)a);
        if (!f->composing && (msg == WM_KEYDOWN || msg == WM_KEYUP) && (command || a == VK_ESCAPE || a == VK_TAB)) {
            if (!command) SetFocus(host);
            return SendMessageW(host, msg, a, b);
        }
        if (msg == WM_CHAR && (a == VK_ESCAPE || a == VK_TAB ||
            (a > 0 && a <= 26 && (GetKeyState(VK_CONTROL) & 0x8000) && !wcschr(L"ACVXYZ", (wchar_t)('A'+a-1))))) return 0;
    }
    return CallWindowProcW(edit_proc, w, msg, a, b);
}

static BOOL CALLBACK locate(HWND w, LPARAM p) {
    wchar_t name[64];
    if (GetClassNameW(w, name, 64) && !wcscmp(name, L"BloodUiWindowClass")) {
        host = w;
        return FALSE;
    }
    return TRUE;
}

bool win_dark(void) {
    if (refresh) {
        DWORD light = 1, size = sizeof(light);
        RegGetValueW(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize",
                     L"AppsUseLightTheme", RRF_RT_REG_DWORD, NULL, &light, &size);
        dark = !light;
        refresh = FALSE;
        if (host) {
            DwmSetWindowAttribute(host, 20, &dark, sizeof(dark));
            for (size_t i = 0; i < count; i++) if (fields[i].edit) InvalidateRect(fields[i].edit, NULL, TRUE);
        }
    }
    return dark;
}

bool win_begin(uint64_t n) {
    if (!host) {
        EnumThreadWindows(GetCurrentThreadId(), locate, 0);
        if (!host || n > SIZE_MAX / sizeof(Field)) return false;
        if (n) fields = calloc(n, sizeof(Field));
        if (n && !fields) return false;
        count = n;
        parent_proc = (WNDPROC)SetWindowLongPtrW(host, GWLP_WNDPROC, (LONG_PTR)parent);
        if (!parent_proc) return false;
        DwmSetWindowAttribute(host, 20, &dark, sizeof(dark));
        HICON icon = LoadIconW(GetModuleHandleW(NULL), MAKEINTRESOURCEW(1));
        if (icon) SendMessageW(host, WM_SETICON, ICON_BIG, (LPARAM)icon);
    }
    if (!count) return true;
    UINT scale = GetDpiForWindow(host);
    if (scale != dpi) {
        HFONT next = CreateFontW(-MulDiv(16, scale, 96), 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
            DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, CLEARTYPE_QUALITY, DEFAULT_PITCH, L"Segoe UI");
        if (!next) return false;
        for (size_t i = 0; i < count; i++) if (fields[i].edit) {
            SendMessageW(fields[i].edit, WM_SETFONT, (WPARAM)next, TRUE);
            SetRectEmpty(&fields[i].bounds);
        }
        if (font) DeleteObject(font);
        font = next;
        dpi = scale;
    }
    for (size_t i = 0; i < count; i++) fields[i].seen = false;
    return true;
}

static LONG px(float x) { return (LONG)(x * dpi / 96.f + (x < 0 ? -.5f : .5f)); }

static BYTE srgb(float c) {
    float x = c <= .0031308f ? 12.92f*c : 1.055f*powf(c, 1.f/2.4f)-.055f;
    return (BYTE)(max(0.f, min(1.f, x)) * 255 + .5f);
}

static COLORREF color(const float *p, COLORREF fallback) {
    return p[3] > 0 ? RGB(srgb(p[0]), srgb(p[1]), srgb(p[2])) : fallback;
}

static int decode(const uint8_t *p, uint64_t n) {
    if (n > 524288 || (n && memchr(p, 0, n))) return -1;
    int len = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, (const char *)p, (int)n, wide, 131072);
    if (n && !len) return -1;
    int out = len;
    for (int i = 0; i < len; i++) out += wide[i] == '\n';
    if (out > 131072) return -1;
    wide[out] = 0;
    for (int i = len, j = out; i > 0;) {
        wchar_t c = wide[--i];
        wide[--j] = c;
        if (c == '\n') wide[--j] = '\r';
    }
    return out;
}

static DWORD units(const uint8_t *p, uint64_t n) {
    DWORD pos = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, (const char *)p, (int)n, NULL, 0);
    for (size_t i = 0; i < n; i++) pos += p[i] == '\n';
    return pos;
}

bool win_mount(uint64_t index, uint64_t id, uint64_t generation, const uint8_t *p, uint64_t n,
               uint64_t anchor, uint64_t caret, const float *box, uint64_t length) {
    if (index >= count || length != 16 || anchor > n || caret > n) return false;
    Field *f = fields + index;
    if (!f->edit) {
        f->edit = CreateWindowExW(WS_EX_LAYERED, L"EDIT", L"", WS_CHILD | WS_TABSTOP | WS_VSCROLL |
            ES_MULTILINE | ES_AUTOVSCROLL | ES_WANTRETURN | ES_NOHIDESEL,
            0, 0, 0, 0, host, (HMENU)(UINT_PTR)(1000 + index), GetModuleHandleW(NULL), NULL);
        if (!f->edit || !SetLayeredWindowAttributes(f->edit, 0, 255, LWA_ALPHA)) return false;
        edit_proc = (WNDPROC)SetWindowLongPtrW(f->edit, GWLP_WNDPROC, (LONG_PTR)child);
        if (!edit_proc) return false;
        SendMessageW(f->edit, EM_SETLIMITTEXT, 131072, 0);
        SendMessageW(f->edit, WM_SETFONT, (WPARAM)font, TRUE);
    }
    HWND w = f->edit;
    COLORREF page = color(box+8, dark ? RGB(32,33,37) : RGB(255,255,255));
    COLORREF ink = color(box+12, dark ? RGB(240,240,242) : RGB(25,25,28));
    if (!f->brush || page != f->page || ink != f->ink) {
        if (f->brush) DeleteObject(f->brush);
        f->brush = CreateSolidBrush(page);
        f->page = page;
        f->ink = ink;
        if (!index) {
            BOOL dim = GetRValue(page) + GetGValue(page) + GetBValue(page) < 384;
            DwmSetWindowAttribute(host, 20, &dim, sizeof(dim));
        }
        InvalidateRect(w, NULL, TRUE);
    }
    f->seen = true;
    RECT r = {px(box[0]), px(box[1]), px(box[0]+box[2]), px(box[1]+box[3])};
    RECT clip = {px(box[4])-r.left, px(box[5])-r.top, px(box[4]+box[6])-r.left, px(box[5]+box[7])-r.top};
    if (!EqualRect(&f->bounds, &r) || !EqualRect(&f->clip, &clip)) {
        MoveWindow(w, r.left, r.top, r.right-r.left, r.bottom-r.top, FALSE);
        HRGN region = CreateRectRgnIndirect(&clip);
        if (!SetWindowRgn(w, region, TRUE)) { DeleteObject(region); return false; }
        RECT inner;
        GetClientRect(w, &inner);
        InflateRect(&inner, -px(10), -px(8));
        SendMessageW(w, EM_SETRECT, 0, (LPARAM)&inner);
        f->bounds = r;
        f->clip = clip;
    }
    if (id != f->id || generation != f->generation) {
        if (decode(p, n) < 0 || !SetWindowTextW(w, wide)) return false;
        f->id = id;
        f->generation = generation;
        f->backwards = anchor > caret;
        SendMessageW(w, EM_SETSEL, units(p, anchor), units(p, caret));
        SendMessageW(w, EM_GETSEL, (WPARAM)&f->lo, (LPARAM)&f->hi);
        SendMessageW(w, EM_SCROLLCARET, 0, 0);
        SendMessageW(w, EM_SETMODIFY, FALSE, 0);
    }
    if (!IsWindowVisible(w)) ShowWindow(w, SW_SHOWNOACTIVATE);
    return true;
}

void win_end(uint64_t focus) {
    static uint64_t last_focus;
    HWND destination = host;
    for (size_t i = 0; i < count; i++) {
        Field *f = fields + i;
        if (!f->seen && f->edit && IsWindowVisible(f->edit)) {
            if (GetFocus() == f->edit) SetFocus(host);
            ShowWindow(f->edit, SW_HIDE);
            f->id = 0;
        }
        if (f->seen && f->id == focus) destination = f->edit;
    }
    if (focus && focus != last_focus && GetActiveWindow() == host) SetFocus(destination);
    last_focus = focus;
    for (size_t i = 0; i < pending; i++)
        CallWindowProcW(parent_proc, host, deferred[i].message, deferred[i].wParam, deferred[i].lParam);
    pending = 0;
}

bool win_focus(uint64_t i) {
    return i < count && fields[i].edit && GetFocus() == fields[i].edit;
}

uint64_t win_read(uint64_t i, uint64_t generation, uint8_t *out, uint64_t cap, uint64_t *sel, uint64_t size) {
    if (i >= count || size != 2) return UINT64_MAX;
    Field *f = fields + i;
    HWND w = f->edit;
    if (!w || f->composing || !f->seen || f->generation != generation) return 0;
    DWORD lo, hi;
    SendMessageW(w, EM_GETSEL, (WPARAM)&lo, (LPARAM)&hi);
    if (lo == f->lo && hi == f->hi && !SendMessageW(w, EM_GETMODIFY, 0, 0)) return 0;
    int len = GetWindowTextLengthW(w);
    if (len > 131072 || GetWindowTextW(w, wide, 131073) != len) return UINT64_MAX;
    int j = 0, a = 0, b = 0;
    for (int k = 0; k < len; k++) {
        if (wide[k] == '\r' && k+1 < len && wide[k+1] == '\n') continue;
        wide[j++] = wide[k];
        a += k < lo;
        b += k < hi;
    }
    int bytes = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, wide, j, (char *)out, (int)cap, NULL, NULL);
    if (j && !bytes) return 0;
    f->backwards = lo != hi && (hi == (f->backwards ? f->hi : f->lo));
    sel[f->backwards] = WideCharToMultiByte(CP_UTF8, 0, wide, a, NULL, 0, NULL, NULL);
    sel[!f->backwards] = WideCharToMultiByte(CP_UTF8, 0, wide, b, NULL, 0, NULL, NULL);
    f->lo = lo;
    f->hi = hi;
    SendMessageW(w, EM_SETMODIFY, FALSE, 0);
    return (uint64_t)bytes + 1;
}

void win_close(void) {
    if (IsWindow(host)) {
        SetWindowLongPtrW(host, GWLP_WNDPROC, (LONG_PTR)parent_proc);
        for (size_t i = 0; i < count; i++) if (fields[i].edit) DestroyWindow(fields[i].edit);
    }
    for (size_t i = 0; i < count; i++) if (fields[i].brush) DeleteObject(fields[i].brush);
    free(fields);
    if (font) DeleteObject(font);
}
