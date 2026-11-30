# 启动弈识 YISHI
#
#   .\start.ps1                    # 默认 http://127.0.0.1:8902
#   .\start.ps1 -Port 8903         # 换端口
#   .\start.ps1 -Lan               # 局域网访问（手机同网，无认证，别在公共网络用）
#   .\start.ps1 -Python C:\Python312\python.exe
#   .\start.ps1 -ModelDir D:\models
#
# 依赖：python -m pip install -r requirements.txt
# 本地识别模型（可选，只影响没有公开字幕的视频）：python tools\setup_models.py
param(
    [int]$Port = 8902,
    [switch]$Lan,
    [string]$Python = "",
    [string]$ModelDir = ""
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

$probe = 'import sys; print(sys.executable)'
$pyExe = ""

function Test-Python([string]$exe) {
    # 真跑一下，能拿到 sys.executable 才算可用（Windows 商店的 python.exe 是个空壳）
    try {
        $out = & $exe -c $probe 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) {
            $line = [string](@($out)[-1])
            if ($line.Trim()) { return $line.Trim() }
        }
    } catch { }
    return ""
}

# 1) 找 Python：显式参数 > 环境变量 > 项目 venv > PATH 里的 python > py -3 > DSH 运行时
if ($Python) {
    $pyExe = Test-Python $Python
    if (-not $pyExe) {
        Write-Host "指定的 Python 不能用：$Python" -ForegroundColor Red
        exit 1
    }
}
if (-not $pyExe -and $env:YISHI_PYTHON) {
    $pyExe = Test-Python $env:YISHI_PYTHON
}
if (-not $pyExe) {
    foreach ($venv in @('.venv\Scripts\python.exe', 'venv\Scripts\python.exe')) {
        $cand = Join-Path $here $venv
        if (Test-Path $cand) {
            $pyExe = Test-Python $cand
            if ($pyExe) { break }
        }
    }
}
if (-not $pyExe) {
    $pyExe = Test-Python 'python'
}
if (-not $pyExe) {
    try {
        $out = & py -3 -c $probe 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) {
            $line = [string](@($out)[-1])
            if ($line.Trim()) { $pyExe = $line.Trim() }
        }
    } catch { }
}
if (-not $pyExe -and $env:DSH_HOME) {
    # 在 DSH 运行时里跑的时候，兜底用它的解释器（新用户一般用不到这一段）
    $cands = @(Get-ChildItem -Path (Join-Path $env:DSH_HOME 'dsh-runtimes\*\dependencies\python\python.exe') -File -ErrorAction SilentlyContinue)
    foreach ($c in $cands) {
        $pyExe = Test-Python $c.FullName
        if ($pyExe) { break }
    }
}
if (-not $pyExe) {
    Write-Host "没找到可用的 Python 3.10+。" -ForegroundColor Yellow
    Write-Host "  1) 安装 Python 3.10+，安装时勾选 Add Python to PATH" -ForegroundColor Yellow
    Write-Host "  2) 或者显式指定： .\start.ps1 -Python C:\Python312\python.exe" -ForegroundColor Yellow
    exit 1
}

# 2) 模型目录：默认放纯 ASCII 路径（Windows 上 sentencepiece 读不了中文路径）
$defaultRoot = Join-Path $env:USERPROFILE 'yishi-models'
if ($ModelDir) {
    $env:YISHI_ASR_MODEL = Join-Path $ModelDir 'sensevoice'
    $env:MODELSCOPE_CACHE = Join-Path $ModelDir 'cache'
} else {
    if (-not $env:YISHI_ASR_MODEL) { $env:YISHI_ASR_MODEL = Join-Path $defaultRoot 'sensevoice' }
    if (-not $env:MODELSCOPE_CACHE) { $env:MODELSCOPE_CACHE = Join-Path $defaultRoot 'cache' }
}
if ($env:YISHI_ASR_MODEL -match '[^\x00-\x7F]') {
    Write-Host "模型路径含非 ASCII 字符：$env:YISHI_ASR_MODEL" -ForegroundColor Yellow
    Write-Host "  Windows 上 sentencepiece 读不了中文路径，请用 -ModelDir 指到纯英文目录。" -ForegroundColor Yellow
}

