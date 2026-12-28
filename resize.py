import ctypes as c,ctypes.wintypes as w,subprocess as sp,hashlib,os,time,sys
from pathlib import Path as P
import paired
root=P.cwd()
os.environ['RESIZE']='1'
user=c.WinDLL('user32')
user.GetWindowThreadProcessId.argtypes=[w.HWND,c.POINTER(w.DWORD)]
user.GetClientRect.argtypes=[w.HWND,c.POINTER(w.RECT)]
user.GetWindowRect.argtypes=[w.HWND,c.POINTER(w.RECT)]
user.SetWindowPos.argtypes=[w.HWND,w.HWND,c.c_int,c.c_int,c.c_int,c.c_int,w.UINT]
callback=c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
user.EnumWindows.argtypes=[callback,w.LPARAM]
def windows(pid):
    found=[]
    @callback
    def visitor(hwnd,_):
        who=w.DWORD()
        user.GetWindowThreadProcessId(hwnd,c.byref(who))
        if who.value==pid:
            rc=w.RECT()
            user.GetClientRect(hwnd,c.byref(rc))
            if rc.right>=700 and rc.bottom>=500:found.append(hwnd)
        return True
    user.EnumWindows(visitor,0)
    return found
def resize(app,k):
    dest=root/(app+k)
    dest.mkdir()
    log=dest/'events'
    live=dest/'live'
    proc=sp.Popen([root/(k+app+'.exe')],cwd=dest,env=dict(os.environ,TRACE=str(log),CAPTURE='snap',LIVE='live'))
    try:
        for _ in range(200):
            time.sleep(.05)
            assert proc.poll() is None
            if log.exists() and (found:=windows(proc.pid)):break
        else:raise RuntimeError('window missing')
        time.sleep(.7)
        hwnd=found[0]
        a,b=w.RECT(),w.RECT()
        user.GetWindowRect(hwnd,c.byref(a)); user.GetClientRect(hwnd,c.byref(b))
        dx,dy=a.right-a.left-b.right,a.bottom-a.top-b.bottom
        for iw,ih in [(810,690),(980,630),(675,505),(850,580),(900,600)]:
            assert user.SetWindowPos(hwnd,None,0,0,iw+dx,ih+dy,22)
            time.sleep(.55)
            assert proc.poll() is None
            user.GetClientRect(hwnd,c.byref(b))
            assert (b.right,b.bottom)==(iw,ih),(b.right,b.bottom)
            out=dest/f'{iw}x{ih}'
            assert out.stat().st_size==iw*ih*4
            print('RESIZED',app,k,out.name,hashlib.sha256(out.read_bytes()).hexdigest())
        lines=live.read_text().splitlines() if live.exists() else []
        print('LIVE',app,k,len(lines),lines[:16])
        return len(lines)
    finally:
        proc.kill()
        proc.wait()
for app in ('Hello','Messages'):
    counts=[]
    for k in ('baseline','candidate'):
        paired.build(k,app)
        counts.append(resize(app,k))
    assert bool(counts[0])==bool(counts[1])
    if app=='Hello': assert min(counts)>2
    for file in (root/(app+'baseline')).glob('*x*'):
        a,b=file.read_bytes(),(root/(app+'candidate')/file.name).read_bytes()
        print('RESIZE_DIFF',app,file.name,len(a),sum(x!=y for x,y in zip(a,b)))
        assert a==b
