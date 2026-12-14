"""Check and start the Windows desktop app from its source folder."""
import importlib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / '.venv'
REQUIREMENTS = ROOT / 'requirements-desktop.txt'
WEBVIEW2_URL = 'https://developer.microsoft.com/microsoft-edge/webview2/#download-section'
RUNTIME_KEY = r'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
RUNTIME_FILES = ('desktop.py', 'requirements-desktop.txt',
                 'examples/lessons.json',
                 'frontend/index.html', 'frontend/app.js', 'frontend/docs.js', 'frontend/style.css')
MODULES = ('webview', 'matplotlib', 'docx', 'ezdxf')


def webview2_version():
    import winreg

    keys = (
        (winreg.HKEY_CURRENT_USER, 0),
        (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
        (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
    )
    for root, view in keys:
        try:
            with winreg.OpenKey(root, RUNTIME_KEY, 0, winreg.KEY_READ | view) as key:
                value, _ = winreg.QueryValueEx(key, 'pv')
        except OSError:
            continue
        if isinstance(value, str) and re.fullmatch(r'\d+(\.\d+){3}', value) and any(map(int, value.split('.'))):
            return value
    return None


def dependency_problems():
    try:
        from packaging.requirements import Requirement
    except ImportError:
        return ['缺少 Python 依赖检查组件 packaging']
    problems = []
    for line in REQUIREMENTS.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        requirement = Requirement(line)
        try:
            installed = version(requirement.name)
        except PackageNotFoundError:
            problems.append(f'缺少 {requirement.name}')
        else:
            if installed not in requirement.specifier:
                problems.append(f'{requirement.name} {installed}，需要 {requirement.specifier}')
    if problems:
        return problems
    for module in MODULES:
        try:
            importlib.import_module(module)
        except Exception as error:
            problems.append(f'{module} 无法加载（{type(error).__name__}: {error}）')
    return problems


def prepare_and_restart(mode):
    interpreter = ENV / 'Scripts' / 'python.exe'
    if not interpreter.is_file():
        print('正在创建项目专用的 Python 环境…', flush=True)
        subprocess.run([sys.executable, '-m', 'venv', str(ENV)], cwd=ROOT, check=True)
    print('正在为项目安装 Python 组件…', flush=True)
    subprocess.run([str(interpreter), '-m', 'pip', 'install', '--disable-pip-version-check',
                    '-r', str(REQUIREMENTS)], cwd=ROOT, check=True)
    next_mode = 'prepared' if mode == 'prepare' else 'launch-ready'
    return subprocess.run([str(interpreter), '-B', '-X', 'utf8', __file__, next_mode], cwd=ROOT).returncode


def main(mode):
    mode = mode.lower()
    if mode not in ('launch', 'check', 'prepare', 'verify', 'verify-desktop', 'prepared', 'launch-ready'):
        print('请使用 start.bat，或指定 check、prepare、verify、verify-desktop。')
        return 1
    if sys.platform != 'win32':
        print('桌面窗口需要 Windows。命令行计算可从 cli.py 启动。')
        return 1
    missing = [name for name in RUNTIME_FILES if not (ROOT / name).is_file() or not (ROOT / name).stat().st_size]
    if missing:
        print('项目文件不完整。请取得完整的项目文件夹。缺少：' + '、'.join(missing))
        return 1
    runtime = webview2_version()
    if runtime is None:
        print('未检测到 Microsoft Edge WebView2 Runtime。请先安装，再重新运行。')
        print(WEBVIEW2_URL)
        return 1
    print(f'Python {sys.version.split()[0]} · {sys.executable}')
    print(f'WebView2 Runtime {runtime} · 桌面界面文件齐全', flush=True)
    problems = dependency_problems()
    if problems:
        for problem in problems:
            print(problem)
        if mode in ('launch-ready', 'prepared'):
            print('安装后仍有组件无法加载。请按上方错误检查 Python 环境与单位的软件配置。')
            return 1
        if mode in ('check', 'verify', 'verify-desktop'):
            print('请运行 start.bat prepare 安装所需组件。')
            return 1
        try:
            return prepare_and_restart(mode)
        except (OSError, subprocess.CalledProcessError) as error:
            print(f'项目组件安装失败。请检查项目文件夹写入权限及 pip 源设置。\n{error}')
            return 1
    if mode in ('check', 'prepare', 'prepared'):
        print('环境检查通过。可以启动桌面版。')
        return 0
    if mode == 'verify':
        return subprocess.run([sys.executable, '-B', '-X', 'utf8', str(ROOT / 'tools' / 'verify_delivery.py')],
                              cwd=ROOT).returncode
    if mode == 'verify-desktop':
        try:
            return subprocess.run([sys.executable, '-B', '-X', 'utf8', str(ROOT / 'tools' / 'verify_desktop.py')],
                                  cwd=ROOT, timeout=100).returncode
        except subprocess.TimeoutExpired:
            print('桌面验收超时，请检查 Windows 会话、WebView2 或本机回环连接。')
            return 1
    sys.path.insert(0, str(ROOT))
    import desktop

    return desktop.main()


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else 'launch'))
