#include <jni.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdatomic.h>

extern int32_t blood_android_register_view(uint64_t);
extern int device_android_init(JavaVM *, JNIEnv *);

static JavaVM *jvm;
static jclass activity;
static jmethodID preview;
static jmethodID chrome_method;
static atomic_int dark_mode;

int32_t android_dark(void) {
    return atomic_load(&dark_mode);
}

void android_chrome(int32_t argb) {
    JNIEnv *env = NULL;
    if ((*jvm)->GetEnv(jvm, (void **)&env, JNI_VERSION_1_6) == JNI_OK)
        (*env)->CallStaticVoidMethod(env, activity, chrome_method, argb);
}

void android_preview(int32_t amount) {
    JNIEnv *env = NULL;
    if ((*jvm)->GetEnv(jvm, (void **)&env, JNI_VERSION_1_6) == JNI_OK)
        (*env)->CallStaticVoidMethod(env, activity, preview, amount);
}

static jboolean files(JNIEnv *env, jclass cls, jstring path, jboolean dark) {
    atomic_store(&dark_mode, dark);
    const char *value = (*env)->GetStringUTFChars(env, path, NULL);
    if (!value) return JNI_FALSE;
    int ok = setenv("APP_FILES_DIR", value, 1) == 0;
    (*env)->ReleaseStringUTFChars(env, path, value);
    return ok;
}

int32_t register_host(uint64_t handle) {
    JavaVM *vm = (JavaVM *)(uintptr_t)handle;
    JNIEnv *env = NULL;
    if ((*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_6) != JNI_OK) return JNI_ERR;
    if (!device_android_init(vm, env)) return JNI_ERR;
    jclass cls = (*env)->FindClass(env, "app/notes/Main");
    JNINativeMethod method = {"files", "(Ljava/lang/String;Z)Z", files};
    if (!cls || (*env)->RegisterNatives(env, cls, &method, 1) != JNI_OK) return JNI_ERR;
    jvm = vm;
    activity = (*env)->NewGlobalRef(env, cls);
    preview = (*env)->GetStaticMethodID(env, cls, "preview", "(I)V");
    chrome_method = (*env)->GetStaticMethodID(env, cls, "chrome", "(I)V");
    if (!activity || !preview || !chrome_method) return JNI_ERR;
    return blood_android_register_view(handle);
}
