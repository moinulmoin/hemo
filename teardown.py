from pathlib import Path as P
import os,sys,subprocess as sp,re,collections
root=P(__file__).resolve().parent
kinds=['stock','baseline','candidate']
def build(k):
    sys.path.insert(0,str(P('hosts/windows').resolve()))
    import stock as s
    s.native.toolchain()
    pins=dict(re.findall(r"^(\w+)=(\S+)$",P("tools/downloads").read_text(),re.M))
    rev=pins['rev']
    source=root/'source.tgz'
    s.native.fetch(source,f'https://codeload.github.com/anomalyco/blood/tar.gz/{rev}',pins['source_sha'])
    tree=s.ROOT/('check-'+k)
    s.extract(source,rev,tree)
    if k!='stock':s.apply_patches(tree)
    ui=tree/'pkg/ui'
    s.instrument(ui)
    gpu=ui/'win/d3d12_win.c'
    text=gpu.read_text()
    a=text.index('static void shared_destroy(')
    b=text.index('free(s);',a)
    chunk=re.sub(r'    COM_RELEASE\(s->(\w+)\);',r'    puts("RELEASE \1"); COM_RELEASE(s->\1);',text[a:b])
    gpu.write_text(text[:a]+chunk+text[b:])
    s.driver(ui,['test_cleartype_render(true)'])
    s.compile_judge(ui)
if len(sys.argv)>1:
    build(sys.argv[1])
else:
    paths={k:root/('baseline' if k=='stock' else k) for k in kinds}
    for k in kinds:sp.run([sys.executable,'-X','utf8',P(__file__).resolve(),k],cwd=paths[k],check=True)
    results=collections.Counter()
    for i in range(3):
        for k in kinds[i%3:]+kinds[:i%3]:
            ui=paths[k]/('check-'+k)/'pkg/ui'
            try:
                proc=sp.run([ui/'judge.exe','0'],stdout=sp.PIPE,stderr=sp.STDOUT,cwd=ui,timeout=25)
                if proc.returncode:print(proc.stdout.decode());sys.exit(1)
                status='success'
            except sp.TimeoutExpired as e:
                s=e.stdout.decode()
                print('HANG',k,'DComp' if 'DESTROY ct-dcomp' in s else 'other',s.splitlines()[-16:])
                status=s.splitlines()[-1]
            results[k,status]+=1
            print('TEARDOWN',k,i,status)
    print('RESULTS',results)
