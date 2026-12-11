from base64 import b64encode
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app.desktop_projects import DesktopProjects
from app.project_file import ProjectFile, ProjectFileConflict
from app.project_recovery import DraftInUse, ProjectRecovery


class ProjectFileTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_legacy_file_and_first_project_save(self):
        original = self.root/'旧模型.json'
        original.write_text('{"case_name":"旧项目"}',encoding='utf-8-sig')
        project = ProjectFile()
        self.assertEqual(project.open(original),{'case_name':'旧项目'})
        saved = project.save({'case_name':'新名称','route_sections':[{'name':'桥头坡段'}]},self.root/'运输方案')
        self.assertEqual(saved.name,'运输方案.stab_model')
        self.assertEqual(project.path,saved)
        project.save({'case_name':'继续保存'})
        self.assertEqual(json.loads(saved.read_text(encoding='utf-8')),{'case_name':'继续保存'})
        self.assertIn('旧项目',original.read_text(encoding='utf-8-sig'))

    def test_failed_save_and_external_edit_preserve_existing_file(self):
        project = ProjectFile()
        saved = project.save({'case_name':'原内容'},self.root/'方案.stab_model')
        prior = saved.read_bytes()
        with patch('app.project_file.os.replace',side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                project.save({'case_name':'写入失败'})
        self.assertEqual(saved.read_bytes(),prior)
        self.assertEqual(list(self.root.glob('.wenxing-*.tmp')),[])
        saved.write_text('{"case_name":"外部更新"}',encoding='utf-8')
        with self.assertRaises(ProjectFileConflict):
            project.save({'case_name':'不能覆盖外部更新'})
        self.assertIn('外部更新',saved.read_text(encoding='utf-8'))
        project.save({'case_name':'另存的一份'},self.root/'另存后.stab_model')
        self.assertIn('外部更新',saved.read_text(encoding='utf-8'))

    def test_invalid_open_keeps_previous_destination(self):
        project = ProjectFile()
        saved = project.save({'case_name':'现有项目'},self.root/'项目.stab_model')
        bad = self.root/'未来版本.stab_model'
        bad.write_text('{"schema_version":100}',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'更新版本'):
            project.open(bad)
        self.assertEqual(project.path,saved)
        bad.write_text('{"m1_t":NaN}',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'JSON 模型'):
            project.open(bad)
        self.assertEqual(project.path,saved)
        bad = self.root/'计算结果.json'
        bad.write_text('{"results":{"level":"一级"},"warnings":[],"steps":[]}',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'包含输入参数'):
            project.open(bad)
        project.save({'case_name':'继续编辑现有项目'})
        self.assertIn('继续编辑现有项目',saved.read_text(encoding='utf-8'))
        self.assertIn('"results"',bad.read_text(encoding='utf-8'))

    def test_bridge_requires_local_page_and_a_selected_save_location(self):
        class FakeWindow:
            url = 'http://127.0.0.1:8010/'
            selection = None
            confirm = False
            def get_current_url(self): return self.url
            def create_file_dialog(self,*_,**__): return self.selection
            def create_confirmation_dialog(self,*_): return self.confirm

        api = DesktopProjects('http://127.0.0.1:8010','open','save')
        window = FakeWindow()
        api._window = window
        self.assertIsNone(api.save_project({'case_name':'待保存'},False))
        existing = self.root/'项目.stab_model'
        existing.write_text('{"case_name":"原有内容"}',encoding='utf-8')
        window.selection = (str(self.root/'项目'),)
        self.assertIsNone(api.save_project({'case_name':'待保存'},False))
        self.assertIn('原有内容',existing.read_text(encoding='utf-8'))
        window.confirm = True
        self.assertEqual(api.save_project({'case_name':'保存成功'},False)['name'],existing.name)
        window.url = 'https://example.com/'
        with self.assertRaises(PermissionError):
            api.save_project({'case_name':'外部页面'},False)
        self.assertIn('保存成功',existing.read_text(encoding='utf-8'))

    def test_export_saves_exact_bytes_and_preserves_the_original_on_cancel_or_failure(self):
        class SaveWindow:
            selection = None
            confirm = False
            def get_current_url(self):
                return 'http://127.0.0.1:8010/'
            def create_file_dialog(self, kind, **settings):
                self.settings = settings
                return self.selection
            def create_confirmation_dialog(self, *_):
                return self.confirm

        api = DesktopProjects('http://127.0.0.1:8010', 'open', 'save', self.root/'drafts')
        window = SaveWindow()
        api._window = window
        original = self.root/'图纸.dxf'
        original.write_bytes(b'previous version')
        drawing = b'0\nSECTION\n0\nEOF\n'
        encoded = b64encode(drawing).decode('ascii')
        self.assertIsNone(api.save_export('图纸.dxf', encoded))
        window.selection = (str(self.root/'图纸'),)
        self.assertIsNone(api.save_export('图纸.dxf', encoded))
        self.assertEqual(original.read_bytes(), b'previous version')
        self.assertIn('无法读取', api.save_export('图纸.dxf', '%%%%')['error'])
        window.confirm = True
        with patch('app.desktop_projects.replace', side_effect=PermissionError):
            self.assertIn('无法保存', api.save_export('图纸.dxf', encoded)['error'])
        self.assertEqual(original.read_bytes(), b'previous version')
        self.assertEqual(list(self.root.glob('.wenxing-*.tmp')), [])
        self.assertEqual(api.save_export('图纸.dxf', encoded), {'name':'图纸.dxf'})
        self.assertEqual(original.read_bytes(), drawing)
        self.assertEqual(window.settings['file_types'], ('CAD 图纸 (*.dxf)',))

    def test_recovery_retains_last_checkpoint_and_isolates_live_windows(self):
        first, second, third = (ProjectRecovery(self.root/'recovery') for _ in range(3))
        for instance in (first,second,third):
            self.addCleanup(instance.close)
        model = {'case_name':'未完成工程','n':'','route_sections':[{'name':'桥头','cross_pct':''}]}
        first.checkpoint(model,7,'原工程.stab_model')
        with patch('app.project_recovery.os.replace',side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                first.checkpoint({**model,'case_name':'写入未完成'},7,'原工程.stab_model')
        key = next(first.directory.glob('*.json')).stem
        self.assertEqual(second.list(),[])
        with self.assertRaises(DraftInUse):
            second.restore(key)

        second.checkpoint({'case_name':'第二个窗口'},2,'')
        second.close()
        first.close()
        entries = third.list()
        self.assertEqual({entry['title'] for entry in entries},{'未完成工程','第二个窗口'})
        record = third.restore(key)
        self.assertEqual(record['model'],model)
        self.assertEqual(record['page'],7)
        self.assertEqual(record['source_name'],'原工程.stab_model')
        remaining, = third.list()
        self.assertEqual(remaining['title'],'第二个窗口')
        third.close()
        observer = ProjectRecovery(self.root/'recovery')
        self.assertIn('未完成工程',{entry['title'] for entry in observer.list()})
        observer.discard(remaining['id'])
        remaining, = observer.list()
        self.assertEqual(remaining['title'],'未完成工程')

    def test_recovery_opens_unsaved_copy_and_requires_confirmed_deletion(self):
        class FakeWindow:
            selection = None
            confirm = False
            def get_current_url(self): return 'http://127.0.0.1:8010/'
            def create_file_dialog(self,*_,**__): return self.selection
            def create_confirmation_dialog(self,*_): return self.confirm

        directory = self.root/'recovery'
        previous = ProjectRecovery(directory)
        previous.checkpoint({'case_name':'恢复后的模型','m1_t':'79.5'},1,'原工程.stab_model')
        previous.close()
        api = DesktopProjects('http://127.0.0.1:8010','open','save',directory)
        self.addCleanup(api._release_recovery)
        window = FakeWindow()
        api._window = window
        original = self.root/'原工程.stab_model'
        original.write_text('{"case_name":"原工程"}',encoding='utf-8')
        window.selection = (str(original),)
        api.open_project()
        key = api.list_recovery()[0]['id']
        self.assertEqual(api.discard_recovery(key),{'cancelled':True})
        self.assertEqual(len(api.list_recovery()),1)
        record = api.restore_recovery(key)
        self.assertEqual(record['model']['m1_t'],'79.5')
        self.assertIsNone(api._project.path)
        copy = self.root/'副本.stab_model'
        window.selection = (str(copy),)
        self.assertEqual(api.save_project(record['model'],False)['name'],copy.name)
        api.clear_recovery()
        self.assertEqual(json.loads(original.read_bytes()),{'case_name':'原工程'})
        self.assertEqual(list(directory.glob('*.json')),[])
