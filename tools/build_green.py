"""Build the portable (green) Windows folder of the desktop app.

Two steps:
  1. PyInstaller onedir -> dist/稳行绿色版/{稳行稳定性工作台.exe, _internal/}
  2. copy runtime sources + static assets -> dist/稳行绿色版/resources/

The result is a self-contained folder: copy it anywhere (same Windows x64,
with Edge WebView2 Runtime installed) and double-click the exe. No Python
installation required, nothing written to the registry.

Usage:
  python tools/build_green.py            # full build
  python tools/build_green.py --verify    # verify an existing dist folder only
"""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist' / '稳行绿色版'
EXE_NAME = '稳行稳定性工作台.exe'

# Keep the same source set as backend.review_archive._engine_digest.
def runtime_files():
    if (ROOT/'REVISION').is_file():
        yield Path('REVISION')
    for name in ('config.py', 'app/service.py', 'examples/lessons.json',
                 'frontend/index.html', 'frontend/app.js', 'frontend/docs.js', 'frontend/style.css'):
        yield Path(name)
    for pattern in ('app/core/*.py', 'examples/*.stab_model', 'docs/images/fig*.png'):
        for source in sorted(ROOT.glob(pattern)):
            yield source.relative_to(ROOT)


def clean():
    if DIST.exists():
        print(f'[1/3] 清理旧目录: {DIST}')
        shutil.rmtree(DIST)
    DIST.parent.mkdir(parents=True, exist_ok=True)


def run_pyinstaller() -> int:
    print('[2/3] PyInstaller onedir 构建…')
    with TemporaryDirectory(prefix='wenxing-build-') as work:
        cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
               '--distpath', str(DIST.parent), '--workpath', work,
               str(ROOT / 'StabilitySystem.spec')]
        return subprocess.run(cmd, cwd=ROOT).returncode


def assemble_resources():
    print('[3/3] 组装 resources/（源码 + 静态资源）…')
    res = DIST / 'resources'
    for path in runtime_files():
        (res / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / path, res / path)
    # A small README placed at the top level of the green folder.
    readme = DIST / '使用说明.txt'
    readme.write_text(
        '稳行 · 大件运输稳定性工作台（绿色版）\n'
        '========================================\n\n'
        '启动：双击「稳行稳定性工作台.exe」。\n\n'
        '运行条件：\n'
        '  1. Windows 10/11 x64；\n'
        '  2. 需已安装 Microsoft Edge WebView2 Runtime（Win11 一般自带；\n'
        '     Win10 若提示缺少，请从微软官网下载「WebView2 Runtime」安装一次）。\n'
        '  3. 本目录可整体复制到任意位置，无需安装 Python，无需写入注册表。\n\n'
        '目录结构：\n'
        '  稳行稳定性工作台.exe   程序入口\n'
        '  _internal/             Python 运行时与第三方依赖（请勿删除）\n'
        '  resources/             源码、界面、算例、说明文档（请勿删除）\n\n'
        '数据文件：项目模型、导出的图纸与报告通过软件内的保存/导出对话框\n'
        '          选择存放位置，不会自动写入本目录。\n',
        encoding='utf-8')


def verify() -> bool:
    print('校验绿色目录完整性…')
    required = [DIST / EXE_NAME, *(DIST / 'resources' / p for p in runtime_files())]
    missing = [p for p in required if not p.is_file()]
    internal = DIST / '_internal'
    ok = True
    if missing:
        ok = False
        print('  缺失文件:')
        for m in missing:
            print('   -', m)
    if not internal.is_dir():
        ok = False
        print('  缺失目录: _internal/')
    # examples count
    models = list((DIST / 'resources' / 'examples').glob('*.stab_model'))
    print(f'  内置算例: {len(models)} 个')
    if len(models) < 1:
        ok = False
        print('  无内置算例')
    if ok:
        print('  运行打包程序自检，复算算例并导出和核验复核包…', flush=True)
        ok = subprocess.run([str(DIST / EXE_NAME), '--self-test'], cwd=DIST, timeout=180).returncode == 0
    print('  校验结果:', '通过' if ok else '失败')
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--verify', action='store_true', help='仅校验现有 dist 目录')
    args = ap.parse_args()
    if args.verify:
        return 0 if verify() else 1
    if sys.platform != 'win32':
        print('绿色版仅支持 Windows。', file=sys.stderr)
        return 1
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print('缺少 PyInstaller，请先: pip install pyinstaller', file=sys.stderr)
        return 1
    clean()
    rc = run_pyinstaller()
    if rc != 0:
        print(f'PyInstaller 失败，退出码 {rc}', file=sys.stderr)
        return rc
    assemble_resources()
    if not verify():
        return 1
    target = DIST.with_suffix('.zip')
    with ZipFile(target, 'w', ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(DIST.rglob('*')):
            if path.is_file():
                archive.write(path, path.relative_to(DIST.parent))
    print(f'\n完成：{DIST}，压缩包 {target.stat().st_size/2**20:.2f} MiB')
    return 0


if __name__ == '__main__':
    sys.exit(main())
