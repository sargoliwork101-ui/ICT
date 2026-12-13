"""Display scaling must persist without changing printed dimensions or pointer coordinates."""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'Code'))
from test_settings_bridge import SettingsBase
import desktop_api

class DisplayScaleSettingsTest(SettingsBase):
    def test_default_save_restore_and_old_clients(self):
        self.assertEqual(self.bridge.state()['ui_zoom'], 100)
        result = self.bridge.save(self.payload(ui_zoom='۱۲۵', preview_zoom='150'))
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['ui_zoom'], 125)
        self.assertEqual(result['preview_zoom'], 150)
        self.assertEqual(self.history.get_kv('ui_zoom'), '125')
        self.assertTrue(self.bridge.save(self.payload())['ok'])
        self.assertEqual(self.bridge.state()['ui_zoom'], 125)
        self.assertEqual(self.bridge.state()['preview_zoom'], 150)
        api = desktop_api.DesktopApi(self.db)
        self.assertEqual(api.app_state()['ui_zoom'], 125)
        self.assertEqual(api.app_state()['preview_zoom'], 150)
        api.shutdown()

    def test_invalid_zoom_must_not_partially_save(self):
        for invalid in ('0', '151', 'abc', '90.5', ''):
            result = self.bridge.save(self.payload(ui_zoom=invalid))
            self.assertFalse(result['ok'], invalid)
            self.assertEqual(self.history.get_kv('ui_zoom', 'unset'), 'unset')
            self.assertEqual(self.history.get_kv('paper_w_mm', 'unset'), 'unset')
        self.assertFalse(self.bridge.save(self.payload(preview_zoom='201'))['ok'])
        self.assertEqual(self.history.get_kv('paper_w_mm', 'unset'), 'unset')
        self.history.set_kv('ui_zoom', 'garbage')
        self.assertEqual(self.bridge.state()['ui_zoom'], 100)

class DisplayScaleUiTest(unittest.TestCase):
    def test_shared_preview_resizes_without_saving_or_printing(self):
        js = (HERE.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("window.addEventListener('resize'", js)
        tail = js[js.rindex("window.addEventListener('resize'"):]
        self.assertIn('offset: [POS.x, POS.y]', tail)
        self.assertNotIn('position_print', tail)
        self.assertNotIn('position_commit', tail)
        self.assertGreaterEqual(js.count('/ previewPointerScale()'), 4)

    @unittest.skipUnless(shutil.which('node'), 'Node.js not installed')
    def test_fit_and_pointer_scale(self):
        js = (HERE.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
        functions = []
        for name in ('fitPreviewScale', 'previewPointerScale'):
            found = re.search(r'function ' + name + r'\([^)]*\) \{[\s\S]*?\n\}', js)
            self.assertIsNotNone(found, name)
            functions.append(found.group())
        script = '''const assert = require('assert'); let POS = {scale: 4};
const stage = {offsetWidth:400, getBoundingClientRect(){return {width:500}}};
const $ = () => stage;
''' + '\n'.join(functions) + '''
assert.strictEqual(fitPreviewScale(40,20,200,80),4);
assert.strictEqual(fitPreviewScale(40,20,80,200),2);
assert.strictEqual(previewPointerScale(),5);
'''
        subprocess.run(['node', '-e', script], check=True)

if __name__ == '__main__':
    unittest.main()
