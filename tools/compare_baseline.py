"""Exact differential tests. Only the child process imports the target app."""
import argparse
from contextlib import contextmanager, nullcontext
from dataclasses import fields, is_dataclass
from hashlib import sha256
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
BASE = '6acea11a28def095b3dc200c85079f3b4cf45a80'


def fixtures(examples, limit):
    cases = examples.copy()

    def get(name):
        return next(value for key, value in examples.items() if name in key)

    standard, explicit = get('例3-1'), get('三纵列_三回路')
    cases['layout/column-float'] = dict(standard,column_count=2.0)
    cases['layout/circuit-float'] = dict(standard,circuit_count=3.0)
    cases['layout/first-error'] = dict(standard,explicit_layout=None,circuit_count=3.0)
    cases['layout/explicit-errors'] = dict(explicit,k1=False,circuit_count=3.0)
    strict = dict(explicit, beta1_mode='严格口径', eps_pct=0)
    for i, model in enumerate((standard, explicit)):
        for k in (None, 2, 3, .999, True, '', '3', 0, 'nan'):
            case = dict(model, k1=k)
            if k is None:
                del case['k1']
            cases[f'A01/{i}/{k!r}'] = case
        cases[f'A05/fail/{i}'] = dict(model, tan_alpha_pct=0, beta1_mode='原书口径')
    for sign in (1, -1):
        cases[f'A02/{sign}'] = dict(strict, yg_mm=sign*250, tan_alpha_pct=sign*10, suspension_limit_kN=250)
        for name in ('四回路与支承高差', '横向拼车'):
            cases[f'A04/{name}/{sign}'] = dict(get(name), tan_alpha_pct=sign*2)
    cases['A03'] = dict(strict, yg_mm=-750, tan_alpha_pct=-5, suspension_limit_kN=300)
    for b, c in ((125, 180), (180, 125)):
        for slope in (2, 0, -2):
            cases[f'A04/{b}/{slope}'] = dict(strict, tan_alpha_pct=slope,
                                              circuit_suspension_limits_kN={'B': b, 'C': c})
    for d in (-1e-5, 0, 1e-5):
        cases[f'A05/{d}'] = dict(standard, beta1_mode='严格口径', tan_alpha_pct=limit+d)
    for name in ('例3-3初算', '措施后'):
        for mode in ('原书口径', '严格口径'):
            model = dict(get(name), beta1_mode=mode)
            cases[f'A06/{name}/{mode}'] = model
            measured = dict(model, tyre_curve='0:0,50:80')
            measured.pop('Kp_mm_per_kN')
            cases[f'A06/{name}/{mode}/curve'] = measured
    return cases


def digest(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return sha256(data.encode()).hexdigest()


def differences(old, new, path='$'):
    if type(old) is type(new) is dict:
        for key in sorted(old.keys() | new.keys()):
            here = f'{path}.{key}'
            if key not in old or key not in new:
                yield here, old.get(key, {'missing': True}), new.get(key, {'missing': True})
            else:
                yield from differences(old[key], new[key], here)
    elif type(old) is type(new) is list:
        if len(old) != len(new):
            yield path+'.length', len(old), len(new)
        for i, (a, b) in enumerate(zip(old, new)):
            yield from differences(a, b, f'{path}[{i}]')
    elif type(old) is not type(new) or repr(old) != repr(new):
        yield path, old, new


def native(value):
    """Preserve Python container types, field values and non-string keys across JSON."""
    if type(value) is dict:
        return {f'{type(k).__name__}:{k!r}': native(v) for k, v in value.items()}
    if type(value) is list:
        return [native(v) for v in value]
    if type(value) is tuple:
        return {'tuple': [native(v) for v in value]}
    if is_dataclass(value):
        return {type(value).__qualname__: {f.name: native(getattr(value, f.name)) for f in fields(value)}}
    if hasattr(value, '__dict__'):
        return {type(value).__qualname__: native(vars(value))}
    if type(value) is float and not math.isfinite(value):
        return {'float': repr(value)}
    if value is None or type(value) in (str, bool, float, int):
        return value
    return {type(value).__qualname__: repr(value)}


def invocation(fn, model, *, raw=False):
    try:
        value = fn(model)
    except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
        return {'error': type(exc).__name__, 'message': str(exc)}
    if raw:
        return native(value)
    return {'native': native(value), 'output': value}


def adapters(data, port):
    with TemporaryDirectory() as folder:
        source = Path(folder)/'input.json'
        source.write_bytes(data)
        proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', 'cli.py', 'calculate', source],
                              encoding='utf-8', capture_output=True, timeout=60)
    cli = {'exit': proc.returncode, 'stderr': proc.stderr,
           'body': json.loads(proc.stdout) if proc.returncode == 0 else proc.stdout}
    conn = HTTPConnection('127.0.0.1', port, timeout=60)
    try:
        conn.request('POST', '/api/calculate', data, {'Content-Type':'application/json'})
        response = conn.getresponse()
        http = {'status': response.status, 'body': json.loads(response.read())}
    finally:
        conn.close()
    return cli, http


