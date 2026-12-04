<#
llama-server 启动脚本
配套配置：llama-server_config.txt（同目录，首次运行自动生成模板）
用法：pwsh -File ./llama-server.ps1
#>

$ErrorActionPreference = 'Stop'
$ConfigPath = Join-Path $PSScriptRoot 'llama-server_config.txt'

# 缺配置时生成默认模板
if (-not (Test-Path -LiteralPath $ConfigPath)) {
@'
# llama.cpp 服务启动配置（改完重跑脚本生效）

# --- 路径 ---
LLAMA_DIR=D:\llama\bin
CUDART_DIR=D:\llama\bin
MODEL_PATH=D:\llama\models\qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf

# --- 网络 ---
HOST=0.0.0.0
PORT=8080
ALIAS=qwen25-7b-q4

# --- 显存与性能 ---
NGL=99
CTX=8192
CTK=q8_0
CTV=q8_0
THREADS=6
BATCH=2048
UBATCH=512
FLASH_ATTN=off
NO_MMAP=on
PARALLEL=1
USE_JINJA=on

# --- 运行方式 ---
BACKGROUND=off
LOG_FILE=D:\llama\start\llama-server.log
EXTRA_ARGS=
'@ | Set-Content -LiteralPath $ConfigPath -Encoding UTF8
    Write-Host "[info] config template created: $ConfigPath"
    Write-Host "[info] edit LLAMA_DIR / CUDART_DIR / MODEL_PATH, then run again."
    exit 0
}

# 解析配置
$cfg = @{}
Get-Content -LiteralPath $ConfigPath -Encoding UTF8 | ForEach-Object {
    $line = $_.Trim()
    if ($line -eq '' -or $line.StartsWith('#')) { return }
    $idx = $line.IndexOf('=')
    if ($idx -lt 1) { return }
    $cfg[$line.Substring(0, $idx).Trim().ToUpper()] = $line.Substring($idx + 1).Trim()
}

function Get-Cfg([string]$key, [string]$default = '') {
    if ($cfg.ContainsKey($key) -and $cfg[$key] -ne '') { return $cfg[$key] }
    return $default
}

$llamaDir  = Get-Cfg 'LLAMA_DIR'
$cudartDir = Get-Cfg 'CUDART_DIR' $llamaDir
$model     = Get-Cfg 'MODEL_PATH'
$httpHost  = Get-Cfg 'HOST' '127.0.0.1'
$port      = Get-Cfg 'PORT' '8080'

# 校验
$exe = Join-Path $llamaDir 'llama-server.exe'
if (-not (Test-Path -LiteralPath $exe))       { throw "[error] llama-server.exe not found: $exe" }
if (-not (Test-Path -LiteralPath $model))     { throw "[error] model file not found: $model" }
if (-not (Test-Path -LiteralPath $cudartDir)) { throw "[error] cudart dir not found: $cudartDir" }

# 端口占用检查
$conn = Get-NetTCPConnection -LocalPort ([int]$port) -State Listen -ErrorAction SilentlyContinue
if ($conn) { throw "[error] port $port already in use (pid=$($conn[0].OwningProcess))" }

# CUDA DLL 优先加入 PATH
$env:PATH = "$cudartDir;$llamaDir;$env:PATH"
Write-Host "[info] PATH prepended: $cudartDir"

# 组装参数
$cmdArgs = @(
    '-m', $model,
    '--host', $httpHost,
    '--port', $port,
    '-ngl', (Get-Cfg 'NGL' '99'),
    '-c',   (Get-Cfg 'CTX' '8192'),
    '-t',   (Get-Cfg 'THREADS' '6'),
    '-b',   (Get-Cfg 'BATCH' '2048'),
    '-ub',  (Get-Cfg 'UBATCH' '512'),
    '-np',  (Get-Cfg 'PARALLEL' '1')
)

$alias = Get-Cfg 'ALIAS'
if ($alias) { $cmdArgs += @('--alias', $alias) }

$ctk = Get-Cfg 'CTK'
if ($ctk) { $cmdArgs += @('-ctk', $ctk) }
$ctv = Get-Cfg 'CTV'
if ($ctv) { $cmdArgs += @('-ctv', $ctv) }

if ((Get-Cfg 'FLASH_ATTN' 'off') -eq 'on') { $cmdArgs += @('-fa', 'on') }
else                                       { $cmdArgs += @('-fa', 'off') }

# 关闭 mmap：新版 llama.cpp 用 --load-mode none（老版本是 --no-mmap）
if ((Get-Cfg 'NO_MMAP' 'on') -eq 'on')    { $cmdArgs += @('--load-mode', 'none') }
if ((Get-Cfg 'USE_JINJA' 'on') -eq 'on')  { $cmdArgs += '--jinja' }

$extra = Get-Cfg 'EXTRA_ARGS'
if ($extra) { $cmdArgs += ($extra -split ' ' | Where-Object { $_ -ne '' }) }

Write-Host "[info] launching: $exe"
Write-Host "[info] args: $($cmdArgs -join ' ')"

# 启动
$background = (Get-Cfg 'BACKGROUND' 'off') -eq 'on'
$logFile    = Get-Cfg 'LOG_FILE'

if ($background) {
    if (-not $logFile) { throw '[error] LOG_FILE required when BACKGROUND=on' }
    $errLog = [IO.Path]::ChangeExtension($logFile, '.err.log')
    $proc = Start-Process -FilePath $exe -ArgumentList $cmdArgs `
        -RedirectStandardOutput $logFile -RedirectStandardError $errLog `
        -WindowStyle Hidden -PassThru
    Write-Host "[info] started in background, pid=$($proc.Id)"
    Write-Host "[info] log: $logFile / $errLog"
} else {
    Write-Host '[info] running in foreground, Ctrl+C to stop.'
    & $exe @cmdArgs
}
