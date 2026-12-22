param(
    [switch]$SkipModels,
    [switch]$SkipTests,
    [switch]$GpuProvider
)
$ErrorActionPreference = 'Stop'
# Force UTF-8 for every child Python process; GitHub Windows runners otherwise
# may use cp1252 and crash when Japanese status messages are printed.
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Assert-NativeExit([string]$Label) {
    if ($LASTEXITCODE -ne 0) { throw "$Label に失敗しました (exit=$LASTEXITCODE)" }
}

if ($env:OS -ne 'Windows_NT') { throw 'このビルドスクリプトはWindows上で実行してください。' }
$PythonExe = $null
$PyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
if ($PyLauncher) {
    $Candidate = & $PyLauncher.Source -3.11 -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $Candidate -and (Test-Path $Candidate.Trim())) {
        $PythonExe = $Candidate.Trim()
    }
}
if (-not $PythonExe) {
    $PythonCmd = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($PythonCmd) {
        $CandidateVersion = & $PythonCmd.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
        if ($LASTEXITCODE -eq 0 -and $CandidateVersion.Trim() -eq '3.11') {
            $PythonExe = $PythonCmd.Source
        }
    }
}
if (-not $PythonExe) {
    throw 'Python 3.11 x64が必要です。https://www.python.org/downloads/release/python-3119/ からインストールしてください。'
}
$ver = & $PythonExe -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
Assert-NativeExit 'Pythonバージョン確認'
if ($ver -ne '3.11') { throw "Python 3.11が必要です。検出: $ver" }

if (-not (Test-Path '.venv')) { & $PythonExe -m venv .venv; Assert-NativeExit '仮想環境作成' }
$VenvPython = Join-Path $Root '.venv\Scripts\python.exe'
& $VenvPython -m pip install --upgrade pip wheel setuptools
Assert-NativeExit 'pip/wheel/setuptools導入'

# CPU PyTorch provides the DeepFilterNet reference frontend; the neural
# encoder/decoders themselves are run with the verified ONNX graphs.
& $VenvPython -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1+cpu torchaudio==2.5.1+cpu
Assert-NativeExit 'CPU版PyTorch導入'
& $VenvPython -m pip install -r requirements.txt
Assert-NativeExit 'Python依存関係導入'
if ($GpuProvider) {
    & $VenvPython -m pip uninstall -y onnxruntime
    Assert-NativeExit 'CPU版ONNX Runtime削除'
    & $VenvPython -m pip install -r requirements-gpu.txt
    Assert-NativeExit 'GPU版ONNX Runtime導入'
}
if (-not $SkipModels) {
    & $VenvPython scripts\download_models.py
    Assert-NativeExit 'AIモデル取得・検証'
}
if (-not $SkipTests) {
    & $VenvPython -m pytest -q
    Assert-NativeExit '自動テスト'
    & $VenvPython scripts\preflight.py
    Assert-NativeExit '配布前チェック'
}

& $VenvPython -c "from imageio_ffmpeg import get_ffmpeg_exe; print(get_ffmpeg_exe())"
Assert-NativeExit 'FFmpeg解決'
& $VenvPython -m PyInstaller --noconfirm --clean nova.spec
Assert-NativeExit 'PyInstallerビルド'

$Iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
if (-not $Iscc) {
    $Known = 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
    if (Test-Path $Known) { $Iscc = @{ Source = $Known } }
    else {
        $Winget = Get-Command winget.exe -ErrorAction SilentlyContinue
        if ($Winget) {
            winget install --id JRSoftware.InnoSetup -e --silent --accept-package-agreements --accept-source-agreements
            if ($LASTEXITCODE -eq 0 -and (Test-Path $Known)) { $Iscc = @{ Source = $Known } }
        }
        if (-not $Iscc) {
            throw 'Inno Setup 6がありません。https://jrsoftware.org/isdl.php からインストール後、再実行してください。'
        }
    }
}
& $Iscc.Source installer.iss
Assert-NativeExit 'Inno Setupインストーラー作成'

Write-Host 'BUILD COMPLETE' -ForegroundColor Green
Write-Host 'EXE folder: dist\NOVA_AI_RESTORATION'
Write-Host 'Installer:  dist_installer\NOVA_AI_RESTORATION_Setup_1.0.0.exe'
