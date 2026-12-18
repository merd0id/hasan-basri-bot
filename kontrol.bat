@echo off
cd /d "%~dp0"
setlocal
set "UV_PROJECT_ENVIRONMENT=.runtime"
set "UV=uv"
if exist ".venv\Scripts\uv.exe" set "UV=.venv\Scripts\uv.exe"
if exist ".python\cpython-3.13-windows-x86_64-none" set "UV_PYTHON_INSTALL_DIR=%CD%\.python"
set "UV_CACHE_DIR=%CD%\.uv-cache"
"%UV%" sync --locked || exit /b 1
.runtime\Scripts\ruff.exe check . || exit /b 1
.runtime\Scripts\ruff.exe format --check . || exit /b 1
.runtime\Scripts\python.exe -m pytest -q
