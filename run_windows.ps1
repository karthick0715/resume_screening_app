# Run the app on Windows 11.  Usage (from this folder):
#   powershell -ExecutionPolicy Bypass -File .\run_windows.ps1
# The first run creates a virtual environment and installs dependencies.
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment..."
    py -3 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    # CPU build of PyTorch (smaller). Remove --index-url if you have an NVIDIA GPU with CUDA.
    .\.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
}

if (-not $env:PORT) { $env:PORT = "5000" }
Write-Host "Starting on http://127.0.0.1:$($env:PORT)  (Ctrl+C to stop)"
.\.venv\Scripts\python.exe app.py
