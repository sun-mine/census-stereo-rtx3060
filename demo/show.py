"""Run a full-screen slide show with a local, non-activating distance readout."""
import ctypes
import time
import os
import traceback
from pathlib import Path
import pythoncom
import win32gui as gui
import win32api as api
import win32con as wc
import win32com.client as com
from distance import ROOT,scene,measure,reference

PPT=ROOT/'Census双目立体匹配与RTX3060加速实验汇报.pptx'
# Slide geometry in 1920 x 1080 design units. Photo aspect is preserved.
FRAMES={6:[(120,356,812),(980,356,812)],7:[(120,306,1010)],8:[(120,306,1010)]}


def locate(page,pos,rect,c):
    x,y=pos
    l,t,r,b=rect
    scale=min((r-l)/1920,(b-t)/1080)
    if scale<=0:
        return
    u=(x-(l+r)/2)/scale+960
    v=(y-(t+b)/2)/scale+540
    for left,top,width in FRAMES.get(page,[]):
        height=width*c['h']/c['w']
        if left<=u<left+width and top<=v<top+height:
            return (min(c['w']-1,int((u-left)*c['w']/width)),
                    min(c['h']-1,int((v-top)*c['h']/height)))


def find_window(win,title):
    try:
        h=win.HWND
        if callable(h): h=h()
        if gui.IsWindow(h):return h
    except Exception:
        pass
    def collect(h,items):
        if not gui.IsWindowVisible(h):return
        caption=gui.GetWindowText(h)
        if title in caption and ('Slide Show' in caption or '放映' in caption or gui.GetClassName(h)=='screenClass'):
            items.append(h)
    for _ in range(30):
        found=[]
        gui.EnumWindows(collect,found)
        if found:return found[0]
        time.sleep(.08)
    raise RuntimeError('未找到全屏放映窗口。')


def start_show(file):
    errors=[]
    for prog in ['KWPP.Application','PowerPoint.Application']:
        try:
            app=com.Dispatch(prog)
            p=next((s for s in app.Presentations if Path(s.FullName)==file),None)
            if p is None:
                p=app.Presentations.Open(str(file),True,False,True)
            time.sleep(.4)
            st=p.SlideShowSettings
            if st.ShowType!=1:st.ShowType=1
            win=st.Run()
            if win is None: win=app.SlideShowWindows(1)
            return app,p,win
        except Exception as exc:
            errors.append(str(exc))
    raise RuntimeError('无法启动放映。'+' '.join(errors))