@contextmanager
def local_server(handler):
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
        server.daemon_threads = False
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05})
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def cli_file_operations(data, route_bytes=None):
    """Exercise non-interactive file commands in each archive's own interpreter."""
    rows = {}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        standard = folder/'standard.json'
        standard.write_bytes(data)
        legacy = folder/'legacy.json'
        legacy.write_text(json.dumps(dict(n=12,a_m=1.5,beam_cargo_xg_mm=0,column_count=2.0)),encoding='utf8')
        route = folder/'route-input.stab_model'
        if route_bytes is None:
            route_bytes = next((ROOT/'examples').glob('*三纵列_坡面*.stab_model')).read_bytes()
        route.write_bytes(route_bytes)
        changed = folder/'changed.json'
        model = json.loads(data)
        changed.write_text(json.dumps(dict(model,case_name='质量调整方案',m1_t=float(model['m1_t'])+1)),
                           encoding='utf8')
        survey = folder/'survey.csv'
        survey.write_text('路段名称,纵坡 / %,横坡 / %\n测试段,1,-2\n',encoding='utf-8-sig')
        broken = folder/'broken.zip'
        broken.write_bytes(b'not a review archive')

        def capture(label, *args, output=None):
            command = [sys.executable,'-B','-X','utf8','cli.py',label.removesuffix('-invalid'),*args]
            if output:
                command.extend(['-o',output])
            proc = subprocess.run(command, capture_output=True, encoding='utf8',timeout=60)
            body = proc.stdout
            if output and output.is_file():
                body = (json.loads(output.read_bytes()) if output.suffix=='.json'
                        else output.read_bytes().decode('utf8'))
            # Keep output channels independent, including an absent or empty file.
            args_record = [str(arg.relative_to(folder)) if isinstance(arg,Path) else arg
                           for arg in command[5:]]
            # The generated route.json is already compared field by field above export.
            inputs = {str(arg.relative_to(folder)):sha256(arg.read_bytes()).hexdigest()
                      for arg in args if isinstance(arg,Path) and arg.is_file() and arg!=folder/'route.json'}
            rows[label] = dict(exit=proc.returncode,stdout=proc.stdout,stderr=proc.stderr,body=body,
                               arguments=args_record,inputs=inputs,
                               output_exists=output.is_file() if output else None)

        capture('convert-supports',legacy,'--reference','center','--position-unit','m',
                '--positions','1,-1',output=folder/'supports.json')
        capture('compare',standard,changed,output=folder/'comparison.json')
        capture('compare-invalid',legacy,standard)
        capture('measure',standard)
        capture('import-route-table',route,survey,'--mode','replace',output=folder/'route.json')
        capture('export',folder/'route.json','--type','route_csv',output=folder/'route.csv')
        capture('verify-review',broken,'--json')
    return rows


