@echo off
rem uv ile .runtime ortamini hazirlar, Ruff ve pytest kontrollerini calistirir.
cd /d "%~dp0"
setlocal
set "UV_PROJECT_ENVIRONMENT=.runtime"
set "UV=uv"
if exist ".tools\uv.exe" set "UV=.tools\uv.exe"
if exist ".python\cpython-3.13-windows-x86_64-none" set "UV_PYTHON_INSTALL_DIR=%CD%\.python"
set "UV_CACHE_DIR=%CD%\.uv-cache"
"%UV%" sync --locked || exit /b 1
if exist .git .runtime\Scripts\python.exe tools\check_private_files.py || exit /b 1
.runtime\Scripts\ruff.exe check . || exit /b 1
.runtime\Scripts\ruff.exe format --check . || exit /b 1
.runtime\Scripts\python.exe -m pytest -q
