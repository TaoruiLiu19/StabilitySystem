import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tools import compare_delivery, save_delivery


class DeliveryInventory(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.old, self.new = self.root/'old', self.root/'new'
        for folder in (self.old, self.new):
            dest = folder/'one'
            dest.mkdir(parents=True)
            with ZipFile(dest/'review.zip','w') as package:
                package.writestr('文件清单.json', json.dumps(dict(exported_at_utc='now',engine_sha256='x',files={})))

    @patch.object(compare_delivery, 'verify_review_archive', return_value={'replay':'match','same_engine':True})
    def test_matching_subsets_are_not_complete(self, verify):
        with self.assertRaisesRegex(ValueError, '清单'):
            compare_delivery.main(self.old, self.new)
        verify.assert_not_called()

    @patch.object(compare_delivery, 'verify_review_archive', return_value={'replay':'match','same_engine':True})
    def test_self_comparison_is_not_cross_version(self, verify):
        with self.assertRaisesRegex(ValueError, '目录'):
            compare_delivery.main(self.new, self.new)
        verify.assert_not_called()

    def test_reuse_and_missing_examples(self):
        with self.assertRaisesRegex(ValueError,'目录'):
            save_delivery.main(self.root, self.new)
        with self.assertRaisesRegex(ValueError,'清单'):
            save_delivery.main(self.root, self.root/'empty')

    def test_wrong_baseline_engine_is_rejected(self):
        with ZipFile(self.old/'one'/'review.zip') as package:
            with self.assertRaisesRegex(ValueError, '基线'):
                compare_delivery.manifest(package, baseline=True)
