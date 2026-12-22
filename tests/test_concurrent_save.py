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


class ConcurrentSave(unittest.TestCase):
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
