@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"
title 稳行 · 大件运输稳定性工作台

echo ============================================================
echo   稳行 · 大件运输稳定性工作台
echo ============================================================
echo.

rem ============================================================
rem 1. 定位 Python（优先本机安装路径，其次 py 启动器，最后 PATH）
rem ============================================================
set "PY="

if exist "E:\python\Python312\python.exe" set "PY=E:\python\Python312\python.exe"

if not defined PY (
    for /f "delims=" %%I in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%I"
)
if not defined PY (
    for /f "delims=" %%I in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%I"
)

if not defined PY (
    echo [错误] 没有找到可用的 Python。
    echo        请安装 Python 3.10 或更新版本，并勾选 "Add python.exe to PATH"，
    echo        或安装到 E:\python\Python312。
    goto :fail
)

"%PY%" -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
if errorlevel 1 (
    echo [错误] Python 不可用或版本低于 3.10：
    echo        %PY%
    goto :fail
)

echo [1/3] 解释器
"%PY%" -c "import sys; print('      ' + sys.executable); print('      version ' + sys.version.split()[0])"

rem ============================================================
rem 2. 检查并安装运行依赖（只在缺失时联网安装）
rem ============================================================
echo [2/3] 依赖检查
set "DEPS=import importlib.util as u,sys; sys.exit(0 if all(u.find_spec(m) for m in ('webview','matplotlib','docx','ezdxf')) else 1)"

"%PY%" -c "%DEPS%" >nul 2>&1
if errorlevel 1 (
    echo       缺少依赖，开始安装 requirements-desktop.txt ...
    "%PY%" -m pip install --disable-pip-version-check -r requirements-desktop.txt
    if errorlevel 1 (
        echo       默认源失败，改用清华镜像重试 ...
        "%PY%" -m pip install --disable-pip-version-check -r requirements-desktop.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    )
    "%PY%" -c "%DEPS%" >nul 2>&1
    if errorlevel 1 (
        echo [错误] 依赖仍未安装成功，请手动执行：
        echo        "%PY%" -m pip install -r requirements-desktop.txt
        goto :fail
    )
)
echo       依赖就绪（pywebview / matplotlib / python-docx / ezdxf）

rem ============================================================
rem 3. 界面文件：app.ts 比 app.js 新时重新编译（需要 Node.js）
rem ============================================================
echo [3/3] 界面文件
set "NEED_BUILD="
if /i "%~1"=="build" set "NEED_BUILD=1"

if not defined NEED_BUILD (
    "%PY%" -c "import os,sys; a='frontend/app.ts'; b='frontend/app.js'; sys.exit(0 if (os.path.exists(b) and os.path.getmtime(a) <= os.path.getmtime(b)) else 1)" >nul 2>&1
    if errorlevel 1 set "NEED_BUILD=1"
)

if defined NEED_BUILD (
    if exist "node_modules\.bin\tsc.cmd" (
        echo       正在编译 app.ts ...
        call npm run build
    ) else (
        where npm >nul 2>&1
        if errorlevel 1 (
            echo       [提示] app.ts 比 app.js 新，但本机没有 Node.js / npm，
            echo              继续使用已编译的 frontend\app.js。
        ) else (
            echo       正在安装前端构建依赖并编译 ...
            call npm install --no-audit --no-fund
            if errorlevel 1 (
                echo       [提示] npm install 失败，继续使用已编译的 frontend\app.js。
            ) else (
                call npm run build
            )
        )
    )
    if exist "frontend\app.js" (echo       界面文件就绪) else (
        echo [错误] 缺少 frontend\app.js，界面无法加载。
        goto :fail
    )
) else (
    echo       界面文件就绪（app.js 为最新）
)

if /i "%~1"=="check" (
    echo.
    echo 环境检查通过，可以启动。
    endlocal
    exit /b 0
)

rem ============================================================
rem 4. 启动桌面窗口
rem ============================================================
echo.
echo 正在启动桌面窗口，关闭窗口即退出程序 ...
echo.
"%PY%" desktop.py
set "CODE=%ERRORLEVEL%"

if not "%CODE%"=="0" (
    echo.
    echo [错误] 程序异常退出，返回代码 %CODE%。
    echo        如果提示窗口组件缺失，请安装 Microsoft Edge WebView2 Runtime：
    echo        https://go.microsoft.com/fwlink/p/?LinkId=2124703
    goto :fail
)

endlocal
exit /b 0

:fail
echo.
pause
endlocal
exit /b 1
