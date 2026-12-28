import stock as s,re,sys,os
from pathlib import Path
s.native.toolchain()
pins=dict(re.findall(r"^(\w+)=(\S+)$",Path("tools/downloads").read_text(),re.M))
rev=pins['rev']
source=s.ROOT/'source.tgz'
s.run('curl.exe','-fsSL','--retry','3',f'https://codeload.github.com/anomalyco/blood/tar.gz/{rev}','-o',source)
assert s.sha256(source)==pins['source_sha']
tree=s.ROOT/'removal'
s.extract(source,rev,tree)
s.apply_patches(tree)
ui=tree/'pkg/ui'
gpu=ui/'win/d3d12_win.c'
gpu.write_text(gpu.read_text()+r'''
bool remove_now(UiGpu *g) {
    ID3D12Device5 *dev = NULL;
    if (!g->atlas_ct_tex || FAILED(ID3D12Device_QueryInterface(g->shared->device, &IID_ID3D12Device5, (void**)&dev))) return false;
    printf("ClearType texture present before removal\n");
    ID3D12Device5_RemoveDevice(dev);
    ID3D12Device5_Release(dev);
    HRESULT reason = ID3D12Device_GetDeviceRemovedReason(g->shared->device);
    printf("Removed reason: 0x%08lx\n", (unsigned long)reason);
    return FAILED(reason);
}
''')
smoke=ui/'win/smoke_win.c'
src=smoke.read_text()
i=src.index('if (ui_gpu_recover_device_removed(ga))')
j=src.index('// PUA / icon-font',i)
smoke.write_text(src[:i]+r'''
        extern bool remove_now(UiGpu *);
        if (getenv("SINGLE")) { ui_gpu_destroy(gc); ui_gpu_destroy(gov); }
        if (!iso_ok || !remove_now(ga)) return false;
        for (int n=0; n<80; ++n) {
            if (!getenv("SINGLE") && (!getenv("IDLE") || n >= 20)) {
                (void)ui_gpu_render(gc, &qc, 1u, NULL, 0u, &rc, 1u, (const uint8_t *)sample, slen, NULL, 0u, NULL, 0u, NULL, 0u, 0.0f, 0u);
                (void)ui_gpu_render(gov, qs, 2u, NULL, 0u, rs, 2u, (const uint8_t *)sample, slen, NULL, 0u, NULL, 0u, NULL, 0u, 0.0f, 0u);
            }
            (void)ui_gpu_render(ga, qs, 2u, NULL, 0u, rs, 2u, (const uint8_t *)sample, slen, NULL, 0u, NULL, 0u, NULL, 0u, 0.0f, 0u);
            printf("attempt %d, removals %llu, backoff %llu\n",n+1,ui_gpu_device_removed_count(ga),ui_gpu_recover_backoff_us(ga));
            if (ui_gpu_read_pixels(ga, px2, nbytes) == nbytes && ui_gpu_test_has_ct_atlas(ga)) {
                bool same = memcmp(px, px2, nbytes) == 0;
                printf("attempt %d, recovery count %llu, %zu bytes identical %d\n",n+1,ui_gpu_device_removed_count(ga),nbytes,same);
                return same && ui_gpu_device_removed_count(ga) >= 1;
            }
            Sleep(100);
        }
        return false;
''' +src[j:])
s.driver(ui,['test_cleartype_render(true)'])
s.compile_judge(ui)
for mode in ['single','active peers','idle peers for 2 seconds']:
    print(mode)
    env=os.environ.copy()
    if mode=='single':env['SINGLE']='1'
    if mode.startswith('idle'):env['IDLE']='1'
    s.run(ui/'judge.exe','0',cwd=ui,timeout=90,env=env)
