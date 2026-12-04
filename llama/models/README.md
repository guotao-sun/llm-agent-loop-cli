# models 目录说明

本目录用于存放 **GGUF 模型权重**，不提交到 Git（体积大、且可由下面的命令随时重新下载）。

---

## 一、当前使用的模型

| 项 | 值 |
|---|---|
| 模型 | Qwen2.5-7B-Instruct |
| 量化 | Q4_K_M |
| 格式 | 分片 GGUF（2 片） |
| 体积 | 约 4.36 GB（3808MB + 658MB） |
| 授权 | Apache-2.0 |
| 用途 | 本地对话 / 会后纪要整理 |

分片文件名：

```
qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf
qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf
```

> 分片规则：所有分片放同一目录，`MODEL_PATH` **只填第 1 片**，llama.cpp 自动找剩余分片；缺片会加载失败。

---

## 二、下载方式

### 方式 A：ModelScope（国内推荐，支持续传）

```powershell
$env:MODELSCOPE_CACHE='D:\DoubaoWorkspace\LLM\models\modelscope'
& 'D:\DoubaoWorkspace\LLM\asr-env\Scripts\modelscope.exe' download `
  --model 'Qwen/Qwen2.5-7B-Instruct-GGUF' `
  --include '*q4_k_m*.gguf' `
  --local_dir 'D:\llama\models'
```

- `--model`：`组织/模型名`，先在 `https://modelscope.cn/models` 搜到目标仓库
- `--include`：通配符过滤，避免拉下整仓库几十个量化档
- `--local_dir`：落地目录，改成自己的模型目录
- 中断后重跑同一命令会从 `.incomplete` 续传

### 方式 B：HuggingFace 镜像

```powershell
$env:HF_ENDPOINT='https://hf-mirror.com'
$env:HF_HUB_DISABLE_XET='1'
& 'D:\DoubaoWorkspace\LLM\asr-env\Scripts\hf.exe' download 'Qwen/Qwen2.5-7B-Instruct-GGUF' `
  --include '*q4_k_m*.gguf' --local-dir 'D:\llama\models'
```

### 方式 C：浏览器直链

hf-mirror 直链格式：

```
https://hf-mirror.com/<组织>/<模型>/resolve/main/<文件名>.gguf
```

Qwen2.5-7B-Instruct Q4_K_M 的两个分片：

```
https://hf-mirror.com/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/main/qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf
https://hf-mirror.com/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/main/qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf
```

---

## 三、量化档怎么选（8GB 显存）

| 档位 | 7B 体积 | 说明 |
|---|---|---|
| `q4_k_m` | 约 4.4GB | 默认推荐，质量与体积平衡 |
| `iq4_xs` | 约 3.9GB | 更省显存，需与 ASR 共存时选 |
| `q5_k_m` | 约 5.2GB | 质量更好，但 8GB 卡偏紧 |
| `q3_k_m` | 约 3.6GB | 明显更省，质量略降 |

想彻底宽松，可换 `Qwen2.5-3B-Instruct-GGUF` 的 `q4_k_m`（约 2GB）。

---

## 四、放好之后怎么接上服务

1. 确认文件在本目录，且没有 `.incomplete` 残留：

```powershell
Get-ChildItem .\models | Select-Object Name, @{n='GB';e={[math]::Round($_.Length/1GB,2)}}
```

2. 改 `llama\start\llama-server_config.txt`：

```text
MODEL_PATH=D:\llama\models\qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf
ALIAS=qwen25-7b-q4
```

3. 重启服务，看日志 `offloaded XX/XX layers to GPU`

---

## 五、注意事项

- **不要提交权重到 Git**：单文件超过 GitHub 100MB 硬限制，整体也远超仓库上限。
- **授权**：Qwen2.5 系列为 Apache-2.0，可用于商用，但再分发需保留 LICENSE 与 NOTICE；其他模型（Llama、Gemma、DeepSeek 等）各有自定义协议，下载前看一眼页面。
- **校验完整性**：优先用官方 CLI 下载，浏览器下大文件容易中断；下完核对体积是否与页面标注一致。
- **磁盘规划**：单个 7B Q4 约 4.4GB，建议同目录只保留 1~2 个常用量化档。
