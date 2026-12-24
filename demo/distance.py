"""Source for the offline viewer and the Windows slide show readout."""
from pathlib import Path
from math import sqrt, isfinite
import json, zlib, base64, hashlib, struct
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


def reference(c):
    """Read the Middlebury left disparity in pixel units. PFM stores rows bottom first."""
    data = (DATA/'disp0.pfm').read_bytes()
    if hashlib.sha256(data).hexdigest()!='e380ceec77374a25ab0632c5cefe9c5f431aff545f8397157d3915566a77c2fd':
        raise ValueError('文件与 Motorcycle-perfect 官方左图视差不符')
    magic, size, scale, raw = data.split(b'\n',3)
    if magic!=b'Pf' or tuple(map(int,size.split()))!=(c['w'],c['h']):
        raise ValueError('官方视差图尺寸或格式不符')
    # The sign selects the byte order. Disparities are already expressed in pixels.
    a=np.frombuffer(raw,dtype='<f4' if float(scale)<0 else '>f4')
    return np.ascontiguousarray(a.reshape(c['h'],c['w'])[::-1])


def measure(c,x,y,d):
    d=float(d)
    if not isfinite(d) or d<0 or d+c['offset']<=0:
        return None
    z=c['B']*c['f']/(d+c['offset'])
    radius=z*sqrt(1+((x-c['cx'])**2+(y-c['cy'])**2)/c['f']**2)
    return radius,z


COLORS=['#a8dfd4','#4395b8','#f6cb66','#ce502e','#34383e']
BOUNDS=[1,5,10]


def write_map(indices):
    """Encode the categorical error raster as a lossless indexed PNG."""
    def chunk(kind, data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    h,w=indices.shape
    png=b'\x89PNG\r\n\x1a\n'
    png+=chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,3,0,0,0))
    png+=chunk(b'PLTE',bytes.fromhex(''.join(c[1:] for c in COLORS)))
    png+=chunk(b'IDAT',zlib.compress(b''.join(b'\0'+row.tobytes() for row in indices),7))
    (ROOT/'results/distance_error.png').write_bytes(png+chunk(b'IEND',b''))


def evaluate(c,disp,gt):
    good=np.isfinite(gt)&(gt>=0)
    valid=good&(disp>=0)
    y,x=np.ogrid[:c['h'],:c['w']]
    factor=c['B']*np.sqrt(c['f']**2+(x-c['cx'])**2+(y-c['cy'])**2)
    est=factor[valid]/(disp[valid].astype(float)+c['offset'])
    ref=factor[valid]/(gt[valid].astype(float)+c['offset'])
    err=np.abs(est-ref)*100
    groups=np.full(valid.shape,4,np.uint8)
    groups[valid]=np.searchsorted(BOUNDS,err,side='left')
    write_map(groups)
    cx,cy=c['w']//2,c['h']//2
    r=measure(c,cx,cy,disp[cy,cx])[0]
    truth=measure(c,cx,cy,gt[cy,cx])[0]
    stats=dict(valid=int(valid.sum()),total=int(valid.size),no_estimate=int((disp<0).sum()),
               missing_reference_with_estimate=int(((disp>=0)&~good).sum()),
               median_cm=float(np.median(err)),mae_cm=float(err.mean()),
               rmse_cm=float(np.sqrt(np.mean(err**2))),p90_cm=float(np.percentile(err,90)),
               within5_pct=float(100*np.mean(err<=5)),within10_pct=float(100*np.mean(err<=10)),
               bin_upper_cm=BOUNDS,colors=COLORS,counts=np.bincount(groups.ravel(),minlength=5).tolist(),
               center=dict(x=cx,y=cy,disparity=int(disp[cy,cx]),reference_disparity=float(gt[cy,cx]),
                           estimate_m=r,reference_m=truth,absolute_cm=abs(r-truth)*100,
                           relative_pct=abs(r-truth)/truth*100))
    (ROOT/'results/distance_metrics.json').write_text(json.dumps(stats,indent=2)+'\n',encoding='utf8')
    return stats


def make_html():
    cfg,disp=scene()
    gt=reference(cfg)
    stats=evaluate(cfg,disp,gt)
    def encode(data):
        return base64.b64encode(data).decode('ascii')
    template=Path(__file__).with_name('viewer.html.in').read_text(encoding='utf8')
    vals={'CALIB':json.dumps(cfg),'DISPARITY':encode(zlib.compress(disp.astype('<i2').tobytes(),6)),
          'REFERENCE':encode(zlib.compress(gt.astype('<f4').tobytes(),6)),
          'METRICS':json.dumps(stats),'ERRORMAP':encode((ROOT/'results/distance_error.png').read_bytes()),
          'PHOTO':encode((DATA/'im0.png').read_bytes()),'GRAY':encode((ROOT/'results/disparity.png').read_bytes())}
    for name,value in vals.items():
        template=template.replace('@@'+name+'@@',value)
    (ROOT/'distance.html').write_text(template,encoding='utf8')


if __name__=='__main__':
    make_html()
