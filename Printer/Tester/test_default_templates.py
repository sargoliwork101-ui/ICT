"""Default labels can be configured and restored without overwriting live text."""
import json
import subprocess
import unittest
from pathlib import Path

from test_settings_bridge import SettingsBase
from test_desktop_api import ApiBase
import config
import witness_bridge
import witness_store
import label_elements

UI = Path(__file__).resolve().parent.parent / 'ui'
PASS = 'QR{{user-code}\n\n18\n\n{date,short}\n\n{time,short}\n\n{serial}}\n\nQC\n\nPASS'


class TestDefaults(SettingsBase):
    def test_factory_defaults_keep_existing_live_templates(self):
        self.history.set_kv('pass_template', 'LIVE PASS')
        self.history.set_kv('fail_template', 'LIVE FAIL')
        defaults = self.bridge.state()['default_templates']
        self.assertEqual(defaults['pass'], PASS)
        self.assertEqual(defaults['fail'], config.DEFAULT_FAIL_TEMPLATE)
        self.assertEqual(defaults['witness'], witness_store.default_template())
        self.assertEqual(self.main._templates(), {'pass': 'LIVE PASS', 'fail': 'LIVE FAIL'})

    def test_pass_qr_is_one_unit_and_other_lines_are_separate(self):
        items = label_elements.parse_template_lines(self.bridge.state()['default_templates']['pass'])
        self.assertEqual([e['type'] for e in items], ['qr', 'text', 'text'])
        self.assertEqual(items[1]['text'], 'QC')
        self.assertEqual(items[2]['text'], 'PASS')
        rendered = label_elements.preview_elements(items, {'user-code':'A1', 'date':'13/12/2026',
                                                           'time':'12:34:56', 'serial':'S1'})
        self.assertIn('A1', rendered[0]['rendered_text'])
        self.assertIn('13/12/26', rendered[0]['rendered_text'])
        self.assertIn('12:34', rendered[0]['rendered_text'])
        self.assertNotIn('12:34:56', rendered[0]['rendered_text'])

    def test_edit_defaults_independently_and_keep_live_data(self):
        self.history.set_kv('pass_template', 'LIVE PASS')
        store = witness_store.WitnessStore(self.db)
        existing = store.save({'code': 'W1', 'template': 'EXISTING'})['sample']
        defaults = {'pass': 'P', 'fail': 'F', 'witness': 'W {code}'}
        result = self.bridge.save(self.payload(default_templates=defaults))
        self.assertTrue(result['ok'])
        self.assertEqual(self.bridge.state()['default_templates'], defaults)
        self.assertEqual(self.main._templates()['pass'], 'LIVE PASS')
        self.assertEqual(store.get(existing['id'])['template'], 'EXISTING')
        wb = witness_bridge.WitnessBridge(store, self.main)
        self.assertEqual(wb.list()['default_template'], 'W {code}')
        self.bridge.save(self.payload())
        self.assertEqual(self.bridge.state()['default_templates'], defaults)

    def test_invalid_default_is_rejected_without_writes(self):
        result = self.bridge.save(self.payload(default_templates={'pass': 'P', 'fail': '', 'witness': 'W'}))
        self.assertFalse(result['ok'])
        self.assertEqual(self.bridge.state()['default_templates']['pass'], PASS)
        self.assertNotEqual(self.history.get_kv('paper_w_mm', ''), '50')

    def test_restore_buttons_and_settings_exist(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        for kind in ('pass', 'fail', 'witness'):
            self.assertIn(f'id="set-default-{kind}"', html)
            self.assertIn(f'id="btn-default-{kind}"', html)

    def test_restore_cancel_confirm_and_changed_form(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('async function restoreDefaultTemplate('):js.index('/* END DEFAULT TEMPLATE RESTORE */')]
        script = '''
let answer=false, queued=0, notify=[];
const pendingPrintFields = new Set();
const WITNESS={selected:'w1'};
const fields={'tpl-pass':{value:'old'},'tpl-fail':{value:'oldF'},'wit-template':{value:'oldW'}};
function $(id){return fields[id]};
async function call(){return {ok:true,templates:{pass:'P',fail:'F',witness:'W'}}};
async function askConfirm(){return answer};function queueTemplateSave(){queued++};
function toast(message){notify.push(message)};
''' + section + '''
(async()=>{await restoreDefaultTemplate('pass');let cancelled=fields['tpl-pass'].value;
answer=true;await restoreDefaultTemplate('pass');await restoreDefaultTemplate('witness');
console.log(JSON.stringify({cancelled,pass:fields['tpl-pass'].value,witness:fields['wit-template'].value,queued}));})();
'''
        result = json.loads(subprocess.check_output(['node', '-e', script], text=True))
        self.assertEqual(result, {'cancelled': 'old', 'pass': 'P', 'witness': 'W', 'queued': 1})


class TestDefaultApi(ApiBase):
    def test_default_read_requires_authentication(self):
        self.assertTrue(self.api.default_templates_state().get('auth_required'))
        self.login()
        self.assertEqual(self.api.default_templates_state()['templates']['pass'], PASS)


if __name__ == '__main__':
    unittest.main()
