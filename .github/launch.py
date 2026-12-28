import io, json, os, re, subprocess, time
from pathlib import Path
from PIL import Image, ImageChops, ImageStat

ios = 'SIM' in os.environ
host = ['xcrun','simctl'] if ios else ['adb','shell']
out = Path('output')
apps = json.loads(Path('apps.json').read_text())

def run(*args):
    return subprocess.check_output(args, stderr=subprocess.PIPE, timeout=150).decode().strip()

def screen():
    if ios:
        run(*host,'io','booted','screenshot','frame.png')
        return Image.open('frame.png').convert('RGB')
    cmd = ['adb','exec-out','screencap','-p']
    return Image.open(io.BytesIO(subprocess.check_output(cmd, stderr=subprocess.DEVNULL,timeout=10))).convert('RGB')

def tap(x,y):
    if ios:
        run('./axe','tap','-x',str(x),'-y',str(y),'--udid',os.environ['SIM'])
    else:
        run(*host,'input','tap',str(x),str(y))

def type_text(text):
    if ios:
        run('./axe','type',text,'--udid',os.environ['SIM'])
    else:
        for char in text:
            run(*host,'input','text',char)
            time.sleep(0.35)
    time.sleep(1)

def verify():
    search_y,row_y,save_x=apps[name][3:]
    start()
    time.sleep(5)
    for phase,term in [('search','1000'),('reopened','zebra')]:
        tap(x,y)
        time.sleep(1)
        tap(100,search_y)
        time.sleep(1)
        type_text(term)
        screen().save(out/f'{name}-{phase}.png')
        if phase=='search':
            tap(100,row_y)
            time.sleep(1)
            tap(135,260 if ios else 465)
            time.sleep(1)
            type_text('zebra')
            tap(save_x,y)
            time.sleep(2)
            screen().save(out/f'{name}-saved.png')
            stop()
            start()
            time.sleep(5)
    stop()

def start():
    if ios:
        return run(*host,'launch','booted',pkg).split()[-1]
    run(*host,'am','start','-n',component)

def stop():
    if ios:
        run(*host,'terminate','booted',pkg)
    else:
        run(*host,'am','force-stop',pkg)
    time.sleep(1)

def crop(image):
    return image.resize((240,480)).crop((0,33,240,200))

def diff(a,b):
    return sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3

def memory(pid):
    if ios:
        return int(run('ps','-o','rss=','-p',pid))
    pid=run(*host,'pidof',pkg)
    info=run(*host,'dumpsys','meminfo',pid)
    return int(re.search(r'TOTAL PSS:\s*(\d+)',info)[1])

refs={}
counts={n:0 for n in apps}
for trial in range(-2,13):
    names=list(apps)
    for name in names[trial%len(names):]+names[:trial%len(names)]:
        pkg,x,y=apps[name][:3]
        try:
            if not ios:
                component=run(*host,'cmd','package','resolve-activity','--brief',pkg).splitlines()[-1]
            if ios:
                if counts[name]>=8 or (trial<0 and name in refs):
                    continue
                begin=time.monotonic()
                pid=start()
                if name not in refs:
                    time.sleep(8)
                    image=screen()
                    while min(ImageStat.Stat(crop(image)).stddev)<8:
                        if time.monotonic()-begin>100:
                            raise ValueError('blank reference')
                        time.sleep(2)
                        image=screen()
                    time.sleep(3)
                    image=screen()
                    assert min(ImageStat.Stat(crop(image)).stddev)>=8
                    image.save(out/f'{name}-editor.png')
                    refs[name]=crop(image)
                else:
                    while True:
                        image=screen()
                        if diff(crop(image),refs[name]) < 0.65:
                            break
                        if time.monotonic()-begin>75:
                            image.save(out/f'{name}-timeout.png')
                            raise ValueError('no editor')
                    visible=time.monotonic()-begin
                    time.sleep(5)
                    mem=memory(pid)
                    image.save(out/f'{name}-{trial}.png')
                    with (out/'measure.jsonl').open('a') as f:
                        print(json.dumps([name,trial,visible,0,mem]),file=f)
                    counts[name]+=1
                stop()
                continue
            if trial < 0:
                start()
                time.sleep(6)
                editor=screen()
                editor.save(out/f'{name}-editor.png')
                tap(x,y)
                time.sleep(2)
                listing=screen()
                if ios and name=='tauri' and diff(crop(editor),crop(listing)) < 1:
                    y=36
                    apps[name][2:5]=[36,36,96]
                    tap(x,y)
                    time.sleep(1)
                    listing=screen()
                listing.save(out/f'{name}-list.png')
                stop()
                refs[name]=crop(editor),crop(listing)
                continue
            editor,listing=refs[name]
            threshold=diff(editor,listing)*0.15
            if threshold < 0.15:
                continue
            begin=time.monotonic()
            start()
            while time.monotonic()-begin<14:
                image=screen()
                if diff(crop(image),editor) < threshold:
                    visible=time.monotonic()-begin
                    tap(x,y)
                    for _ in range(4):
                        image=screen()
                        if diff(crop(image),listing)<threshold:
                            break
                    else:
                        continue
                    elapsed=time.monotonic()-begin
                    break
            else:
                image.save(out/f'{name}-timeout.png')
                raise ValueError('no confirmed list')
            stop()
            pid=start()
            time.sleep(5)
            mem=memory(pid)
            if trial==0:
                screen().save(out/f'{name}-idle.png')
            stop()
            with (out/'measure.jsonl').open('a') as f:
                print(json.dumps([name,trial,visible,elapsed,mem]),file=f)
        except Exception as e:
            print(name,trial,type(e).__name__,getattr(e,'cmd',[])[:2],flush=True)
            if getattr(e,'stderr',None):
                text=re.sub(r'[\da-fA-F-]{24,}|/[^ ]+','...',e.stderr.decode(errors='replace'))
                print(text[:260])
            try: stop()
            except Exception: pass
