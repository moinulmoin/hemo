#include <android/native_window_jni.h>
#include <android/log.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include "vulkan_android.h"

static long long micros(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long long)ts.tv_sec*1000000 + ts.tv_nsec/1000;
}

JNIEXPORT void JNICALL Java_app_notes_Main_show(JNIEnv *env,jclass cls,jobject surface) {
    JavaVM *vm;
    if ((*env)->GetJavaVM(env,&vm)!=JNI_OK) abort();
    blood_android_vulkan_set_jvm(vm);
    ANativeWindow *win=ANativeWindow_fromSurface(env,surface);
    unsigned w=ANativeWindow_getWidth(win), h=ANativeWindow_getHeight(win);
    const BloodAndroidRendererOps *ops=blood_android_vulkan_renderer_ops();
    long long start=micros();
    BloodAndroidRenderer *r=ops->create(win,w,h,1.75f);
    if (!r) abort();
    __android_log_print(ANDROID_LOG_INFO,"OCard","create %lld",micros()-start);
    QuadInst quads[]={
        {.rect={48,96,240,192},.fill={.15,.35,.8,1}},
        {.rect={48,96,240,192},.kind=0x524f5400u,.clip={21,.5,.5,0},.border={1,0,0,0}}
    };
    TextRun text={.rect={64,112,160,32},.byte_len=5,.size_milli=16000,.rgba={255,255,255,255}};
    for (int i=0;i<4;i++) {
        if (i) usleep(1800000);
        if (i==2) {
            quads[1].kind=0x53545200u;
            quads[1].clip=(blood_f32x4){.06f,.1f,22,0};
        }
        start=micros();
        if(!ops->present(r,quads,i==1||i==2?2:1,NULL,0,NULL,0,&text,1,(const uint8_t *)"Hello",5,NULL,0,NULL,0,NULL,0,false)) abort();
        __android_log_print(ANDROID_LOG_INFO,"OCard","frame%d %lld",i,micros()-start);
    }
}
