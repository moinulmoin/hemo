#define main smoke_main
#include "smoke_win.c"
#undef main

int main(int argc, char **argv) {
    CoInitializeEx(NULL, COINIT_MULTITHREADED);
    SetEnvironmentVariableA("BLOOD_UI_CLEARTYPE", "1");
    ui_gpu_test_set_cleartype_params(true, true, false, 1400u);
    ui_gpu_refresh_cleartype();
    enum { W = 512, H = 176, N = W * H * 4 };
    HWND hw = CreateWindowExW(WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW, L"STATIC", L"", WS_POPUP, 0,0,W,H,NULL,NULL,GetModuleHandleW(NULL),NULL);
    if (!hw) return 8;
    UiWinSurface surf = { .kind = UI_WIN_SURFACE_HWND, .hwnd = hw, .prefer_warp = true };
    UiGpu *g = ui_gpu_create(&surf, W, H, 1.0f);
    if (!g) return 1;
    FILE *f = fopen(argv[1], "wb");
    if (!f) return 2;
    uint8_t *pixels = malloc(N);
    const uint8_t text[] = "ClearType abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
    QuadInst q = make_quad(0,0,W,H,255,255,255,0);
    for (int frame = 0; frame < 80; frame++) {
        if (frame == 28 || frame == 70) {
            if (!ui_gpu_recover_device_removed(g)) return 3;
        }
        if (frame == 76 || frame == 78) {
            SetEnvironmentVariableA("BLOOD_UI_CLEARTYPE", frame == 76 ? "0" : "1");
            ui_gpu_refresh_cleartype();
        }
        TextRun runs[] = {
            make_run(6, 4, 496, 28, 0, 28, 16, 0),
            make_run(6, 36, 10000, 102, 0, sizeof(text)-1, (uint16_t)(frame+12), 0),
            make_run(6.3f, 140.5f, 496, 30, 0, 24, 19, 0),
        };
        for (int i=0;i<3;i++) {
            runs[i].rgba[0] = runs[i].rgba[1] = runs[i].rgba[2] = 0;
            runs[i].align = UI_RUN_ON_LIGHT;
        }
        for (int j=0;j<2;j++) {
            if (!ui_gpu_render(g,&q,1,NULL,0,runs,3,text,sizeof(text)-1,NULL,0,NULL,0,NULL,0,0,0)) return 4;
            if (ui_gpu_read_pixels(g,pixels,N)!=N || fwrite(pixels,1,N,f)!=N) return 5;
        }
        if (frame == 0 || frame == 76 || frame == 78) {
            uint32_t chroma = 0;
            count_chroma_bgra(pixels,W,H,0,0,W,32,255,255,255,NULL,&chroma,NULL,NULL);
            printf("frame=%d chroma=%u\n",frame,chroma);
            if ((frame == 76) != (chroma == 0)) return 6;
        }
        for (int j=0;j<3;j++) {
            if (!ui_gpu_render(g,&q,1,NULL,0,runs,3,text,sizeof(text)-1,NULL,0,NULL,0,NULL,0,0,UI_PRESENT_OFFSCREEN)) return 9;
        }
    }
    if (ui_gpu_debug_error_count(g)) return 7;
    ui_gpu_destroy(g);
    DestroyWindow(hw);
    free(pixels);
    fclose(f);
    CoUninitialize();
    return 0;
}
