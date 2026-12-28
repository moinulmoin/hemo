import os, subprocess as sp, sys, hashlib, statistics, re
from pathlib import Path as P

def compile_test(kind):
    sys.path.insert(0,str(P('hosts/windows').resolve()))
    import stock as s
    s.native.toolchain()
    pins=dict(re.findall(r"^(\w+)=(\S+)$",P("tools/downloads").read_text(),re.M))
    rev=pins['rev']
    source=(s.ROOT/'../source.tgz').resolve()
    s.native.fetch(source,f'https://codeload.github.com/anomalyco/blood/tar.gz/{rev}',pins['source_sha'])
    tree=s.ROOT/'scratch'
    s.extract(source,rev,tree)
    s.apply_patches(tree)
    ui=tree/'pkg/ui'
    smoke=(ui/'win/smoke_win.c').read_text()
    i=smoke.index('    const uint32_t W = ',smoke.index('static bool test_odd_width_257x193('))
    j=smoke.index('    ui_gpu_render(g, quads, 7u,',i)
    sample=P(__file__).with_name('first_draw.c').read_text()
    fixture=smoke[i:j]
    if os.getenv('HWND'):
        gpu=ui/'win/d3d12_win.c'
        src=gpu.read_text()
        if 'ensure_draw_pipelines(' in src:
            src=src.replace('    if (!ensure_draw_pipelines(g->shared, g->quads, qn, tn, in_n) ||', '''    uint64_t lazy_t = now_us();
    bool ok_lazy=ensure_draw_pipelines(g->shared, g->quads, qn, tn, in_n);
    uint64_t lazy_us=now_us()-lazy_t;
    if (!ok_lazy ||''')
            src=src.replace('    uint64_t t1 = now_us();\\n    if (g->headless'.replace('\\n','\n'),r'''    if(g->frame_ix==6u)printf("LAZY %llu us\n",(unsigned long long)lazy_us);
    uint64_t t1 = now_us();
    if (g->headless''')
            gpu.write_text(src)
        fixture=fixture.replace('UiWinSurface surf = { .kind = UI_WIN_SURFACE_HEADLESS, .hwnd = NULL,',
        '''HWND hwnd = CreateWindowExW(WS_EX_TOOLWINDOW, L"STATIC", L"", WS_POPUP|WS_VISIBLE, 0,0,W,H,NULL,NULL,GetModuleHandleW(NULL),NULL);
        if (!hwnd) return false;
        UiWinSurface surf = { .kind = UI_WIN_SURFACE_HWND, .hwnd = hwnd,''')
        assert 'WS_VISIBLE' in fixture
        sample=sample.replace('ui_gpu_destroy(g);','ui_gpu_destroy(g);DestroyWindow(hwnd);')
    (ui/'win/judge.c').write_text(sample.replace('FIXTURE',fixture))
    s.compile_judge(ui)

def trial(kind,action):
    ui=P(kind)/'scratch/pkg/ui'
    proc=sp.run([str((ui/'judge.exe').resolve()),str(action)],cwd=ui,timeout=60,capture_output=True,text=True)
    if proc.returncode:
        print(proc.stdout,proc.stderr)
        sys.exit(proc.returncode)
    return proc.stdout.strip()

def measure():
    kinds=['baseline','candidate']
    for k in kinds:
        sp.run([sys.executable,'-X','utf8',P(__file__).resolve(),k],cwd=k,check=True)
    for k in kinds:
        print('GROW',k,trial(k,'grow'))
    px=[(P(k)/'scratch/pkg/ui/grow.bgra').read_bytes() for k in kinds]
    print('MATCH',*[hashlib.sha256(x).hexdigest() for x in px],len(px[0]))
    assert px[0]==px[1] and len(px[0])>5_000_000
    for action in ('all','stroke','vibrancy','triangle','image'):
        observations={k:[] for k in kinds}
        for it in range(16 if os.getenv('HWND') else 8):
            for k in kinds[::1 if it%2==0 else -1]:
                line=trial(k,action)
                print('FIRST',k,action,it,line)
                samples=[float(x) for x in line.splitlines()[-1].split()[1:]]
                observations[k].append(samples)
        for k,series in observations.items():
            for n,values in zip(('first','second','repeat'), zip(*series)):
                print('DRAW',k,action,n,statistics.median(values),min(values),max(values))

if len(sys.argv)>1:compile_test(sys.argv[1])
else:measure()
