"""Exercise actual install, activation and rollback only under a temporary host."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

from integration import module as manager
from integration.active import resolve


def variant(archive, path, changed, refresh=True):
    with ZipFile(archive) as src, ZipFile(path,'w',ZIP_DEFLATED) as dst:
        meta = json.loads(src.read('manifest.json'))
        for name in meta['files']:
            data = changed.get(name,src.read(name))
            dst.writestr(name,data)
            if refresh:
                meta['files'][name] = sha256(data).hexdigest()
        dst.writestr('manifest.json',json.dumps(meta).encode())
    return (path,manager.digest(path))


class Installation(unittest.TestCase):
    def test_switch(self):
        package = manager.build()
        with ZipFile(package[0]) as z:
            self.assertTrue(all(i.date_time==(1980,1,1,0,0,0) for i in z.infolist()))
        self.assertEqual(manager.build(),package)
        with TemporaryDirectory() as folder:
            host = Path(folder)
            protected = ['project.stab_model','settings.json','main.py']
            for name in protected:
                (host/name).write_text('unchanged')
            store = manager.store_for(host)
            pointer = store/'active.json'
            with self.assertRaises(ValueError):
                manager.switch(host,(package[0],None))
            self.assertFalse(pointer.exists())
            first = manager.switch(host,package)
            with self.assertRaises(ValueError):
                manager.switch(host)
            second_package = variant(package[0],host/'next.zip',{'CHANGELOG.md':b'second build'})
            second = manager.switch(host,second_package)
            self.assertNotEqual(first,second)
            before = pointer.read_bytes()
            with manager.exclusive(store), self.assertRaises(RuntimeError):
                manager.switch(host,package)
            with self.assertRaises(ValueError):
                manager.switch(host,(package[0],'0'*64))
            with self.assertRaises(ValueError):
                manager.switch(host,variant(package[0],host/'bad.zip',{'worker.py':b'bad'},False))
            broken = variant(package[0],host/'dependency.zip',{'requirements.txt':b'ezdxf>=999'})
            with self.assertRaises(subprocess.CalledProcessError):
                manager.switch(host,broken)
            self.assertEqual(before,pointer.read_bytes())
            self.assertEqual(resolve(host).name,second)
            self.assertEqual(manager.switch(host),first)
            self.assertEqual(resolve(host).name,first)
            self.assertEqual(manager.load(pointer),dict(active=first,previous=second))
            self.assertEqual(len(list((store/'versions').iterdir())),2)
            for name in protected:
                self.assertEqual((host/name).read_text(),'unchanged')
            self.assertFalse(list(store.glob('.stage-*')))


if __name__=='__main__':
    unittest.main()
