# 打包成单文件 exe
# 用法：pwsh -File build.ps1 [-PublishDir 发布目录]
# 约定：不覆盖历史版本，每次输出带版本号的 exe，旧文件原样保留在 dist
param([string]$PublishDir)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# 优先用项目内的 .venv，避免动系统 Python
$py = "$PSScriptRoot\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "== 未找到 .venv，自动创建 ==" -ForegroundColor Cyan
    python -m venv "$PSScriptRoot\.venv"
    if (-not (Test-Path $py)) { Write-Host "创建虚拟环境失败" -ForegroundColor Red; exit 1 }
}

Write-Host "== 检查依赖 ==" -ForegroundColor Cyan
& $py -c "import PySide6" 2>$null
if ($LASTEXITCODE -ne 0) { & $py -m pip install "PySide6>=6.5" }
& $py -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) { & $py -m pip install pyinstaller }

$appVer = (& $py -c "from clock import APP_VERSION; print(APP_VERSION)" 2>$null | Select-Object -Last 1)
$appVer = "$appVer".Trim()
if (-not $appVer) { $appVer = "0.0.0" }
$appArch = (& $py -c "import struct; print('x64' if struct.calcsize('P')==8 else 'x86')" 2>$null | Select-Object -Last 1)
$appArch = "$appArch".Trim()
if (-not $appArch) { $appArch = "x64" }

$exeName = "浩哥时钟_v${appVer}_${appArch}"
$outExe = "dist\$exeName.exe"
Write-Host "  输出：dist\$exeName.exe" -ForegroundColor Green

# 不覆盖已有产物：同名 exe 存在时先改名留档
if (Test-Path $outExe) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    Rename-Item -LiteralPath $outExe -NewName "${exeName}_旧_$stamp.exe" -Force
    Write-Host "  同名产物已存在，旧文件留档为 ${exeName}_旧_$stamp.exe" -ForegroundColor DarkGray
}

$iconArg = @()
$iconPath = Join-Path $PSScriptRoot "assets\app.ico"
if (Test-Path $iconPath) { $iconArg = @("--icon", $iconPath) }

Write-Host "== 打包 ==" -ForegroundColor Cyan

# 预热：先在主进程把 Qt 二进制/文件缓存热起来，减少 isolated 子进程冷启动竞争
& $py -c "import PySide6.QtWidgets" 2>$null

# 偶发兜底：部分第三方注入组件（远程控制 / 界面定制框架）偶尔会把 PyInstaller
# 拉起的 isolated 子进程阻塞在解释器启动早期，表现为低 CPU、8~9MB 卡死。
# 检测到未出产物时，清理残留 python 与中间目录后自动重试一次。
$built = $false
for ($attempt = 1; $attempt -le 2; $attempt++) {
    if ($attempt -gt 1) {
        Write-Warning "第 $attempt 次打包未出产物（疑似 isolated 子进程被注入组件阻塞），清理残留后重试…"
        Get-Process python, pythonw -ErrorAction SilentlyContinue | Stop-Process -Force
        Start-Sleep -Seconds 2
        Remove-Item -Recurse -Force build -ErrorAction SilentlyContinue
    }

    & $py -m PyInstaller --noconfirm --clean --onefile --windowed --name "$exeName" `
      --specpath build --workpath build\work --distpath dist `
      @iconArg `
      --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets `
      --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick `
      --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtCharts `
      --exclude-module PySide6.QtPdf --exclude-module tkinter --exclude-module unittest `
      --exclude-module numpy --exclude-module cv2 --exclude-module PIL `
      "$PSScriptRoot\main.py"

    if (Test-Path $outExe) { $built = $true; break }
}

if (-not $built) {
    Write-Host "打包失败：连续两次未生成产物。可先退出远程控制客户端 / 在 Windhawk 中对 python.exe 禁用注入后再试。" -ForegroundColor Red
    exit 1
}

$mb = [math]::Round((Get-Item $outExe).Length / 1MB, 1)
Write-Host "== 完成：dist\$exeName.exe ($mb MB) ==" -ForegroundColor Green

# 刻意不清理 dist 里的其它 exe：每个历史版本都留着，方便随时回滚
$others = Get-ChildItem "dist\*.exe" -ErrorAction SilentlyContinue | Where-Object { $_.Name -ne "$exeName.exe" }
if ($others) {
    Write-Host "  dist 里保留的历史版本：$($others.Count) 个" -ForegroundColor DarkGray
    $others | ForEach-Object { Write-Host "    $($_.Name)" -ForegroundColor DarkGray }
}

# 可选：复制到指定发布目录（不传 -PublishDir 则只留在 dist），同名先留档，不覆盖旧文件
if ($PublishDir -and (Test-Path $PublishDir)) {
    $releaseExe = Join-Path $PublishDir "$exeName.exe"
    if (Test-Path $releaseExe) {
        $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
        Rename-Item -LiteralPath $releaseExe -NewName "${exeName}_旧_$stamp.exe" -Force
        Write-Host "  发布目录旧文件留档为 ${exeName}_旧_$stamp.exe" -ForegroundColor DarkGray
    }
    Copy-Item -LiteralPath $outExe -Destination $releaseExe -Force
    Write-Host "  已复制到发布目录：$releaseExe" -ForegroundColor Green
}

# 清掉 PyInstaller 中间产物
Remove-Item -Recurse -Force build -ErrorAction SilentlyContinue
Write-Host "  已清理打包中间目录 build\" -ForegroundColor DarkGray
