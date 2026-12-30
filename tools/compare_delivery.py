"""Compare previously verified review packages, including Office parts and CAD entities."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from PIL import Image
from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.review_archive import verify_review_archive
from tools.compare_baseline import expected_hashes

# backend.review_archive._engine_digest() in a clean git archive of 6acea11.
BASE_ENGINE = 'b7c6b945299ce1e0d2172e5687bbb794d758a984f0d80afe8cf757273d866488'


def word_parts(data):
    with ZipFile(BytesIO(data)) as doc:
        parts = {name: doc.read(name) for name in doc.namelist()}
    body = 'word/document.xml'
    # The cover starts with title, project and author. Only the next standalone
    # timestamp (after optional revision/training paragraphs) may vary.
    root = etree.fromstring(parts[body], parser=etree.XMLParser(resolve_entities=False))
    w = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    for paragraph in root.find(w+'body')[3:6]:
        if paragraph.tag != w+'p':
            break
        nodes = list(paragraph.iter(w+'t'))
        text = ''.join(node.text or '' for node in nodes)
        if text.startswith(('方案 ', '练习资料 · ')):
            continue
        if len(nodes)==1 and re.fullmatch(r'生成时间 \d{4}-\d\d-\d\d \d\d:\d\d:\d\d', text):
            nodes[0].text = 'TIMESTAMP'
            parts[body] = etree.tostring(root)
        break
    return parts


def dxf_tags(data):
    # ezdxf registers classes in set iteration order. Only this section is unordered.
    classes = []
    for tag in _tags(data):
        if tag == (0, b'CLASS'):
            classes.append([tag])
        elif classes and tag == (0, b'ENDSEC'):
            for record in sorted(classes):
                yield from record
            classes.clear()
            yield tag
        elif classes:
            classes[-1].append(tag)
        else:
            yield tag
    if classes:
        raise ValueError('unterminated DXF class section')


def _tags(data):
    lines = data.splitlines()
    # Retain every section, including units, layers, blocks, text and dimensions.
    variable = b''
    entity = section = handle = key = b''
    metadata_handles = set()
    for i in range(0, len(lines), 2):
        code, value = int(lines[i]), lines[i+1]
        if code == 9:
            variable = value
        elif code == 0:
            variable = b''
            entity, handle, key = value, b'', b''
            if entity == b'ENDSEC':
                section = b''
        elif entity == b'SECTION' and code == 2:
            section = value
        elif section == b'OBJECTS':
            if entity == b'DICTIONARY':
                if code == 3:
                    key = value
                elif code in (350, 360) and key in (b'CREATED_BY_EZDXF', b'WRITTEN_BY_EZDXF'):
                    metadata_handles.add(value)
            elif entity == b'DICTIONARYVAR' and code == 5:
                handle = value
        if variable in (b'$TDCREATE', b'$TDUCREATE', b'$TDUPDATE', b'$TDUUPDATE',
                        b'$FINGERPRINTGUID', b'$VERSIONGUID') and code != 9:
            value = b'METADATA'
        if (code == 1 and handle in metadata_handles
                and re.fullmatch(rb'\d+\.\d+\.\d+ @ \d{4}-\d\d-\d\dT[\d:.+Z-]+', value)):
            value = value.split(b' @ ')[0]
        yield code, value


def compare_member(name, a, b, *, report_source=None):
    if a == b:
        return
    if name.endswith('.docx'):
        x, y = word_parts(a), word_parts(b)
        if report_source is not None:
            from app.module_version import provenance
            key = 'docProps/core.xml'
            old, new = (etree.fromstring(parts[key]) for parts in (x,y))
            tag = '{http://purl.org/dc/elements/1.1/}description'
            if new.findtext(tag) != provenance(report_source):
                raise ValueError('计算书版本或输入指纹不匹配')
            # Compare all other properties, including title, author and revision.
            if old.find(tag) is None:
                new.remove(new.find(tag))
            else:
                new.find(tag).text = old.findtext(tag)
            x[key], y[key] = etree.tostring(old), etree.tostring(new)
        bad = [key for key in x.keys() | y.keys() if x.get(key) != y.get(key)]
        if bad:
            raise ValueError(f'{name}: {bad}')
    elif name.endswith('.dxf'):
        from itertools import zip_longest
        diff = [(i, x, y) for i, (x, y) in enumerate(zip_longest(dxf_tags(a), dxf_tags(b))) if x != y]
        if diff:
            raise ValueError(f'{name}: {len(diff)} changed tags {diff[:4]}')
    elif name.endswith('.png'):
        with Image.open(BytesIO(a)) as x, Image.open(BytesIO(b)) as y:
            if x.size != y.size or x.convert('RGBA').tobytes() != y.convert('RGBA').tobytes():
                raise ValueError(name)
    else:
        raise ValueError(f'{name}: bytes differ')


def manifest(package, *, baseline=False):
    data = json.loads(package.read('文件清单.json'))
    data.pop('exported_at_utc')
    engine = data.pop('engine_sha256')
    if baseline and engine != BASE_ENGINE:
        raise ValueError('复核包引擎摘要不属于基线 6acea11')
    entries = data.pop('files')
    if set(entries) | {'文件清单.json'} != set(package.namelist()):
        raise ValueError('清单文件不符')
    for name, entry in entries.items():
        member = package.read(name)
        if entry != {'bytes': len(member), 'sha256': sha256(member).hexdigest()}:
            raise ValueError(name)
    return data


def main(base, candidate):
    if base.resolve() == candidate.resolve():
        raise ValueError('请分别指定基线和候选目录')
    old = {p.parent.name: p for p in base.glob('*/review.zip')}
    new = {p.parent.name: p for p in candidate.glob('*/review.zip')}
    expected = set(expected_hashes())
    for folder, inventory in ((base, old), (candidate, new)):
        if inventory.keys() != expected:
            raise ValueError(f'{folder} 复核包清单不一致，缺失 {sorted(expected-inventory.keys())}，多余 {sorted(inventory.keys()-expected)}')
    counts = Counter()
    for case in sorted(old):
        for path, current in ((old[case], False), (new[case], True)):
            verified = verify_review_archive(path)
            if verified['replay'] != 'match' or (current and not verified['same_engine']):
                raise ValueError(f"{case}: {verified['differences']} {verified['reason']}")
            if verified['model'].get('training_case') != case:
                raise ValueError(f'{case} 归档模型与目录不符')
            counts['current_engine' if current else 'old_same_engine'] += int(verified['same_engine'])
        with ZipFile(old[case]) as x, ZipFile(new[case]) as y:
            if x.namelist() != y.namelist() or manifest(x, baseline=True) != manifest(y):
                raise ValueError(case)
            for name in x.namelist():
                if name != '文件清单.json':
                    compare_member(name, x.read(name), y.read(name),report_source=verified['model'])
                    counts[Path(name).suffix] += 1
        print(case, 'match')
    print(dict(counts))


if __name__ == '__main__':
    main(*map(Path, sys.argv[1:]))
