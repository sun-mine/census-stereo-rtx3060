# Census 双目立体匹配

## 汇报时如何测距

在这台电脑上双击 [启动交互汇报.cmd](启动交互汇报.cmd)，会自动打开 WPS 全屏放映。第 6 页的原图和视差图、第 7 页的摩托车大图和第 8 页的误差图都支持鼠标悬停。浮窗显示估算距离、参考距离、绝对误差、相对误差、原图坐标和视差。移出图片或切到其他内容时浮窗消失，按 Esc 退出放映。放映使用已保存的 GPU 结果，无需重新计算。

直接打开 PPT 时，第 7 页右下角的“打开离线测距演示”链接可在浏览器里测距。换电脑请把 PPT 和 [distance.html](distance.html) 放在同一文件夹，也可以直接双击 HTML 文件。用新版 Edge 或 Chrome 打开后可全屏、切换视差图、用方向键逐点移动，空格键回到中心。网页内嵌了全部数据，无需安装 Python 或联网。

悬浮窗口使用本机 Python、NumPy 和 pywin32，通过 WPS 放映窗口识别当前页。若移动了图片或增删页面，请同步修改 `demo/show.py` 中的 FRAMES。运行 `python demo/distance.py` 可用最新的 `results/gpu.npy` 重新生成离线网页。

### 读数含义

用 [Middlebury 的公式](https://vision.middlebury.edu/stereo/data/scenes2014/) 和 [Motorcycle-perfect 标定参数](https://vision.middlebury.edu/stereo/data/scenes2014/datasets/Motorcycle-perfect/calib.txt) 换算。设原图坐标为 (x, y)，Census 视差为 d，光轴深度 Z 和到左相机光心的直线距离 R 均以米计。

```text
Z = 0.193001 × 3979.911 / (d + 124.343)
R = Z × √(1 + ((x − 1244.772)² + (y − 1019.507)²) / 3979.911²)
```

参考距离由 [Middlebury 官方左图视差真值](https://vision.middlebury.edu/stereo/data/scenes2014/datasets/Motorcycle-perfect/disp0.pfm) 按上式换算。误差按未舍入的两种距离计算。照片中心 (1482, 1000) 的估算距离为 2.4021 米，参考距离为 2.4019 米，绝对误差为 0.026 厘米。外侧七圈视差为 −1，零视差仍有效。缺少估算值或真值时只显示可用的距离，不计入误差统计。

可在浏览器中切换原图、视差图和[误差分布图](results/distance_error.png)。[全图误差统计](results/distance_metrics.json) 覆盖两种距离都有效的 5,693,150 个像素。官方数据仅供事后评估，距离换算和误差计算均在计时之外。

## 重新运行实验

在本机 PowerShell 中进入 `E:\code\gxn\10`，运行以下命令即可重新编译、计时、校验并生成报告。

```powershell
.\run.cmd
```

脚本优先使用当前目录的 `.venv`，其次使用上一级的 `.venv`，再回退到 PATH 中的 Python。原始实验使用上一级虚拟环境，OpenCV 安装在项目的 `.build/packages` 中。两张测试图已随项目保存在 [data/Motorcycle-perfect](data/Motorcycle-perfect)，运行前会校验文件的 SHA-256。

**重测会更新 results 下的同名文件。** [汇报 PPT](Census双目立体匹配与RTX3060加速实验汇报.pptx) 保留首次正式测试的数据。图片和讲稿均已内嵌，悬停测距需要随附的脚本或网页。

## 文件说明

- [cpu/census_cpu.cpp](cpu/census_cpu.cpp) 是按 HANDOFF.md 重建的 C++17 单线程滑动窗口实现。交接目录中没有原版源码，无法直接复用。
- [cuda/census.cu](cuda/census.cu) 包含并行编码和分块匹配两个 CUDA 核函数，使用 CuPy RawModule 编译。
- [compare.py](compare.py) 负责编译、分配缓冲、计时和保存结果。[verify.py](verify.py) 检查两版原始输出、平局、边界与已知位移，并用独立的邻点比较核对部分像素。
- [实验报告](results/报告.md) 汇总本机数据。[CPU 计时](results/cpu.json)、[GPU 计时](results/gpu.json) 记录预热、逐次耗时、分段耗时和编译环境。[验证结果](results/comparison.json) 包含原图中心候选代价。
- `results/cpu.npy`、`results/gpu.npy` 为 int16 原始视差，形状为 (2000, 2964)，单位为像素。[预览图](results/disparity.png) 仅供观察，按灰度由暗到亮显示小视差到大视差。

## 环境与独立运行

同机已验证 Windows 11、Python 3.13.4、LLVM-MinGW Clang 23.1.4、RTX 3060 Laptop GPU，驱动 610.62。需在 PATH 中提供 clang++ 或 g++。GPU 编译目标为 compute_86。移到另一台同类机器时，可在独立的 Python 环境中运行 `python -m pip install -r requirements.txt`。本机启用 CUDA Runtime 13.2，实际编译使用 NVRTC 12.9。此组合下 CuPy 可能提示未检测到统一 CUDA 目录，两个核函数均已在本机验证。

以下命令分别用于单独重跑 CPU、运行完整实验及只从现有数据重新生成报告。单独重跑 CPU 会改变基准时间，需用完整实验重新配对。

```powershell
..\.venv\Scripts\python.exe cpu\run_census_cpu.py
..\.venv\Scripts\python.exe compare.py
..\.venv\Scripts\python.exe report.py
```

图像来自 [Middlebury 2014 Motorcycle-perfect](https://vision.middlebury.edu/stereo/data/scenes2014/datasets/Motorcycle-perfect/)，仅使用 im0.png 和 im1.png。
