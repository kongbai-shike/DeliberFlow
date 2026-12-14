# 双击 start.bat 即可；或右键「使用 PowerShell 运行」本文件。
# 关闭窗口 = 停止服务。
$ErrorActionPreference = "Continue"
Set-Location -LiteralPath $PSScriptRoot

function Pause-Exit([int]$code) {
    Write-Host ""
    Write-Host "按回车关闭窗口..." -ForegroundColor DarkGray
    [void](Read-Host)
    exit $code
}

Write-Host "工作目录：$PWD" -ForegroundColor DarkGray

# 1) Python 是否可用
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "[X] 找不到 python 命令，请确认 Python 已安装并加入 PATH" -ForegroundColor Red
    Pause-Exit 1
}

# 2) 依赖检查（stderr 里可能有 warning，这里只看退出码）
$missing = @()
foreach ($m in @("fastapi", "uvicorn", "langgraph", "langchain_openai", "dotenv")) {
    $null = & python -c "import $m" 2>&1
    if ($LASTEXITCODE -ne 0) { $missing += $m }
}
if ($missing.Count -gt 0) {
    Write-Host "[X] 缺少依赖：$($missing -join ', ')" -ForegroundColor Red
    Write-Host "    先执行：pip install -r requirements.txt" -ForegroundColor Yellow
    Pause-Exit 1
}

# 3) API 配置
if (-not (Test-Path -LiteralPath ".env")) {
    Write-Host "[X] 缺少 .env" -ForegroundColor Red
    Write-Host "    需要两行：OPENAI_BASE_URL=... 与 OPENAI_API_KEY=..." -ForegroundColor Yellow
    Pause-Exit 1
}

# 4) 前端产物
if (-not (Test-Path -LiteralPath "frontend\dist\index.html")) {
    Write-Host "[X] 缺少 frontend\dist" -ForegroundColor Red
    Write-Host "    先构建：cd frontend; npm install; npm run build" -ForegroundColor Yellow
    Pause-Exit 1
}

# 5) 端口占用 —— 最常见的「运行失败」其实是端口被上一次的进程占着
$port = 8000
$busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    $owner = ($busy | Select-Object -First 1).OwningProcess
    $name = (Get-Process -Id $owner -ErrorAction SilentlyContinue).ProcessName
    Write-Host "[X] 端口 $port 已被占用（PID $owner / $name）" -ForegroundColor Red
    Write-Host "    可能上一次的服务还在跑，先试试打开 http://127.0.0.1:$port" -ForegroundColor Yellow
    Write-Host "    确实要重启：Stop-Process -Id $owner -Force" -ForegroundColor Yellow
    Pause-Exit 1
}

Write-Host ""
Write-Host "服务地址：http://127.0.0.1:8000" -ForegroundColor Green
Write-Host "Ctrl+C 或关闭窗口即停止。" -ForegroundColor DarkGray
Write-Host ""

& python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
Pause-Exit $LASTEXITCODE
