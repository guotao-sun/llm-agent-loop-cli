# llama.cpp 本地服务使用说明

> 机器：DESKTOP-GUOTAO（i7-8700 / 31.8GB / GTX 1070 8GB）
> 服务：llama-server（llama.cpp build 12973，cuda-12.4 预编译包）
> 更新日期：2026-12-04

---

## 一、当前部署一览

| 项 | 值 |
|---|---|
| 程序目录 | `D:\llama\bin`（含 `llama-server.exe` 与 CUDA DLL） |
| 启动脚本 | `D:\llama\start\llama-server.ps1` |
| 配置文件 | `D:\llama\start\llama-server_config.txt` |
| 模型目录 | `D:\llama\models` |
| 在用模型 | `qwen2.5-7b-instruct-q4_k_m`（分片，共约 4.36GB） |
| 监听地址 | `0.0.0.0:8080`（本机 `127.0.0.1:8080`，局域网 `192.168.18.69:8080`） |
| 模型 ID（API 里的 model 名） | `qwen25-7b-q4` |
| 日志 | `D:\llama\start\llama-server.log` / `llama-server.err.log` |
| 实测速度 | 约 30 tok/s（7B Q4_K_M，1070，steady state） |
| 显存占用 | 约 5.7GB / 8GB |

---

## 二、启动服务

```powershell
cd D:\llama\start
pwsh -File .\llama-server.ps1
```

脚本会依次做：

1. 读 `llama-server_config.txt`（找不到会自动生成模板并提示）
2. 校验 `llama-server.exe`、模型文件、CUDA DLL 目录是否存在
3. 检查 8080 是否被占用
4. 把 `D:\llama\bin` 加到 PATH（否则会静默退化成纯 CPU）
5. 按配置组装参数并启动（当前 `BACKGROUND=on`，后台运行并写日志）

**判断启动成功**看日志这两行：

```
ggml_cuda_init: found 1 CUDA devices
listening on http://0.0.0.0:8080
```

再验证：

```powershell
Invoke-RestMethod http://127.0.0.1:8080/health
# 期望：{"status":"ok"}
```

### 前台运行（想直接看输出）

把配置改成 `BACKGROUND=off`，再跑脚本，窗口里会滚动日志，`Ctrl+C` 退出。

---

## 三、关闭 / 重启

```powershell
# 查看是否在跑
Get-Process llama-server -ErrorAction SilentlyContinue | Select-Object Id, StartTime, @{n='VRAM_MB';e={'见 nvidia-smi'}}

# 关闭
Get-Process llama-server -ErrorAction SilentlyContinue | Stop-Process -Force

# 或者按 PID 关
taskkill /PID 24900 /F

# 重启 = 关掉 + 再跑脚本
cd D:\llama\start; pwsh -File .\llama-server.ps1
```

后台模式下脚本不会占住窗口，关闭就是杀 `llama-server` 进程本身（没有任何系统服务或自启项，重启电脑也不会自动起来）。

### 查看日志

```powershell
Get-Content D:\llama\start\llama-server.err.log -Tail 30 -Wait   # 实时跟随
Get-Content D:\llama\start\llama-server.log -Tail 30
```

`err.log` 里才是真正的运行日志（llama.cpp 输出走 stderr），`.log` 基本是空的。

---

## 四、修改配置

改 `D:\llama\start\llama-server_config.txt`，**改完必须重启服务**才生效。常用项：

