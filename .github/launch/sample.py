import io,json,os,re,statistics,subprocess,time
from pathlib import Path
from PIL import Image,ImageChops
out=Path('results')

def cmd(*args):
    return subprocess.check_output(args,timeout=30).decode().strip()
def sh(*args):
    return cmd('adb','shell',*args)
def snap(name):
    im=Image.open(io.BytesIO(subprocess.check_output(['adb','exec-out','screencap','-p'],timeout=10))).convert('RGB')
    im.save(out/(name+'.png'))
    return im

names=['base','aarch64','renderx86_64','editor','x86_64','renderaarch64','demand']
for name in names:
    print(name,re.findall(r'primaryCpuAbi=\S+',sh('dumpsys','package','org.launch.'+name)))
rows=[]
for n in range(-1,6):
    order=names[::(-1 if n%2 else 1)]
    rot=(n//2)%len(order)
    for name in order[rot:]+order[:rot]:
        pkg='org.launch.'+name
        cmd('adb','logcat','-c')
        time.sleep(.45)
        start=time.perf_counter()
        result=sh('read uptime rest < /proc/uptime; echo $uptime; am start -W -n '+pkg+'/app.notes.Main')
        elapsed=time.perf_counter()-start
        time.sleep(max(0,5.8-elapsed))
        log=cmd('adb','logcat','-d','-s','OTrace:I','*:S')
        suffix=f'{name}-{n}'
        (out/(suffix+'.txt')).write_text(result+'\n'+log)
        if 'present ' not in log:
            print(result, log)
            print(cmd('adb','logcat','-d','-s','AndroidRuntime:E','OTrace:E','*:S')[-2000:])
            raise ValueError('missing present')
        t={'start':float(result.splitlines()[0])*1000}
        for stage,instant in re.findall(r'OTrace\s*:\s*(\w+) (\d+)',log):
            if name.startswith("render") and stage in t:
                stage += "2" if stage+"2" not in t else "3"
            t.setdefault(stage,int(instant)/1e6)
        info=sh('dumpsys','meminfo',pkg)
        (out/(suffix+'.mem')).write_text(info)
        mem=int(re.search(r'TOTAL PSS:\s*(\d+)',info)[1])/1024
        rss=int(re.search(r'TOTAL RSS:\s*(\d+)',info)[1])/1024
        am=int(re.search(r'TotalTime: (\d+)',result)[1])
        if n==-1:
            im=snap(name)
            if name in ('base','editor','demand'):
                sh('input','tap','86','106')
                time.sleep(1)
                snap(name+'-list')
            else:
                r,g,b=im.getpixel((360,720))
                assert r<g<b and b>150
        sh('am','force-stop',pkg)
        row=dict(app=name,n=n,am=am,ms=round(t['present']-t['process'],2),pss=round(mem,3),rss=round(rss,3),
                 trace={k:round(v-t['process'],3) for k,v in t.items()})
        with (out/'points.jsonl').open('a') as f:
            print(json.dumps(row),file=f)
        print(row)
        if n>=0: rows.append(row)
for name in names:
    print(name,{key:statistics.median(r[key] for r in rows if r['app']==name) for key in ['am','ms','pss','rss']})
for suffix in ['', '-list']:
    a,b=[Image.open(out/(n+suffix+'.png')).crop((0,55,720,1360)) for n in ['base','editor']]
    print(suffix,ImageChops.difference(a,b).getbbox())
    assert ImageChops.difference(a,b).getbbox() is None
