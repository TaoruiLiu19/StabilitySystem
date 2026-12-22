import io
import unittest

import ezdxf

from tools.compare_delivery import compare_member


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
