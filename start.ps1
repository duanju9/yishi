# 启动弈识 YISHI
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

$py = $null
foreach ($c in @('python', 'py')) {
    try {
        & $c -c "import sys" 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { $py = $c; break }
    } catch { }
}
if (-not $py) {
    $cand = Join-Path $env:LOCALAPPDATA 'dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe'
    if (Test-Path $cand) { $py = $cand }
}
if (-not $py) {
    Write-Host "没找到 Python 3.10+，请先安装，或用完整路径运行 app\server.py" -ForegroundColor Yellow
    exit 1
}

$model = Join-Path $env:USERPROFILE 'yishi-models\sensevoice\model.pt'
if (-not (Test-Path $model)) {
    Write-Host "首次使用需要下载本地识别模型（约 900MB）：" -ForegroundColor Yellow
    Write-Host "  python tools\setup_models.py" -ForegroundColor Yellow
}

Write-Host "弈识 YISHI  →  http://127.0.0.1:8902" -ForegroundColor Green
& $py (Join-Path $here 'app\server.py') --port 8902
