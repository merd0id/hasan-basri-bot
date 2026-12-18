@echo off
cd /d "%~dp0"
.runtime\Scripts\python.exe -X utf8 -c "from core.config import settings; (settings()[2]/'.bot.stop').touch()"
