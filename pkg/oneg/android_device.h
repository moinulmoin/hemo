#include <jni.h>

static JavaVM *device_vm;
static jclass device_class;
static jmethodID device_method;

int device_android_init(JavaVM *vm, JNIEnv *env) {
    jclass cls = (*env)->FindClass(env, "app/notes/Device");
    if (!cls) return 0;
    device_method = (*env)->GetStaticMethodID(env, cls, "run", "(I[B[B[I)I");
    if (!device_method) return 0;
    device_class = (*env)->NewGlobalRef(env, cls);
    device_vm = vm;
    return device_class != NULL;
}

static int device_platform(DeviceJob *j) {
    if (!device_vm || !device_class) return -2;
    JNIEnv *env;
    if ((*device_vm)->AttachCurrentThread(device_vm, &env, NULL) != JNI_OK) return -1;
    int result = -1;
    jbyteArray key = (*env)->NewByteArray(env, strlen(j->key));
    if (!key) goto done;
    jbyteArray data = (*env)->NewByteArray(env, 65536);
    if (!data) goto done;
    jintArray lengths = (*env)->NewIntArray(env, 1);
    if (!lengths) goto done;
    jint n = (jint)j->n;
    (*env)->SetIntArrayRegion(env, lengths, 0, 1, &n);
    (*env)->SetByteArrayRegion(env, key, 0, strlen(j->key), (const jbyte *)j->key);
    (*env)->SetByteArrayRegion(env, data, 0, n, (const jbyte *)j->data);
    result = (*env)->CallStaticIntMethod(env, device_class, device_method, j->op, key, data, lengths);
    if ((*env)->ExceptionCheck(env)) goto done;
    (*env)->GetIntArrayRegion(env, lengths, 0, 1, &n);
    if (n < 0 || n > 65536) { result = -4; goto done; }
    j->n = n;
    if (result >= 2) (*env)->GetByteArrayRegion(env, data, 0, n, (jbyte *)j->data);
done:
    if ((*env)->ExceptionCheck(env)) { (*env)->ExceptionClear(env); result = -1; }
    (*device_vm)->DetachCurrentThread(device_vm);
    return result;
}
