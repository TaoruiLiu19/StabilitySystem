"""Exercise the desktop bridge with files owned only by this test."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from app.desktop_projects import DesktopProjects
from app.project_recovery import ProjectRecovery


class ProjectTransactions(unittest.TestCase):
    def draft(self, coefficient):
        previous = ProjectRecovery(self.root/'drafts')
        try:
            previous.checkpoint({'case_name':'B','k1':coefficient}, 1, 'B')
        finally:
            previous.close()
        return self.api.list_recovery()[0]['id']

    def test_invalid_restore_survives_close(self):
        key = self.draft(False)
        path = self.root/'drafts'/(key+'.json')
        before = path.read_bytes()
        result = self.api.restore_recovery(key)
        self.api.clear_recovery()
        self.assertTrue(path.exists())
        self.assertEqual(path.read_bytes(), before)
        self.assertIn('error', result)
        self.assertEqual(self.api._project.path, self.a)

    def test_changed_draft_is_not_claimed(self):
        key = self.draft(2)
        preview = self.api.preview_recovery(key)
        path = self.root/'drafts'/(key+'.json')
        path.write_bytes(path.read_bytes()+b' ')
        self.assertIn('error', self.api.restore_recovery(key, preview['digest']))
        self.assertTrue(path.exists())
        self.assertEqual(self.api._project.path, self.a)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.api = DesktopProjects('http://127.0.0.1:8010', 1, 2, self.root/'drafts')
        self.addCleanup(self.api._release_recovery)
        self.api._window = SimpleNamespace(
            get_current_url=lambda: 'http://127.0.0.1:8010/',
            create_file_dialog=lambda *args, **kwargs: str(self.selected))
        self.a = self.selected = self.root/'A.stab_model'
        self.a.write_text('{"case_name":"A"}', encoding='utf8')
        self.api.open_project()
        self.b = self.selected = self.root/'B.stab_model'
        self.b.write_text('{"case_name":"B","k1":false}', encoding='utf8')

    def test_confirmed_save_as_uses_content_not_clock(self):
        import os
        import time
        future = time.time()+3600
        os.utime(self.b,(future,future))
        self.api._window.create_confirmation_dialog=lambda *args:True
        saved = self.api.save_project({'case_name':'mine'},True,None)
        self.assertEqual(saved['name'],self.b.name)
        self.assertEqual(json.loads(self.b.read_bytes())['case_name'],'mine')

    def test_changed_during_overwrite_prompt(self):
        from app.project_file import ProjectFileConflict
        def confirm(*args):
            self.b.write_bytes(b'changed during confirmation')
            return True
        self.api._window.create_confirmation_dialog=confirm
        with self.assertRaises(ProjectFileConflict):
            self.api.save_project({'case_name':'mine'},True,None)
        self.assertEqual(self.b.read_bytes(),b'changed during confirmation')
        self.assertEqual(self.api._project.path,self.a)

    def test_delayed_draft_operations_cannot_mutate_handoff(self):
        from threading import Event, Thread, current_thread
        from unittest.mock import patch
        for fail in (False, True):
            for op in ('write', 'clear'):
                with self.subTest(fail=fail, op=op), TemporaryDirectory() as folder:
                    root = Path(folder)
                    origin = 'http://127.0.0.1:8010'
                    api = DesktopProjects(origin,1,2,root)
                    paused, resume = Event(), Event()
                    def get_url():
                        if current_thread() is old:
                            paused.set()
                            if not resume.wait(10):
                                raise TimeoutError
                        return origin+'/'
                    results = []
                    def delayed():
                        results.append(api.write_recovery({'case_name':'older'},0,'')
                                       if op=='write' else api.clear_recovery())
                    old = Thread(target=delayed)
                    api._window = SimpleNamespace(get_current_url=get_url)
                    api.project_ui_ready()
                    previous = api._recovery
                    try:
                        api.write_recovery({'case_name':'safe'},0,'')
                        old.start()
                        self.assertTrue(paused.wait(5))
                        pending = dict(model={'case_name':'newest'},page=0,source_name='')
                        if fail:
                            with patch.object(previous,'checkpoint',side_effect=PermissionError), self.assertRaises(PermissionError):
                                api.project_ui_ready(pending)
                        else:
                            api.project_ui_ready(pending)
                        resume.set()
                        old.join(5)
                        self.assertEqual(len(results),1)
                        self.assertEqual([json.loads(p.read_bytes())['model']['case_name']
                                          for p in root.glob('*.json')],['safe' if fail else 'newest'])
                        self.assertEqual(len(api.list_recovery()),1)
                    finally:
                        resume.set()
                        old.join(5)
                        previous.close()
                        api._release_recovery()

    def test_verified_model_preserves_inactive_integer_tokens(self):
        from unittest.mock import patch
        raw = dict(column_count=3,route_loads_enabled=False,route_wind_level=6.0,
                   collapse_enabled=False,collapse_stop_properties=[dict(axle=1.0,column=2)])
        with patch('backend.review_archive.verify_review_archive',return_value={'model':raw}):
            result = self.api.verify_review()['model']
        self.assertEqual(result['route_wind_level'],'6.0')
        self.assertEqual(result['collapse_stop_properties'][0],dict(axle='1.0',column=2))
        self.assertIsInstance(raw['route_wind_level'],float)
        self.assertIsInstance(raw['collapse_stop_properties'][0]['axle'],float)

    def test_ready_arriving_out_of_order(self):
        from threading import Event, Thread, current_thread
        api = self.api
        origin = api._window.get_current_url
        paused, resume = Event(), Event()
        def url():
            if current_thread() is old:
                paused.set()
                if not resume.wait(10):
                    raise TimeoutError
            return origin()
        api.project_ui_ready(None,'1:A')
        api._window.get_current_url = url
        draft = dict(model={'case_name':'first'},page=0,source_name='')
        responses = []
        old = Thread(target=lambda:responses.append(api.project_ui_ready(draft,'2:B')))
        old.start()
        try:
            self.assertTrue(paused.wait(5))
            api.project_ui_ready(draft,'3:C')
            key = api.list_recovery()[0]['id']
            api.restore_recovery(key,page_id='3:C')
            self.selected = self.a
            api.open_project()
            api.write_recovery({'case_name':'latest'},0,'','3:C')
        finally:
            resume.set()
            old.join(5)
        path, = (self.root/'drafts').glob('*.json')
        self.assertEqual(json.loads(path.read_bytes())['model']['case_name'],'latest')
        self.assertEqual(api._project.path,self.a)
        self.assertIn('error',responses[0])
        self.assertIsNone(api.write_recovery({'case_name':'next'},0,'','3:C'))
        self.assertEqual(json.loads(path.read_bytes())['model']['case_name'],'next')
        self.assertIn('error',api.project_ui_ready(draft,'2:B'))

    def test_previous_page_arriving_after_handoff(self):
        self.api.project_ui_ready(None,'old')
        self.api.project_ui_ready(None,'new')
        self.api.write_recovery({'case_name':'new'},0,'','new')
        self.assertIn('error',self.api.write_recovery({'case_name':'old'},0,'','old'))
        self.assertIn('error',self.api.clear_recovery('old'))
        self.assertEqual(json.loads(next((self.root/'drafts').glob('*.json')).read_bytes())['model']['case_name'],'new')

    def test_ready_legacy_client_explicitly_selects_destination(self):
        self.api.project_ui_ready()
        self.selected = self.a
        opened = self.api.open_project()
        before = self.a.read_bytes()
        copy = self.root/'chosen.stab_model'
        choices = iter([None,str(copy)])
        self.api._window.create_file_dialog = lambda *a,**kw:next(choices)
        edit = dict(opened['model'], case_name='legacy edit')
        self.assertIsNone(self.api.save_project(edit,False))
        self.assertEqual(self.api._project.path,self.a)
        self.assertEqual(self.api.save_project(edit,False)['name'],copy.name)
        self.assertEqual(json.loads(copy.read_bytes())['case_name'],'legacy edit')
        with self.assertRaises(ValueError):
            self.api.save_project(edit,False,opened['binding'])
        with self.assertRaises(ValueError):
            self.api.save_project(edit,False,None)
        self.assertEqual(self.a.read_bytes(),before)

    def test_rejected_open_preserves_destination(self):
        before = self.b.read_bytes()
        with self.assertRaises(ValueError):
            self.api.open_project()
        self.api.save_project({'case_name':'edited A'}, False)
        self.assertEqual(json.loads(self.a.read_bytes())['case_name'], 'edited A')
        self.assertEqual(self.b.read_bytes(), before)

    def test_unconfirmed_open_and_stale_confirmation(self):
        self.b.write_text('{"case_name":"B"}', encoding='utf8')
        first = self.api.preview_project()
        second = self.api.preview_project()
        with self.assertRaises(ValueError):
            self.api.confirm_project(first['token'])
        self.api.save_project({'case_name':'edited A'}, False)
        self.assertEqual(json.loads(self.a.read_bytes())['case_name'], 'edited A')
        with self.assertRaises(ValueError):
            self.api.confirm_project(second['token'])
        valid = self.api.preview_project()
        self.api.confirm_project(valid['token'])
        self.api.save_project({'case_name':'edited B'}, False)
        self.assertEqual(json.loads(self.b.read_bytes())['case_name'], 'edited B')
