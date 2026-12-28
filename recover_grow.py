from pathlib import Path
import sys,re,shutil
sys.path.insert(0,'candidate/hosts/windows')
import stock as s
s.native.toolchain()
pins=dict(re.findall(r"^(\w+)=(\S+)$",(s.ROOT/"tools/downloads").read_text(),re.M))
rev=pins['rev']
source=s.ROOT/'source.tgz'
s.native.fetch(source,f'https://codeload.github.com/anomalyco/blood/tar.gz/{rev}',pins['source_sha'])
tree=s.ROOT/'fault'
s.extract(source,rev,tree)
s.apply_patches(tree)
ui=tree/'pkg/ui'
src=ui/'win/d3d12_win.c'
shutil.copyfile('headless.c',ui/'win/judge.c')
s.compile_judge(ui)
expected=ui/'expected.bgra'
s.run(ui/'judge.exe',expected,cwd=ui,timeout=90)
text=src.read_text()
text=text.replace('static bool ensure_draw_pipelines(', 'int fault;\nstatic bool ensure_draw_pipelines(')
text=text.replace('ID3D12Resource *up = create_buffer(dev, D3D12_HEAP_TYPE_UPLOAD, bytes,','if (fault==1) { fault=0; return false; }\n    ID3D12Resource *up = create_buffer(dev, D3D12_HEAP_TYPE_UPLOAD, bytes,')
text=text.replace('DXGI_FORMAT format = ct ?', 'if (!ct && fault==2) { fault=0; return false; }\n    DXGI_FORMAT format = ct ?')
text=text.replace('    if (!triangles && !images) return true;','    if (!triangles && !images) return true;\n    if (fault==3) { fault=0; return false; }')
text=text.replace('    if ((g->atlas_prev || g->atlas_ct_prev)',r'''    uint64_t growth_start=now_us();
    if ((g->atlas_prev || g->atlas_ct_prev)''')
text=text.replace('    lf->ct_ready = ct_rgba', r'''    if(grow_r8)printf("GROW %u gray %u CT %llu us prepare and wait\n",g->atlas_rows,g->atlas_ct_rows,(unsigned long long)(now_us()-growth_start));
    lf->ct_ready = ct_rgba''')
src.write_text(text)
probe=Path('headless.c').read_text()
probe=probe.replace('int main(', 'extern int fault;\nint main(')
anchor='if (!ui_gpu_render(g,&q,1,NULL,0,runs,3,text,sizeof(text)-1,NULL,0,NULL,0,NULL,0,0,0)) return 4;'
assert anchor in probe
probe=probe.replace(anchor,r'''if (frame==0 && j==0) fault=1;
            if (frame==1 && j==0) fault=2;
            if (frame==75 && j==0) fault=3;
            TriInst tri={0};tri.meta[0]=UI_NO_CLIP;
            uint64_t us=ui_gpu_render(g,&q,1,&tri,fault==3,runs,3,text,sizeof(text)-1,NULL,0,NULL,0,NULL,0,0,0);
            if(!us) {
                printf("Injected failure frame=%d, fault=%d, backoff=%llu\n",frame,fault,ui_gpu_recover_backoff_us(g));
                if (fault!=0 || !ui_gpu_recover_backoff_us(g))return 10;
                q.kind=0;
                Sleep(300);
                if (!ui_gpu_render(g,&q,1,NULL,0,runs,3,text,sizeof(text)-1,NULL,0,NULL,0,NULL,0,0,0)) return 4;
            }''')
probe=probe.replace('if (ui_gpu_debug_error_count(g)) return 7;', 'printf("RECOVERED %llu\\n",ui_gpu_device_removed_count(g)); if (ui_gpu_debug_error_count(g) || ui_gpu_device_removed_count(g)!=5) return 7;')
(ui/'win/judge.c').write_text(probe)
s.compile_judge(ui)
out=ui/'fault.bgra'
s.run(ui/'judge.exe',out,cwd=ui,timeout=90)
print('FAULT_PIXELS',out.stat().st_size,s.sha256(out))
assert expected.read_bytes()==out.read_bytes() and out.stat().st_size==57671680
