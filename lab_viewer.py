"""One borderless Surround window, fed by synchronized camera bundles only."""
import io,json,os,threading,time,urllib.request,zipfile
from lab_settings import settings
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

def monitors():
    if os.name!='nt':return []
    import ctypes
    from ctypes import wintypes
    try:ctypes.windll.user32.SetProcessDPIAware()
    except OSError:pass
    result=[]
    callback=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HANDLE,wintypes.HANDLE,ctypes.POINTER(wintypes.RECT),wintypes.LPARAM)
    def visit(handle,hdc,rect,param):
        r=rect.contents;result.append([r.left,r.top,r.right-r.left,r.bottom-r.top]);return True
    ctypes.windll.user32.EnumDisplayMonitors(0,0,callback(visit),0)
    return result

def surround_rect(rects):
    # Never choose a normal monitor merely because it is closest in size.
    exact=next((r for r in rects if r[2:]==[5760,1080]),None)
    if exact:return exact
    # Preserve the calibrated viewport on this PC's three 1920x1200 panels.
    taller=next((r for r in rects if r[2:]==[5760,1200]),None)
    return [taller[0],taller[1]+60,5760,1080] if taller else None

def preview_layout(rects):
    if os.environ.get('HONGIK_LG_PREVIEW')=='1':
        normal=[r for r in rects if r[2]<5000]
        if len(normal)!=1:raise RuntimeError('LG preview requires one independent monitor beside Surround.')
        x,y,w,h=normal[0];width=min(1600,max(16,(w-80)//16*16));height=width*3//16
        return ([x+(w-width)//2,y+max(40,(h-height)//2)],[width,height],False)
    external=next((r for r in rects if r[0]!=0 or r[1]!=0),None)
    # An external laptop monitor is not a reason to silently change 3 views
    # into a single front view. Fit the exact 16:3 preview on that monitor.
    if external:
        width=min(1920,external[2],int(external[3]*16/3));width=max(16,width//16*16);height=width*3//16
        return ([external[0]+(external[2]-width)//2,external[1]+(external[3]-height)//2],[width,height],False)
    return ([40,60],[1200,225],False)

def main():
    cfg=settings();preview=os.environ.get('HONGIK_LAB_PREVIEW')=='1';rect=surround_rect(monitors())
    if rect is None and not preview:raise RuntimeError('5760x1080 Surround not detected. Run lab display check; no off-screen window was opened.')
    os.environ['PYGAME_HIDE_SUPPORT_PROMPT']='1'
    preview_position,preview_size,center_only=preview_layout(monitors()) if preview else (None,None,False)
    os.environ['SDL_VIDEO_WINDOW_POS']=f'{preview_position[0]},{preview_position[1]}' if preview else f'{rect[0]},{rect[1]}'
    import pygame
    from display_frames import CachedFrame
    pygame.display.init();pygame.font.init();size=tuple(preview_size) if preview else tuple(cfg['display'])
    screen=pygame.display.set_mode(size,pygame.RESIZABLE if preview else pygame.NOFRAME)
    pygame.display.set_caption('Hongik Drive · Lab Surround'+(' · preview' if preview else ''))
    stop=threading.Event();lock=threading.Lock();latest=[None];last_frame=[-1];token=[''];received=[0.]
    message=pygame.font.Font(None,28).render('Waiting for live camera views',True,(235,235,235))
    from rig_indicator import RigIndicator
    speaker=RigIndicator(pygame)
    signal_until=0.
    frame_ready=threading.Event()
    def receive():
        nonlocal signal_until
        while not stop.is_set():
            try:
                with urllib.request.urlopen('http://127.0.0.1:8774/rig/bundle?after='+str(last_frame[0])+'&token='+token[0]+'&speaker='+str(int(speaker.ready)),timeout=5) as response:
                    with lock:
                        signal_until=time.monotonic()+1. if response.headers.get('X-Pass-Indicator')=='1' else 0.
                    if response.status==204:continue
                    data=response.read()
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    meta=json.loads(z.read('frame.json'));frame=meta['frame'];parts=[z.read(v+'.jpg') for v in ('left','center','right')]
                with lock:latest[0]=parts;last_frame[0]=frame;token[0]=meta['token'];received[0]=time.monotonic();frame_ready.set()
            except (OSError,ValueError,zipfile.BadZipFile,KeyError):
                stop.wait(.5)
    threading.Thread(target=receive,daemon=True).start();caches=[CachedFrame() for _ in range(3)];clock=pygame.time.Clock()
    last_view=None
    raise_token='';raise_check=0.
    workers=ThreadPoolExecutor(max_workers=3,thread_name_prefix='camera-display')
    try:
        while not stop.is_set():
            if time.monotonic()>=raise_check:
                raise_check=time.monotonic()+.5
                try:new_token=Path(__file__).with_name('display-request.txt').read_text('ascii')
                except OSError:new_token=''
                if new_token and new_token!=raise_token:
                    raise_token=new_token
                    if os.name=='nt':
                        import ctypes
                        window_handle=pygame.display.get_wm_info().get('window')
                        if window_handle:
                            user32=ctypes.windll.user32
                            user32.ShowWindow(window_handle,9 if user32.IsIconic(window_handle) else 5)
                            user32.SetWindowPos(window_handle,-1,0,0,0,0,0x43)
                            user32.SetWindowPos(window_handle,-2,0,0,0,0,0x43)
                            user32.SetForegroundWindow(window_handle)
            for event in pygame.event.get():
                if event.type in (pygame.WINDOWEXPOSED,pygame.WINDOWRESTORED):last_view=None
                if event.type==pygame.QUIT or event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:stop.set()
            with lock:
                frame_ready.clear()
                parts=latest[0];fresh=time.monotonic()-received[0]<3;deadline=signal_until
            speaker.update(deadline)
            w,h=screen.get_size()
            if last_view and parts is last_view[0] and (w,h,fresh)==last_view[1:]:
                frame_ready.wait(.01)
                continue
            last_view=(parts,w,h,fresh)
            screen.fill((8,10,14));panel=w//3
            # Preserve the whole viewport ratio even after a manual resize.
            fit_w=min(w,round(h*16/3));fit_h=round(fit_w*3/16)
            origin_x,origin_y=(w-fit_w)//2,(h-fit_h)//2
            if parts:
                shown_parts=[parts[1]] if center_only else parts
                panel=fit_w if center_only else fit_w//3
                # Each worker owns its cache. Wait for all three matching views
                # before presenting the frame; display calls stay on this thread.
                tasks=[workers.submit(caches[i].surface,jpeg,(panel,fit_h))
                       for i,jpeg in enumerate(shown_parts)]
                for i,task in enumerate(tasks):
                    surf=task.result()
                    if surf:screen.blit(surf,(origin_x+i*panel+(panel-surf.get_width())//2,origin_y+(fit_h-surf.get_height())//2))
            if not fresh:
                shade=pygame.Surface((w,h));shade.set_alpha(170);screen.blit(shade,(0,0));screen.blit(message,((w-message.get_width())//2,(h-message.get_height())//2))
            pygame.display.flip();clock.tick(cfg['fps'])
    finally:
        stop.set();workers.shutdown(wait=True);pygame.quit()
        try:
            with urllib.request.urlopen('http://127.0.0.1:8774/state',timeout=2) as response:current=json.load(response)
            body=json.dumps(dict(mode='paused',session_id=(current.get('scenario') or {}).get('session'))).encode()
            req=urllib.request.Request('http://127.0.0.1:8774/control',data=body,headers={'Content-Type':'application/json'})
            urllib.request.urlopen(req,timeout=2).close()
        except OSError:pass

if __name__=='__main__':main()
