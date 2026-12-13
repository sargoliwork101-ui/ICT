"""Regression tests for contextual guide navigation and per-element position display."""
import json
import re
import subprocess
import unittest
from pathlib import Path
from test_position_bridge import PositionBase

UI = Path(__file__).resolve().parent.parent / 'ui'


class TestPositionReference(PositionBase):
    def test_selected_element_reference_persists_independently_for_each_box(self):
        self.history.set_kv('pass_template', 'one\ntwo')
        self.history.set_kv('fail_template', 'one\ntwo')
        els = [{'id':'line_1','type':'text','text':'one','x_mm':2,'y_mm':1},
               {'id':'line_2','type':'text','text':'two','x_mm':-3,'y_mm':4}]
        self.assertTrue(self.bridge.save_elements('pass', els, 'line_2')['ok'])
        self.assertTrue(self.bridge.save_elements('fail', els, 'line_1')['ok'])
        self.history.set_kv('offset_pass_x_mm', '1')
        self.history.set_kv('offset_pass_y_mm', '-1')
        state = self.main.state()['position_references']
        self.assertEqual(state['pass'], {'id':'line_2','x':-3,'y':4})
        self.assertEqual(state['fail'], {'id':'line_1','x':2,'y':1})
        self.assertEqual(self.main.state()['offsets']['pass'], [1.0,-1.0])

    def test_bad_or_cleared_reference_falls_back_safely(self):
        els = [{'id':'line_1','text':'one','x_mm':5}]
        self.bridge.save_elements('pass', els, 'unknown')
        self.assertEqual(self.main.state()['position_references']['pass']['id'], 'line_1')
        self.bridge.save_elements('pass', [], '')
        self.assertIsNone(self.main.state()['position_references']['pass'])

    def test_reference_change_does_not_change_printed_layout(self):
        els = [{'id':'line_1','text':'one','x_mm':5}, {'id':'line_2','text':'two','x_mm':-4}]
        self.history.set_kv('pass_template', 'one\ntwo')
        self.bridge.save_elements('pass', els, 'line_2')
        before = self.history.get_kv('pass_elements')
        self.main.state()
        self.assertEqual(before, self.history.get_kv('pass_elements'))
        preview = self.bridge.preview('pass', template='one\ntwo')
        self.assertEqual([e['x_mm'] for e in preview['elements']], [5,-4])


class TestGuideAndStatus(unittest.TestCase):
    def setUp(self):
        self.html = (UI / 'index.html').read_text(encoding='utf-8')
        self.js = (UI / 'app.js').read_text(encoding='utf-8')

    def test_variable_guide_and_topic_targets_exist(self):
        self.assertIn('data-guide="variables"', self.html)
        self.assertIn('id="guide-variables"', self.html)
        for topic in ('basic', 'date', 'user', 'qr', 'barcode', 'rotation', 'slice'):
            self.assertIn(f'data-guide-topic="{topic}"', self.html)

    def test_token_routes_to_relevant_topic_and_regular_click_still_copies(self):
        section = self.js[self.js.index('function variableGuideTopic('):self.js.index('async function openGuideSection(')]
        script = section + '''
const inputs=['{serial}','{date,short}','{time,short}','{user-code}','QR{{serial}}','BARCODE{{serial}}','R{90}','{serial:-4}'];
console.log(JSON.stringify(inputs.map(variableGuideTopic)));
'''
        topics = json.loads(subprocess.check_output(['node','-e',script], text=True))
        self.assertEqual(topics, ['basic','date','date','user','qr','barcode','rotation','slice'])
        self.assertIn('navigator.clipboard.writeText(name)', self.js)
        self.assertIn("openGuideSection('variables', name)", self.js)

    def test_save_sends_selected_reference_and_status_uses_it(self):
        block = self.js[self.js.index("$('btn-pos-save').addEventListener"):self.js.index("$('btn-pos-close').addEventListener")]
        self.assertRegex(block, r"call\('position_save_elements',\s*POS.target.kind,\s*POS.elements\s*\|\|\s*\[\],\s*POS.selectedEl,\s*POS.target.sampleId,\s*POS.target.code\)")
        self.assertIn('position_references', self.js)
        self.assertIn('المان انتخاب‌شده', self.js)


if __name__ == '__main__':
    unittest.main()
