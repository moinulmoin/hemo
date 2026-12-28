import os, sys, subprocess
from pathlib import Path

def sub(path, a, b):
    p=Path(path)
    text=p.read_text()
    assert text.count(a)==1, (p,a,text.count(a))
    p.write_text(text.replace(a,b))

def at(p,key,code,after=False):
    sub(p,key,key+'\n'+code if after else code+'\n'+key)

def point(p,key,stage,after=False):
    at(p,key,f'    mark("{stage}");',after)

mark='''#include <android/log.h>
#include <time.h>
static void mark(const char *s) {
    struct timespec ts;
    clock_gettime(CLOCK_BOOTTIME,&ts);
    __android_log_print(ANDROID_LOG_INFO,"OTrace","%s %lld",s,(long long)ts.tv_sec*1000000000+ts.tv_nsec);
}'''
jm='static void mark(String stage) { android.util.Log.i("OTrace",stage+" "+android.os.SystemClock.elapsedRealtimeNanos()); }'
if len(sys.argv)==1:
    m=Path('hosts/android/Main.java')
    sub(m,'static { System.loadLibrary("notes"); }',jm+'''
    static {
        android.util.Log.i("OTrace", "process " + android.os.Process.getStartElapsedRealtime()*1000000L);
        mark("load");
        System.loadLibrary("notes");
        mark("loaded");
    }''')
    point(m,'super.onCreate(state);','activity')
    point(m,'super.onCreate(state);','super',True)
    point(m,'view = new BloodView(this);','newView')
    point(m,'view = new BloodView(this);','hasView',True)
    point(m,'setContentView(frame);','content')
    point(m,'setContentView(frame);','created',True)
    at('hosts/android/buildview.sh','cp -r "$U"/android/{host,AndroidApp.h} android/','export APP_ID="org.launch.$RUN"\npython3 "$DIAG/trace.py" "$U/android"')
    at('hosts/android/files.c','#include <jni.h>',mark+'''
void android_mark(int stage) {
    mark(stage == 1 ? "data" : stage == 2 ? "init" : "initialized");
}''')
    point('hosts/android/files.c','JavaVM *vm = (JavaVM *)(uintptr_t)handle;','jni')
    sub('hosts/android/package.blood','"android_preview"','"android_preview", "android_mark"')
    at('hosts/android/host.blood','extern service Bridge {','    fn mark(stage: i32) = "android_mark";',True)
    sub('hosts/android/host.blood','let app = start(launch_data(), Env { platform: .Android, dark }, snapshot)','''Bridge.mark(1)
    let data = launch_data()
    Bridge.mark(2)
    let app = start(data, Env { platform: .Android, dark }, snapshot)
    Bridge.mark(3)''')
    sys.exit()

root=Path(sys.argv[1])
if os.environ["RUN"]=="editor":
    subprocess.run(['patch','-d',root.parents[2],'-p1','-i',str(Path(__file__).parent/'editor.patch')],check=True)
view=root/'java/org/bloodlang/ui/BloodView.java'
at(view,'private static native byte[] editorState(long token);',jm)
point(view,'editor = new BloodEditor(this);','newEditor')
point(view,'editor = new BloodEditor(this);','hasEditor',True)
point(view,'super.onAttachedToWindow();','attached')
point(view,'@Override public void surfaceChanged(SurfaceHolder holder, int format, int w, int h) {','surface',True)
point(view,'openHintSession(appContext);','opened')
point(view,'configured = window(token, surface, w, h, d);','window')
point(view,'configured = window(token, surface, w, h, d);','configured',True)
point(view,'flags = rendered ? tick(ns, live) : 0;','tick')
point(view,'editor.sync(state, density, font, mediumFont);','sync')
at(view,'editor.sync(state, density, font, mediumFont);','mark(state == null ? "noedit" : "edit");',True)
vk=root/'host/vulkan_android.c'
tx=root/'host/vulkan_text_android.c'
at(vk,'#include "vulkan_text_android.h"',mark)
at(tx,'#include "vulkan_text_android.h"',mark)
point(vk,'if (!vk_load_global(r) || !vk_create_instance(r) || !vk_load_instance(r) ||','vk')
sub(vk,'if (!vk_load_global(r) || !vk_create_instance(r) || !vk_load_instance(r) ||','''if (!vk_load_global(r)) goto fail;
    mark("global");
    if (!vk_create_instance(r)) goto fail;
    mark("instance");
    if (!vk_load_instance(r) ||''')
point(vk,'const float prio = 1.0f;','picked')
point(vk,'if (!vk_create_frames(r) || !vk_create_pixel_sets(r)) goto fail;','device')
point(vk,'if (!vk_recreate_swapchain(r)) goto fail;','swap')
point(vk,'if (!vk_ensure_pipeline(r, fmt.view_format)) goto fail;','quad')
point(vk,'if (!vk_wait_all_acquire_fences(r)) return false;\n    VkResult wait_rc = r->vk.DeviceWaitIdle(r->device);','waiting')
point(vk,'rc = r->vk.CreateSwapchainKHR(r->device, &sci, NULL, &sc_tmp);','createSwap')
point(vk,'if (!vk_ensure_pipeline(r, fmt.view_format)) goto fail;','quadDone',True)
point(vk,'if (!vk_recreate_swapchain(r)) goto fail;','swapped',True)
point(vk,'JavaVM *vm = vk_copy_jvm();','cardDone')
if os.environ["RUN"]=="demand":
    sub(vk,'if (!card_ensure_pipeline(r) && r->device_lost) goto fail;','')
point(vk,'    return r;\nfail:','ready')
point(tx,'vt->text = blood_android_text_create_for_target(vm, vk->encoded);','font')
point(tx,'vt->text = blood_android_text_create_for_target(vm, vk->encoded);','fontDone',True)
point(tx,'if (render_pass != VK_NULL_HANDLE &&','textPipe')
point(tx,'    return vt;\n\nfail:','textDone')
point(vk,'uint32_t dst_cap = nq;','draw')
point(vk,'bool text_ok = vk_prepare_text(r, icons, ni, runs, nr, bytes, nb, clips, fb_cn, &draws.marker, &tprep);','shape')
point(vk,'bool text_ok = vk_prepare_text(r, icons, ni, runs, nr, bytes, nb, clips, fb_cn, &draws.marker, &tprep);','shaped',True)
point(vk,'VkResult acq = r->vk.AcquireNextImageKHR(','acquire')
point(vk,'bool suboptimal = (acq == VK_SUBOPTIMAL_KHR);','acquired')
point(vk,'rc = r->vk.QueueSubmit(r->queue, 1u, &submit, f->in_flight);','submit')
point(vk,'rc = r->vk.QueueSubmit(r->queue, 1u, &submit, f->in_flight);','submitted',True)
point(vk,'bool need_redraw = false;','present')
