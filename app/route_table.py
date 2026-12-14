"""Import route survey measurements from the published CSV input template."""
import csv
from io import StringIO

from app.core.route_sections import parse_route_input


COLUMNS = {
    '路段名称': 'name',
    '纵坡 / %': 'longitudinal_pct',
    '横坡 / %': 'cross_pct',
    '制动减速度 / m/s²': 'brake_mps2',
    '侧风合力 / kN': 'wind_kN',
    '风力作用高 / m': 'wind_height_m',
    '附着系数': 'adhesion',
}
REQUIRED = tuple(COLUMNS)[:3]
SLOPES = ('longitudinal_pct','cross_pct')


def route_table_template():
    output = StringIO(newline='')
    csv.writer(output).writerow(COLUMNS)
    return output.getvalue().encode('utf-8-sig')


def _read_records(content):
    if content.startswith((b'\xff\xfe',b'\xfe\xff')):
        encodings = ('utf-16',)
    elif content.startswith(b'\xef\xbb\xbf'):
        encodings = ('utf-8-sig',)
    else:
        encodings = ('utf-8','gb18030')
    for encoding in encodings:
        try:
            source = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError('无法读取 CSV 编码，请将勘测表另存为 CSV UTF-8') from None
    if '\x00' in source:
        raise ValueError('请选择按模板填写的 CSV 文件')
    reader = csv.reader(StringIO(source,newline=''),strict=True)
    while True:
        line = reader.line_num+1
        try:
            cells = [cell.strip() for cell in next(reader)]
        except StopIteration:
            return
        except csv.Error:
            raise ValueError(f'CSV 第 {line} 行的引号或分隔符有误，请检查原表') from None
        if any(cells):
            yield line,cells


def parse_route_table(content):
    records = _read_records(content)
    try:
        line, headers = next(records)
    except StopIteration:
        raise ValueError('CSV 文件没有内容') from None
    if '工况' in headers and '路段' in headers:
        raise ValueError('请选择勘测输入表。计算结果明细含有同一路段的多个工况')
    prefix = f'CSV 第 {line} 行'
    if len(set(headers))!=len(headers):
        raise ValueError(f'{prefix}：表头有重复列，请使用下载的模板')
    unknown = [header or '空白表头' for header in headers if header not in COLUMNS]
    if unknown:
        raise ValueError(f'{prefix}：无法识别「{"、".join(unknown)}」，请核对模板表头和单位')
    missing = [header for header in REQUIRED if header not in headers]
    if missing:
        raise ValueError(f'{prefix}：缺少「{"、".join(missing)}」列')

    rows = []
    names = {}
    keys = [COLUMNS[header] for header in headers]
    for line,cells in records:
        prefix = f'CSV 第 {line} 行'
        if len(cells)!=len(keys):
            raise ValueError(f'{prefix}：单元格数量与表头不一致，请核对分隔符')
        values = dict(zip(keys,cells))
        for key in SLOPES:
            values[key] = values[key].removesuffix('%').removesuffix('％').strip()
        for header, key in COLUMNS.items():
            if key!='name' and '_' in values.get(key,''):
                raise ValueError(f'{prefix}：{header}须填写有效数字')
        row = parse_route_input(values,prefix)
        name = row['name'].casefold()
        if name in names:
            raise ValueError(f'{prefix}：路段名称与第 {names[name]} 行重复')
        names[name] = line
        rows.append({'line':line,'values':row})
    if not rows:
        raise ValueError('表内没有路段，请从表头下一行开始填写')
    return {'rows':rows}
