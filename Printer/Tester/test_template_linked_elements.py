"""Keep converted label lines linked to their source template."""
import sys
import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'Code')]
import label_elements
from test_position_bridge import PositionBase
from test_main_bridge import MainBridgeBase
from test_app_core import TestProcessReport
import app_core


class TestLinkedElements(unittest.TestCase):
    def test_update_linked_lines_without_losing_layout_or_independent_element(self):
        elements = [
            {'id': 'el_123456_0', 'type': 'qr', 'text': 'old', 'x_mm': -4, 'w_mm': 7},
            {'id': 'el_123456_1', 'type': 'text', 'text': '12/13/26', 'rotation': 270, 'x_mm': 5},
            {'id': 'el_333', 'type': 'text', 'text': 'independent'},
        ]
        result = label_elements.link_template_elements(elements, 'QR{{user-code}}\nR{270} {date}')
        self.assertEqual([x['text'] for x in result], ['{user-code}', '{date}', 'independent'])
        self.assertEqual(result[0]['w_mm'], 7)
        self.assertEqual((result[1]['rotation'], result[1]['x_mm']), (270, 5))
        self.assertEqual(label_elements.preview_elements(result, {'date': 'new date'})[1]['rendered_text'], 'new date')

    def test_multiline_qr_is_one_element_with_nested_variables(self):
        tpl = 'QR{\nQC PASS\n{serial}\n{date}\n}\nR{270} {time}'
        elements = label_elements.parse_template_lines(tpl)
        self.assertEqual(len(elements), 2)
        self.assertEqual(elements[0]['type'], 'qr')
        self.assertEqual(elements[0]['text'], 'QC PASS\n{serial}\n{date}')
        self.assertEqual(elements[1]['text'], '{time}')
        self.assertEqual(elements[1]['rotation'], 270)

    def test_legacy_lines_are_grouped_without_losing_following_line_position(self):
        tpl = 'QR{\nQC PASS\n{serial}\n}\nR{270} {time}'
        old = [{'id': f'line_{i+1}', 'text': text, 'x_mm': i} for i, text in enumerate(tpl.splitlines())]
        result = label_elements.link_template_elements(old, tpl)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]['type'], 'qr')
        self.assertEqual(result[0]['text'], 'QC PASS\n{serial}')
        self.assertEqual(result[1]['text'], '{time}')
        self.assertEqual(result[1]['x_mm'], 4)

    def test_javascript_split_matches_backend(self):
        js = (HERE.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('function splitTemplateUnits('):js.index('function splitTemplateToElements(')]
        tpl = 'QR{\nQC PASS\n{serial}\n}\nR{270} {date}'
        out = subprocess.check_output(['node', '-e', section + '\nconsole.log(JSON.stringify(splitTemplateUnits(' + json.dumps(tpl) + ')));'], text=True)
        self.assertEqual(json.loads(out), ['QR{\nQC PASS\n{serial}\n}', 'R{270} {date}'])

    def test_independent_elements_remain_unchanged(self):
        els = [{'id': 'manual', 'text': 'independent'}]
        self.assertEqual(label_elements.link_template_elements(els, 'new text')[0]['text'], 'independent')

    def test_added_and_removed_template_lines_are_reflected(self):
        elements = [{'id': 'line_1', 'text': 'old'}, {'id': 'line_2', 'text': 'old'}]
        short = label_elements.link_template_elements(elements, 'one')
        self.assertEqual([x['text'] for x in short], ['one'])
        more = label_elements.link_template_elements(elements, 'one\ntwo\nthree')
        self.assertEqual([x['text'] for x in more], ['one', 'two', 'three'])


class TestAutomaticPrint(TestProcessReport):
    def test_automatic_report_uses_template_not_stale_sample(self):
        fake = mock.Mock()
        elements = '[{"id":"line_1","type":"text","text":"12/13/26","x_mm":5}]'
        result, parsed = app_core.process_report(
            self.pass_file, self.history, 'PRN', '{date}', 'fail',
            pass_elements=elements, printer_module=fake)
        self.assertEqual(result, 'printed')
        kwargs = fake.print_label.call_args.kwargs
        self.assertEqual(kwargs['elements'][0]['text'], '{date}')
        self.assertEqual(kwargs['context']['date'], parsed['date'])
        self.assertEqual(kwargs['elements'][0]['x_mm'], 5)


class TestLinkedPreview(PositionBase):
    def test_unsaved_template_overrides_old_converted_content(self):
        self.history.set_kv('pass_elements', '[{"id":"line_1","type":"text","text":"old","x_mm":3}]')
        data = self.bridge.preview('pass', template='new {user}')
        self.assertEqual(data['elements'][0]['rendered_text'], 'new admin')
        self.assertEqual(data['elements'][0]['x_mm'], 3)

    def test_multiline_qr_preview_has_one_qr_and_separate_text(self):
        template = 'QR{\nQC PASS\n{serial}\n}\nR{270} {date}'
        data = self.bridge.preview('pass', template=template)
        self.assertEqual([el['type'] for el in data['elements']], ['qr', 'text'])
        self.assertEqual(data['elements'][0]['rendered_text'], 'QC PASS\n123456')
        import importlib.util
        if importlib.util.find_spec('segno') is None:
            self.skipTest('segno نصب نیست')
        self.assertTrue(data['elements'][0]['code_svg'].startswith('data:image/svg+xml'))

    def test_directives_preserve_variables_for_print(self):
        data = self.bridge.preview('pass', template='QR{{user-code}}\nR{270} {date}')
        self.assertEqual(data['elements'][0]['text'], '{user-code}')
        self.assertEqual(data['elements'][1]['text'], '{date}')


class TestLinkedPrint(MainBridgeBase):
    def test_test_print_uses_current_template_with_saved_layout(self):
        self.history.set_kv('pass_elements', '[{"id":"line_1","type":"text","text":"old","x_mm":3}]')
        result = self.bridge.print_test('pass', template='new {user}')
        self.assertTrue(result['ok'], result.get('message'))
        self.assertEqual(self.printed[0][1]['elements'][0]['text'], 'new {user}')
        self.assertEqual(self.printed[0][1]['elements'][0]['x_mm'], 3)


if __name__ == '__main__':
    unittest.main()