| 配置项 | 含义 | 建议 |
|---|---|---|
| `LLAMA_DIR` | 程序目录 | `D:\llama\bin` |
| `CUDART_DIR` | CUDA DLL 目录 | 与 `LLAMA_DIR` 相同 |
| `MODEL_PATH` | GGUF 路径 | 换模型只改这里 |
| `HOST` | 监听地址 | `0.0.0.0` 允许局域网；只本机用改 `127.0.0.1` |
| `PORT` | 端口 | 默认 8080，与 Ollama(11434) 不冲突 |
| `ALIAS` | API 里的模型名 | 客户端填的就是这个 |
| `NGL` | 卸载到 GPU 的层数 | 99=尽量全上卡 |
| `CTX` | 上下文长度 | 8192；显存紧改 4096 |
| `CTK` | K 缓存量化 | `q8_0` 省显存 |
| `CTV` | V 缓存量化 | **必须留空**（量化 V 需要 FA，Pascal 不支持） |
| `THREADS` | CPU 线程 | 6（i7-8700 物理核数，别开超线程） |
| `BATCH`/`UBATCH` | 批大小 | 2048/512 够用 |
| `FLASH_ATTN` | Flash Attention | **Pascal 必须 off** |
| `NO_MMAP` | 关闭 mmap | on（脚本会转成 `--load-mode none`） |
| `PARALLEL` | 并发槽位 | 1 最省显存，多客户端才加 |
| `USE_JINJA` | 对话模板 | on，支持工具调用 |
| `BACKGROUND` | 后台运行 | on 日常用，off 调试用 |
| `LOG_FILE` | 后台日志路径 | `D:\llama\start\llama-server.log` |
| `EXTRA_ARGS` | 追加参数 | 如 `--api-key 你的密钥` |

> 注意：本机 8GB 显存，`CTX=8192` + Q4_K_M 已占约 5.7GB。若同时还要跑 SenseVoice ASR（约 1.9GB），把 `CTX` 降到 4096，或先停 LLM。

---

## 五、下载 / 更换模型

### 5.1 目录约定

所有 GGUF 放 `D:\llama\models`，然后改配置的 `MODEL_PATH` 指向它。

### 5.2 分片模型（重点）

Qwen 官方 GGUF 常用分片，例如：

```
qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf
qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf
```

规则：**两个都下到同一目录，`MODEL_PATH` 只填第 1 片**，llama.cpp 会自动找剩余分片。缺片会加载失败。

### 5.3 用 ModelScope 下载（国内推荐，支持续传）

先查仓库里有哪些量化档（浏览器打开 `https://modelscope.cn/models/Qwen/Qwen2.5-7B-Instruct-GGUF/files` 看文件名）。

```powershell
$env:MODELSCOPE_CACHE='D:\DoubaoWorkspace\LLM\models\modelscope'
& 'D:\DoubaoWorkspace\LLM\asr-env\Scripts\modelscope.exe' download `
  --model 'Qwen/Qwen2.5-7B-Instruct-GGUF' `
  --include '*q4_k_m*.gguf' `
  --local_dir 'D:\llama\models'
```

- `--model`：平台上的 `组织/模型名`
- `--include`：只下匹配的文件（通配符），避免把整仓库几十个量化档全拉下来
- `--local_dir`：落地目录
- 中断后重跑同一命令会从 `.incomplete` 续传

### 5.4 用 HuggingFace 镜像下载

```powershell
$env:HF_ENDPOINT='https://hf-mirror.com'
$env:HF_HUB_DISABLE_XET='1'
& 'D:\DoubaoWorkspace\LLM\asr-env\Scripts\hf.exe' download 'Qwen/Qwen2.5-7B-Instruct-GGUF' `
  --include '*q4_k_m*.gguf' --local-dir 'D:\llama\models'
```

### 5.5 浏览器直接下

hf-mirror 直链格式：

```
https://hf-mirror.com/<组织>/<模型>/resolve/main/<文件名>.gguf
```

例：

```
https://hf-mirror.com/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/main/qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf
https://hf-mirror.com/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/main/qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf
```

### 5.6 换模型三步

1. 下载新 GGUF 到 `D:\llama\models`
2. 改配置：`MODEL_PATH=` 新文件路径；顺手把 `ALIAS=` 改成能认出的名字（客户端里显示这个）
3. 重启服务，看日志 `offloaded XX/XX layers`

### 5.7 量化档怎么选（8GB 卡）

| 档位 | 7B 体积 | 说明 |
|---|---|---|
| `q4_k_m` | 约 4.4GB | 默认推荐，质量/体积平衡 |
| `iq4_xs` | 约 3.9GB | 更省显存，想和 ASR 共存时用 |
| `q5_k_m` | 约 5.2GB | 质量更好，但显存很紧 |
| `q3_k_m` | 约 3.6GB | 明显更省，质量略降 |

