import io, json, re, subprocess, time
from pathlib import Path
from PIL import Image,ImageChops

out=Path('results')
def adb(*args):
    return subprocess.check_output(['adb',*args],timeout=25,text=True)

names=['baseaarch64','fastx86_64','fastaarch64','basex86_64']
for n in range(-1,4):
    for name in names[::(-1 if n%2 else 1)]:
        pkg='org.launch.'+name
        adb('logcat','-c')
        adb('shell','am','start','-n',pkg+'/app.notes.Main')
        for i in range(4):
            begin=time.monotonic()
            while True:
                log=adb('logcat','-d','-s','OCard:I','*:S')
                if f'frame{i} ' in log:break
                if time.monotonic()-begin>10:
                    print(log)
                    raise ValueError('no frame')
                time.sleep(.15)
            if n==-1:
                time.sleep(.4)
                im=Image.open(io.BytesIO(subprocess.check_output(['adb','exec-out','screencap','-p'],timeout=10))).convert('RGB')
                im.crop((0,55,720,1360)).save(out/f'{name}-{i}.png')
        adb('shell','am','force-stop',pkg)
        row=dict(app=name,n=n,**{k:int(v)/1000 for k,v in re.findall(r'OCard\s*:\s*(\w+) (\d+)',log)})
        print(row)
        with (out/'card.jsonl').open('a') as f: print(json.dumps(row),file=f)
for arch in ['aarch64','x86_64']:
    images=[Image.open(out/f'base{arch}-{i}.png') for i in range(4)]
    assert images[0].getextrema()[0][1]>240
    for i in [1,2]: assert ImageChops.difference(images[0],images[i]).getbbox()
    assert ImageChops.difference(images[0],images[3]).getbbox() is None
    for i,reference in enumerate(images):
        actual=Image.open(out/f'fast{arch}-{i}.png')
        assert ImageChops.difference(reference,actual).getbbox() is None,(i,arch)
