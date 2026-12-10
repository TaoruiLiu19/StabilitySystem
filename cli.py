"""Local app launcher and command-line entry point."""
import argparse
import json
import sys
from app.service import calculate

def main():
    parser = argparse.ArgumentParser(description='大件运输稳定性工作台')
    sub = parser.add_subparsers(dest='command', required=True)
    calc = sub.add_parser('calculate', help='读取模型并计算')
    calc.add_argument('model', help='.stab_model 或 JSON 文件')
    calc.add_argument('-o', '--output', help='结果 JSON 文件')
    export = sub.add_parser('export', help='导出工程图或 Word 计算报告')
    export.add_argument('model', help='.stab_model 或 JSON 文件')
    from backend.export import EXPORT_KINDS
    export.add_argument('--type', choices=EXPORT_KINDS, required=True)
    export.add_argument('-o', '--output', required=True, help='输出文件路径')
    server = sub.add_parser('serve', help='启动本地工作台')
    server.add_argument('--port', type=int, default=8765)
    server.add_argument('--open', action='store_true', help='启动后打开浏览器')
    args = parser.parse_args()
    if args.command == 'serve':
        from backend.server import serve
        serve(args.port, open_browser=args.open)
        return 0
    try:
        with open(args.model, encoding='utf-8-sig') as f: model = json.load(f)
        if args.command == 'export':
            from backend.export import render
            data = render(model, args.type)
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
