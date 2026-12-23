$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot

Write-Host "[1/3] 正在检查 Python..." -ForegroundColor Cyan

if (Get-Command py -ErrorAction SilentlyContinue) {
    $pythonCommand = "py"
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $pythonCommand = "python"
} else {
    Write-Host "未找到 Python 3。" -ForegroundColor Red
    Write-Host "请安装 Python 3，并在安装时启用 Add Python to PATH。"
    exit 1
}

& $pythonCommand --version
if ($LASTEXITCODE -ne 0) {
    Write-Host "Python 无法正常启动。" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "[2/3] 正在检查 PyInstaller..." -ForegroundColor Cyan

& $pythonCommand -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "未安装 PyInstaller，正在自动安装..." -ForegroundColor Yellow
    & $pythonCommand -m pip install pyinstaller
    if ($LASTEXITCODE -ne 0) {
        Write-Host "PyInstaller 安装失败。" -ForegroundColor Red
        exit 1
    }
}

Write-Host ""
Write-Host "[3/3] 正在打包可执行文件..." -ForegroundColor Cyan

& $pythonCommand packaging/build_exe.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "打包失败，请查看上方错误信息。" -ForegroundColor Red
    exit 1
}

if (Get-Command ie4uinit.exe -ErrorAction SilentlyContinue) {
    Write-Host "正在刷新 Windows 图标缓存..." -ForegroundColor Cyan
    & ie4uinit.exe -ClearIconCache
    & ie4uinit.exe -show
}

Write-Host ""
Write-Host "打包完成：" -ForegroundColor Green
Write-Host (Join-Path $projectRoot "3DPrint_Taximeter_Calculator") -ForegroundColor Green
exit 0

