#define main smoke_main
#include "smoke_win.c"
#undef main
static double clock_ms(void) {
    LARGE_INTEGER t, f;
    QueryPerformanceCounter(&t);
    QueryPerformanceFrequency(&f);
    return t.QuadPart * 1000.0 / f.QuadPart;
}

static bool drive(char *name) {
    bool prefer_warp = true;
    FIXTURE
    bool all = !strcmp(name,"all");
    bool vib = all || !strcmp(name,"vibrancy");
    bool use_tri = all || !strcmp(name,"triangle");
    bool stroke = all || !strcmp(name,"stroke");
    bool image = all || !strcmp(name,"image");
    bool grow = !strcmp(name,"grow");
    for (int i=0;i<5;i++)
        if (!ui_gpu_render(g,quads,3,&(TriInst){0},0,&tr,1,(const uint8_t*)msg,sizeof(msg)-1,NULL,0,NULL,0,clips,1,0,0)) return false;
    if (!grow) {
        double samples[3];
        for (int i=0;i<3;i++) {
            double t0=clock_ms();
            uint64_t us=ui_gpu_render(g,quads,vib?7:3,&tri,use_tri?1:0,&tr,1,(const uint8_t*)msg,sizeof(msg)-1,strokes,stroke?2:0,imgs,image?2:0,clips,1,0,0);
            samples[i]=clock_ms()-t0;
            if(!us)return false;
        }
        printf("DRAW %.4f %.4f %.4f\n",samples[0],samples[1],samples[2]);
    } else {
        FILE *out=fopen("grow.bgra","wb");
        if(!out)return false;
        static QuadInst qs[4096];static TriInst ts[4096];static StrokeInst ss[4096];
        static ClipRect cs[16384];static ImageInst im[2049];static TextRun rs[3000];
        static uint8_t pixels[257*193*4];
        memcpy(qs,quads,sizeof(quads));ts[0]=tri;memcpy(ss,strokes,sizeof(strokes));
        memcpy(im,imgs,sizeof(imgs));cs[0]=clips[0];
        for(int i=0;i<3000;i++){rs[i]=tr;if(i)rs[i].rect[1]=350.0f;}
        for (int frame=0;frame<48;frame++) {
            bool reset=(frame==24);
            if(reset&&!ui_gpu_recover_device_removed(g))return false;
            int sz=frame%24;
            int n=sz<3?8:sz<6?128:sz<9?129:sz<12?513:sz<15?2048:sz<18?4096:sz<21?32:8;
            int ni=n<2049?n:2049;
            int nc=n*4;
            int nr=n<3000?n:3000;
            qs[n-1]=make_quad(n%150,1,3,3,52,83,133,0);
            double begin=clock_ms();
            uint64_t us=ui_gpu_render(g,qs,n,ts,n,rs,nr,(const uint8_t*)msg,sizeof(msg)-1,ss,n,im,ni,cs,nc,0,0);
            double dt=clock_ms()-begin;
            printf("frame %d size %d dt %.3f\n",frame,n,dt);
            if(!us||ui_gpu_read_pixels(g,pixels,sizeof(pixels))!=sizeof(pixels))return false;
            if(fwrite(pixels,1,sizeof(pixels),out)!=sizeof(pixels))return false;
        }
        fclose(out);
    }
    bool ok=ui_gpu_debug_error_count(g)==0;
    ui_gpu_destroy(g);
    return ok;
}
int main(int argc,char **argv) {
    setbuf(stdout,NULL);
    (void)CoInitializeEx(NULL,COINIT_MULTITHREADED);
    bool ok=argc==2 && drive(argv[1]);
    CoUninitialize();
    return ok?0:1;
}
