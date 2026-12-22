import io
import unittest

import ezdxf

from tools.compare_delivery import compare_member


class ReportTimestamp(unittest.TestCase):
    def test_only_standalone_cover_timestamp_may_change(self):
        import re
        from zipfile import ZipFile
        from backend.export import render
        from tests.test_stability_extensions import load
        report = render(dict(load('例3-1'),case_revision='R8'), 'report')
        changed = io.BytesIO()
        with ZipFile(io.BytesIO(report)) as original, ZipFile(changed,'w') as copy:
            for name in original.namelist():
                part = original.read(name)
                if name=='word/document.xml':
                    modified = re.sub('生成时间 '.encode()+rb'\d{4}-','生成时间 1999-'.encode(),part)
                    self.assertNotEqual(modified,part)
                    part = modified
                copy.writestr(name,part)
        compare_member('report.docx',report,changed.getvalue())

    def test_cover_title_that_looks_like_timestamp(self):
        from zipfile import ZipFile
        from backend.export import render
        from tests.test_stability_extensions import load
        title = '生成时间 2025-01-02 12:34:56'
        report = render(dict(load('例3-1'), case_name=title), 'report')
        changed = io.BytesIO()
        with ZipFile(io.BytesIO(report)) as original, ZipFile(changed,'w') as copy:
            for name in original.namelist():
                part = original.read(name)
                if name=='word/document.xml':
                    self.assertIn(title.encode(),part)
                    part = part.replace(title.encode(),title.replace('2025','2023').encode(),1)
                copy.writestr(name,part)
        with self.assertRaisesRegex(ValueError,'document.xml'):
            compare_member('report.docx',report,changed.getvalue())



class DeliveryText(unittest.TestCase):
    def test_ezdxf_dictionary_time_is_metadata(self):
        import re
        output = io.StringIO()
        ezdxf.new('R2010').write(output)
        before = output.getvalue().encode()
        after = re.sub(rb' @ \d{4}-', b' @ 1980-', before)
        self.assertNotEqual(before, after)
        compare_member('demo.dxf', before, after)

    def test_dxf_timestamp_in_visible_text(self):
        doc = ezdxf.new('R2010')
        text = '1.2.3 @ 2025-01-01T00:00:00Z'
        doc.modelspace().add_text(text)
        output = io.StringIO()
        doc.write(output)
        before = output.getvalue().encode()
        after = before.replace(text.encode(), text.replace('2025','2026').encode())
        self.assertNotEqual(before, after)
        with self.assertRaisesRegex(ValueError,'changed tags'):
            compare_member('demo.dxf', before, after)
