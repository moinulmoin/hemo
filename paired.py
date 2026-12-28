import os,sys,psutil,time,shutil,statistics as st,subprocess as sp,hashlib
from pathlib import Path as P

root=P(__file__).resolve().parent

def instrument():
    if os.getenv('ALLOCATION_LADDER'):
        import commit_trace
        commit_trace.inject()
        return
    gpu=P('../pkg/ui/win/d3d12_win.c')
    text=gpu.read_text()
    needle='HRESULT phr = IDXGISwapChain3_Present(g->swapchain, 1u, 0u);'
    assert text.count(needle)==1
    text=text.replace(needle, needle+r'''
        static bool measured;
        if (!measured && SUCCEEDED(phr)) {
            LARGE_INTEGER clock, freq;
            QueryPerformanceCounter(&clock);
            QueryPerformanceFrequency(&freq);
            FILE *f=fopen(getenv("TRACE"),"w");
            if (!f) abort();
            fprintf(f,"%.6f %d %u %u %u %u %u %u %u\n",1000.0*clock.QuadPart/freq.QuadPart,g->shared->is_warp,g->px_w,g->px_h,qn,tn,sn,in_n,base_g+ov_g+base_ig+ov_ig);
            fclose(f);
            measured=true;
        }
''')
    needle='    uint64_t t1 = now_us();\n    if (g->headless'
    assert text.count(needle)==1
    text=text.replace(needle,r'''
    if(!g->headless && g->frame_ix==1 && getenv("CAPTURE")) {
        size_t bytes=(size_t)g->px_w*g->px_h*4;
        uint8_t *dst=malloc(bytes);
        if(!dst || ui_gpu_read_pixels(g, dst, bytes)!=bytes)abort();
        FILE *f=fopen(getenv("CAPTURE"),"wb");
        if(!f || fwrite(dst,1,bytes,f)!=bytes)abort();
        fclose(f);free(dst);
    }
''' + needle)
    if os.getenv('RESIZE'):
        text=text.replace('g->frame_ix==1 && getenv("CAPTURE")', 'getenv("CAPTURE")').replace('FILE *f=fopen(getenv("CAPTURE"),"wb");','char name[64]; snprintf(name,64,"%ux%u",g->px_w,g->px_h); FILE *f=fopen(name,"wb");')
        shell=gpu.with_name('shell_win.c')
        body=shell.read_text()
        point='bool entered = on_live && win_live_enter(host);'
        assert point in body
        shell.write_text(body.replace(point,point+r'''
        FILE *log=fopen(getenv("LIVE"),"a");
        fprintf(log,"%llu %d\n",ctx,entered);
        fclose(log);'''))
    gpu.write_text(text)

def build(kind,app):
    repo=root/kind
    pkg=repo/'hosts/windows/package.sh'
    old=pkg.read_text()
    needle='if [[ -n ${APP_LOCK:-} ]]'
    assert needle in old
    pkg.write_text(old.replace(needle,'python -X utf8 "../../../../../paired.py" inject\n'+needle))
    try:
        path={'Messages':'examples/messages','Hello':'tools/blank','Notes':'examples/notes'}[app]
        sp.run([sys.executable,'-X','utf8','hosts/windows/native.py','release','--app',path],cwd=repo,check=True)
    finally:
        pkg.write_text(old)
    exe=repo/'.oneg/windows/release'/app.lower()/(app+'.exe')
    shutil.copy2(exe,root/(kind+app+'.exe'))

def trial(app,kind,i):
    trace=root/'events'
    trace.write_text('')
    cap=root/(kind+app+'.bgra')
    env=dict(os.environ,TRACE=str(trace))
    if i==0:env['CAPTURE']=str(cap)
    cmd=[root/(kind+app+'.exe')]
    start=time.perf_counter()*1000
    proc=sp.Popen(cmd,env=env)
    try:
        p=psutil.Process(proc.pid)
        time.sleep(2)
        m=p.memory_info()
        assert proc.poll() is None
        if i==0:
            for _ in range(100):
                if trace.stat().st_size and cap.is_file() and cap.stat().st_size: break
                print('WARMUP_WAIT',app,kind,proc.poll(),trace.stat().st_size)
                time.sleep(.1)
        t,warp,w,h,*counts=trace.read_text().split()
        assert warp=='1'
        values=[round(x,3) for x in (float(t)-start,m.private/2**20,m.peak_pagefile/2**20)]
        print('SAMPLE',app,kind,i,*values,*counts,flush=True)
        if i==0:
            px=cap.read_bytes()
            print('CAPTURE',app,kind,w,h,len(px),hashlib.sha256(px).hexdigest(),flush=True)
            assert len(px)==int(w)*int(h)*4 and len(set(px))>40
        return values
    finally:
        proc.kill();proc.wait()

def compare(app,rounds):
    kinds=['baseline','candidate']
    for k in kinds:build(k,app)
    samples={k:[] for k in kinds}
    for i in range(rounds+1):
        for k in (kinds if i%2==0 else kinds[::-1]):
            r=trial(app,k,i)
            if i:samples[k].append(r)
        if i==0:
            a,b=[(root/(k+app+'.bgra')).read_bytes() for k in kinds]
            print('PIXELS',app,len(a),sum(x!=y for x,y in zip(a,b)))
            assert a==b
    for k,rows in samples.items():
        for name,col in zip(('ms','MiB','peak'),zip(*rows)):
            print('MEDIAN',app,k,name,st.median(col),min(col),max(col))

if __name__=='__main__':
    if sys.argv[1:]==['inject']:instrument()
    else:
        for app,n in [('Messages',10),('Hello',4)]:
            compare(app,n)