想彻底轻松，可以换 `Qwen2.5-3B-Instruct-GGUF` 的 `q4_k_m`（约 2GB），速度和显存都友好。

### 5.8 需要更多功能时

```powershell
# 查询量化工具用法（把 f16 压成 q4 等）
& 'D:\llama\bin\llama-quantize.exe' --help

# 查看模型元信息
& 'D:\llama\bin\llama-cli.exe' -m D:\llama\models\xxx.gguf --no-warmup -p "" -n 0
```

---

## 六、Web 页面用法

浏览器打开：

```
本机：http://127.0.0.1:8080
局域网：http://192.168.18.69:8080
```

自带聊天界面，模型已就绪可直接对话。

Settings 里几个关键项：

| 设置 | 说明 |
|---|---|
| **API Key** | 只有服务端启动时加了 `--api-key` 才需要填，当前没设，留空 |
| System Prompt | 自定义模型行为 |
| Show Models | 侧栏显示模型管理 |
| Enter 发送 | 关掉则 Enter 换行、Ctrl+Enter 发送 |

> 日志里的 `security: no API key is set and CORS allows all origins` 表示服务端未开鉴权，局域网内任何人可直接调用。要在意就加 `EXTRA_ARGS=--api-key 你的密钥`，然后 Web 页和客户端都填同一个值。

---

## 七、局域网客户端 API 调用

服务监听 `0.0.0.0`，同一网段设备都能调。

### 7.1 第一步：放行防火墙（只需一次，管理员权限）

```powershell
New-NetFirewallRule -DisplayName 'llama.cpp 8080' -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow
```

不加这条规则，手机/别的电脑只能本机访问。

### 7.2 连接参数（所有客户端通用）

| 参数 | 值 |
|---|---|
| Base URL | `http://192.168.18.69:8080/v1`（本机可用 `127.0.0.1`） |
| API Key | 留空（或服务端设了密钥就填那个值） |
| Model | `qwen25-7b-q4` |

### 7.3 客户端选择

- **Chatbox / Cherry Studio / Open WebUI**：选 OpenAI 兼容，按上面三项填
- **VS Code 的 Continue / Cline**：Provider 选 OpenAI Compatible，同上
- **手机浏览器**：直接开 `http://192.168.18.69:8080` 用自带页面，不用配任何参数

### 7.4 命令行验证

PowerShell：

```powershell
$body = @{
  model = 'qwen25-7b-q4'
  messages = @(@{ role = 'user'; content = '你好，介绍一下你自己' })
  max_tokens = 200
} | ConvertTo-Json -Depth 5

Invoke-RestMethod 'http://192.168.18.69:8080/v1/chat/completions' `
  -Method Post -ContentType 'application/json; charset=utf-8' `
  -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

curl（Windows 自带 `curl.exe`）：

```powershell
curl.exe http://192.168.18.69:8080/v1/chat/completions `
  -H "Content-Type: application/json" `
  -d "{\"model\":\"qwen25-7b-q4\",\"messages\":[{\"role\":\"user\",\"content\":\"你好\"}]}"
```

### 7.5 Python（openai SDK）

```python
from openai import OpenAI

client = OpenAI(base_url="http://192.168.18.69:8080/v1", api_key="none")

resp = client.chat.completions.create(
    model="qwen25-7b-q4",
    messages=[{"role": "user", "content": "把这段会议记录整理成待办事项：……"}],
    temperature=0.3,
)
print(resp.choices[0].message.content)
```

### 7.6 其他可用端点

| 端点 | 说明 |
|---|---|
| `GET /health` | 健康检查，返回 `{"status":"ok"}` |
| `GET /v1/models` | 列出模型及别名 |
| `POST /v1/chat/completions` | 对话（支持 stream:true 流式） |
| `POST /v1/completions` | 纯文本补全 |
| `POST /v1/embeddings` | 需加载 embedding 模型才有意义 |

---

## 八、查看显卡利用率与显存

### 8.1 一次性快照（最准）

