import os, sys, time, subprocess as sp, shutil
from pathlib import Path as P

def run(*args,**kwargs):
    sp.run(args,check=True,**kwargs)

def inject():
    win=P('../pkg/ui/win')
    hdr=P(__file__).resolve().parent/'commit_trace.h'
    def tags(path,seq):
        p=win/path
        s=p.read_text()
        for needle, name in seq:
            i = s.index(needle)
            j = s.rfind('\n',0,i)+1 if not name.startswith('+') else s.index('\n',i)+1
            s=s[:j]+'    PROBE("'+name.strip('+')+'");\n'+s[j:]
        i=s.index('\n',s.index('#include "ui_win.h"'))+1
        p.write_text(s[:i]+'#include "'+hdr.as_posix()+'"\n'+s[i:])
    tags('shell_win.c',[('WinShell *s = calloc','shell'),('HWND hwnd = CreateWindowExW(', 'window'),
        ('if (sync_dcomp_swapchain(s)) {','+sync_dcomp'), ('ok = init_windowed_surface(s);','+surface'),
        ('uint64_t handle = ui_host_table_alloc','uia'), ('ShowWindow(show_hwnd,','+show'),('UpdateWindow(pub_s->hwnd);','+update'),
        ('    return handle;\n}\n\nstatic void close_shell_deferred','opened'),
        ('uint64_t us = ui_gpu_render','layout')])
    p=win/'shell_win.c'
    s=p.read_text()
    for f in ('blood_ui_poll_live','blood_ui_poll','blood_ui_measure_text','blood_ui_present_frame','blood_ui_register_face'):
        if f+'(' not in s:continue
        i=s.index('{',s.index(f+'('))+1
        s=s[:i]+'\n    PROBE("'+f+'");'+s[i:]
    p.write_text(s)
    tags('text_win.c',[('HRESULT hr = DWriteCreateFactory','scratch')])
    demand='grow_ring_slot(' in (win/'d3d12_win.c').read_text()
    tags('d3d12_win.c',[
        ('UiGpu *g = calloc','gpu'), ('g->text     = ui_text_create','cpu_arrays'),('g->shared   = shared_acquire','directwrite'),
        ('if (FAILED(hr) || !s->queue || !shared_create_pipelines','device'),
        ('s->quad_pso     = make_pso','root'), ('s->vibrancy_pso = make_pso','quad'),
        *([('s->glyph_pso    = make_pso','vibrancy')] if demand else [('s->tri_pso      = make_pso','vibrancy'),('s->glyph_pso    = make_pso','tri')]),
        ('s->glyph_ct_pso = make_pso','glyph'), ('s->stroke_pso   = make_pso','glyph_ct'),
        *([('s->dcomp_pso    = make_pso_ex','stroke')] if demand else [('s->image_pso    = make_pso','stroke'), ('s->dcomp_pso    = make_pso_ex','image')]),
        ('// 1. Tightly bounded SRV heap','dcomp'), ('// 2. Fence + command','descriptors'), ('(void)ID3D12GraphicsCommandList_Close(g->cmd);','+fence_allocs'),
        *([('g->atlas_rows = 128u;','images'),('    // Slot ri is now GPU-idle','ring')] if demand else [('g->ring_gpu = ID3D12Resource','+ring'), ('// 4. R8 2048x2048','images')]), ('// 5. Dummy','r8'),
        ('return configure_targets(g);','dummy'), ('    return g;','targets'),('uint32_t base_g = shape_layer','pre_shape'),
        ('uint32_t upload_cn = cn','shaping'), ('// Upload dirty glyph atlas','pre_uploads'), ('if (grow_ct && !replace_' if demand else 'if (g->atlas_ct_prev &&','staging'),
        ('if (need_r8) {','ct_texture'), ('encode_scene_pass(g, g->cmd, scene_rtv','+encoded'),
        ('HRESULT phr = IDXGISwapChain3_Present','submitted'),('HRESULT phr = IDXGISwapChain3_Present','+presented')])
    p=win/'d3d12_win.c'
    s=p.read_text()
    i=s.index('    lf->ct_ready = ct_rgba')
    p.write_text(s[:i]+r'''
    if(g->frame_ix==1) {
        uint32_t nv=0;for(uint32_t i=0;i<qn;i++) nv+=g->quads[i].kind==1;
        FILE *out=fopen(getenv("TRACE"),"a");
        fprintf(out,"COUNTS %u %u %u %u %u %u %u %u %u\n",qn,nv,tn,in_n,sn,cn,base_g+ov_g+base_ig+ov_ig,g->surf.kind,g->shared->is_warp);
''' + (r'''        fprintf(out,"COUNTS R8 %u CT %u ring_capacity %u %u %u %u %u ring_bytes %llu\n",g->atlas_rows,g->atlas_ct_rows,slot->cap[0],slot->cap[1],slot->cap[2],slot->cap[3],slot->cap[4],(unsigned long long)align_up_any(slot->off[4]+slot->cap[4]*sizeof(StrokeInst),RING_ALIGN));
''' if demand else '')+r'''        fclose(out);
    }
''' +s[i:])

def build(app):
    pkg=P('hosts/windows/package.sh')
    old=pkg.read_text()
    needle='if [[ -n ${APP_LOCK:-} ]]'
    assert needle in old
    pkg.write_text(old.replace(needle,'python -X utf8 "../../../../commit_trace.py" inject\n'+needle))
    try:
        run(sys.executable,'-X','utf8','hosts/windows/native.py','release','--app','examples/messages' if app=='Messages' else 'tools/blank')
    finally:
        pkg.write_text(old)
    exe=P('.oneg/windows/release')/app.lower()/(app+'.exe')
    shutil.copy2(exe,app+'.exe')
    pe=exe.read_bytes()
    off=int.from_bytes(pe[60:64],'little')+24
    print(app,'stack reserve, stack commit, heap reserve, heap commit', [int.from_bytes(pe[off+i:off+i+8],'little') for i in (72,80,88,96)])

def trial(app):
    import psutil
    trace=P('events').resolve()
    trace.write_text('')
    start=time.perf_counter()*1000
    proc=sp.Popen([P(app+'.exe').resolve()],env=dict(os.environ,TRACE=str(trace)))
    try:
        p=psutil.Process(proc.pid)
        time.sleep(2)
        m=p.memory_info()
        assert proc.poll() is None
        events=trace.read_text().splitlines()
        last,prev=0,start
        for row in events:
            if row.startswith('COUNTS '):
                print('FRAME',app,row)
                continue
            name,t,mem,peak,*rest=row.split()
            t,mem=float(t),int(mem)
            print('DELTA',app,name,round(t-prev,2),round((mem-last)/2**20,3),round(mem/2**20,3),round(int(peak)/2**20,3),*rest)
            last,prev=mem,t
        print('ROW',app,round(m.private/2**20,3),round(m.peak_pagefile/2**20,3),flush=True)
        assert any(e.startswith('presented ') for e in events)
    finally:
        proc.kill();proc.wait()

if __name__=='__main__':
    if len(sys.argv)>1:
        inject()
    else:
        for a in ('Messages',):
            build(a)
            for i in range(3):
                trial(a)
