@echo off
rem Yerel botu kontrol.bat ile hazirlanan Python ortaminda baslatir.
cd /d "%~dp0"
.runtime\Scripts\python.exe -X utf8 main.py
pause