```powershell
nvidia-smi
```

关注三处：

- `Memory-Usage`：显存占用（如 `5708MiB / 8192MiB`）
- `GPU-Util`：算力利用率百分比
- `Processes`：哪个进程在用（WDDM 模式下显存列可能显示 N/A）

### 8.2 实时刷新（观察推理时的波动）

```powershell
nvidia-smi -l 1      # 每秒刷新，Ctrl+C 退出
nvidia-smi -l 2      # 每 2 秒
```

### 8.3 只取关键字段（适合脚本/一眼看）

```powershell
nvidia-smi --query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu,power.draw --format=csv
```

输出列含义：型号、总显存、已用、空闲、GPU 利用率、温度、功耗。

### 8.4 看是哪个进程占显存

```powershell
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
```

### 8.5 图形界面

`Ctrl+Shift+Esc` → 性能 → GPU 0，看"专用 GPU 内存"和"3D/Compute"曲线。

### 8.6 PyTorch 查本进程显存

```python
import torch
print(torch.cuda.memory_allocated() / 1024**3)   # 当前张量占用 GB
print(torch.cuda.memory_reserved()  / 1024**3)   # 缓存预留 GB
print(torch.cuda.max_memory_allocated() / 1024**3)  # 峰值 GB
```

只能看当前 Python 进程，llama-server 不适用，看整卡用 `nvidia-smi`。

### 8.7 判断"是不是全在 GPU 上跑"

看启动日志：

```
llama_model_load: offloading 29/29 layers to GPU
```

- `29/29` = 全部层在 GPU，最快
- `27/29` 之类 = 有层留在 CPU，速度会掉一截，需要降 `CTX` / 换更小量化 / 降 `NGL`

---

## 九、和 Ollama / SenseVoice 共存注意

| 组合 | 情况 |
|---|---|
| llama.cpp + Ollama 同时跑 7B | ❌ 8GB 塞不下，二选一 |
| llama.cpp + SenseVoice ASR | ⚠️ 剩约 2.3GB，ASR 要 1.9GB，建议 `CTX=4096` |
| 只跑 llama.cpp | ✅ 最稳，`CTX=8192` 没问题 |

- Ollama 监听 11434、并会开机自启；llama.cpp 是 8080、不会自启，互不冲突但要抢显存。
- 需要时可以先 `Get-Process ollama* | Stop-Process` 再启动本服务。

---

## 十、常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 启动报 `invalid argument: --no-mmap` | 新版 llama.cpp 移除了该参数 | 脚本已改为 `--load-mode none`，别手写旧的 |
| 报 `quantized V cache requires flash_attn to be enabled` | `CTV=q8_0` 需要 FA，Pascal 不支持 | `CTV` 留空（f16 V 缓存），只保留 `CTK=q8_0` |
| 只有个位数 tok/s | CUDA DLL 没进 PATH / 层没卸载 | 检查 `CUDART_DIR`，看日志 `offloaded` 比例 |
| 加载失败提示找不到分片 | 分片 GGUF 缺文件 | 所有分片放同一目录，`MODEL_PATH` 填第 1 片 |
| 端口被占用 | 旧实例没退 | 脚本会打印占用 PID，先 `Stop-Process` |
| 局域网访问不了 | 防火墙没放行 | 执行第七节的 `New-NetFirewallRule` |
| 报 401 | 服务端设了 `--api-key` | 客户端和 Web 页面都填同一密钥 |
| 中文回答带奇怪符号 / 不遵循指令 | 对话模板没生效 | 保持 `USE_JINJA=on`，客户端不要再套模板 |
| 想换更省显存的 | 7B Q4 仍偏重 | 换 `iq4_xs` 或 3B 模型 |

---

## 附：一条命令快速自检

```powershell
cd D:\llama\start
Get-Process llama-server -ErrorAction SilentlyContinue | Select-Object Id, StartTime
Invoke-RestMethod http://127.0.0.1:8080/health
nvidia-smi --query-gpu=memory.used,memory.free,utilization.gpu --format=csv
Get-Content .\llama-server.err.log -Tail 5
```
