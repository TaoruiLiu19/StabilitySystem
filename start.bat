@echo off
chcp 65001 >nul
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
title 稳行 · 大件运输稳定性工作台

if /i "%~1"=="build" goto :build
if not "%~1"=="" if /i not "%~1"=="check" if /i not "%~1"=="prepare" if /i not "%~1"=="verify" if /i not "%~1"=="verify-desktop" goto :usage

set "WENXING_PY="
set "WENXING_PY_ARGS="
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
    if not errorlevel 1 set "WENXING_PY=%CD%\.venv\Scripts\python.exe"
)
if not defined WENXING_PY (
    py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
    if not errorlevel 1 (
        set "WENXING_PY=py.exe"
        set "WENXING_PY_ARGS=-3"
    )
)
if not defined WENXING_PY (
    python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
    if not errorlevel 1 set "WENXING_PY=python.exe"
)
if not defined WENXING_PY (
    echo [错误] 未找到可用的 Python 3.10 或更新版本。请安装 Python 并在安装时启用 PATH。
    goto :fail
)

"%WENXING_PY%" %WENXING_PY_ARGS% -B -X utf8 tools\desktop_start.py "%~1"
if errorlevel 1 goto :fail
goto :done

:build
where npm >nul 2>&1
if errorlevel 1 (
    echo [错误] 编译界面需要 Node.js 和 npm。
    goto :fail
)
if not exist "node_modules\.bin\tsc.cmd" (
    call npm ci --no-audit --no-fund
    if errorlevel 1 goto :fail
)
call npm run build
if errorlevel 1 goto :fail
goto :done

:usage
echo 用法：start.bat [check ^| prepare ^| verify ^| verify-desktop ^| build]
goto :fail

:done
popd
endlocal
exit /b 0

:fail
if "%~1"=="" pause
popd
endlocal
exit /b 1
