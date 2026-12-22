# Windows x64, Python 3.13 and .NET Framework 4.x. Keeps all product files together.
[CmdletBinding()]
param([string]$InstallDir = 'D:\LenovoSoftstore\Install\GazePilot',
      [switch]$Offline)
$ErrorActionPreference = 'Stop'
$InstallDir = [IO.Path]::GetFullPath($InstallDir)
$packages = Join-Path $InstallDir 'packages'
$models = Join-Path $InstallDir 'models'
$cache = Join-Path $InstallDir 'cache'
$runtime = Join-Path $InstallDir 'runtime'
$app = Join-Path $InstallDir 'app'
$python = Join-Path $runtime 'Scripts\python.exe'
$model = Join-Path $models 'face_landmarker.task'
$requirements = Join-Path $PSScriptRoot 'requirements.txt'
$bin = Join-Path $InstallDir (([string][char]0x7738) + [char]0x70b9 + '.exe')
$ico = Join-Path $InstallDir 'GazePilot.ico'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$hash = '64184E229B263107BC2B804C6625DB1341FF2BB731874B0BCC2FE6544E0BC9FF'

foreach ($dir in @($InstallDir,$packages,$models,$cache,$app)) {
    [void][IO.Directory]::CreateDirectory($dir)
}
if (-not (Test-Path -LiteralPath $python)) {
    & python -c "import sys; sys.exit(0 if sys.version_info[:2] == (3,13) and sys.maxsize > 2**32 else 1)"
    if ($LASTEXITCODE -ne 0) { throw "Requires Python 3.13 x64" }
    & python -m venv $runtime
    if ($LASTEXITCODE -ne 0) { throw 'Cannot initialize runtime' }
}
if (-not $Offline) {
    & $python -m pip download --no-cache-dir --disable-pip-version-check --only-binary=:all: --dest $packages -r $requirements
    if ($LASTEXITCODE -ne 0) { throw 'Cannot download packages' }
    if (-not (Test-Path -LiteralPath $model)) {
        Invoke-WebRequest -UseBasicParsing -Uri 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task' -OutFile $model -TimeoutSec 90
    }
}
if ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash -ne $hash) {
    throw 'Face Landmarker model does not match the expected file.'
}
& $python -m pip install --quiet --no-index --no-cache-dir --disable-pip-version-check --find-links $packages -r $requirements
if ($LASTEXITCODE -ne 0) { throw 'Installation failed' }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed' }
foreach ($file in @('camera.py','dashboard.py','design.py','gaze_math.py','main.py','overlays.py','tracking.py','win_pointer.py')) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Destination $app
}
foreach ($file in @('README.md','requirements.txt','preview.png')) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $file) -Destination $InstallDir
}
& $python -B -c "import sys; sys.path.insert(0,sys.argv[1]); from PySide6.QtWidgets import QApplication; from design import logo; a=QApplication([]); sys.exit(0 if logo().save(sys.argv[2],'ICO') else 1)" $app $ico
if ($LASTEXITCODE -ne 0) { throw 'Icon export failed' }
& $compiler /nologo /codepage:65001 /target:winexe /optimize+ /reference:System.Windows.Forms.dll "/win32icon:$ico" "/out:$bin" (Join-Path $PSScriptRoot 'Launcher.cs')
if ($LASTEXITCODE -ne 0) { throw 'Could not build launcher' }
$check = Start-Process -FilePath $bin -ArgumentList '--check' -WindowStyle Hidden -Wait -PassThru
if ($check.ExitCode -ne 0) { throw "App check failed ($($check.ExitCode))" }
Write-Output "Ready: $bin"
