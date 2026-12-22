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


class ConcurrentSave(unittest.TestCase):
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
