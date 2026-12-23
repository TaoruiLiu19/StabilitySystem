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
