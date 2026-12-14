"""把 docs/ 里的教材整理稿打包成前端可内置读取的 docs.js。

用法：python tools/build_docs.py
生成：frontend/docs.js（window.STABILITY_DOCS）
说明：这是构建产物，需与 frontend/app.js 一起提交；改动文档后重新运行即可。
"""
import io
import html as html_lib
import json
import re
from pathlib import Path

try:
    import markdown
except ImportError:  # pragma: no cover
    raise SystemExit('需要先安装 markdown：python -m pip install markdown')
try:
    from latex2mathml.converter import convert as to_mathml
except ImportError:  # pragma: no cover
    raise SystemExit('需要先安装文档构建依赖：python -m pip install -r requirements-docs.txt')

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / 'docs'
OUT = ROOT / 'frontend' / 'docs.js'

SOURCES = [
    ('manual', '使用手册', '用户手册.md'),
    ('intro', '图解入门', '教学_这套软件在算什么.md'),
    ('ch2', '第二章 液压支承与轴载', '第二章_液压支承与轴载_整理.md'),
    ('ch3', '第三章 运输稳定性', '第三章_运输稳定性_整理.md'),
    ('ch4', '第四章 挂车受力与变形', '第四章_挂车受力与变形_整理.md'),
    ('norms', '规范核对表（现行版本）', '规范核对表.md'),
    ('drawings', '出图清单', '出图清单.md'),
    ('verification', '独立算例校核', '扩展模型与验证记录.md'),
]


def build():
    items = []
    for key, title, name in SOURCES:
        path = DOCS / name
        text = io.open(path, encoding='utf-8').read()
        equations = []
        def capture_math(match):
            source = match.group(1).strip()
            if not source:
                raise ValueError(f'{name}: 空公式')
            mathml = to_mathml(source, display='block')
            equations.append(f'<div class="math-equation" role="math" aria-label="{html_lib.escape(source, quote=True)}">{mathml}</div>')
            return f'\n\nSTABILITYMATHPLACEHOLDER{len(equations)-1}END\n\n'
        expected_equations = len(re.findall(r'(?m)^```math[ \t]*$', text))
        text = re.sub(r'(?m)^```math[ \t]*\n([\s\S]*?)^```[ \t]*$', capture_math, text)
        if len(equations) != expected_equations:
            raise ValueError(f'{name}: 数学公式代码块未闭合')
        html = markdown.markdown(text, extensions=['tables', 'sane_lists', 'fenced_code'])
        for i, equation in enumerate(equations):
            placeholder = f'<p>STABILITYMATHPLACEHOLDER{i}END</p>'
            if placeholder not in html:
                raise ValueError(f'{name}: 公式占位符未找到')
            html = html.replace(placeholder, equation, 1)
        html = html.replace('src="images/', 'src="/docs-images/')
        items.append({'id': key, 'title': title, 'html': html})
    payload = 'window.STABILITY_DOCS=' + json.dumps(items, ensure_ascii=False, separators=(',', ':')) + ';\n'
    io.open(OUT, 'w', encoding='utf-8', newline='\n').write(payload)
    print('写入', OUT, len(payload), '字符，', len(items), '篇')


if __name__ == '__main__':
    build()
