"""Compare actual browser input handling with the service and a temporary desktop bridge."""
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest

from playwright.sync_api import sync_playwright

from app.desktop_projects import DesktopProjects
from app.project_recovery import ProjectRecovery
from app.service import calculate
from backend.server import Handler
from tests.test_stability_extensions import load


class BrowserInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.addClassCleanup(server.server_close)
        Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.shutdown)
        cls.origin = f'http://127.0.0.1:{server.server_port}'
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(channel='msedge', headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(6000)
        self.page.goto(self.origin)
        self.page.locator('#field-case_name').wait_for()

    def test_integer_activation(self):
        wind = dict(load('三纵列_坡面'),route_loads_enabled=False,route_wind_mode='按教材风级估算',
                    route_wind_level=6.0,route_wind_area_m2=50,
                    route_wind_shape=load('例3-1')['shape'],route_wind_terrain='A')
        stop = dict(load('四纵列_分位置'),collapse_enabled=False)
        stop['collapse_stop_properties'][0]['axle'] = 1.0
        self.connect_files()
        active = dict(wind,route_loads_enabled=True,explicit_layout=False,
                      column_count='2纵列',circuit_count=' 4回路')
        self.b.write_text(json.dumps(active),encoding='utf8')
        self.page.set_input_files('#file',self.b)
        self.page.wait_for_function('!editor.projectBusy')
        self.assertEqual(self.page.evaluate('editor.model.case_name'),'A')
        for raw,key in [(wind,'route_loads_enabled'),(stop,'collapse_enabled')]:
            calculate(raw)
            browser = self.page.evaluate("""async s=>prepareProject(await WorkbenchApi.readProject(
                new File([s],'test.json')))""",json.dumps(raw))
            with self.assertRaises(ValueError):
                calculate(dict(browser,**{key:True}))
            self.open_fixture(raw)
            self.edit_choice(key,'true')
            saved = self.save_reopen()
            with self.assertRaises(ValueError):
                calculate(saved)
            self.assertFalse(self.page.evaluate('async()=>{await run();return !!editor.resultModel}'))


    def test_storage_unavailable(self):
        self.connect_files()
        self.page.expose_function('ready',self.api.project_ui_ready)
        failure = self.page.evaluate("""async()=>{
          const api=window.pywebview.api;
          api.project_ui_ready=window.ready;
          Storage.prototype.getItem=Storage.prototype.removeItem=Storage.prototype.setItem=()=>{
            throw new DOMException('denied','SecurityError')};
          try{await attachDocument(api);return ''}catch(e){return e.name}
        }""")
        self.assertEqual(failure,'')
        self.page.fill('#field-case_name','dirty')
        self.assertTrue(self.api._ready)
        self.api._request_close = lambda:None
        self.assertFalse(self.api._on_closing())
        self.page.wait_for_function('recoveryTimer===undefined')
        self.page.evaluate('recoveryWork')
        path, = (self.a.parent/'drafts').glob('*.json')
        self.assertEqual(json.loads(path.read_bytes())['model']['case_name'],'dirty')
        self.assertNotIn('无法保存',self.page.locator('#project-file-status').inner_text())


    def test_twin_reactivation(self):
        self.connect_files()
        raw = load('横向拼车')
        self.open_fixture(raw)
        self.edit_choice('twin_trailer_enabled','false')
        self.page.evaluate('openInputPage(2)')
        self.page.fill('#field-column_gaps_m','1.9，0.6，1.8')
        self.edit_choice('twin_trailer_enabled','true')
        saved = self.save_reopen()
        self.assertEqual(float(saved['twin_left_track_m']),1.9)
        self.assertEqual(calculate(saved),calculate(dict(raw,twin_left_track_m=1.9,
                         column_gaps_m='1.9，0.6，1.8',k1=3)))
        self.assertTrue(self.page.evaluate('async()=>{await run();return !!editor.resultModel}'))


    def test_legacy_axle_reopen(self):
        self.connect_files()
        for label in ('未填','不用',' 未填 '):
            raw = dict(load('例3-1'),case_name='legacy '+label,n1=label)
            self.open_fixture(raw)
            self.assertIn('n1',self.page.evaluate('collectInputIssues().map(i=>i.key)'))
            self.assertFalse(self.page.evaluate('async()=>{await run();return !!editor.resultModel}'))
            self.page.evaluate('openInputPage(3)')
            self.page.fill('#field-n1',str(load('例3-1')['n1']))
            self.assertEqual(calculate(self.save_reopen()),calculate(dict(raw,n1=load('例3-1')['n1'],k1=3)))


    def test_unsafe_extension_integer(self):
        self.connect_files()
        self.api._window.create_file_dialog=lambda *args,**kw:str(self.b)
        for value in (9007199254740993,-9007199254740993):
            raw = dict(load('例3-1'),case_name='unsafe',external=[{'record_id':value}])
            original = json.dumps(raw).encode()
            self.b.write_bytes(original)
            for entry in ('desktop','browser'):
                with self.subTest(entry=entry,value=value):
                    if entry=='desktop':
                        self.page.evaluate('openModel()')
                    else:
                        self.page.set_input_files('#file',self.b)
                        self.page.wait_for_function('!editor.projectBusy')
                    self.assertEqual(self.page.evaluate('editor.model.case_name'),'A')
                    self.assertEqual(self.b.read_bytes(),original)
        raw['external'][0]['record_id']=9007199254740991
        self.open_fixture(raw)
        self.assertEqual(self.save_reopen()['external'],raw['external'])


    def test_bounded_stop_validation(self):
        model = dict(load('四纵列_分位置'),n='200000',collapse_stop_grid=None)
        result = self.page.evaluate("""m=>{
          displayProject(m,null);
          let reads=0;
          // WorkbenchSession freezes its input. Observe a temporary view instead.
          const view={...editor.model,suspension_grid:new Proxy(editor.model.suspension_grid,{
            get(target,key){reads++;return target[key]}
          })};
          Object.defineProperty(editor,'model',{value:view,configurable:true});
          try{
            const field=fields.flatMap(g=>g.fields).find(f=>f[0]==='collapse_stop_grid');
            const error=fieldProblem(field), invalidReads=reads;
            view.n=view.suspension_grid.length;
            fieldProblem(field);
            return {reads:invalidReads,validReads:reads-invalidReads,error};
          }finally{delete editor.model}
        }""",model)
        self.assertGreater(result['validReads'],0)
        self.assertEqual(result['reads'],0)
        self.assertTrue(result['error'])


    def test_multiline_geometry(self):
        self.connect_files()
        for raw,key,page,text,expected in [
                (load('例4-1'),'beam_extra_supports',4,'13\r\n17','13，17'),
                (load('三纵列_三回路'),'column_gaps_m',2,'1.8\n1.8','1.8，1.8')]:
            raw[key]=text
            self.open_fixture(raw)
            self.page.evaluate('i=>openInputPage(i)',page)
            self.assertEqual(self.page.locator('#field-'+key).input_value(),expected)
            saved=self.save_reopen()
            self.assertEqual(saved[key],text)
            self.assertEqual(calculate(saved),calculate(dict(raw,k1=3)))
            self.assertTrue(self.page.evaluate('async()=>{await run();return !!editor.resultModel}'))
            self.page.click('#back-input')


    def test_clear_incomplete_rating(self):
        self.connect_files()
        raw = dict(load('三纵列_三回路'),suspension_limit_kN=300,
                   circuit_suspension_limits_kN={'A':'10'})
        self.open_fixture(raw)
        rating=self.page.locator('[data-circuit-rating="A"]')
        for key in ('Backspace','Delete'):
            self.page.evaluate('openInputPage(3)')
            rating.evaluate("el=>{const details=el.closest('details');if(details)details.open=true}")
            rating.click()
            rating.press('Control+a')
            rating.press_sequentially('1e')
            self.save_reopen()
            self.page.evaluate('openInputPage(3)')
            self.assertIn('circuit_suspension_limits_kN',
                          self.page.evaluate('collectInputIssues().map(i=>i.key)'))
            rating.click()
            rating.press('Control+a')
            rating.press(key)
            self.assertEqual(self.page.evaluate('editor.model.circuit_suspension_limits_kN.A'),'')
            saved=self.save_reopen()
            self.assertEqual(calculate(saved),calculate(dict(raw,k1=3,circuit_suspension_limits_kN={})))


    def test_invalid_utf8(self):
        from app.project_file import decode_project
        self.connect_files()
        data=json.dumps(dict(load('例3-1'),case_name='BROKEN')).encode()
        bad=data.replace(b'BROKEN',b'a\xffb')
        with self.assertRaises(ValueError):
            decode_project(bad)
        for payload,expected in [(bad,'A'),(b'\xef\xbb\xbf'+data,'BROKEN')]:
            self.page.set_input_files('#file',dict(name='model.json',mimeType='application/json',buffer=payload))
            self.page.wait_for_function('!editor.projectBusy')
            self.assertEqual(self.page.evaluate('editor.model.case_name'),expected)


    def connect_files(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.a, self.b = [root/(s+'.stab_model') for s in 'AB']
        for path in (self.a, self.b):
            path.write_text(json.dumps(dict(load('例3-1'), case_name=path.stem)), encoding='utf8')
        self.api = DesktopProjects(self.origin, 1, 2, root/'drafts')
        self.addCleanup(self.api._release_recovery)
        paths = iter((self.a, self.b))
        self.api._window = SimpleNamespace(get_current_url=lambda:self.origin+'/',
            create_file_dialog=lambda *args, **kw:str(next(paths)))
        methods = ['open_project','preview_project','confirm_project','save_project','clear_project',
                   'preview_recovery','restore_recovery','confirm_recovery','clear_recovery','write_recovery','list_recovery']
        for method in methods:
            self.page.expose_function(method, getattr(self.api, method))
        self.page.evaluate('window.pywebview={api:{'+','.join(methods)+'}};true')
        self.page.evaluate('openModel()')

    def test_lost_confirmation_cannot_overwrite(self):
        self.connect_files()
        before = self.b.read_bytes()
        self.page.evaluate("""async ()=>{
            const api=window.pywebview.api, confirm=api.confirm_project;
            api.confirm_project=async token=>{await confirm(token);throw Error('lost reply')};
            await openModel();
        }""")
        self.assertEqual(self.api._project.path, self.b)
        self.assertEqual(self.page.evaluate('editor.model.case_name'), 'A')
        self.page.fill('#field-case_name','edited A')
        self.page.keyboard.press('Control+s')
        self.page.wait_for_function('!editor.projectBusy')
        self.assertEqual(self.b.read_bytes(), before)
        self.assertTrue(self.page.evaluate('editor.changed'))

    def test_edit_while_opening(self):
        self.connect_files()
        page = self.page
        page.evaluate("""()=>{
            const api=window.pywebview.api, preview=api.preview_project;
            api.preview_project=async()=>{const file=await preview();
                await new Promise(resolve=>window.release=resolve);return file};
            void openModel();
        }""")
        page.wait_for_function('!!window.release')
        page.fill('#field-case_name','edited A')
        drafts = self.a.parent/'drafts'
        page.wait_for_function('recoveryTimer===undefined')
        page.evaluate('recoveryWork')
        saved = next(drafts.glob('*.json'))
        page.evaluate('release()')
        page.wait_for_function('!editor.projectBusy')
        page.evaluate('recoveryWork')
        self.assertEqual(page.evaluate('editor.model.case_name'), 'edited A')
        self.assertEqual(self.api._project.path, self.a)
        self.assertEqual(json.loads(saved.read_bytes())['model']['case_name'], 'edited A')
        self.assertTrue(page.evaluate('editor.changed'))

    def test_confirm_blocks_edits(self):
        self.connect_files()
        page = self.page
        page.evaluate("""()=>{
            const api=window.pywebview.api, confirm=api.confirm_project;
            api.confirm_project=async token=>{await confirm(token);
                await new Promise(resolve=>window.release=resolve)};
            void openModel();
        }""")
        page.wait_for_function('!!window.release')
        self.assertFalse(page.evaluate("""()=>{
            const field=document.querySelector('#field-case_name');
            field.focus();return document.activeElement===field;
        }"""))
        page.evaluate('release()')
        page.wait_for_function('!editor.projectBusy')
        page.fill('#field-case_name','edited B')
        self.assertEqual(page.evaluate('editor.model.case_name'), 'edited B')

    def test_lost_restore_survives_close(self):
        self.connect_files()
        prior = ProjectRecovery(self.a.parent/'drafts')
        try:
            prior.checkpoint(dict(load('例3-1'), case_name='Draft'), 0, 'old')
        finally:
            prior.close()
        key = self.api.list_recovery()[0]['id']
        self.page.evaluate("""()=>{
            const api=window.pywebview.api, restore=api.restore_recovery;
            api.restore_recovery=async(...args)=>{await restore(...args);throw Error('lost reply')};
            openProjectRecovery();
        }""")
        self.page.click('#recovery-restore')
        self.page.wait_for_function('!editor.projectBusy')
        self.page.keyboard.press('Escape')
        self.assertTrue(self.page.evaluate('requestProjectClose()'))
        self.assertEqual([row['id'] for row in self.api.list_recovery()], [key])
        self.assertEqual(self.api._project.path, self.a)
        self.page.evaluate('window.pywebview.api.restore_recovery=window.restore_recovery;openProjectRecovery()')
        self.page.click('#recovery-restore')
        self.page.wait_for_function('!editor.projectBusy')
        self.assertEqual(self.page.evaluate('[editor.model.case_name,editor.changed]'), ['Draft',True])
        self.assertIsNone(self.api._project.path)
        self.assertEqual(self.api.list_recovery(), [])

    def test_legacy_inactive_switches(self):
        from backend.export import render
        from backend.review_archive import verify_review_archive
        model = dict(load('例3-1'), route_loads_enabled=None, collapse_enabled='', twin_trailer_enabled='false')
        with TemporaryDirectory() as folder:
            archive = Path(folder)/'review.zip'
            archive.write_bytes(render(model,'review_zip'))
            review = verify_review_archive(archive)
        self.assertEqual(review['replay'], 'match')
        got = self.page.evaluate("""async m=>{
            displayProject(m,null);await run();return editor.result.results.ak_deg
        }""", review['model'])
        self.assertEqual(got, calculate(model)['results']['ak_deg'])
        for key in ('route_loads_enabled', 'collapse_enabled'):
            with self.assertRaisesRegex(Exception,'布尔值'):
                self.page.evaluate('m=>normalizeModel(m)', dict(load('三纵列_三回路'), **{key:None}))

    def test_failed_review_copy_keeps_original_binding(self):
        self.connect_files()
        self.page.evaluate("""m=>{
            openReviewVerify();
            verifiedReview={model:m};
            document.querySelector('#review-verify-open').click();
        }""", dict(load('例3-1'), acc_on=1))
        self.page.wait_for_function('!editor.projectBusy')
        self.assertEqual(self.page.evaluate('editor.model.case_name'), 'A')
        self.assertEqual(self.api._project.path, self.a)
        self.page.keyboard.press('Escape')
        self.page.fill('#field-case_name','still A')
        self.page.keyboard.press('Control+s')
        self.page.wait_for_function('!editor.projectBusy')
        self.assertEqual(json.loads(self.a.read_bytes())['case_name'], 'still A')

    def test_complete_default_sources(self):
        for name in ('三纵列_三回路','例3-1'):
            missing = ['beta1_mode','eval_boundary','k1']
            if name=='三纵列_三回路':
                missing.append('acc_on')
            model = {k:v for k,v in load(name).items() if k not in missing}
            basis = calculate(model)['results']['calculation_basis']
            actual = self.page.evaluate("""async m=>{
                displayProject(m,null);await run();return editor.result.results.calculation_basis
            }""",model)
            self.assertEqual(actual, basis)
            self.assertEqual(self.page.evaluate("""()=>{
                const saved=ProjectSnapshots.forSave(editor.model,false);
                return ['beta1_mode','eval_boundary'].filter(k=>k in saved)
            }"""), [])

    def test_import_does_not_silently_repair(self):
        for key,value in [('beta1_mode',''),('eval_boundary',None),('n2',222),('n2',True),('yg_mm',[])]:
            with self.subTest(key=key):
                model = dict(load('例3-1'), **{key:value})
                with self.assertRaises(ValueError):
                    calculate(model)
                rejected = self.page.evaluate("""m=>{
                    try{displayProject(m,null);return false}catch(e){return true}
                }""", model)
                self.assertTrue(rejected)
        model = dict(load('例3-1'), k1='３')
        basis = self.page.evaluate("""async m=>{
            displayProject(m,null);await run();return editor.result.results.calculation_basis
        }""",model)
        self.assertEqual(basis, calculate(model)['results']['calculation_basis'])

    def test_two_argument_recovery_bridge(self):
        self.connect_files()
        prior = ProjectRecovery(self.a.parent/'drafts')
        try:
            prior.checkpoint(dict(load('例3-1'),case_name='Legacy draft'),1,'original')
        finally:
            prior.close()
        self.page.expose_function('legacyRestore', self.api._recovery.restore)
        self.page.evaluate("""()=>{
            const api=window.pywebview.api;
            delete api.confirm_recovery;
            api.restore_recovery=(...args)=>{
                if(args.length!==2)throw Error('expected key and digest');
                return legacyRestore(...args);
            };
            openProjectRecovery();
        }""")
        self.page.click('#recovery-restore')
        self.page.wait_for_function('!editor.projectBusy')
        self.assertEqual(self.page.evaluate('editor.model.case_name'), 'Legacy draft')
        self.assertTrue(self.page.evaluate('editor.changed'))

    def assert_import_rejected(self, model):
        with self.assertRaises(ValueError):
            calculate(model)
        error = self.page.evaluate("""m=>{
            try {prepareProject(m);return null} catch(e){return e.message}
        }""", model)
        self.assertTrue(error, '工作台不应自动改写非法输入')

    def test_invalid_route_wind_never_becomes_no_wind(self):
        model = dict(load('三纵列_三回路'), route_loads_enabled=True,
                     route_brake_mps2=0, route_adhesion=0.7, route_wind_height_m=5, route_wind_kN=100)
        for value in (None, '', 0, False, '未知'):
            with self.subTest(value=value):
                self.assert_import_rejected(dict(model, route_wind_mode=value))
        for actual in (model, dict(model, route_wind_mode='输入侧向合力')):
            sent = self.page.evaluate("""async m=>{
                displayProject(m,null);await run();return editor.resultModel
            }""", actual)
            self.assertEqual(calculate(sent),calculate(actual))

    def test_twin_layout_import(self):
        model = load('横向拼车')
        for key,bad in [('circuit_count','4回路'), ('column_count',3),
                        ('column_count',None), ('circuit_count',None)]:
            with self.subTest(key=key,bad=bad):
                raw = model.copy()
                if bad is None:
                    raw.pop(key)
                else:
                    raw[key] = bad
                self.assert_import_rejected(raw)
        sent = self.page.evaluate('m=>calculationInput(prepareProject(m))',
                                  dict(model,column_count=4,circuit_count=6))
        self.assertEqual(calculate(sent), calculate(model))

    def test_layout_counts_distinguish_missing_and_invalid(self):
        model = load('例3-1')
        for key in ('column_count','circuit_count'):
            for value in (None,False,0,'','5',[3],'2纵列2'):
                with self.subTest(key=key,value=value):
                    self.assert_import_rejected(dict(model,**{key:value}))
        for raw in (model, dict(model,column_count=2,circuit_count=' 3回路')):
            sent = self.page.evaluate('m=>calculationInput(prepareProject(m))',raw)
            self.assertEqual([sent['column_count'],sent['circuit_count']],['2纵列','3回路'])
            self.assertEqual(calculate(raw),calculate(sent))

    def test_inactive_twin_legacy_switch(self):
        model = load('三纵列_三回路')
        for value in (0,'0','false','',None):
            with self.subTest(value=value):
                raw = dict(model,twin_trailer_enabled=value)
                sent = self.page.evaluate("""async m=>{
                    displayProject(m,null);await run();return editor.resultModel
                }""", raw)
                self.assertIs(sent['twin_trailer_enabled'],False)
                self.assertEqual(calculate(sent),calculate(raw))
        for value in (1,'true','other'):
            self.assertTrue(self.page.evaluate("""m=>{
                try{prepareProject(m);return false}catch(e){return true}
            }""",dict(model,twin_trailer_enabled=value)))

    def test_vehicle_preview_checks_original_axles(self):
        from app.library import VEHICLE_KEYS
        current = load('例3-1')
        conflict = dict(current,n2=7)
        self.assert_import_rejected(conflict)
        error,unchanged = self.page.evaluate("""([m,source,keys])=>{
            displayProject(m,null);libraryKeys=keys;
            const before=editor.model;
            let error='';
            try{previewVehicle('A',source,false)}catch(e){error=e.message}
            return [error,editor.model===before && document.querySelector('#library-confirm').hidden];
        }""",[current,conflict,sorted(VEHICLE_KEYS)])
        self.assertIn('n1 + n2',error)
        self.assertTrue(unchanged)
        self.page.evaluate("m=>previewVehicle('A',m,false)",current)
        self.assertFalse(self.page.evaluate("document.querySelector('#library-confirm').hidden"))

    def test_imported_values_visible_on_wire_and_reopen(self):
        for name,changes,expected in [
            ('例3-1',dict(n='+12',n1='4.',yg_mm='+0'), dict(n='12',n1='4',yg_mm='0')),
            ('例3-1',dict(m1_t='１００',wind_level=6),dict(m1_t='100',wind_level='6级')),
            ('例3-1',dict(wind_level='６.０级',a_m='1.5_0'),dict(wind_level='6级',a_m='1.50')),
            ('三纵列_坡面',dict(route_wind_mode='按教材风级估算',route_wind_level=6,
                         route_wind_area_m2=50,route_wind_shape=load('例3-1')['shape'],route_wind_terrain='A'),
             dict(route_wind_level='6级'))]:
            with self.subTest(changes=changes):
                raw = dict(load(name),**changes)
                result = calculate(raw)
                shown,sent,saved = self.page.evaluate("""async ([m,keys])=>{
                    displayProject(m,null);
                    const display={};
                    for(const k of keys){
                        openInputPage(fields.findIndex(g=>visibleFields(g).some(f=>f[0]===k)));
                        display[k]=document.querySelector('#field-'+k)?.value;
                    }
                    await run();
                    return [display,editor.resultModel,prepareProject(ProjectSnapshots.forSave(editor.model,false))];
                }""",[raw,list(expected)])
                self.assertEqual(shown,expected)
                self.assertIsNotNone(sent)
                self.assertEqual(calculate(sent),result)
                self.assertEqual(calculate(saved),calculate(dict(raw,k1=3)))

    def test_project_headers_match_file_decoder(self):
        from app.project_file import decode_project
        for key,values in [('schema_version', ('６',None,[6],'0x6',True,'6.1','7','0_6','6e0')),
                           ('format', (False,0,None,'',[])),
                           ('k1', ('\ufeff2','\x852','\x1c2','\u202f２','３_０e-1'))]:
            for value in values:
                with self.subTest(key=key,value=value):
                    raw = dict(load('例3-1'),**{key:value})
                    try:
                        decode_project(json.dumps(raw).encode())
                    except ValueError:
                        accepted = False
                    else:
                        accepted = True
                    sent = self.page.evaluate("""m=>{
                        try{return calculationInput(prepareProject(m))}catch(e){return null}
                    }""",raw)
                    self.assertEqual(sent is not None,accepted)
                    if accepted:
                        self.assertEqual(calculate(sent),calculate(raw))

    def test_six_circuit_twin_switch_never_changes_solver_branch(self):
        model = load('横向拼车')
        for value in ('false','0'):
            with self.subTest(value=value):
                raw = dict(model,twin_trailer_enabled=value)
                # parse_coupling treats nonempty strings as enabled for six circuits.
                self.assertNotEqual(calculate(raw)['results']['ak_deg'],
                                    calculate(dict(raw,twin_trailer_enabled=False))['results']['ak_deg'])
                error = self.page.evaluate("""m=>{
                    try{prepareProject(m);return null}catch(e){return e.message}
                }""", raw)
                self.assertTrue(error, '六回路拼车开关有歧义，不能静默切换求解分支')
        for value in (True,False,0):
            raw = dict(model,twin_trailer_enabled=value)
            sent = self.page.evaluate('m=>calculationInput(prepareProject(m))',raw)
            self.assertEqual(calculate(sent),calculate(raw))

    def test_all_examples_across_workbench_and_saved_copy(self):
        from app.assessment_presentation import calculate_with_presentation
        from tools.compare_baseline import expected_hashes

        for name in expected_hashes():
            with self.subTest(name=name):
                path = Path(__file__).resolve().parents[1]/'examples'/(name+'.stab_model')
                raw = json.loads(path.read_text(encoding='utf-8-sig'))
                expected = calculate(raw)
                issues,sent,shown,reopened = self.page.evaluate("""async m=>{
                    displayProject(m,null);
                    const issues=collectInputIssues();
                    await run();
                    const copy=ProjectSnapshots.forSave(editor.model,false);
                    return [issues,editor.resultModel,editor.result?.results,prepareProject(copy)];
                }""",raw)
                self.assertEqual(issues,[])
                self.assertIsNotNone(sent)
                self.assertEqual(calculate(sent),expected)
                # The presentation adapter supplies display text for assessment and advice.
                presentation = calculate_with_presentation(raw)['results']
                self.assertEqual(shown,json.loads(json.dumps(presentation)))
                self.assertEqual(shown['assessment']['state'],expected['results']['assessment']['state'])
                self.assertEqual(reopened['k1'],3)
                self.assertEqual(calculate(reopened),calculate(dict(raw,k1=3)))

    def test_compound_fields_show_effective_numbers(self):
        for text in ('+200','200.',' 200 ','２００','2_00'):
            with self.subTest(text=text):
                raw = dict(load('三纵列_三回路'),suspension_limit_kN=80,
                           circuit_suspension_limits_kN={g:text for g in 'ABC'})
                self.assert_compound_input(raw,{'[data-circuit-rating]':['200']*3})
        stops = load('四纵列_分位置')
        stops['circuit_springs']['A'].update(stiffness_kN_mm='+20',rest_offset_mm='2.')
        stops['collapse_stop_properties'][0].update(limit_kN=' 25 ',stiffness_kN_mm='+24')
        stops['collapse_stop_grid'][0][1]='１３６'
        self.assert_compound_input(stops,{
            '[data-spring="A"]':['20','2'],
            '[data-stop-property-row="0"][data-stop-property-key="limit_kN"]':['25'],
            '[data-stop-property-row="0"][data-stop-property-key="stiffness_kN_mm"]':['24'],
            '[data-stop-station="0"][data-column="1"]':['136']})
        beam = load('四托架_两段')
        beam['beam_reinforcements'][0].update(start_m='+7',end_m='14.',added_ei_kNm2='1_102_900')
        self.assert_compound_input(beam,{'[data-beam-zone="0"]':['7','14','1102900']})
        route = load('三纵列_多路段')
        route['route_sections'][1]['cross_pct']='５'
        self.assert_compound_input(route,{'#route-1-cross_pct':['5']})

    def assert_compound_input(self, raw, expected):
        result = calculate(raw)
        values, sent, saved = self.page.evaluate("""async ([m,selectors])=>{
            displayProject(m,null);
            const values={};
            for(const i of availablePages()){
                openInputPage(i);
                for(const s of selectors){
                    const nodes=[...document.querySelectorAll(s)];
                    if(nodes.length)values[s]=nodes.map(el=>el.value);
                }
            }
            await run();
            return [values,editor.resultModel,prepareProject(ProjectSnapshots.forSave(editor.model,false))];
        }""",[raw,list(expected)])
        self.assertEqual(values,expected)
        self.assertIsNotNone(sent)
        self.assertEqual(calculate(sent),result)
        self.assertEqual(calculate(saved),calculate(dict(raw,k1=3)))

    def open_fixture(self, model):
        self.a.write_text(json.dumps(model),encoding='utf8')
        self.api._window.create_file_dialog=lambda *args,**kw:str(self.a)
        self.page.evaluate('openModel()')
        self.assertEqual(self.page.evaluate('editor.model.case_name'),model['case_name'])

    def edit_choice(self,key,value):
        self.page.evaluate("""k=>openInputPage(fields.findIndex(g=>
            visibleFields(g).some(f=>f[0]===k)))""",key)
        self.page.select_option('#field-'+key,value)

    def save_reopen(self):
        page = self.page
        page.keyboard.press('Control+s')
        page.wait_for_function('!editor.projectBusy && !editor.changed')
        saved = json.loads(self.a.read_bytes())
        page.evaluate('newModel()')
        page.evaluate('openModel()')
        self.assertEqual(page.evaluate('editor.projectLocation?.name'),self.a.name,
                         page.locator('#project-file-status').inner_text())
        self.assertEqual(page.evaluate('editor.model.case_name'),saved['case_name'])
        return saved

    def test_twin_edit_save_reopen(self):
        self.connect_files()
        model = load('横向拼车')
        self.open_fixture(model)
        for key,value in [('column_count','3纵列'),('circuit_count','4回路')]:
            self.edit_choice(key,value)
            saved = self.save_reopen()
            self.assertTrue(saved['twin_trailer_enabled'])
            self.assertEqual((saved['column_count'],saved['circuit_count']),('4纵列','6回路'))
            self.assertEqual(calculate(saved),calculate(model))
        self.edit_choice('twin_trailer_enabled','false')
        self.edit_choice('circuit_count','4回路')
        self.assertEqual(self.save_reopen()['circuit_count'],'4回路')

    def test_route_activation_save_reopen(self):
        self.connect_files()
        raw = load('三纵列_坡面')
        self.open_fixture(dict(raw,route_loads_enabled=False,route_wind_mode=None))
        self.edit_choice('route_loads_enabled','true')
        pending = self.save_reopen()
        self.assertTrue(pending['route_loads_enabled'])
        with self.assertRaisesRegex(ValueError,'侧风'):
            calculate(pending)
        self.assertTrue(self.page.evaluate("""async()=>{await run()
            openInputPage(fields.findIndex(g=>visibleFields(g).some(f=>f[0]==='route_wind_mode')))
            return !editor.result && !document.querySelector('#field-route_wind_mode').value}"""))
        self.edit_choice('route_wind_mode','输入侧向合力')
        self.assertEqual(calculate(self.save_reopen()),calculate(dict(raw,k1=3,route_loads_enabled=True,
                                                                      route_wind_mode='输入侧向合力')))

    def test_float_layout_file_entries(self):
        self.connect_files()
        self.api._window.create_file_dialog=lambda *args,**kw:str(self.b)
        for key,value in [('column_count',2.0),('circuit_count',3.0)]:
            bad = dict(load('例3-1'),case_name='bad',**{key:value})
            with self.assertRaises(ValueError):
                calculate(bad)
            self.b.write_text(json.dumps(bad),encoding='utf8')
            for entry in ('desktop','browser'):
                with self.subTest(key=key,entry=entry):
                    if entry=='desktop':
                        self.page.evaluate('openModel()')
                    else:
                        self.page.set_input_files('#file',self.b)
                        self.page.wait_for_function('!editor.projectBusy')
                    self.assertEqual(self.page.evaluate('editor.model.case_name'),'A')
                    self.assertIn('数须为',self.page.locator('#project-file-status').inner_text())

    def test_runtime_digit_repertoire(self):
        from app.project_file import decode_project
        for key,value in [('schema_version','\U00011f56'),('k1','\U00011f52'),('m1_t','\U00011f51\U00011f58\U00011f50')]:
            with self.subTest(key=key):
                model=dict(load('例3-1'),**{key:value})
                try:
                    calculate(decode_project(json.dumps(model).encode()))
                except ValueError:
                    expected=False
                else:
                    expected=True
                actual=self.page.evaluate("""async m=>{
                    try{displayProject(m,null)}catch(e){return false}
                    await run();return !!editor.resultModel
                }""",model)
                self.assertEqual(actual,expected)

    def test_large_browser_project_remains_editable(self):
        raw=dict(load('例3-1'),case_name='large')
        data=json.dumps(raw).encode()+b' '*110000
        self.page.set_input_files('#file',dict(name='large.json',mimeType='application/json',buffer=data))
        self.page.wait_for_function('!editor.projectBusy')
        self.assertEqual(self.page.evaluate('editor.model.case_name'),'large',
                         self.page.locator('#project-file-status').inner_text())

    def test_comparison_file_numeric_tokens(self):
        self.page.evaluate("async m=>{displayProject(m,null);await run()}",load('例3-1'))
        self.assertTrue(self.page.evaluate("!!editor.resultModel"))
        for legacy in (False,True):
            # Exercise the fallback for browsers without JSON.parse source context.
            if legacy:
                self.page.evaluate("""()=>{const parse=JSON.parse;
                  JSON.parse=(s,fn)=>fn?parse(s,function(k,v){return fn.call(this,k,v)}):parse(s)}""")
            for source in ('2','2.0','2e0'):
                res=self.page.evaluate("""async s=>{
                  const file=new File(['{"case_name":"old","column_count":'+s+'}'],'old.json');
                  try{return (await WorkbenchApi.readProject(file)).case_name}
                  catch(e){return e.message}
                }""",source)
                self.assertEqual(res,'old' if source=='2' else '悬架纵列数须为 2、3 或 4')
            self.page.evaluate('setComparisonStatus()')
            payload=b'{"column_count":2,"circuit_count":3.0}'
            self.page.set_input_files('#comparison-file',dict(name='bad.json',mimeType='application/json',buffer=payload))
            self.page.wait_for_function("document.querySelector('#comparison-status').textContent.includes('回路数须为')")
            self.assertEqual(self.page.evaluate('editor.changed'),False)

    def test_incomplete_numeric_controls_never_inherit(self):
        rated=dict(load('三纵列_三回路'),suspension_limit_kN=300,circuit_suspension_limits_kN={'A':'10'})
        stop=load('四纵列_分位置')
        for model,selector,key in [
                (rated,'[data-circuit-rating="A"]','circuit_suspension_limits_kN'),
                (stop,'[data-spring="A"][data-property="rest_offset_mm"]','circuit_springs'),
                (stop,'[data-stop-property-row="0"][data-stop-property-key="limit_kN"]','collapse_stop_properties'),
                (load('四托架_两段'),'[data-beam-zone="0"]','beam_reinforcements'),
                (load('三纵列_坡面'),'#field-route_adhesion','route_adhesion')]:
            with self.subTest(key=key):
                p=self.page
                p.evaluate("""([m,key])=>{displayProject(m,null)
                    openInputPage(fields.findIndex(g=>visibleFields(g).some(f=>f[0]===key)))
                }""",[model,key])
                el=p.locator(selector).first
                el.evaluate("n=>{if(n.closest('details'))n.closest('details').open=true}")
                el.click()
                el.press('Control+a')
                el.press_sequentially('1e')
                self.assertTrue(el.evaluate('n=>n.validity.badInput'))
                p.click('#calculate')
                p.wait_for_function("!document.querySelector('#calculate').disabled")
                self.assertFalse(p.evaluate('!!editor.resultModel'))
                self.assertIn(key,p.evaluate('collectInputIssues().map(i=>i.key)'))
                if key=='circuit_suspension_limits_kN':
                    p.evaluate('openInputPage(2);openInputPage(3)')
                    self.assertIn(key,p.evaluate('collectInputIssues().map(i=>i.key)'))
                    el.fill('10')
                    el.fill('')
                    p.evaluate('run()')
                    self.assertEqual(p.evaluate('editor.result.results.assessment.state'),'满足')

    def test_strict_nested_integer_tokens(self):
        wind=dict(load('三纵列_坡面'),route_wind_mode='按教材风级估算',route_wind_level=6.0,
                  route_wind_area_m2=50,route_wind_shape=load('例3-1')['shape'],route_wind_terrain='A')
        stop=load('四纵列_分位置')
        self.connect_files()
        self.api._window.create_file_dialog=lambda *args,**kw:str(self.b)
        for key in ('route_wind_level','axle','column'):
            current=wind if key=='route_wind_level' else json.loads(json.dumps(stop))
            if current is not wind:
                row=current['collapse_stop_properties'][0]
                row[key]=float(row[key])
            with self.assertRaises(ValueError):
                calculate(current)
            self.b.write_text(json.dumps(current),encoding='utf8')
            for entry in ('desktop','browser'):
                with self.subTest(key=key,entry=entry):
                    if entry=='desktop':
                        self.page.evaluate('openModel()')
                    else:
                        self.page.set_input_files('#file',self.b)
                        self.page.wait_for_function('!editor.projectBusy')
                    self.assertEqual(self.page.evaluate('editor.model.case_name'),'A')
        self.open_fixture(dict(wind,route_wind_level=6,case_name='valid'))
        self.page.evaluate('run()')
        self.assertIsNotNone(self.page.evaluate('editor.resultModel'))

    def test_nonfinite_numbers_cannot_turn_into_inheritance(self):
        self.connect_files()
        for raw in [dict(load('三纵列_三回路'),circuit_suspension_limits_kN={'A':'overflow'}),
                    dict(load('例3-1'),legacy=[{'value':'overflow'}])]:
            with self.subTest(name=raw['case_name']):
                data=json.dumps(raw).replace('"overflow"','1e400').encode()
                self.page.set_input_files('#file',dict(name='bad.json',mimeType='application/json',buffer=data))
                self.page.wait_for_function('!editor.projectBusy')
                self.assertEqual(self.page.evaluate('editor.model.case_name'),'A')
        self.assertTrue(self.page.evaluate("""()=>{
            try{ProjectSnapshots.forSave({...editor.model,extra:[-Infinity]},false);return false}
            catch(e){return true}
        }"""))

    def test_inactive_axle_placeholder_can_be_saved_after_switch(self):
        self.connect_files()
        raw=dict(load('三纵列_三回路'),n1='不用',case_name='switch')
        calculate(raw)
        self.open_fixture(raw)
        self.edit_choice('column_count','2纵列')
        self.edit_choice('explicit_layout','false')
        self.save_reopen()
        self.assertIn('n1',self.page.evaluate('collectInputIssues().map(i=>i.key)'))
        self.page.evaluate('openInputPage(3)')
        self.page.fill('#field-n1','1')
        saved=self.save_reopen()
        self.assertEqual(saved['n2'],int(saved['n'])-1)

    def test_twin_track_edit_roundtrip(self):
        self.connect_files()
        raw=load('横向拼车')
        conflict=dict(raw,twin_left_track_m='1.9')
        with self.assertRaisesRegex(ValueError,'不一致'):
            calculate(conflict)
        self.assertEqual(self.page.evaluate('m=>prepareProject(m).column_gaps_m',conflict),raw['column_gaps_m'])
        self.open_fixture(raw)
        for key,value in [('twin_left_track_m','1.9'),('twin_clear_gap_m','0.7'),('twin_right_track_m','1.85')]:
            self.page.evaluate('openInputPage(2)')
            self.page.fill('#field-'+key,value)
            raw[key]=value
            expected=dict(raw,k1=3)
            del expected['column_gaps_m']
            saved=self.save_reopen()
            self.assertEqual(calculate(saved),calculate(expected))
            sent=self.page.evaluate('async()=>{await run();return editor.resultModel}')
            self.assertIsNotNone(sent)
            self.assertEqual(calculate(sent),calculate(expected))
            self.page.click('#back-input')

    def test_legacy_composite_text_and_explicit_choices(self):
        g=load('三纵列_三回路')
        beam=load('四托架_两段')
        fw=str.maketrans('0123456789','０１２３４５６７８９')
        for key,model in [
                ('column_gaps_m',dict(g,column_gaps_m='１.８，１.８')),
                ('beam_extra_supports',dict(beam,beam_extra_supports=beam['beam_extra_supports'].translate(fw))),
                ('shape',dict(g,shape=' '+load('例3-1')['shape']+' '))]:
            with self.subTest(key=key):
                result=calculate(model)
                sent=self.page.evaluate('async m=>{displayProject(m,null);await run();return editor.resultModel}',model)
                self.assertIsNotNone(sent)
                self.assertEqual(calculate(sent),result)
                if key!='shape':
                    self.assertEqual(sent[key],model[key])

    def test_large_legacy_browser_file_preserves_number_tokens(self):
        self.page.evaluate("""()=>{const parse=JSON.parse;
            JSON.parse=(s,fn)=>fn?parse(s,function(k,v){return fn.call(this,k,v)}):parse(s)}""")
        note='"column_count": 2e0, "axle":1.0, ' + '大'*40000
        for token in ('2','2.0','2e0'):
            with self.subTest(token=token):
                raw=json.dumps(dict(load('例3-1'),column_count='TOKEN',note=note),
                               ensure_ascii=False).replace('"TOKEN"',token)
                result=self.page.evaluate("""async text=>{
                    try{return (await WorkbenchApi.readProject(new File([text],'old.json'))).note}
                    catch(e){return e.message}
                }""",raw)
                if token=='2':
                    self.assertTrue(result==note,result[:30])
                else:
                    self.assertIn('悬架纵列数须为',result[:30])

    def test_all_examples_disk_roundtrip(self):
        from tools.compare_baseline import expected_hashes
        self.connect_files()
        for name in expected_hashes():
            with self.subTest(name=name):
                raw=load(name)
                self.open_fixture(raw)
                saved=self.save_reopen()
                self.assertEqual(saved['k1'],3)
                expected=calculate(dict(raw,k1=3))
                self.assertEqual(calculate(saved),expected)
                sent=self.page.evaluate('async()=>{await run();return editor.resultModel}')
                self.assertIsNotNone(sent)
                self.assertEqual(calculate(sent),expected)
                self.page.click('#back-input')

    def test_invalid_rating_reopen_does_not_show_default(self):
        self.connect_files()
        self.open_fixture(dict(load('三纵列_三回路'),suspension_limit_kN=300,
                               circuit_suspension_limits_kN={'A':'10'}))
        p=self.page
        p.evaluate('openInputPage(3)')
        rating=p.locator('[data-circuit-rating="A"]')
        rating.click()
        rating.press('Control+a')
        rating.press_sequentially('1e')
        self.save_reopen()
        p.evaluate('openInputPage(3)')
        self.assertIn('未输入完整',rating.get_attribute('placeholder') or '')
        p.click('#calculate')
        self.assertFalse(p.evaluate('!!editor.resultModel'))
        rating.fill('10')
        p.evaluate('run()')
        self.assertEqual(p.evaluate('editor.result.results.assessment.state'),'不满足')

    def test_review_roundtrip_matches_solver(self):
        from backend.export import render
        from backend.review_archive import verify_review_archive
        self.connect_files()
        complete = dict(load('三纵列_三回路'), terrain='A', wind_level='8级',
                        cargo_L='20', cargo_H='6', cargo_W='4')
        for missing in ('shape','wind_level','terrain','cargo_L','cargo_H'):
            with self.subTest(missing=missing):
                model = {k:v for k,v in complete.items() if k!=missing}
                expected = calculate(model)
                if missing=='shape':
                    archive = self.a.parent/'original.zip'
                    archive.write_bytes(render(model,'review_zip'))
                    review = verify_review_archive(archive)
                    self.assertEqual(review['replay'],'match')
                    self.page.evaluate("""r=>{
                        window.pywebview.api.verify_review=async()=>r;openReviewVerify()
                    }""", review)
                    self.page.click('#review-verify-choose')
                    self.page.click('#review-verify-open')
                    self.page.wait_for_function('!editor.projectBusy')
                else:
                    self.page.evaluate('m=>displayProject(m,null)',model)
                actual, sent, saved = self.page.evaluate("""async ()=>{
                    await run();
                    return [editor.result?.results,editor.resultModel,ProjectSnapshots.forSave(editor.model,false)]
                }""")
                self.assertIsNotNone(actual)
                self.assertEqual(actual['ak_deg'],expected['results']['ak_deg'])
                self.assertEqual(actual['assessment']['state'],expected['results']['assessment']['state'])
                self.assertEqual(calculate(sent),expected)
                self.assertEqual(calculate(saved),expected)

    def test_claim_prevents_interleaved_checkpoint(self):
        self.connect_files()
        prior = ProjectRecovery(self.a.parent/'drafts')
        try:
            prior.checkpoint(dict(load('例3-1'),case_name='Draft'),0,'original')
        finally:
            prior.close()
        page = self.page
        page.evaluate("""()=>{
            const api=window.pywebview.api, claim=api.confirm_recovery;
            api.confirm_recovery=async(...args)=>{
                await new Promise(resolve=>window.resumeClaim=resolve);
                return claim(...args)
            };
            openProjectRecovery();
        }""")
        page.click('#recovery-restore')
        page.wait_for_function('!!window.resumeClaim')
        editable = page.evaluate("""()=>{
            const field=document.querySelector('#field-case_name');
            field.focus();return document.activeElement===field;
        }""")
        if editable:
            page.fill('#field-case_name','newer checkpoint')
            page.wait_for_function('recoveryTimer===undefined')
            page.evaluate('recoveryWork')
        page.evaluate('resumeClaim()')
        page.wait_for_function('!editor.projectBusy')
        path, = (self.a.parent/'drafts').glob('*.json')
        self.assertEqual(json.loads(path.read_bytes())['model']['case_name'],
                         page.evaluate('editor.model.case_name'))
        self.assertFalse(editable)
        page.fill('#field-case_name','after claim')
        page.wait_for_function('recoveryTimer===undefined')
        page.evaluate('recoveryWork')
        self.assertEqual(json.loads(path.read_bytes())['model']['case_name'],'after claim')

    def test_imported_decimal_contract(self):
        for key,text in [('n2','８'),('n2','8_0e-1'),('n2','٨'),('n2','0x8'),('n2','0o10'),
                         ('n','１_２'),('n1','４'),('k1','٣'),('k1','３_０e-1'),('k1','3__0')]:
            with self.subTest(key=key,text=text):
                model = dict(load('例3-1'), **{key:text})
                try:
                    expected = calculate(model)
                except ValueError:
                    self.assertTrue(self.page.evaluate("""m=>{
                        try{prepareProject(m);return false}catch(e){return true}
                    }""", model))
                else:
                    snapshot = self.page.evaluate("""async m=>{
                        displayProject(m,null);await run();return editor.resultModel
                    }""",model)
                    self.assertIsNotNone(snapshot)
                    self.assertEqual(calculate(snapshot),expected)

    def test_standard_offset_display_and_wire(self):
        for raw in ('   ', '\t', '０', '0x0', '25'):
            with self.subTest(raw=raw):
                m=dict(load('例3-1'),yg_mm=raw)
                self.page.evaluate('m=>{displayProject(m,null);openInputPage(3)}',m)
                if raw in ('0x0','25'):
                    reset=self.page.locator('[data-reset-standard-offset]')
                    self.assertTrue(reset.is_visible())
                    reset.click()
                self.assertEqual(self.page.input_value('#field-yg_mm'),'0')
                sent,saved=self.page.evaluate("""async()=>{
                    await run();
                    return [editor.resultModel, ProjectSnapshots.forSave(editor.model,false)];
                }""")
                self.assertIsNotNone(sent)
                self.assertEqual(float(sent['yg_mm']),0)
                self.assertEqual(calculate(saved),calculate(dict(m,yg_mm='0')))

    def test_layout_switch_matrix(self):
        for name,key in [('例3-1','route_loads_enabled'),('例3-1','collapse_enabled'),
                         ('三纵列_三回路','manual')]:
            for raw in (0,1,'0','1','false','true',None,''):
                with self.subTest(name=name,key=key,value=raw):
                    model=dict(load(name),**{key:raw})
                    sent=self.page.evaluate('m=>calculationInput(prepareProject(m))',model)
                    self.assertIs(type(sent[key]),bool)
                    self.assertEqual(calculate(model),calculate(sent))
        for name,key in [('例3-1','manual'),('三纵列_三回路','route_loads_enabled'),
                         ('三纵列_三回路','collapse_enabled')]:
            for raw in (0,1,'false',None):
                self.assertTrue(self.page.evaluate("""m=>{
                    try{prepareProject(m);return false}catch(e){return true}
                }""",dict(load(name),**{key:raw})))
        model=load('例3-1')
        del model['acc_on']
        with self.assertRaises(ValueError):
            calculate(model)
        flags=self.page.evaluate("""async m=>{
            displayProject(m,null);await run();openInputPage(5);
            return [!!editor.result,document.querySelector('#field-acc_on').value,
                    'acc_on' in ProjectSnapshots.forSave(editor.model,false)]
        }""",model)
        self.assertEqual(flags,[False,'',False])
        self.page.select_option('#field-acc_on','false')
        self.page.evaluate('run()')
        self.assertEqual(self.page.evaluate('editor.result.results.ak_deg'),
                         calculate(dict(model,acc_on=False))['results']['ak_deg'])

    def test_invalid_values(self):
        for key, value in [('k1', []), ('k1', '  '), ('k1', '0x2'), ('k1', False),
                           ('acc_on', 1), ('beam_enabled', 1), ('manual', 'false'),
                           ('explicit_layout', 0), ('acc_on', None)]:
            with self.subTest(key=key, value=value):
                model = {**load('例3-1'), key: value}
                with self.assertRaises(ValueError):
                    calculate(model)
                self.assertTrue(self.page.evaluate("""m=>{
                    try {normalizeModel(m); return false} catch(e) {return true}
                }""", model))

    def test_coefficient_source(self):
        for name in ('例3-1', '三纵列_三回路'):
            for k in ('missing', None, '', 2, '3.0'):
                with self.subTest(name=name, k=k):
                    model = dict(load(name), k1=k)
                    if k == 'missing':
                        del model['k1']
                    basis = calculate(model)['results']['calculation_basis']
                    actual = self.page.evaluate("""async m=>{
                        displayProject(m,null);
                        await run();
                        return editor.result?.results.calculation_basis;
                    }""", model)
                    self.assertIsNotNone(actual)
                    self.assertEqual(actual['parameters']['k1'], 3)
                    self.assertEqual(actual['original_k1'], basis['original_k1'])
                    self.assertEqual('k1' in actual['defaults'], 'k1' in basis['defaults'])

    def test_failed_frontend_validation_is_not_committed(self):
        with TemporaryDirectory() as folder:
            a, b = [Path(folder)/(s+'.json') for s in 'AB']
            a.write_text('{"case_name":"A"}', encoding='utf8')
            invalid = dict(case_name='B', acc_on=1)
            b.write_text(json.dumps(invalid), encoding='utf8')
            paths = iter((a,b))
            api = DesktopProjects(self.origin, 1, 2, Path(folder)/'drafts')
            api._window = SimpleNamespace(get_current_url=lambda:self.origin+'/',
                                          create_file_dialog=lambda *args,**kw:str(next(paths)))
            previous = ProjectRecovery(Path(folder)/'drafts')
            previous.checkpoint(invalid, 1, 'B')
            previous.close()
            methods = ['open_project','preview_project','confirm_project','save_project',
                       'preview_recovery','restore_recovery','clear_recovery','list_recovery']
            page = self.page
            try:
                for method in methods:
                    page.expose_function(method, getattr(api, method))
                page.evaluate('window.pywebview={api:{'+','.join(methods)+'}};true')
                page.evaluate('openModel()')
                page.evaluate('openModel()')
                self.assertEqual(page.evaluate('editor.model.case_name'), 'A')
                page.fill('#field-case_name','edited')
                page.keyboard.press('Control+s')
                page.wait_for_function('!editor.projectBusy')
                self.assertEqual(json.loads(a.read_bytes())['case_name'], 'edited')
                self.assertEqual(json.loads(b.read_bytes()), invalid)
                page.evaluate('openProjectRecovery()')
                page.click('#recovery-restore')
                page.wait_for_function('!editor.projectBusy')
                self.assertTrue(page.evaluate('recoveryDialog.open'))
                self.assertEqual(api._project.path, a)
                page.keyboard.press('Escape')
                self.assertTrue(page.evaluate('requestProjectClose()'))
                self.assertEqual(len(api.list_recovery()), 1)
            finally:
                api._release_recovery()
