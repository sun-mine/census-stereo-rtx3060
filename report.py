from pathlib import Path
import sys
import json
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent/'.build/packages'))
import cv2


def generate(out,a,b,v):
    from demo.distance import make_html
    raw = np.load(out/'gpu.npy')
    # Continuous grayscale encodes the absolute disparity scale. Black is invalid.
    preview = np.where(raw<0,0,1+np.rint(raw* (254.0/269))).astype(np.uint8)
    (out/'disparity.png').write_bytes(cv2.imencode('.png',preview)[1].tobytes())
    make_html()
    stats=json.loads((out/'distance_metrics.json').read_text(encoding='utf8'))
    point=stats['center']
    stages = b['stage_median_ms']
    cpu = a['stage_median_ms']
    example = '，'.join(f"d = {r['d']} 时聚合代价为 {r['sum9']}" for r in v['example'])
    runtime = b['cuda_runtime']
    unit = lambda x: f'{x//1000}.{x%1000//10}'
    nvrtc = '.'.join(map(str,b['nvrtc']))
    text = f"""# Census 双目立体匹配实验报告

在 Middlebury Motorcycle-perfect 原图上，CUDA 版的端到端中位耗时为 {b['median_ms']:.2f} ms，相对同机 C++ 单线程加速 **{v['speedup']:.2f} 倍**。两版输出的 {v['pixels']:,} 个 int16 数值逐一相同。

| 实现 | 中位耗时（ms） | FPS | 加速比 | 相对 CPU 不一致像素数 |
|---|---:|---:|---:|---:|
| CPU 单线程 | {a['median_ms']:.2f} | {a['fps']:.3f} | 1.00× | 0 |
| CUDA 优化版 | {b['median_ms']:.2f} | {b['fps']:.3f} | {v['speedup']:.2f}× | {v['mismatches']} |

## 输入与匹配规则

[Middlebury 2014 Motorcycle-perfect](https://vision.middlebury.edu/stereo/data/scenes2014/datasets/Motorcycle-perfect/) 的 im0.png 和 im1.png 经 OpenCV {a['opencv']} 直接解码为 2964 × 2000 的连续 uint8 灰度图。按行扫描 7×7 窗口，跳过中心，只把严格小于中心的邻点记作 1，将 48 位存入 uint64。以左图为基准，右图候选点在同一行向左移动 d 像素。对两点编码异或后统计 1 的个数，再累加固定 d 下周围 9×9 区域的 81 个汉明距离。代价相同时选较小的 d。

以左图 (1482, 1000) 为例，遍历 270 个候选后，在右图 ({1482-v['selected']}, 1000) 取得最小代价，视差为 {v['selected']} 像素。对比最优值和相邻两项，{example}。坐标从左上角 (0, 0) 起算，数组按 [y, x] 索引。

## 实现与耗时

- 交接目录未包含原 CPU 源文件，本次按文档重建单线程滑动窗口基准。CPU 按 d 递增扫描，循环缓冲保存九行汉明距离。纵向移除旧行并加入新行，横向移除旧列并加入新列。编码中位用时 {cpu['encode']:.2f} ms，匹配和选择用时 {cpu['match']:.2f} ms。
- CUDA 先并行编码双图。每个 32×8 线程块读取带四像素边缘的 32×40 代价区，输出 24×32 个像素。每轮计算两个视差，以 32 位整数的高低各 16 位独立累加，单路上限 3888。全块用 9 KiB 共享内存复用代价与列和。每个有效输出线程负责一列上连续四个像素，按代价优先、视差次之更新最优值。最末批逐像素检查上界，边缘线程参加所有同步。设备工作数组共 {b['device_buffers_bytes']/2**20:.2f} MiB，未分配完整三维代价体。
- GPU 事件记录的上传、编码、匹配与选择、回传中位时间依次为 {stages['upload']:.3f}、{stages['encode']:.3f}、{stages['match']:.3f}、{stages['download']:.3f} ms。共需比较 {v['valid_candidates']:,} 个有效候选，匹配阶段占端到端中位耗时约 {stages['match']/b['median_ms']:.1%}，含输出初始化。事件区间可能包含主机提交间隙。各段独立取中位数，与主机总时间不必相加相等。

## 一致性验证

有效中心距四边至少 7 像素，0 ≤ d ≤ min(269, x−7)。{v['valid']:,} 个有效像素和 {v['invalid']:,} 个无效像素全部一致，外侧七圈均为 −1。恒定灰度图的 {v['constant_zero_pixels']:,} 个有效像素均取 0。另测最小尺寸、非整块尺寸和 269 像素位移，在小图的 {v['direct_small_checks']} 个中心及原图的 {len(v['direct_scene_points'])} 个中心直接逐邻点比较核对。官方真值仅用于匹配后的距离评价，未参与匹配和计时。

![视差预览，亮度越高表示视差越大，黑色为无效区](disparity.png)

## 测距误差

采用同一组[相机标定参数](https://vision.middlebury.edu/stereo/data/scenes2014/datasets/Motorcycle-perfect/calib.txt)，将 CUDA 视差和 [Middlebury 官方左图视差真值](https://vision.middlebury.edu/stereo/data/scenes2014/datasets/Motorcycle-perfect/disp0.pfm) 分别换算为到左相机光心的直线距离。绝对误差为两者之差的绝对值，相对误差为绝对误差除以参考距离。按原始数值计算，最后才舍入。

图像中心 (1482, 1000) 的估算距离为 {point['estimate_m']:.4f} 米，参考距离为 {point['reference_m']:.4f} 米，绝对误差为 {point['absolute_cm']:.3f} 厘米，相对误差为 {point['relative_pct']:.2f}%。

排除 {stats['no_estimate']:,} 个无估算值的边界像素和另外 {stats['missing_reference_with_estimate']:,} 个缺少官方真值的像素后，共 {stats['valid']:,} 个可比较像素。绝对误差中位数为 **{stats['median_cm']:.2f} 厘米**，平均绝对误差为 **{stats['mae_cm']:.2f} 厘米**。{stats['within5_pct']:.2f}% 的可比较像素误差不超过 5 厘米。另有 {stats['counts'][3]:,} 个像素误差超过 10 厘米，较大的误差拉高了平均值。以上结果只代表本场景。

![浅绿、蓝、黄、橙红分别表示绝对误差不超过 1 厘米、超过 1 至 5 厘米、超过 5 至 10 厘米、超过 10 厘米，深灰表示无法比较](distance_error.png)

[查看完整统计](distance_metrics.json) 或 [打开交互测距演示](../distance.html)。

## 计时与环境

同机依次执行 CPU 和 GPU，各预热 2 次，再正式运行 10 次。主机单调时钟从两张灰度图已在内存中开始，至主机收到视差图为止，含编码、匹配、选择、GPU 双向复制和同步。主机使用 NumPy 普通内存，两版预分配并复用缓冲，计时内重置计算状态。编译、文件读写、图像解码、验证和可视化均在计时外。FPS = 1000 / 中位毫秒数，加速比用未舍入的 CPU 与 GPU 中位耗时相除。

- {a['cpu']}，{a['compiler'].split(' (')[0]}，{' '.join(a['command'][1:-3])}。
- {b['gpu']}，驱动 {b['driver']}，CUDA Runtime {unit(runtime)}，驱动 API {unit(b['cuda_driver'])}，CuPy {b['cupy']} 实际调用 NVRTC {nvrtc}，{' '.join(b['options'])}。
- {a['os']}，Python {a['python']}，NumPy {a['numpy']}。在项目根目录运行 ` .\\run.cmd `。原始数据见 [cpu.json](cpu.json)、[gpu.json](gpu.json) 和 [comparison.json](comparison.json)。
"""
    (out/'报告.md').write_text(text,encoding='utf8')


if __name__=='__main__':
    out=Path(__file__).resolve().parent/'results'
    generate(out,*(json.loads((out/f'{name}.json').read_text(encoding='utf8')) for name in ('cpu','gpu','comparison')))
