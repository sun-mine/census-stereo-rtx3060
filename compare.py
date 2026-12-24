"""Run from this directory with run.cmd, or python compare.py [--cpu-only]."""
from pathlib import Path
import ctypes as ct
import json, platform, subprocess, sys, time, hashlib, shutil
from statistics import median
import numpy as np

ROOT = Path(__file__).resolve().parent
BUILD, DATA, OUT = ROOT/'.build', ROOT/'data/Motorcycle-perfect', ROOT/'results'
sys.path.insert(0, str(BUILD/'packages'))
import cv2

FLAGS = ['-O3', '-std=c++17', '-march=native', '-DNDEBUG', '-shared']
OPTIONS = ('--std=c++17', '--gpu-architecture=compute_86')
if sys.platform != 'win32':
    FLAGS += ['-fPIC']
else:
    FLAGS += ['-static']


def save(name, obj):
    (OUT/name).write_text(json.dumps(obj, indent=2, ensure_ascii=False)+'\n', encoding='utf8')


def build_cpu():
    compiler = shutil.which('clang++') or shutil.which('g++')
    if not compiler:
        raise RuntimeError('Install Clang or GCC with C++17 support.')
    cmd = [compiler, *FLAGS, 'cpu/census_cpu.cpp', '-o', '.build/census.dll']
    subprocess.run(cmd, cwd=ROOT, check=True)
    fn = ct.CDLL(str(BUILD/'census.dll')).census_cpu
    fn.argtypes = [ct.c_void_p]*2+[ct.c_int]*2+[ct.c_void_p]*7
    fn.restype = None
    cpu = platform.processor()
    if sys.platform == 'win32':
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as reg:
            cpu = winreg.QueryValueEx(reg, 'ProcessorNameString')[0].strip()
    return fn, dict(cpu=cpu, compiler=subprocess.check_output([compiler,'--version'],text=True).splitlines()[0],
                    command=cmd, threads=1)


class CPU:
    stages = ['encode', 'match']
    def __init__(self, fn, images):
        _, h, w = images.shape
        self.out = np.empty((h,w),np.int16)
        self.times = np.empty(2,np.float64)
        self.buffers = [images[0], images[1], self.out, np.empty((h,w),np.uint64),
                        np.empty((h,w),np.uint64), np.empty((h,w),np.uint16),
                        np.empty((9,w),np.uint8), np.empty(w,np.uint16), self.times]
        ptr = [a.ctypes.data for a in self.buffers]
        self.args = [*ptr[:2], w, h, *ptr[2:]]
        self.fn = fn

    def run(self):
        start = time.perf_counter_ns()
        self.fn(*self.args)
        return (time.perf_counter_ns()-start)/1e6, self.times.tolist()


def build_gpu():
    global cp
    import cupy as cp
    rt = cp.cuda.runtime
    props = rt.getDeviceProperties(0)
    mod = cp.RawModule(code=(ROOT/'cuda/census.cu').read_text(encoding='utf8'),
                       options=OPTIONS, backend='nvrtc')
    kernels = (mod.get_function('census7'), mod.get_function('match9'))
    meta = dict(gpu=props['name'].decode(), memory_bytes=props['totalGlobalMem'],
                cupy=cp.__version__, cuda_runtime=rt.runtimeGetVersion(),
                cuda_driver=rt.driverGetVersion(), nvrtc=cp.cuda.nvrtc.getVersion(), options=OPTIONS,
                driver=subprocess.check_output(['nvidia-smi','--query-gpu=driver_version',
                                                 '--format=csv,noheader'],text=True).strip(),
                attributes=[k.attributes for k in kernels])
    return kernels, meta