def worker():
    sys.path.insert(0, str(Path.cwd()))
    from app.service import calculate, calculate_raw
    from backend.server import Handler
    with local_server(Handler) as server:
        request = json.load(sys.stdin)
        route_bytes = bytes.fromhex(request.pop('__route_bytes__','')) or None
        for name, model in request.items():
            try:
                data = json.dumps(model, ensure_ascii=False).encode()
                failure = patch('app.core.lateral.solve_actual_state', side_effect=ValueError('未收敛'))
                # Fault injection is process-local. Exercise both transport paths with the original input.
                with failure if name.startswith('A05/fail/') else nullcontext():
                    row = invocation(calculate, json.loads(data))
                    row['raw'] = invocation(calculate_raw, json.loads(data), raw=True)
                row['cli'], row['http'] = adapters(data, server.server_port)
                if name.startswith('例3-1_'):
                    row['commands'] = cli_file_operations(data,route_bytes)
                line = json.dumps([name, row], allow_nan=False)
            except Exception as exc:
                line = json.dumps([name, {'worker_error': {'message': repr(exc), 'exit': None}}])
            print(line, flush=True)


class WorkerRows(dict):
    """A process can fail after emitting valid rows, even during shutdown."""
    process_error = None


def run(root, cases, route_bytes=None):
    request = dict(cases)
    if route_bytes is not None:
        request['__route_bytes__'] = route_bytes.hex()
    env = os.environ.copy()
    env.pop('PYTHONPATH', None)
    rows = WorkerRows()
    try:
        proc = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(Path(__file__).resolve()), '--worker'],
                              cwd=root, env=env, input=json.dumps(request), encoding='utf-8',
                              capture_output=True, timeout=90*len(cases)+30)
        output = proc.stdout
        error = {'exit': proc.returncode, 'message': proc.stderr[-2000:] or 'missing worker result'}
        if proc.returncode:
            rows.process_error = error
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        output = exc.output if isinstance(exc, subprocess.TimeoutExpired) else None
        error = {'exit': None, 'message': repr(exc)}
        rows.process_error = error
    # TimeoutExpired may carry bytes even in text mode. Decode records separately
    # so a truncated UTF-8 character or JSON tail cannot discard earlier cases.
    for line in (output or '').splitlines():
        try:
            name, row = json.loads(line)
            if name not in cases or not isinstance(row, dict) or name in rows:
                raise ValueError('unexpected worker result')
            rows[name] = row
        except (ValueError, TypeError) as exc:
            if not rows.process_error:
                error = {'exit': None, 'message': repr(exc)}
                rows.process_error = error
    for name in cases:
        rows.setdefault(name, {'worker_error': error})
    return rows


def expected_hashes():
    plan = (ROOT/'docs/全项目重构计划书.md').read_text(encoding='utf-8-sig')
    expected = {n: h for h, n in re.findall(r'^([a-f0-9]{64}) (.+)$', plan, re.M)}
    if len(expected) != 15:
        raise ValueError('附录算例清单不完整')
    return expected


def example_changes(base, candidate, examples):
    """Check the shipped inputs separately from the shared solver fixtures."""
    fixtures = [(name,name+'.stab_model',model,'$.example') for name,model in examples.items()]
    lessons = json.loads((base/'examples'/'lessons.json').read_text(encoding='utf-8-sig'))
    fixtures.append(('lessons','lessons.json',lessons,'$.lesson'))
    for name, filename, model, prefix in fixtures:
        original = (base/'examples'/filename).read_text(encoding='utf-8')
        try:
            text = (candidate/'examples'/filename).read_text(encoding='utf-8')
            if original == text:
                continue
            raw = json.loads(text.removeprefix('\ufeff'))
        except (OSError, ValueError, RecursionError) as exc:
            yield dict(model=name, path=prefix, old=filename, new={'error':str(exc)})
            continue
        changed = False
        for path, before, after in differences(model, raw, prefix):
            changed = True
            yield dict(model=name, path=path, old=before, new=after)
        if not changed:
            # Also catch key reordering or duplicate keys. read_text handles CRLF.
            yield dict(model=name, path=prefix+'.text_sha256',
                       old=sha256(original.encode()).hexdigest(), new=sha256(text.encode()).hexdigest())


