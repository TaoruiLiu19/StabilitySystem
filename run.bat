@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title Road Heavy Cargo Lashing System

rem ===== 使用本机全局 Python（不指定版本）=====
set "PY="

rem 1) 优先用 py launcher 选默认版本
py -V >nul 2>&1 && set "PY=py"

rem 2) 退而求其次，直接用 PATH 里的 python
if not defined PY python -V >nul 2>&1 && set "PY=python"

rem 3) 都找不到，报错退出
if not defined PY (
    echo [ERROR] Python not found on this machine.
    echo Please install Python and make sure either "py" or "python" works in PATH.
    pause
    exit /b 1
)

rem 健康检查：能打印版本才继续
%PY% -c "import encodings, sys; print(sys.version)" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] The detected Python is broken:
    echo     %PY%
    echo Check PYTHONHOME / PYTHONPATH, or reinstall Python.
    pause
    exit /b 1
)

echo Using Python: %PY%
%PY% -u main.py
set "EXITCODE=%ERRORLEVEL%"
echo.
echo Program exited with code %EXITCODE%.
echo If there was an error, the detail is saved in runtime.log in this folder.
pause
exit /b %EXITCODE%