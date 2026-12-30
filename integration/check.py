"""Executed by the target Python; never installs anything."""
import json
from pathlib import Path
import subprocess
import sys
from importlib.metadata import version


def check(root):
    if sys.version_info<(3,10):
        raise RuntimeError('需要 Python 3.10 或更新版本')
    from packaging.requirements import Requirement
    for line in (root/'requirements.txt').read_text(encoding='utf8').splitlines():
        requirement = Requirement(line)
        if version(requirement.name) not in requirement.specifier:
            raise RuntimeError(f'目标环境不满足 {line}')
    sys.path.insert(0,str(root/'engine'))
    sys.path.insert(1,str(Path(__file__).resolve().parent))
    import regression
    from app.module_api import StabilityAPI
    api = StabilityAPI()
    manifest = json.loads((root/'manifest.json').read_bytes())
    if api.get_version()!=manifest['versions'] or api.get_version()['git']!=manifest['revision']:
        raise RuntimeError('版本信息不一致')
    if api.get_models()!=json.loads((root/'data/models.json').read_bytes()):
        raise RuntimeError('随包数据库与内核不一致')
    regression.verify(root,api.calculate,api.render)
    response = subprocess.check_output([sys.executable,'-I','-B',str(root/'worker.py')],
                                       input=b'{"action":"get_version"}\n',cwd=root,timeout=30)
    if json.loads(response)['result']!=manifest['versions']:
        raise RuntimeError('进程接口版本不一致')


if __name__=='__main__':
    check(Path(sys.argv[1]))
