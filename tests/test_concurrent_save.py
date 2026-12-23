"""Run two independent editors on the same disposable file."""
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import unittest
from unittest.mock import patch

from app.project_file import ProjectFile, ProjectFileConflict


def _save(path, label, opened, replacing, attempted, finished, results):
    project = ProjectFile()
    project.open(path)
    opened.wait(15)
    replace = os.replace

    def delayed_replace(src, dest):
        if label == 'first':
            replacing.set()
            # Without mutual exclusion both checks pass and the second writer
            # finishes before the first. A protected writer waits here briefly.
            if not attempted.wait(10):
                raise TimeoutError('second process not started')
            finished.wait(1)
        return replace(src, dest)

    if label == 'second':
        if not replacing.wait(10):
            raise TimeoutError('first writer did not reach replace')
        attempted.set()
    try:
        with patch('app.project_file.os.replace', delayed_replace):
            project.save({'case_name':label})
    except ProjectFileConflict:
        results.put((label,'conflict'))
    else:
        results.put((label,'saved'))
    finally:
        if label == 'second':
            finished.set()


def _save_as(path, label, barrier, results):
    from types import SimpleNamespace
    from app.desktop_projects import DesktopProjects
    origin = 'http://127.0.0.1:8001'
    api = DesktopProjects(origin, 1, 2, path.parent/label)

    def choose(*args, **kwargs):
        if path.exists():
            raise AssertionError('new destination already exists')
        barrier.wait(15)
        return (str(path),)

    api._window = SimpleNamespace(get_current_url=lambda:origin+'/', create_file_dialog=choose)
    api.project_ui_ready()
    try:
        api.save_project({'case_name':label}, True, None)
    except ProjectFileConflict:
        results.put((label,'conflict'))
    else:
        results.put((label,'saved'))


def _staggered_save(path, label, staged, chosen, published, results):
    from types import SimpleNamespace
    from app.desktop_projects import DesktopProjects
    from time import sleep
    origin = 'http://127.0.0.1:8001'
    api = DesktopProjects(origin, 1, 2, path.parent/label)
    replace = os.replace

    def wait(event):
        if not event.wait(15):
            raise TimeoutError('save handshake timed out')

    def choose(*args, **kwargs):
        if path.exists():
            raise AssertionError('target must be absent during both choices')
        if label == 'B':
            chosen.set()
            wait(published)
        return (str(path),)

    def delayed_replace(src, dst):
        if label == 'A':
            staged.set()
            wait(chosen)
        return replace(src, dst)

    api._window = SimpleNamespace(get_current_url=lambda:origin+'/', create_file_dialog=choose,
                                  create_confirmation_dialog=lambda *args:False)
    api.project_ui_ready()
    if label == 'B':
        wait(staged)
        sleep(.15)  # temp file timestamp must predate the second dialog
    try:
        with patch('app.project_file.os.replace',delayed_replace):
            saved = api.save_project({'case_name':label},True,None)
        results.put((label,'saved' if saved else 'declined'))
    except ProjectFileConflict:
        results.put((label,'conflict'))
    finally:
        if label == 'A':
            published.set()


class ConcurrentSave(unittest.TestCase):
    def test_staged_before_second_dialog_published_during_selection(self):
        ctx = get_context('spawn')
        sync = (ctx.Event(),ctx.Event(),ctx.Event(),ctx.Queue())
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'staggered.stab_model'
            children = [ctx.Process(target=_staggered_save,args=(path,label,*sync)) for label in 'AB']
            for child in children:
                child.start()
            for child in children:
                child.join(35)
                self.assertEqual(child.exitcode,0)
            outcomes = dict(sync[-1].get(timeout=3) for _ in children)
            self.assertEqual(outcomes['A'],'saved')
            self.assertIn(outcomes['B'],('conflict','declined'))
            self.assertEqual(json.loads(path.read_bytes())['case_name'],'A')

    def test_save_as_does_not_read_during_another_replace(self):
        from threading import Event, Thread
        from types import SimpleNamespace
        from app.desktop_projects import DesktopProjects
        from app.project_file import _save_lock

        with TemporaryDirectory() as tmp:
            path = Path(tmp).resolve()/'new.stab_model'
            origin = 'http://127.0.0.1:8001'
            api = DesktopProjects(origin, 1, 2, path.parent/'drafts')
            replacing, finished = Event(), Event()

            def writer():
                with _save_lock(path):
                    path.write_bytes(b'{"case_name":"other"}')
                    replacing.set()
                    finished.wait(.5)
                    finished.set()

            def choose(*args, **kwargs):
                other.start()
                self.assertTrue(replacing.wait(5))
                return (str(path),)

            other = Thread(target=writer)
            api._window = SimpleNamespace(get_current_url=lambda:origin+'/', create_file_dialog=choose)
            original = Path.open

            def open_file(target, mode='r', *args, **kwargs):
                if target == path and mode == 'rb' and not finished.is_set():
                    raise PermissionError('replace in progress')
                return original(target, mode, *args, **kwargs)

            try:
                with patch.object(Path,'open',open_file), self.assertRaises(ProjectFileConflict):
                    api.save_project({'case_name':'mine'},True,None)
            finally:
                finished.set()
                other.join(5)
            self.assertEqual(json.loads(path.read_bytes())['case_name'],'other')

    def test_two_new_documents_same_destination(self):
        ctx = get_context('spawn')
        barrier, results = ctx.Barrier(2), ctx.Queue()
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'new.stab_model'
            children = [ctx.Process(target=_save_as, args=(path,label,barrier,results))
                        for label in ('A','B')]
            for child in children:
                child.start()
            for child in children:
                child.join(30)
                self.assertEqual(child.exitcode, 0)
            outcomes = dict(results.get(timeout=3) for _ in children)
            self.assertCountEqual(outcomes.values(), ['saved','conflict'])
            self.assertEqual(outcomes[json.loads(path.read_bytes())['case_name']], 'saved')

    def test_same_revision_only_one_writer(self):
        ctx = get_context('spawn')
        sync = (ctx.Barrier(2), ctx.Event(), ctx.Event(), ctx.Event(), ctx.Queue())
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'same.stab_model'
            path.write_text('{"case_name":"initial"}',encoding='utf8')
            processes = [ctx.Process(target=_save,args=(path,name,*sync)) for name in ('first','second')]
            for child in processes:
                child.start()
            for child in processes:
                child.join(30)
                self.assertEqual(child.exitcode,0)
            self.assertEqual(dict(sync[-1].get(timeout=3) for _ in processes),
                             {'first':'saved','second':'conflict'})
            self.assertEqual(json.loads(path.read_bytes())['case_name'],'first')
