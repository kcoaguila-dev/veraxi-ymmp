param(
    [switch]$Full
)

$ErrorActionPreference = "Stop"

$python = if (Test-Path "venv\Scripts\python.exe") {
    "venv\Scripts\python.exe"
} elseif (Test-Path ".venv\Scripts\python.exe") {
    ".venv\Scripts\python.exe"
} else {
    "python"
}

Write-Host "==> Using Python: $python" -ForegroundColor Cyan

Write-Host "==> 1/4 Checking local paths and secrets..." -ForegroundColor Cyan
& $python scripts/check_no_local_paths.py --all
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> 2/4 Running Ruff lint..." -ForegroundColor Cyan
& $python -m ruff check veraxi_ymmp/ tests/ scripts/
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> 3/4 Running Mypy type check..." -ForegroundColor Cyan
& $python -m mypy veraxi_ymmp
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if ($Full) {
    Write-Host "==> 4/4 Running full pytest suite..." -ForegroundColor Cyan
    & $python -m pytest -q
} else {
    Write-Host "==> 4/4 Running architectural fitness tests..." -ForegroundColor Cyan
    & $python -m pytest tests/test_architectural_fitness.py -q
}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "All local checks passed." -ForegroundColor Green
