#include <jni.h>
#include <stdint.h>
#include <stdlib.h>

extern int32_t blood_android_register_view(uint64_t);

static jboolean files(JNIEnv *env, jclass cls, jstring path) {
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
    jclass cls = (*env)->FindClass(env, "app/notes/Main");
    JNINativeMethod method = {"files", "(Ljava/lang/String;)Z", files};
    if (!cls || (*env)->RegisterNatives(env, cls, &method, 1) != JNI_OK) return JNI_ERR;
    return blood_android_register_view(handle);
}