def fixed_coefficient_save(path, old, new):
    """Only explicit file outputs gained a mandatory k1. Never exempt solver results."""
    return (path in ('$.commands.convert-supports.body.k1','$.commands.import-route-table.body.k1')
            and old == {'missing': True} and type(new) is float and new == 3.0)


def compare(base, candidate, pattern, commit):
    examples = {p.stem: json.loads(p.read_text(encoding='utf-8-sig'))
                for p in sorted((base/'examples').glob('*.stab_model'))}
    standard = next(m for n, m in examples.items() if '例3-1' in n)
    ref = run(base, {'ref': dict(standard, beta1_mode='严格口径')})
    if 'output' not in ref['ref']:
        return dict(count=0, hashes={}, differences=[dict(model='例3-1', path='$.reference',
                                                         old=ref['ref'], new=None)])
    limit = 100*math.tan(math.radians(ref['ref']['output']['results']['ak_deg']))
    cases = {k: v for k, v in fixtures(examples, limit).items() if pattern in k}
    if not cases:
        raise ValueError('没有匹配的算例')
    route = next((base/'examples').glob('*三纵列_坡面*.stab_model')).read_bytes()
    old = run(base, cases, route)
    new = run(candidate, cases, route)
    hashes = {k: digest(old[k]['output']) for k in cases if k in examples and 'output' in old[k]}
    diffs = []
    save_changes = []
    for label, rows in [('reference',ref), ('base',old), ('candidate',new)]:
        if rows.process_error:
            diffs.append(dict(model=label, path='$.worker_error',
                              old=None if label=='candidate' else rows.process_error,
                              new=rows.process_error if label=='candidate' else None))
    if commit == BASE:
        expected = expected_hashes()
        if set(expected) != set(examples):
            raise ValueError('算例与附录清单不符')
        candidate_names = {p.stem for p in (candidate/'examples').glob('*.stab_model')}
        if candidate_names != set(expected):
            diffs.append(dict(model='examples', path='$.inventory', old=sorted(expected), new=sorted(candidate_names)))
        diffs.extend(example_changes(base, candidate, examples))
        for name, h in expected.items():
            if pattern in name and hashes.get(name) != h:
                diffs.append(dict(model=name, path='$.sha256', old=h, new=hashes.get(name)))
    for name in cases:
        if 'worker_error' in old[name] or 'worker_error' in new[name]:
            diffs.append(dict(model=name, path='$.worker_error',
                              old=old[name].get('worker_error'), new=new[name].get('worker_error')))
            continue
        for path, a, b in differences(old[name], new[name]):
            if commit == BASE and fixed_coefficient_save(path,a,b):
                save_changes.append(dict(model=name,path=path,old=a,new=b))
                continue
            diffs.append(dict(model=name, path=path, old=a, new=b,
                              codes=[old[name]['cli']['exit'], new[name]['cli']['exit']],
                              http=[old[name]['http']['status'], new[name]['http']['status']]))
    return dict(count=len(cases), hashes=hashes, differences=diffs, save_changes=save_changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=BASE)
    parser.add_argument('--candidate', default='.', help='directory or @base for a self-test')
    parser.add_argument('--case', default='')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        archive = folder/'source.zip'
        commit = subprocess.check_output(['git', 'rev-parse', '--verify', args.base+'^{commit}'],
                                         cwd=ROOT, text=True).strip()
        subprocess.run(['git', 'archive', '-o', archive, commit], cwd=ROOT, check=True)
        with ZipFile(archive) as package:
            package.extractall(folder/'base')
        candidate = folder/'base' if args.candidate == '@base' else Path(args.candidate).resolve()
        report = compare(folder/'base', candidate, args.case, commit)
    report['base'] = commit
    for item in report.get('save_changes',[]):
        print('Explicit k1 on save:',item)
    if args.report:
        args.report.parent.mkdir(exist_ok=True, parents=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"{report['count']} cases, {len(report['hashes'])} examples, {len(report['differences'])} differences")
    for item in report['differences'][:10]:
        print(item)
    return int(bool(report['differences']))


if __name__ == '__main__':
    if sys.argv[1:] == ['--worker']:
        worker()
    else:
        sys.exit(main())
