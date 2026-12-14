"""Local app launcher and command-line entry point."""
import argparse
import json
from pathlib import Path
import sys
from app.service import calculate

def main():
    parser = argparse.ArgumentParser(description='大件运输稳定性工作台')
    sub = parser.add_subparsers(dest='command', required=True)
    calc = sub.add_parser('calculate', help='读取模型并计算')
    calc.add_argument('model', help='.stab_model 或 JSON 文件')
    calc.add_argument('-o', '--output', help='结果 JSON 文件')
    measures = sub.add_parser('measure',help='生成实测模板，或对照同工况实测表')
    measures.add_argument('model')
    measures.add_argument('--table',help='已填写的 UTF-8 实测 CSV')
    measures.add_argument('-o','--output',help='模板 CSV 或对照结果 JSON')
    compare = sub.add_parser('compare', help='复算两个方案并输出并排比较结果')
    compare.add_argument('baseline', help='基准 .stab_model 或 JSON 文件')
    compare.add_argument('model', help='当前 .stab_model 或 JSON 文件')
    compare.add_argument('-o', '--output', help='对比结果 JSON 文件')
    export = sub.add_parser('export', help='导出工程图、计算报告或复核资料包')
    export.add_argument('model', help='.stab_model 或 JSON 文件')
    from backend.export import EXPORT_KINDS
    export.add_argument('--type', choices=EXPORT_KINDS, required=True)
    export.add_argument('--circuit', choices=tuple('ABCD'), help='指定失压图纸或静载明细的回路')
    export.add_argument('--section', type=int, help='力学工况图的路段序号，从 1 开始')
    export.add_argument('-o', '--output', required=True, help='输出文件路径')
    supports = sub.add_parser('convert-supports', help='换算旧资料的托架坐标并另存模型')
    supports.add_argument('model', help='已填写轴线数、轴距和货物重心的稳行模型')
    supports.add_argument('--reference', choices=('cargo', 'center'), required=True, help='cargo 为货物重心，center 为车组中点')
    supports.add_argument('--position-unit', choices=('m', 'mm'), required=True, help='原偏距单位')
    supports.add_argument('--positions', required=True, help='按原记录输入纵向偏距，向前为正，用逗号分隔')
    supports.add_argument('--elevations', default='', help='可选底面高程，与偏距一一对应')
    supports.add_argument('--height-unit', choices=('m', 'mm'), default='mm', help='底面高程单位')
    supports.add_argument('-o', '--output', required=True, help='换算后的新模型路径')
    route_table = sub.add_parser('import-route-table', help='将勘测路段写入新模型')
    route_table.add_argument('model', help='已启用坡面力学校核的稳行模型')
    route_table.add_argument('table', help='按勘测表模板保存的 CSV 文件')
    route_table.add_argument('--mode', choices=('append','replace'), default='append', help='追加（默认）或替换全部路段')
    route_table.add_argument('-o', '--output', required=True, help='填写后的新模型路径')
    review = sub.add_parser('verify-review', help='核对复核资料 ZIP 中的文件并复算')
    review.add_argument('archive', help='从稳行导出的复核资料 ZIP')
    review.add_argument('--json', action='store_true', help='输出 JSON 核验摘要')
    server = sub.add_parser('serve', help='启动本地工作台')
    server.add_argument('--port', type=int, default=8765)
    server.add_argument('--open', action='store_true', help='启动后打开浏览器')
    args = parser.parse_args()
    if args.command == 'verify-review':
        from backend.review_archive import verify_review_archive
        try:
            result = verify_review_archive(args.archive)
        except (OSError, ValueError) as exc:
            print(f'核验失败：{exc}', file=sys.stderr)
            return 1
        if args.json:
            result.pop('model')
            print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
        else:
            print(f"{result['project_name']} · {result['exported_at_utc']}")
            print(f"包内 {result['file_count']} 个文件与清单一致")
            print('求解代码与导出时一致' if result['same_engine'] else '求解代码与导出时不同')
            if result['replay']=='match':
                print('复算结果、步骤和提示均与原记录一致')
            elif result['replay']=='different':
                print('复算发现差异：'+'、'.join(result['differences']))
            else:
                print(result['reason'])
        return 0 if result['replay']=='match' else 2
    if args.command == 'serve':
        from backend.server import serve
        serve(args.port, open_browser=args.open)
        return 0
    try:
        if args.command in ('convert-supports','import-route-table'):
            from app.project_file import MODEL_FORMAT, MODEL_VERSION, ProjectFile

            output = Path(args.output).resolve()
            if not output.suffix:
                output = output.with_suffix('.stab_model')
            if output == Path(args.model).resolve():
                raise ValueError('请选择不同的输出文件，保留原始模型')
            project = ProjectFile()
            model = project.open(args.model)
            if args.command == 'convert-supports':
                from app.core.beam import convert_support_coordinates
                inputs = {key:getattr(args,key) for key in
                          ('reference','position_unit','positions','height_unit','elevations')}
                model.update(convert_support_coordinates({**model, **inputs})['fields'])
            else:
                from app.route_table import parse_route_table
                from app.service import parse_model
                table = Path(args.table)
                if table.resolve()==output:
                    raise ValueError('输出文件不能覆盖勘测表')
                imported = parse_route_table(table.read_bytes())['rows']
                existing = model.get('route_sections')
                if args.mode == 'replace' or existing is None:
                    existing = []
                if not isinstance(existing,list):
                    raise ValueError('现有路段格式有误，请改用替换方式')
                model['route_sections'] = existing+[row['values'] for row in imported]
                params = parse_model(model)
                if params.get('route_loads') is None:
                    raise ValueError('请在逐悬架编点模型中启用坡面力学校核')
            project.save({**model,'format':MODEL_FORMAT,'schema_version':MODEL_VERSION},output)
            return 0
        if args.command == 'measure':
            from app.measurements import measure
            inputs = [Path(args.model)] + ([Path(args.table)] if args.table else [])
            if args.output and any(Path(args.output).resolve()==path.resolve() for path in inputs):
                raise ValueError('请勿覆盖原模型或实测表')
            request = dict(model=json.loads(inputs[0].read_text(encoding='utf-8-sig')))
            if args.table:
                request['table'] = inputs[1].read_text(encoding='utf-8-sig')
            result = measure(request)
            if not args.table:
                if args.output:
                    Path(args.output).write_bytes(result['template'].encode('utf-8-sig'))
                else:
                    print(result['template'],end='')
                return 0
        elif args.command == 'compare':
            from app.comparison import compare_models
            from app.project_file import ProjectFile

            if args.output and Path(args.output).resolve() in {Path(args.baseline).resolve(),Path(args.model).resolve()}:
                raise ValueError('对比结果须另存为新文件')
            project = ProjectFile()
            result = compare_models({'baseline':project.open(args.baseline),'current':project.open(args.model)})
        else:
            with open(args.model, encoding='utf-8-sig') as f: model = json.load(f)
            if args.command == 'export':
                from backend.export import render
                data = render(model, args.type, circuit=args.circuit, section=args.section)
                with open(args.output, 'wb') as f: f.write(data)
                return 0
            result = calculate(model)
        data = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f: f.write(data + '\n')
        else: print(data)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
        print(f'计算失败：{exc}', file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__': sys.exit(main())
