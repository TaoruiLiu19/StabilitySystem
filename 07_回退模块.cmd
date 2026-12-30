@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not defined STABILITY_PY set "STABILITY_PY=python"
"%STABILITY_PY%" -B -X utf8 -m integration.module rollback %*
exit /b %errorlevel%
