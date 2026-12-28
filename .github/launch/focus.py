import io,subprocess,time
from pathlib import Path
from PIL import Image,ImageChops

out=Path("results")
def sh(cmd):
    subprocess.run(['adb','shell',cmd],timeout=20,check=True)

def capture(label):
    data=subprocess.check_output(['adb','exec-out','screencap','-p'],timeout=10)
    image=Image.open(io.BytesIO(data)).convert("RGB").crop((0,77,720,1360))
    image.save(out/(label+'.png'))
    return image

refs={}
for n in range(5):
    for name in (['base','editor'] if n%2==0 else ['editor','base']):
        key=f'{name}-{n}'
        pkg='org.launch.'+name
        sh('am start -W -n '+pkg+'/app.notes.Main')
        time.sleep(1.6)
        sh('input tap 86 106')
        time.sleep(1.2)
        listing=capture(key+'-list')
        sh('input tap 100 204')
        transition=capture(key+'-transition')
        time.sleep(3.5)
        empty=capture(key+'-empty')
        sh('input text 1000')
        time.sleep(1.5)
        typed=capture(key+'-typed')
        for state,image in [('list',listing),('empty',empty),('typed',typed)]:
            ref=refs.setdefault(state,image)
            print(key,state,ImageChops.difference(image,ref).getbbox())
        sh('am force-stop '+pkg)
        time.sleep(.5)
