# Census 双目立体匹配

在本机 PowerShell 中进入 `E:\code\gxn\10`，运行以下命令即可重新编译、计时、校验并生成报告。

```powershell
.\run.cmd
```

脚本优先使用当前目录的 `.venv`，其次使用上一级的 `.venv`，再回退到 PATH 中的 Python。原始实验使用上一级虚拟环境，OpenCV 安装在项目的 `.build/packages` 中。两张测试图已随项目保存在 [data/Motorcycle-perfect](data/Motorcycle-perfect)，运行前会校验文件的 SHA-256。

**重测会更新 results 下的同名文件。** [汇报 PPT](Census双目立体匹配与RTX3060加速实验汇报.pptx) 保留首次正式测试的数据。带走本次结果时可以直接复制 PPT，图片和讲稿均已内嵌。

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