class GPU:
    stages = ['upload', 'encode', 'match', 'download']
    def __init__(self, kernels, images):
        _, h, w = images.shape
        self.encode, self.match = kernels
        self.images = images
        self.out = np.empty((h,w),np.int16)
        self.raw, self.disp = cp.empty(images.shape,cp.uint8), cp.empty((h,w),cp.int16)
        pitch = ((272+w+32+31)//32)*32
        plane = pitch*(h+40)
        self.codes = cp.zeros((2,plane),cp.uint64)
        self.grid1 = ((w+31)//32,(h+7)//8,2)
        self.grid2 = ((w-14+23)//24,(h-14+31)//32)
        sizes = tuple(map(np.int32, (w,h,pitch,plane)))
        self.inputs = (self.raw, self.codes, *sizes)
        self.work = (self.codes, self.disp, *sizes)
        self.events = [cp.cuda.Event() for _ in range(5)]
        self.device_bytes = self.raw.nbytes+self.disp.nbytes+self.codes.nbytes
        cp.cuda.Stream.null.synchronize()

    def run(self):
        a,b,c,d,e = self.events
        start = time.perf_counter_ns()
        a.record()
        self.raw.set(self.images)
        b.record()
        self.encode(self.grid1,(32,8),self.inputs)
        c.record()
        self.disp.fill(-1)
        self.match(self.grid2,(32,8),self.work)
        d.record()
        self.disp.get(out=self.out)
        e.record()
        e.synchronize()
        elapsed = (time.perf_counter_ns()-start)/1e6
        return elapsed, [cp.cuda.get_elapsed_time(f,g) for f,g in zip(self.events,self.events[1:])]


def bench(name, runner, meta):
    warmup, samples, timing = [], [], []
    for i in range(12):
        ms, parts = runner.run()
        print(f'{name} {i-1:2d}  {ms:.3f} ms', flush=True)
        if i<2:
            warmup.append(ms)
        else:
            samples.append(ms)
            timing.append(dict(zip(runner.stages,parts)))
    t = median(samples)
    data = dict(**meta, warmup_ms=warmup, samples_ms=samples, median_ms=t, fps=1000/t,
                stages_ms=timing, stage_median_ms={k:median(r[k] for r in timing) for k in runner.stages})
    np.save(OUT/f'{name}.npy',runner.out)
    save(f'{name}.json',data)
    return data


def inputs():
    hashes = ['caed0f8d075dd962c3720b134c6684f3b8e0cbd621c608c626093c6427b08edf',
              '3202c23bdab212b31f4f6505607f0d539a8bdf59fc20ea85cc2b5a43012ac3c0']
    pair = []
    for i, sha in enumerate(hashes):
        buf = (DATA/f'im{i}.png').read_bytes()
        if hashlib.sha256(buf).hexdigest()!=sha:
            raise ValueError(f'Unexpected input im{i}.png')
        pair.append(cv2.imdecode(np.frombuffer(buf,np.uint8),cv2.IMREAD_GRAYSCALE))
    images = np.stack(pair)
    assert images.shape==(2,2000,2964) and images.dtype==np.uint8 and images.flags.c_contiguous
    return images, dict(input_sha256=hashes, shape=images.shape, opencv=cv2.__version__,
                        numpy=np.__version__, python=platform.python_version(), os=platform.platform())


def main(cpu_only=False):
    BUILD.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    images, common = inputs()
    fn, info = build_cpu()
    cpu = CPU(fn,images)
    a = bench('cpu',cpu,{**info,**common})
    if cpu_only:
        return
    kernels, info = build_gpu()
    gpu = GPU(kernels,images)
    b = bench('gpu',gpu,{**info,**common,'device_buffers_bytes':gpu.device_bytes})
    from verify import verify
    verdict = verify(cpu.out,gpu.out,images,lambda z:CPU(fn,z),lambda z:GPU(kernels,z))
    verdict['speedup'] = a['median_ms']/b['median_ms']
    save('comparison.json', verdict)
    print(json.dumps(verdict, indent=2))
    from report import generate
    generate(OUT,a,b,verdict)


if __name__ == '__main__':
    main('--cpu-only' in sys.argv)