class Readout:
    def __init__(self,scale,gt):
        self.gt=gt
        self.truth=self.error=''
        self.value=''
        self.detail=''
        self.unit=max(.68,scale)
        self.w,self.h=round(338*self.unit),round(164*self.unit)
        def font(size,weight):
            f=gui.LOGFONT()
            f.lfHeight=-round(self.unit*size)
            f.lfFaceName='Microsoft YaHei'
            f.lfWeight=weight
            return gui.CreateFontIndirect(f)
        self.fonts=[font(25,700),font(25,700),font(21,600),font(16,400)]
        self.black=gui.CreateSolidBrush(api.RGB(22,22,22))
        cls=gui.WNDCLASS()
        cls.hInstance=api.GetModuleHandle(None)
        cls.lpszClassName='CensusDistance'+str(os.getpid())
        cls.lpfnWndProc=self.proc
        self.atom=gui.RegisterClass(cls)
        style=wc.WS_EX_TOPMOST | wc.WS_EX_TOOLWINDOW | wc.WS_EX_TRANSPARENT | 0x08000000
        self.hwnd=gui.CreateWindowEx(style,self.atom,'Census 测距',wc.WS_POPUP,0,0,self.w,self.h,0,0,cls.hInstance,None)
        self.last=None

    def proc(self,hw,msg,w,l):
        if msg==wc.WM_NCHITTEST:return wc.HTTRANSPARENT
        if msg==wc.WM_ERASEBKGND:return 1
        if msg!=wc.WM_PAINT:return gui.DefWindowProc(hw,msg,w,l)
        dc,paint=gui.BeginPaint(hw)
        try:
            gui.FillRect(dc,(0,0,self.w,self.h),self.black)
            gui.FrameRect(dc,(0,0,self.w,self.h),gui.GetStockObject(wc.WHITE_BRUSH))
            gui.SetBkMode(dc,wc.TRANSPARENT)
            for j,(text,top,bottom) in enumerate([(self.value,6,45),(self.truth,44,82),
                                                  (self.error,84,120),(self.detail,122,153)]):
                old=gui.SelectObject(dc,self.fonts[j])
                gui.SetTextColor(dc,[0xffffff,0xffffff,api.RGB(255,216,125),0xdddddd][j])
                gui.DrawText(dc,text,-1,(0,round(top*self.unit),self.w,round(bottom*self.unit)),wc.DT_CENTER|wc.DT_VCENTER|wc.DT_SINGLELINE)
                gui.SelectObject(dc,old)
        finally:gui.EndPaint(hw,paint)
        return 0

    def display(self,pos,rect,xy,c,disp):
        if xy is None:
            if self.last is not None:gui.ShowWindow(self.hwnd,wc.SW_HIDE)
            self.last=None
            return
        if self.last==(pos,xy):return
        self.last=(pos,xy)
        ix,iy=xy
        d=int(disp[iy,ix])
        reading=measure(c,ix,iy,d)
        gt=measure(c,ix,iy,self.gt[iy,ix])
        self.value=f'估算距离   {reading[0]:.4f} 米' if reading else '估算距离   无效区'
        self.truth=f'参考距离   {gt[0]:.4f} 米' if gt else '参考距离   无真值'
        self.error='误差无法计算'
        if reading and gt:
            diff=abs(reading[0]-gt[0])
            self.error=f'误差 {diff*100:.3f} 厘米   {diff/gt[0]*100:.2f}%'
        self.detail=f'({ix}, {iy})   '+(f'视差 {d} px' if reading else '图像边界')
        pad=round(20*self.unit)
        x,y=pos[0]+pad,pos[1]+pad
        if x+self.w>=rect[2]: x=pos[0]-pad-self.w
        if y+self.h>=rect[3]: y=pos[1]-pad-self.h
        gui.SetWindowPos(self.hwnd,wc.HWND_TOPMOST,x,y,self.w,self.h,wc.SWP_NOACTIVATE|wc.SWP_SHOWWINDOW)
        gui.InvalidateRect(self.hwnd,None,False)
        gui.UpdateWindow(self.hwnd)

    def close(self):
        gui.DestroyWindow(self.hwnd)
        for h in [self.black,*self.fonts]:gui.DeleteObject(h)


def main():
    ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
    cfg,disp=scene()
    gt=reference(cfg)
    app,p,win=start_show(PPT)
    handle=find_window(win,PPT.stem)
    try:
        gui.SetForegroundWindow(handle)
    except gui.error:
        pass
    rect=gui.GetWindowRect(handle)
    tip=Readout(min((rect[2]-rect[0])/1920,(rect[3]-rect[1])/1080),gt)
    page=0
    next_check=0
    try:
        while gui.IsWindow(handle) and gui.IsWindowVisible(handle):
            pythoncom.PumpWaitingMessages()
            if time.monotonic()>=next_check:
                try:
                    if not app.SlideShowWindows.Count:break
                    page=win.View.Slide.SlideIndex
                    rect=gui.GetWindowRect(handle)
                except Exception:
                    page=0
                next_check=time.monotonic()+.075
            pos=gui.GetCursorPos()
            xy=locate(page,pos,rect,cfg)
            if xy and gui.GetAncestor(gui.WindowFromPoint(pos),wc.GA_ROOT)!=handle:
                xy=None
            tip.display(pos,rect,xy,cfg,disp)
            time.sleep(.016 if page in FRAMES else .055)
    finally:
        tip.close()


if __name__=='__main__':
    try:
        main()
    except Exception:
        traceback.print_exc()
        os.startfile(str(ROOT/'distance.html'))
