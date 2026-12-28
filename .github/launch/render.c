#include <android/native_window_jni.h>
#include <stdlib.h>
#include <unistd.h>
#include "vulkan_android.h"

JNIEXPORT void JNICALL Java_app_notes_Main_show(JNIEnv *env,jclass cls,jobject surface) {
    JavaVM *vm;
    if ((*env)->GetJavaVM(env,&vm)!=JNI_OK) abort();
    blood_android_vulkan_set_jvm(vm);
    ANativeWindow *win=ANativeWindow_fromSurface(env,surface);
    unsigned w=ANativeWindow_getWidth(win), h=ANativeWindow_getHeight(win);
    const BloodAndroidRendererOps *ops=blood_android_vulkan_renderer_ops();
    BloodAndroidRenderer *r=ops->create(win,w,h,1.75f);
    if (!r) abort();
    QuadInst quad={.rect={0,0,w/1.75f,h/1.75f},.fill={.15,.35,.8,1}};
    TextRun text={.rect={16,16,160,32},.byte_len=5,.size_milli=16000,.rgba={255,255,255,255}};
    for(int i=0;i<3;i++) {
        if (i) usleep(500000);
        ops->present(r,&quad,1,NULL,0,NULL,0,&text,1,(const uint8_t *)"Hello",5,NULL,0,NULL,0,NULL,0,false);
    }
}
