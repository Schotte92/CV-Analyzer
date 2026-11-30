<#
    Build CV-Analyzer as a single Windows EXE (PyInstaller).

    Run from the repository root:

        powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1

    Requirements:
      * Miniforge with the conda environment "cv-analyzer-build"
        (see packaging\README.md)
      * the files must be in a checkout of this repository (paths are
        resolved relative to the repository root)

    Result:
      dist\CV-Analyzer.exe
#>
param(
    # name of the conda environment used for the build
    [string]$EnvName = "cv-analyzer-build",

    # conda installation (directory containing conda.exe)
    [string]$CondaHome = "$env:USERPROFILE\miniforge3",

    # build the EXE only, do not install anything
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"

$Repo = Split-Path -Parent $PSScriptRoot
Set-Location $Repo

$conda = Join-Path $CondaHome "Scripts\conda.exe"
if (-not (Test-Path $conda)) {
    $conda = Join-Path $CondaHome "condabin\conda.bat"
}
if (-not (Test-Path $conda)) {
    Write-Host "ERROR: conda not found under $CondaHome" -ForegroundColor Red
    exit 1
}

Write-Host "== 1/4  Checking the environment ==" -ForegroundColor Cyan
& $conda env list | Out-String | Write-Host
if (-not (Test-Path (Join-Path $CondaHome "envs\$EnvName"))) {
    Write-Host "ERROR: environment '$EnvName' is missing. See packaging\README.md" -ForegroundColor Red
    exit 1
}

# Activate the environment so that the DLL directories (Library\bin) are on
# the search path — without them the process dies on the first BLAS call
# with a silent error.
Write-Host "== 2/4  Activating the environment ==" -ForegroundColor Cyan
& $conda shell.powershell hook | Out-String | Invoke-Expression
conda activate $EnvName
if ($env:CONDA_DEFAULT_ENV -ne $EnvName) {
    Write-Host "ERROR: environment '$EnvName' could not be activated" -ForegroundColor Red
    exit 1
}
Write-Host "active: $env:CONDA_DEFAULT_ENV  ->  $env:CONDA_PREFIX"

if (-not $SkipInstall) {
    Write-Host "== 3/4  Checking package and tools ==" -ForegroundColor Cyan
    python -m pip install -e . --no-deps --quiet
    python -m pip install --quiet pyinstaller pillow
}

# Everything the spec needs must be importable before PyInstaller starts.
# Without pygmo the spec aborts with a clear message; without pefile it would
# silently ship no conda DLLs at all.
Write-Host "== 3b/4  Checking the build environment ==" -ForegroundColor Cyan
python -c "import pygmo, pefile, pandastable, cmcrameri, PyInstaller, tkinter; print('ok: pygmo %s, PyInstaller %s' % (pygmo.__version__, PyInstaller.__version__))"
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: the environment is incomplete (see the traceback above)" -ForegroundColor Red
    exit 1
}

Write-Host "== 4/4  Running PyInstaller ==" -ForegroundColor Cyan
python packaging\make_icon.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

python -m PyInstaller --noconfirm --clean packaging\cv-analyzer.spec
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: PyInstaller failed" -ForegroundColor Red
    exit $LASTEXITCODE
}

$exe = Join-Path $Repo "dist\CV-Analyzer.exe"
if (-not (Test-Path $exe)) {
    Write-Host "ERROR: $exe was not created" -ForegroundColor Red
    exit 1
}

$groesse = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host ""
Write-Host "DONE: $exe  ($groesse MB)" -ForegroundColor Green
Write-Host "Self-test:   & '$exe' --selftest"
Write-Host "Log file :   %LOCALAPPDATA%\CV-Analyzer\selftest.log"
