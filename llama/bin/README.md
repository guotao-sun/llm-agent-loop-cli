# bin 目录说明

本目录用于存放 **llama.cpp 预编译二进制**（Windows x64 + CUDA），不提交到 Git（总大小约 1.35GB，单文件如 `ggml-cuda.dll` 达 772MB，超过 GitHub 100MB 硬限制）。

---

## 一、下载哪个包（关键）

去 releases 页面找对应版本，**必须选 `cuda-12.x`**：

```
https://github.com/ggml-org/llama.cpp/releases
```

需要两个 zip，解压到**同一个目录**（也就是本 `bin` 目录）：

| 包名 | 内容 |
|---|---|
| `llama-bXXXXX-bin-win-cuda-12.4-x64.zip` | 主程序（llama-server / llama-cli / llama-quantize 等） |
| `cudart-llama-bin-win-cuda-12.4-x64.zip` | CUDA 运行库（cudart64_12.dll、cublas64_12.dll、cublasLt64_12.dll） |

> **为什么必须是 cuda-12.x**：GTX 1070 是 Pascal 架构（compute capability 6.1）。CUDA 13 已彻底移除 Pascal 支持，用 cuda-13 的包会直接报 `unsupported gpu architecture 'compute_61'`。cuda-12.4 是最后一批完整支持 Pascal 的构建。

> **为什么不需要装 CUDA Toolkit**：运行库已经打包在 cudart 那个 zip 里，只要把 DLL 放在 exe 旁边即可；机器上只需装好 NVIDIA 驱动（本机 582.28）。

---

## 二、当前记录

| 项 | 值 |
|---|---|
| 版本 | build 12973（`version: 1.1.0-dev`） |
| 包 | `llama-b12973-bin-win-cuda-12.4-x64.zip` |
| 运行库 | `cudart-llama-bin-win-cuda-12.4-x64` |
| 平台 | Windows x86_64 |
| 体积 | 约 1.35 GB |
| 显卡 | GTX 1070 8GB（sm_61） |

---

## 三、解压后应包含的关键文件

| 文件 | 作用 |
|---|---|
| `llama-server.exe` | HTTP 服务入口（体积极小，逻辑在 impl dll 里） |
| `llama-server-impl.dll` | 服务实现 |
| `llama-cli.exe` | 命令行交互推理 |
| `llama-quantize.exe` | 量化工具（f16 → q4 等） |
| `ggml-cuda.dll` | CUDA 后端，体积最大（约 772MB） |
| `ggml-cpu-*.dll` | 各 CPU 指令集后端（按 CPU 自动选择） |
| `cudart64_12.dll` | CUDA 运行时 |
| `cublas64_12.dll` / `cublasLt64_12.dll` | cuBLAS 线性代数库 |

> 新版把主程序逻辑拆到了 `*-impl.dll`，所以 **整个 bin 目录是一个整体**：移动、备份都要整目录搬，不要只拷某个 exe。

---

## 四、验证是否可用

```powershell
$env:PATH='D:\llama\bin;'+$env:PATH
& 'D:\llama\bin\llama-server.exe' --list-devices
```

期望输出：

```
Available devices:
  CUDA0: NVIDIA GeForce GTX 1070 (8191 MiB, 7215 MiB free)
```

再确认版本：

```powershell
& 'D:\llama\bin\llama-server.exe' --version
```

如果只列出 CPU、没有 CUDA0，说明 DLL 没被找到（检查是否把 cudart 的三个 dll 放进同一目录，或 PATH 没加）。

---

## 五、升级方法

1. 记下当前版本：`llama-server.exe --version`
2. 从 releases 页下新版的 `cuda-12.x` 两个 zip（**仍然不要选 cuda-13**）
3. 把 bin 目录整体备份或改名（如 `bin-b12973`），解压新版到 `bin`
4. 跑一次 `--list-devices` 和一次短对话验证
5. 新版若参数有变化，注意同步 `start\llama-server_config.txt`

已知的参数变化（踩过的坑）：

| 旧写法 | 新写法 |
|---|---|
| `--no-mmap` | `--load-mode none` |
| `--flash-attn`（布尔） | `-fa on|off|auto` |

---

## 六、注意事项

- **不要提交到 Git**：单文件超过 100MB 无法上传，且属于可再获取的第三方构建产物。
- **不要再往仓库里塞原始 zip**：同一份内容占 0.7GB，纯冗余。
- **Pascal 限制**：`flash-attention` 不可用（要 Turing 以上）；V 缓存不能量化（`CTV` 必须留空），只能量化 K 缓存（`CTK=q8_0`）。
- **32 位 / ARM 包不要用**：本机是 Windows x64。
- **llama.cpp 许可**：MIT / Apache-2.0 双许可，再分发需附 LICENSE；但 CUDA 运行库受 NVIDIA EULA 约束，不适合公开分发。
