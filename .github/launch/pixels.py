import io, json, re, statistics, subprocess, time
from pathlib import Path
from PIL import Image, ImageChops, ImageStat

out=Path('results')
def sh(command):
    return subprocess.check_output(['adb','shell',command],timeout=20,text=True).strip()

def screen():
    image=Image.open(io.BytesIO(subprocess.check_output(['adb','exec-out','screencap','-p'],timeout=10))).convert('RGB')
    assert image.size==(720,1440)
    return image

def app(im):
    return im.crop((0,55,720,1360))

def crop(im):
    return im.resize((240,480)).crop((0,33,240,200))

def diff(a,b):
    return sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3

def wait_for(reference):
    end=time.monotonic()+10
    while time.monotonic()<end:
        image=screen()
        if diff(crop(image),crop(reference))<threshold:
            return image
    image.save(out/'timeout.png')
    raise RuntimeError('no match')

def start(name,wait=False):
    return sh('/data/local/tmp/launch-clock && am start '+('-W ' if wait else '')+'-n org.launch.'+name+'/app.notes.Main')

def stop(name):
    sh('am force-stop org.launch.'+name)
    time.sleep(.85)

def check(name,phase,ref=None):
    im=screen()
    im.save(out/(name+'-'+phase+'.png'))
    if ref is not None:
        assert not ImageChops.difference(app(im),app(ref)).getbbox(), phase
    return im

def event(name):
    surface=[x for x in sh('dumpsys SurfaceFlinger --list').splitlines() if ('SurfaceView' in x and 'org.launch.'+name in x)]
    data=''
    first=None
    for label in surface:
        label=label.removeprefix('RequestedLayerState{').split(" parentId=")[0].rstrip('}')
        if "'" in label: raise ValueError(label)
        raw=sh("dumpsys SurfaceFlinger --latency '"+label+"'")
        data+=label+'\n'+raw+'\n'
        for line in raw.splitlines()[1:]:
            nums=line.split()
            if len(nums)==3 and nums[1].isdigit():
                actual=int(nums[1])
                if 0<actual<2**63-1:
                    first=min(first or actual,actual)
    return first,data

names=['base','editor']
editor=listing=None
for name in names:
    start(name,True)
    time.sleep(4)
    editor=check(name,'editor',editor)
    assert min(ImageStat.Stat(crop(editor)).stddev)>8
    sh('input tap 86 106')
    time.sleep(2)
    listing=check(name,'list',listing)
    sh('input tap 100 204')
    time.sleep(2)
    check(name,'keyboard')
    stop(name)

threshold=diff(crop(editor),crop(listing))*.15
assert threshold>.15
rows=[]
for n in range(10):
    order=names[::(-1 if n%2 else 1)]
    for name in order:
        begin=time.monotonic()
        start(name)
        im=wait_for(editor)
        visible=time.monotonic()
        sh('input tap 86 106')
        listed=wait_for(listing)
        confirm=time.monotonic()
        im.save(out/f'{name}-{n}-editor.png')
        listed.save(out/f'{name}-{n}-list.png')
        assert not ImageChops.difference(app(im),app(editor)).getbbox()
        assert not ImageChops.difference(app(listed),app(listing)).getbbox()
        tap=time.monotonic()
        sh('input tap 100 204')
        while True:
            kb=screen()
            if min(ImageStat.Stat(kb.crop((0,1040,720,1340))).stddev)>25:break
            if time.monotonic()-tap>10:raise ValueError("no keyboard")
        first_input=round((time.monotonic()-tap)*1000)
        kb.save(out/f'{name}-{n}-keyboard.png')
        time.sleep(1.5)
        after=sh('dumpsys meminfo org.launch.'+name)
        (out/f'{name}-{n}.focused').write_text(after)
        stop(name)
        result=start(name,True)
        time.sleep(5)
        mem=sh('dumpsys meminfo org.launch.'+name)
        first,data=event(name)
        (out/f'{name}-{n}.txt').write_text(result+'\n'+mem+'\n'+data)
        check(name,'idle',editor)
        stop(name)
        sf=first/1e6-float(result.splitlines()[0])*1000 if first else None
        am=int(re.search(r'TotalTime: (\d+)',result)[1])
        pss=int(re.search(r'TOTAL PSS:\s*(\d+)',mem)[1])/1024
        rss=int(re.search(r'TOTAL RSS:\s*(\d+)',mem)[1])/1024
        row=dict(app=name,n=n,editor=round((visible-begin)*1000),confirm=round((confirm-begin)*1000),
                 first_input=first_input,after=int(re.search(r'TOTAL PSS:\s*(\d+)',after)[1])/1024,
                 sf=round(sf,2) if sf else None,am=am,pss=round(pss,3),rss=round(rss,3))
        print(row)
        rows.append(row)
        with (out/'pixels.jsonl').open('a') as f:
            print(json.dumps(row),file=f)
for name in names:
    print(name,{k:statistics.median(r[k] for r in rows if r['app']==name) for k in ['editor','confirm','am','pss','rss']})
blank=None
for n in range(-1,5):
    for variant in names[::(-1 if n%2 else 1)]:
        name=variant+'blank'
        start(name,True)
        time.sleep(5)
        mem=sh('dumpsys meminfo org.launch.'+name)
        (out/f'{name}-{n}.txt').write_text(mem)
        blank=check(name,'blank',blank)
        assert min(ImageStat.Stat(app(blank)).stddev)>8
        stop(name)
        row=dict(app=variant,n=n,pss=int(re.search(r'TOTAL PSS:\s*(\d+)',mem)[1])/1024,rss=int(re.search(r'TOTAL RSS:\s*(\d+)',mem)[1])/1024)
        print('blank',row)
        with (out/'blank.jsonl').open('a') as f:
            print(json.dumps(row),file=f)
for name in names:
    start(name,True)
    time.sleep(2)
    sh('input tap 86 106')
    wait_for(listing)
    sh('input tap 100 204')
    time.sleep(1)
    sh('input text 1000')
    time.sleep(1)
    check(name,'typed')
    sh('input tap 100 308')
    time.sleep(1)
    sh('input tap 135 465')
    time.sleep(1)
    sh('input text zebra')
    time.sleep(1)
    sh('input tap 644 106')
    time.sleep(2)
    check(name,'saved')
    stop(name)
    start(name,True)
    time.sleep(2)
    check(name,'reopen')
    stop(name)
