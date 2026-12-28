import sys,hashlib,shutil
from pathlib import Path
sys.path.insert(0,'candidate/hosts/windows')
import stock
stock.native.toolchain()
for src in ['headless.c','atlas.c']:
    pixels=[]
    for k in ('baseline','candidate'):
        ui=Path(k).resolve()/'scratch/pkg/ui'
        shutil.copyfile(src,ui/'win/judge.c')
        stock.compile_judge(ui)
        out=ui/'glyph.bgra'
        stock.run(ui/'judge.exe',out,cwd=ui/'win',timeout=100)
        pixels.append(out.read_bytes())
        print('GLYPHS',src,k,len(pixels[-1]),hashlib.sha256(pixels[-1]).hexdigest())
    assert pixels[0]==pixels[1] and len(pixels[0])==57671680
