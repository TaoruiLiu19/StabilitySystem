"""Version and provenance shared by packaged and source builds."""
from hashlib import sha256
import json
import subprocess

import config
from app.paths import resource_root
from app.project_file import MODEL_VERSION, MODEL_FORMAT
from app.vehicle_reference_seed import SEED_MARKER


def fingerprint(case):
    encoded = json.dumps(case, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(',', ':'))
    return sha256(encoded.encode()).hexdigest()


def revision():
    root = resource_root()
    stamp = root/'REVISION'
    if stamp.is_file():
        return stamp.read_text(encoding='ascii').strip()
    if (root/'.git').exists():
        try:
            return subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,timeout=3,
                                           stderr=subprocess.DEVNULL,text=True).strip()
        except (OSError,subprocess.SubprocessError):
            pass
    return 'unversioned'


def get_version():
    return dict(software=config.APP_VERSION, kernel=config.SOLVER_VERSION, database=SEED_MARKER,
                api=1, project=MODEL_VERSION, git=revision())


def provenance(model):
    version = get_version()
    normalized = dict(model,format=MODEL_FORMAT,schema_version=MODEL_VERSION)
    return json.dumps(dict(kernel=version['kernel'],database=version['database'],
                           input_sha256=fingerprint(normalized)),separators=(',',':'))
