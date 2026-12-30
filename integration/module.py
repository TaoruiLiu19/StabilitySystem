"""Local release tools. Only install an in-process build or an explicitly pinned archive."""
from argparse import ArgumentParser
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'output'/'release'
MODULE = 'stability'
PY = [sys.executable,'-B','-X','utf8']
UI = ('index.html','app.js','docs.js','style.css','embedded.css','stability-panel.js')


def run(*args, cwd=ROOT, timeout=900):
    subprocess.run(args,cwd=cwd,timeout=timeout,check=True)


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT).decode('utf8').strip()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_bytes((json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode())


def load(path):
    return json.loads(path.read_bytes())


def require(condition, error):
    if not condition:
        raise ValueError(error)


def compile_ui():
    run('node','node_modules/typescript/lib/tsc.js','-p','frontend')
    run('node','--check','frontend/stability-panel.js')
    run('node','node_modules/typescript/lib/tsc.js','--noEmit','--target','es2020','contracts/host.ts')


def inventory(root):
    entries = {}
    for p in root.rglob('*'):
        require(not linked(p),'版本目录不允许符号链接或联接点')
        if p.is_file() and p!=root/'manifest.json':
            entries[p.relative_to(root).as_posix()] = digest(p)
    return entries


def linked(p):
    return p.is_symlink() or (p.exists() and
        bool(getattr(p.lstat(),'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT))


def bundle(stage):
    from app.module_api import get_models, get_version
    tracked = git('ls-files','-z').split('\0')
    for name in filter(None,tracked):
        path = Path(name)
        top = path.parts[0]
        if name=='config.py' or (top in ('app','backend') and path.suffix=='.py'):
            dest = stage/'engine'/path
        elif top=='examples' or (name.startswith('docs/images/fig') and name.endswith('.png')):
            dest = stage/'data'/path
        elif top=='contracts' or name in ('README.md','CHANGELOG.md','regression.json','worker.py'):
            dest = stage/path
        elif top=='frontend' and path.name in UI:
            dest = stage/'ui'/path.name
        else:
            continue
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/path,dest)
    versions = get_version()
    (stage/'engine'/'REVISION').write_text(versions['git'],encoding='ascii')
    write(stage/'data'/'models.json',get_models())
    shutil.copyfile(ROOT/'integration'/'requirements.txt',stage/'requirements.txt')
    write(stage/'manifest.json',dict(module=MODULE,versions=versions,revision=versions['git'],
          dirty=bool(git('status','--porcelain')),files=inventory(stage)))


def build():
    OUT.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=OUT) as tmp:
        stage = Path(tmp)/'module'
        bundle(stage)
        key = digest(stage/'manifest.json')
        target = OUT/f'{MODULE}-{key[:16]}.zip'
        archive = Path(tmp)/'build.zip'
        with ZipFile(archive,'w',ZIP_DEFLATED) as z:
            for p in sorted(stage.rglob('*')):
                if p.is_file():
                    # Stable DOS epoch, platform and permissions for a repeatable archive pin.
                    entry = ZipInfo(p.relative_to(stage).as_posix())
                    entry.create_system = 3
                    entry.external_attr = 0o100644 << 16
                    z.writestr(entry,p.read_bytes(),compress_type=ZIP_DEFLATED)
        pin = digest(archive)
        os.replace(archive,target)
        print(target,'SHA-256',pin,flush=True)
        return target,pin


def unpack(archive, stage, pin):
    from io import BytesIO
    require(pin and re.fullmatch('[0-9a-f]{64}',pin),'外部包必须提供可信渠道核对的 --sha256')
    data = archive.read_bytes()
    require(sha256(data).hexdigest()==pin,'模块包 SHA-256 不匹配')
    with ZipFile(BytesIO(data)) as z:
        names = set()
        for entry in z.infolist():
            name = entry.filename
            path = PurePosixPath(name)
            require(path.as_posix()==name and not path.is_absolute() and '..' not in path.parts
                    and '\\' not in name and ':' not in name and not entry.is_dir()
                    and all(not PureWindowsPath(s).is_reserved() and not s.endswith((' ','.'))
                            for s in path.parts)
                    and not stat.S_ISLNK(entry.external_attr>>16)
                    and name.casefold() not in names,'非法或重复的模块文件')
            names.add(name.casefold())
            dest = stage/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('xb') as f:
                f.write(z.read(entry))
    return digest(stage/'manifest.json')


def verify_files(stage, key):
    require(not linked(stage) and not linked(stage/'manifest.json'),'版本目录无效')
    require(digest(stage/'manifest.json')==key,'清单指纹错误')
    meta = load(stage/'manifest.json')
    require(meta['module']==MODULE and meta['versions']['api']==1,'模块或接口版本不兼容')
    files = inventory(stage)
    require(files==meta['files'],'模块文件清单不一致')
    require({'engine/REVISION','contracts/project.schema.json','worker.py','data/models.json',
             'requirements.txt','regression.json','README.md','CHANGELOG.md',
             *('ui/'+p for p in UI)}<=files.keys(),'模块缺少必要文件')


def verify(stage, key, python):
    verify_files(stage,key)
    run(python,'-I','-B','-X','utf8',ROOT/'integration'/'check.py',stage,cwd=stage,timeout=240)
    run(*PY,ROOT/'integration'/'probe.py',stage,python,cwd=stage,timeout=180)
    verify_files(stage,key)


@contextmanager
def exclusive(store):
    lock = store/'.sync-lock'
    try:
        lock.mkdir()
    except FileExistsError:
        raise RuntimeError('模块正在更新，或上次异常退出后锁未解除') from None
    try:
        yield
    finally:
        lock.rmdir()


def store_for(target):
    require(target and target.is_dir(),'请指定已存在的 --target 或 STABILITY_TARGET')
    store = target.resolve()
    for part in ('modules',MODULE,'versions'):
        store = store/part
        require(not linked(store),'目标模块路径含链接')
        store.mkdir(exist_ok=True)
    return store.parent


def switch(target, package=None, python=None):
    store = store_for(target)
    runtime = target/'runtime'/'venv' / ('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    python = python or (runtime if runtime.is_file() else sys.executable)
    print('目标解释器',python,flush=True)
    current = store/'active.json'
    with exclusive(store), TemporaryDirectory(dir=store,prefix='.stage-') as work:
        require(not linked(current),'版本指针不能是链接')
        state = load(current) if current.exists() else {'active':None,'previous':None}
        active, previous = state['active'],state['previous']
        for item in (active,previous):
            require(item is None or re.fullmatch('[a-f0-9]{64}',item),'版本指针错误')
        if package:
            stage = Path(work)/'module'
            key = unpack(package[0],stage,package[1])
            final = store/'versions'/key
            verify(stage,key,python)
            require(not linked(final),'版本目录含链接')
            if final.exists():
                verify_files(final,key)
            else:
                stage.rename(final)
        else:
            require(previous,'没有可回退的版本')
            key = previous
            verify(store/'versions'/key,key,python)
        if key!=active:
            temp = Path(work)/'next.json'
            write(temp,dict(active=key,previous=active))
            os.replace(temp,current)
        print('active',key,flush=True)
        return key

def standalone():
    # Isolate PyInstaller and retain the existing distribution.
    OUT.mkdir(parents=True,exist_ok=True)
    py = ROOT/'.tooling/harness-build/Scripts/python.exe'
    executable = os.environ.get('STABILITY_BUILD_PY') or (py if py.is_file() else sys.executable)
    with TemporaryDirectory(dir=OUT) as folder:
        stage = Path(folder)
        for name in filter(None,git('ls-files','-z').split('\0')):
            dest = stage/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/name,dest)
        (stage/'REVISION').write_text(git('rev-parse','HEAD'),encoding='ascii')
        run(executable,'-B','-X','utf8','tools/build_green.py',cwd=stage,timeout=1800)
        dest = OUT/('稳行绿色版-'+git('rev-parse','--short','HEAD')+'.zip')
        os.replace(stage/'dist/稳行绿色版.zip',dest)
        print(dest,flush=True)


def regress():
    run(*PY,'-m','integration.regression')
    run(*PY,'-m','unittest','discover','-s','tests','-q')
    run(*PY,'verify.py')
    run('node','--test','tests/workbench_state.cjs')
    run(*PY,'-m','unittest','-q','tools.verify_input_contracts')
    run(*PY,'tools/verify_desktop.py')
    run(*PY,'tools/verify_delivery.py')
    run(*PY,'-m','integration.verify_update')
    run(*PY,'tools/compare_baseline.py','--base','6acea11','--candidate','.')


def main():
    parser = ArgumentParser()
    parser.add_argument('action',choices=['dev','test','build','verify','sync','desktop','release','rollback'])
    parser.add_argument('--target',type=Path,default=os.getenv('STABILITY_TARGET') or None)
    parser.add_argument('--archive',type=Path)
    parser.add_argument('--sha256')
    parser.add_argument('--python',type=Path)
    args = parser.parse_args()
    cmd = args.action
    python = args.python.absolute() if args.python else None
    if cmd=='rollback':
        switch(args.target,python=python)
        return
    if args.archive or cmd=='verify':
        require(args.archive and cmd in ('sync','verify'),'仅 sync / verify 可指定 --archive')
        package = (args.archive,args.sha256)
    else:
        compile_ui()
        if cmd=='dev':
            subprocess.run([*PY,'desktop.py'],cwd=ROOT,check=True)
            return
        if cmd in ('test','release'):
            regress()
        if cmd in ('desktop','release'):
            standalone()
        if cmd=='desktop':
            return
        package = build()
    if cmd=='sync' or (cmd=='release' and args.target):
        switch(args.target,package,python)
    else:
        with TemporaryDirectory() as folder:
            path = Path(folder)
            key = unpack(package[0],path,package[1])
            verify(path,key,python or sys.executable)
        if cmd=='release':
            print('没有指定宿主，仅生成本地交付物')


if __name__=='__main__':
    main()
