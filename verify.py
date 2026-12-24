"""Independent patch-level checks outside the timed path."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as windows


def costs_at(img, x, y):
    # Directly compare boolean 7x7 neighborhoods, without bit packing or rolling sums.
    # The center bit is always false, so including it does not change the distance.
    last = min(269,x-7)
    views = windows(img[:,y-7:y+8,x-7-last:x+8],(7,7),axis=(1,2))
    bits = views < views[...,3,3,None,None]
    left = bits[0,:,-9:]
    right = windows(bits[1],9,axis=1).transpose(1,0,4,2,3)[::-1]
    hamming = np.count_nonzero(left!=right,axis=(-2,-1))
    return hamming.sum(axis=(1,2)), hamming[:,4,4]


def compare_values(ref, test, name):
    bad = np.argwhere(ref!=test)
    if len(bad):
        for y,x in bad[:10]:
            print(f'{name} (x={x}, y={y}) expected={ref[y,x]} actual={test[y,x]}')
        raise AssertionError(f'{name}: {len(bad)} mismatches')


def check_bounds(arr):
    h,w = arr.shape
    assert arr.dtype==np.int16
    invalid = np.ones((h,w),bool)
    invalid[7:-7,7:-7]=False
    compare_values(invalid,arr==-1,'invalid mask')
    valid = arr[7:-7,7:-7]
    assert np.all((valid>=0) & (valid<=np.minimum(269,np.arange(w-14))))


def verify(cpu,gpu,images,cpu_factory,gpu_factory):
    compare_values(cpu,gpu,'CPU vs GPU')
    for output in (cpu,gpu):
        check_bounds(output)
    rng = np.random.default_rng(2026)
    tests = [np.full((2,53,315),127,np.uint8),rng.integers(0,256,(2,15,15),dtype=np.uint8),
             rng.integers(0,5,(2,26,44),dtype=np.uint8),
             rng.integers(0,256,(2,47,311),dtype=np.uint8)]
    tests[-1][1,:,:-269]=tests[-1][0,:,269:]
    checks = 0
    for idx,pair in enumerate(tests):
        a,b = cpu_factory(pair),gpu_factory(pair)
        a.run()
        b.run()
        compare_values(a.out,b.out,f'test {idx}')
        check_bounds(b.out)
        if idx==0:
            assert (b.out[7:-7,7:-7]==0).all()
        elif idx==3:
            assert (b.out[7:-7,276:-7]==269).all()
        else:
            for y in range(7,pair.shape[1]-7):
                for x in range(7,pair.shape[2]-7):
                    assert costs_at(pair,x,y)[0].argmin()==b.out[y,x], (x,y)
                    checks+=1
    h,w=cpu.shape
    samples=[(7,7),(8,7),(30,38),(31,39),(275,54),(276,54),(277,54),(w-8,h-8),(1482,1000)]
    for x,y in samples:
        costs,center=costs_at(images,x,y)
        assert costs.argmin()==cpu[y,x], (x,y)
    d=int(costs.argmin())
    example=[dict(d=i,right_x=x-i,hamming=int(center[i]),sum9=int(costs[i]))
             for i in range(max(0,d-1),min(len(costs),d+2))]
    return dict(mismatches=int(np.count_nonzero(cpu!=gpu)), mask_mismatches=int(np.count_nonzero((cpu==-1)!=(gpu==-1))),
                pixels=cpu.size, valid=int((cpu>=0).sum()), invalid=int((cpu==-1).sum()),
                valid_candidates=int((h-14)*np.minimum(270,np.arange(1,w-13)).sum()),
                constant_zero_pixels=int((tests[0].shape[1]-14)*(tests[0].shape[2]-14)),
                shift269_passed=True, direct_small_checks=checks, direct_scene_points=samples,
                example_xy=[x,y], example=example, selected=d, tied_minima=int((costs==costs.min()).sum()))
