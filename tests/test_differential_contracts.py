import json
from io import StringIO
import sys
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import compare_baseline as cb
from tests.test_stability_extensions import load


class DifferentialContracts(unittest.TestCase):
    def test_candidate_examples_are_checked_independently(self):
        from shutil import copytree
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            examples = copytree(cb.ROOT/'examples', root/'examples')
            case = next(examples.glob('例3-1*.stab_model'))
            broken = next(examples.glob('例4-1*.stab_model'))
            raw = json.loads(case.read_text(encoding='utf-8-sig'))
            case.write_text(json.dumps(dict(raw,m1_t='999')),encoding='utf8')
            broken.write_text('{',encoding='utf8')
            # Hold both solvers identical and isolate changes to the input files.
            rows = cb.run(cb.ROOT,{case.stem:raw})
            reference = cb.WorkerRows(ref=rows[case.stem])
            with patch.object(cb,'run',side_effect=[reference,rows,rows]):
                report = cb.compare(cb.ROOT,root,'例3-1',cb.BASE)
            changes = {(d['model'],d['path']):d for d in report['differences']}
            self.assertIn((case.stem,'$.example.m1_t'), changes)
            self.assertEqual(changes[case.stem,'$.example.m1_t']['old'],raw['m1_t'])
            self.assertEqual(changes[case.stem,'$.example.m1_t']['new'],'999')
            self.assertIn((broken.stem,'$.example'),changes)

    def test_lesson_metadata_checked_even_for_single_case(self):
        from shutil import copytree
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = copytree(cb.ROOT/'examples',root/'examples')
            file = folder/'lessons.json'
            lessons = json.loads(file.read_text(encoding='utf-8-sig'))
            name = next(n for n in lessons if '例3-1' not in n)
            lessons[name]['preview']['reason'] = 'changed'
            case = next(folder.glob('例3-1*.stab_model'))
            rows = cb.run(cb.ROOT,{case.stem:load('例3-1')})
            for data,path in [(json.dumps(lessons),f'$.lesson.{name}.preview.reason'),
                              ('{','$.lesson'),(None,'$.lesson')]:
                with self.subTest(path=path):
                    if data is None:
                        file.unlink()
                    else:
                        file.write_text(data,encoding='utf8')
                    with patch.object(cb,'run',side_effect=[cb.WorkerRows(ref=rows[case.stem]),rows,rows]):
                        report = cb.compare(cb.ROOT,root,'例3-1',cb.BASE)
                    self.assertIn(path,[d['path'] for d in report['differences']])

    def test_save_contract_never_exempts_calculations_or_changed_coefficients(self):
        path='$.commands.convert-supports.body.k1'
        missing={'missing':True}
        self.assertTrue(cb.fixed_coefficient_save(path,missing,3.0))
        for candidate in (2.0,3,True,None,'3'):
            self.assertFalse(cb.fixed_coefficient_save(path,missing,candidate))
        self.assertFalse(cb.fixed_coefficient_save(path,2.0,3.0))
        self.assertFalse(cb.fixed_coefficient_save('$.output.results.k1',missing,3.0))

    def test_cli_stdout_files_and_distinct_inputs(self):
        model = load('例3-1')
        data = json.dumps(model).encode()
        original = cb.cli_file_operations(data)
        run = cb.subprocess.run
        def corrupt(args,**options):
            result = run(args,**options)
            if '-o' in args:
                result.stdout = 'unexpected output'
            return result
        with patch.object(cb.subprocess,'run',side_effect=corrupt):
            changed = cb.cli_file_operations(data)
        self.assertTrue(original!=changed,"未检测到 CLI 标准输出变化")
        for key in ('compare','convert-supports','import-route-table','export'):
            self.assertIn('$.stdout',[path for path,_,_ in cb.differences(original[key],changed[key])])
            self.assertTrue(original[key]['output_exists'])
            self.assertEqual(original[key]['body'],changed[key]['body'])
        comparison = original['compare']['body']
        self.assertEqual(comparison['baseline_name'],model['case_name'])
        self.assertNotEqual(comparison['current_name'],comparison['baseline_name'])
        self.assertTrue(any(row['delta'] for group in comparison['groups'] for row in group['rows']))
        route = json.dumps(dict(load('三纵列_坡面'),case_name='shared fixture')).encode()
        name = next(n for n in cb.expected_hashes() if '例3-1' in n)
        row = cb.run(cb.ROOT,{name:model},route)[name]['commands']['import-route-table']
        self.assertEqual(row['body']['case_name'],'shared fixture')

    def test_reference_case_includes_real_cli_file_operations(self):
        name=next(n for n in cb.expected_hashes() if '例3-1' in n)
        row=cb.run(cb.ROOT,{name:load(name)})[name]
        commands=row.get('commands',{})
        self.assertEqual(set(commands),{'convert-supports','compare','compare-invalid','measure',
                                        'import-route-table','export','verify-review'})
        for key,result in commands.items():
            with self.subTest(key=key):
                if key in ('compare-invalid','verify-review'):
                    self.assertNotEqual(result['exit'],0)
                else:
                    self.assertEqual(result['exit'],0,result['stderr'])
                    self.assertTrue(result['body'])
                    if key in ('convert-supports','import-route-table'):
                        self.assertEqual(result['body']['k1'],3)
                        self.assertIs(type(result['body']['k1']),float)

    def test_worker_joins_server_before_interpreter_exit(self):
        for payload in ('{}', 'invalid'):
            with self.subTest(payload=payload), patch.object(cb, 'ThreadingHTTPServer') as factory, \
                    patch.object(cb, 'Thread') as thread, patch.object(sys, 'path', sys.path.copy()), \
                    patch.object(sys, 'stdin', StringIO(payload)):
                if payload == '{}':
                    cb.worker()
                else:
                    with self.assertRaises(json.JSONDecodeError):
                        cb.worker()
                factory.return_value.__enter__.return_value.shutdown.assert_called_once()
                thread.return_value.join.assert_called_once()

    def test_native_types_and_real_adapters(self):
        rows = cb.run(cb.ROOT, {'valid': load('例4-1'), 'invalid':dict(load('例3-1'), k1=False)})
        valid, invalid = rows['valid'], rows['invalid']
        self.assertIn('raw', valid)
        self.assertIn('CalcLog', json.dumps(valid['raw']))
        self.assertIn('tuple', json.dumps(valid['native']))
        self.assertNotEqual(cb.native((1,)), cb.native([1]))
        self.assertNotEqual(cb.native({1:'a'}), cb.native({'1':'a'}))
        self.assertEqual(valid['cli']['exit'], 0)
        self.assertEqual(valid['http']['status'], 200)
        self.assertEqual(valid['cli']['body'], valid['output'])
        self.assertEqual(valid['http']['body'], valid['output'])
        self.assertEqual(invalid['cli']['exit'], 1)
        self.assertEqual(invalid['http']['status'], 400)
        self.assertIn('k1', invalid['cli']['stderr'])
        self.assertIn('k1', invalid['http']['body']['error'])

    def test_worker_crash_reports_case_and_real_code(self):
        with patch.object(cb.subprocess, 'run', return_value=CompletedProcess([], 7, '', 'failure')):
            rows = cb.run(cb.ROOT, {'bad':{}})
        self.assertEqual(rows['bad']['worker_error']['exit'], 7)
        self.assertIn('failure', rows['bad']['worker_error']['message'])

    def test_timeout_preserves_completed_cases(self):
        from subprocess import TimeoutExpired
        row = {'output':{'name':'已完成','ak_deg':2.5}}
        first = json.dumps(['A',row],ensure_ascii=False)
        for output in (first, (first+'\n["B","').encode()+b'\xe4', first+'\n["B",'):
            with self.subTest(output=output):
                failure = TimeoutExpired('worker',30,output=output)
                with patch.object(cb.subprocess,'run',side_effect=failure):
                    rows = cb.run(cb.ROOT,{'A':{},'B':{}})
                self.assertEqual(rows['A'],row)
                self.assertIn('TimeoutExpired',rows.process_error['message'])
                self.assertEqual(rows['B']['worker_error'],rows.process_error)

    def test_candidate_import_failure_produces_differences(self):
        with TemporaryDirectory() as folder:
            report = cb.compare(cb.ROOT, Path(folder), '例3-1', cb.BASE)
        self.assertTrue(any('worker_error' in diff['path'] and '例3-1' in diff['model']
                            for diff in report['differences']))
