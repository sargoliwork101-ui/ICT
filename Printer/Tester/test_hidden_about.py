"""Regression checks for the intentionally hidden bilingual About dialog."""
import pathlib
import re
import shutil
import subprocess
import unittest

UI = pathlib.Path(__file__).resolve().parents[1] / 'ui'

class HiddenAboutTest(unittest.TestCase):
    def test_dialog_is_hidden_and_bilingual(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        self.assertRegex(html, r'id="modal-about" hidden')
        self.assertIn('این برنامه توسط حامد سرگلی ساخته شده است.', html)
        self.assertIn('This program was created by Hamed Sargoli.', html)
        self.assertIn('id="about-close"', html)
        self.assertNotRegex(html, r'href="#modal-about"|data-target="modal-about"')

    @unittest.skipUnless(shutil.which('node'), 'Node.js not installed')
    def test_secret_shortcut_and_escape(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        func = re.search(r'function handleHiddenAboutKey\(event\) \{[\s\S]*?\n\}', js)
        self.assertIsNotNone(func)
        script = '''const assert = require('assert');
const about = {hidden:true}, button = {focus(){}};
const document = {querySelector(){return null}, activeElement:null};
const $ = id => id === 'modal-about' ? about : button;
let aboutPreviousFocus = null;
''' + func.group(0) + '''
function key(code, opts={}) {let e = {code, key:code, ctrlKey:false, shiftKey:false, altKey:false, metaKey:false, repeat:false, preventDefault(){}, ...opts}; handleHiddenAboutKey(e);}
key('KeyA', {ctrlKey:true, shiftKey:true}); assert(about.hidden);
key('KeyA', {ctrlKey:true, shiftKey:true, altKey:true}); assert(!about.hidden);
key('Escape'); assert(about.hidden);
'''
        subprocess.run(['node', '-e', script], check=True)

if __name__ == '__main__':
    unittest.main()