# 3) 依赖 / 模型 / 密钥的提示（缺了也照常起服务，只是对应功能会降级）
$check = "import importlib.util as u; miss=[m for m in ('PIL','numpy','imageio_ffmpeg','modelscope','funasr') if u.find_spec(m) is None]; print(','.join(miss))"
$miss = ""
try { $miss = (& $pyExe -c $check 2>$null | Select-Object -Last 1) } catch { }
if ($miss) {
    Write-Host "缺依赖：$miss" -ForegroundColor Yellow
    Write-Host "  先安装： $pyExe -m pip install -r requirements.txt" -ForegroundColor Yellow
    Write-Host "  （缺 funasr 时仍可打开界面、浏览已有数据，但没有公开字幕的视频无法识别）" -ForegroundColor DarkGray
}

$modelFile = Join-Path $env:YISHI_ASR_MODEL 'model.pt'
if (-not (Test-Path $modelFile)) {
    Write-Host "本地识别模型还没准备（可选，约 900MB，只影响 ASR）：" -ForegroundColor Yellow
    Write-Host "  $pyExe tools\setup_models.py" -ForegroundColor Yellow
}

$credFile = Join-Path $env:USERPROFILE '.dsh\.credentials.yaml'
if (-not $env:YISHI_LLM_KEY -and -not (Test-Path $credFile)) {
    Write-Host "没有 DeepSeek 密钥：章节标题 / 摘要会退回规则抽取（流水线不中断）。" -ForegroundColor DarkGray
    Write-Host "  要接 DeepSeek：`$env:YISHI_LLM_KEY = 'sk-...' 后再启动。" -ForegroundColor DarkGray
}

# 4) 端口：被占用时不杀进程。若占用的就是弈识，直接提示打开；否则顺延一个端口
function Test-PortFree([int]$p) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect('127.0.0.1', $p, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne(400)) { return $true }
        $client.EndConnect($iar)
        return $false
    } catch {
        return $true
    } finally {
        $client.Close()
    }
}

$usePort = $Port
if (-not (Test-PortFree $usePort)) {
    $already = $false
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$usePort/api/health" -TimeoutSec 2 -UseBasicParsing
        if ($resp.StatusCode -eq 200) { $already = $true }
    } catch { }
    if ($already) {
        Write-Host "端口 $usePort 上已经有一个弈识实例在跑：http://127.0.0.1:$usePort" -ForegroundColor Green
        Write-Host "直接打开它即可，不用再起一个。（要并行调试： .\start.ps1 -Port 8903）" -ForegroundColor DarkGray
        exit 0
    }
    Write-Host "端口 $usePort 被其他程序占用（不会结束它）。" -ForegroundColor Yellow
    $alt = $Port + 1
    if (Test-PortFree $alt) {
        Write-Host "改用 $alt" -ForegroundColor Yellow
        $usePort = $alt
    } else {
        Write-Host "端口 $alt 也被占用。请换一个： .\start.ps1 -Port 8910" -ForegroundColor Yellow
        exit 1
    }
}

# 5) 起服务（前台运行，Ctrl+C 停止）
$serverArgs = @((Join-Path $here 'app\server.py'), '--port', "$usePort")
if ($Lan) { $serverArgs += '--lan' }

if ($Lan) {
    Write-Host "弈识 YISHI  →  局域网模式（端口 $usePort）" -ForegroundColor Green
} else {
    Write-Host "弈识 YISHI  →  http://127.0.0.1:$usePort" -ForegroundColor Green
}
Write-Host "（Ctrl+C 停止）" -ForegroundColor DarkGray

& $pyExe @serverArgs
