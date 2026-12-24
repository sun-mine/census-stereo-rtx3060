"""Source for the offline viewer and the Windows slide show readout."""
from pathlib import Path
from math import sqrt
import json, zlib, base64
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'data'/'Motorcycle-perfect'


def scene():
    raw = dict(line.split('=',1) for line in (DATA/'calib.txt').read_text().splitlines() if line)
    k = list(map(float, raw['cam0'].strip('[]').replace(';',' ').split()))
    cfg = dict(w=int(raw['width']), h=int(raw['height']), f=k[0], cx=k[2],cy=k[5],
               B=float(raw['baseline'])/1000,offset=float(raw['doffs']))
    disp = np.load(ROOT/'results'/'gpu.npy',allow_pickle=False)
    if disp.shape!=(cfg['h'],cfg['w']) or disp.dtype!=np.int16:
        raise ValueError('视差图与相机参数不匹配')
    return cfg,disp


def measure(c,x,y,d):
    if d<0 or d+c['offset']<=0:
        return None
    z=c['B']*c['f']/(d+c['offset'])
    radius=z*sqrt(1+((x-c['cx'])**2+(y-c['cy'])**2)/c['f']**2)
    return radius,z


def make_html():
    cfg,disp=scene()
    def encode(data):
        return base64.b64encode(data).decode('ascii')
    template=Path(__file__).with_name('viewer.html.in').read_text(encoding='utf8')
    vals={'CALIB':json.dumps(cfg),'DISPARITY':encode(zlib.compress(disp.astype('<i2').tobytes(),9)),
          'PHOTO':encode((DATA/'im0.png').read_bytes()),'GRAY':encode((ROOT/'results/disparity.png').read_bytes())}
    for name,value in vals.items():
        template=template.replace('@@'+name+'@@',value)
    (ROOT/'distance.html').write_text(template,encoding='utf8')


if __name__=='__main__':
    make_html()
