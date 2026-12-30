"""Read-only acceptance against reviewed data from 05d3cc5."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile
from xml.etree import ElementTree


def fingerprint(data):
    return sha256(json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True,
                             separators=(',', ':')).encode()).hexdigest()


def artifacts(render):
    from PIL import Image
    with Image.open(BytesIO(render('geometry'))) as png:
        pixels = sha256(png.convert('RGBA').tobytes()).hexdigest()
    with ZipFile(BytesIO(render('report'))) as doc:
        body = ElementTree.fromstring(doc.read('word/document.xml'))
        text = [re.sub(r'^生成时间 \d{4}-\d\d-\d\d \d\d:\d\d:\d\d$', '生成时间', node.text or '')
                for node in body.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t')]
        images = sum(name.startswith('word/media/') for name in doc.namelist())
    return dict(geometry_pixels=pixels, size=list(png.size), report_text=fingerprint(text), images=images)


def observe(model, calculate):
    try:
        response = calculate(model)
    except ValueError as error:
        return dict(error=str(error))
    result = response['results']
    return dict(response=fingerprint(response), ak_deg=result.get('ak_deg'),
                state=result['assessment']['state'])


def verify(root, calculate, export):
    records = json.loads((Path(root)/'regression.json').read_bytes())
    if len(records)!=20:
        raise ValueError('回归样例清单不完整')
    for row in records:
        model = row['case']
        actual = observe(model, calculate)
        if actual != row['expected']:
            raise ValueError(f"{row['name']} 回归失败 {actual}")
        if 'artifacts' in row:
            actual = artifacts(lambda kind: export(model,kind))
            if actual != row['artifacts']:
                raise ValueError(f"{row['name']} 图纸或报告差异 {actual}")
    print(f'{len(records)} cases OK', flush=True)


if __name__ == '__main__':
    from app.service import calculate
    from backend.export import render
    verify(Path(__file__).resolve().parents[1], calculate, render)
