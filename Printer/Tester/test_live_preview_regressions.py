"""Regression: live template edits, label directives and witness print preview."""
import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from test_position_bridge import PositionBase
from test_main_bridge import MainBridgeBase
from test_app_core import TestProcessReport
import app_core
import label_elements

UI = Path(__file__).resolve().parent.parent / 'ui'


class TestTemplatePreview(PositionBase):
    def test_changed_type_follows_current_template_and_preserves_geometry(self):
        for kind in ('pass', 'fail'):
            with self.subTest(kind=kind):
                self.history.set_kv(kind + '_elements', '[{"id":"line_1","type":"qr","text":"old","x_mm":3}]')
                data = self.bridge.preview(kind, template='new text')
                self.assertEqual(data['elements'][0]['type'], 'text')
                self.assertEqual(data['elements'][0]['rendered_text'], 'new text')
                self.assertEqual(data['elements'][0]['x_mm'], 3)
                self.history.set_kv(kind + '_elements', '[{"id":"line_1","type":"text","text":"old","x_mm":3}]')
                data = self.bridge.preview(kind, template='QR{new {serial}}')
                self.assertEqual(data['elements'][0]['type'], 'qr')
                self.assertEqual(data['elements'][0]['rendered_text'], 'new 123456')
                self.assertEqual(data['elements'][0]['x_mm'], 3)

    def test_unchanged_manual_element_type_is_not_reset(self):
        self.history.set_kv('pass_elements', '[{"id":"line_1","type":"qr","text":"{serial}","x_mm":3}]')
        data = self.bridge.preview('pass', template='{serial}')
        self.assertEqual(data['elements'][0]['type'], 'qr')
        self.assertEqual(data['elements'][0]['x_mm'], 3)

    def test_empty_witness_template_never_falls_back_to_saved(self):
        sample = self.witness.store.save({'code':'W1','template':'SAVED'})['sample']
        data = self.bridge.preview('witness', sample_id=sample['id'], code='W1', template='')
        self.assertTrue(data['ok'])
        self.assertNotIn('SAVED', '\n'.join(line['text'] for line in data['lines']))
        result = self.witness.print_sheet(sample['id'], 'W1', template='')
        self.assertFalse(result['ok'])

    def test_witness_qr_preview_matches_print_content(self):
        template = 'QR{\n{code}\n{barcode}\n}\n{title}'
        sample = self.witness.store.save({'code':'W1','title':'New','part_barcode':'12345','template':'old'})['sample']
        data = self.bridge.preview('witness', sample_id=sample['id'], code='W1', template=template)
        self.assertEqual([e['type'] for e in data['elements']], ['qr', 'text'])
        self.assertEqual(data['elements'][0]['rendered_text'], 'W1\n12345')
        self.assertEqual(data['elements'][1]['rendered_text'], 'New')
        fake = mock.Mock()
        self.witness.printer_module = fake
        self.assertTrue(self.witness.print_sheet(sample['id'], 'W1', template=template)['ok'])
        printed_text = fake.print_label.call_args.args[1]
        printed = label_elements.parse_template_lines(printed_text, page_h_mm=data['page_h_mm'])
        self.assertEqual([e['type'] for e in printed], ['qr', 'text'])
        self.assertEqual(printed[0]['text'], data['elements'][0]['rendered_text'])
        self.assertEqual(printed[1]['text'], data['elements'][1]['rendered_text'])


class TestPanelPrint(MainBridgeBase):
    def test_test_print_tracks_changed_kind_without_moving_layout(self):
        for kind in ('pass', 'fail'):
            self.history.set_kv(kind + '_elements', '[{"id":"line_1","type":"qr","text":"old","x_mm":3}]')
            self.assertTrue(self.bridge.print_test(kind, template='NEW')['ok'])
            element = self.printed[-1][1]['elements'][0]
            self.assertEqual((element['type'], element['text'], element['x_mm']), ('text', 'NEW', 3))


class TestAutomaticPrint(TestProcessReport):
    def test_automatic_print_uses_new_type_and_preserves_location(self):
        fake = mock.Mock()
        stored = '[{"id":"line_1","type":"text","text":"old","x_mm":3}]'
        result, _ = app_core.process_report(self.pass_file, self.history, 'PRN', 'QR{{serial}}', 'FAIL',
                                            pass_elements=stored, printer_module=fake)
        self.assertEqual(result, 'printed')
        element = fake.print_label.call_args.kwargs['elements'][0]
        self.assertEqual((element['type'], element['text'], element['x_mm']), ('qr', '{serial}', 3))


class TestPreviewJavascript(unittest.TestCase):
    def test_stale_print_state_cannot_overwrite_unsaved_field_after_blur(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('function renderPrint() {'):js.index('/* ۱.۴۹.۰: تولتیپ')]
        script = '''
const fields = {};
function $(id){return fields[id] || (fields[id]={value:'',textContent:'',appendChild(){},classList:{toggle(){}},style:{}})};
const document={activeElement:null,createElement:()=>({})};
const pendingPrintFields = new Set(['tpl-pass']);
const PRINT={printers:[],printer:'',folder:'',recursive:false,templates:{pass:'OLD',fail:'F'},fonts:{pass:'',fail:''},render_modes:{},offsets:{pass:[0,0],fail:[0,0]},variables:[]};
function updateRecursiveNote(){};function paintStyleButtons(){};function renderDatetimeMode(){};function updatePanelSummaries(){};function applyPermissions(){};
$('tpl-pass').value='NEW';
''' + section + '''
renderPrint(); console.log(JSON.stringify($('tpl-pass').value));
'''
        self.assertEqual(json.loads(subprocess.check_output(['node','-e',script], text=True)), 'NEW')

    def test_template_saves_are_serialized_and_newer_edits_are_preserved(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('async function saveTemplates(options)'):js.index('/* ذخیرهٔ خودکار:')]
        script = """
let templateSaveChain=Promise.resolve(),templateSaveLastOK=true,stylesPending=true, calls=[],resolveFirst, marks=0;
const pendingPrintFields=new Set(['tpl-pass']);
const fields={'tpl-pass':{value:'first'},'tpl-fail':{value:'f'},'font-pass':{value:''},'font-fail':{value:''}};
function $(id){return fields[id]};function latinDigits(x){return x};function fontIsValid(){return true};
function panelPayload(){return {pass_template:fields['tpl-pass'].value,fail_template:'f',pass_font_px:'',fail_font_px:''}};
async function call(method,payload){calls.push(payload.pass_template);if(calls.length===1)await new Promise(r=>resolveFirst=r);return {ok:true}};
function applyPrint(){};function tplState(){};function markSaved(){marks++};
""" + section + """
(async()=>{const a=saveTemplates({quiet:true});await Promise.resolve();await Promise.resolve();
fields['tpl-pass'].value='second';pendingPrintFields.add('tpl-pass');
const b=saveTemplates({quiet:true});await Promise.resolve();const during=calls.slice();resolveFirst();
await Promise.all([a,b]);console.log(JSON.stringify({during,calls,pending:pendingPrintFields.size,marks}));})();
"""
        result = json.loads(subprocess.check_output(['node','-e',script], text=True))
        self.assertEqual(result, {'during':['first'], 'calls':['first','second'], 'pending':0, 'marks':1})

    def test_late_preview_response_does_not_replace_new_target(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('function queuePreview(x, y)'):js.index('async function commitPosition()')]
        script = """
const POS={target:{kind:'witness',code:'OLD'},busy:false,pending:null,style:''};
let resolve,drawn=[];
function $(id){return {hidden:false}};function positionFont(){return ''};function styleString(){return ''};
function renderPosition(data){drawn.push(data.label)};function say(){};
async function call(){return await new Promise(r=>resolve=r)};
""" + section + """
(async()=>{queuePreview(1,0);POS.target={kind:'witness',code:'NEW'};
resolve({ok:true,label:'OLD'});await new Promise(r=>setTimeout(r,0));console.log(JSON.stringify(drawn));})();
"""
        result = json.loads(subprocess.check_output(['node','-e',script], text=True))
        self.assertEqual(result, [])

    def test_selected_witness_print_uses_current_form(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('async function printWitness('):js.index('async function deleteWitness(')]
        script = '''
const WITNESS={selected:'c:w1'}; const row={id:4,code:'W1',style:'bold'};
const fields={'wit-template':{value:'NEW'},'wit-font':{value:'40'}};
function $(id){return fields[id]};function witnessRowByKey(key){return key==='c:w1'?row:null};
function witnessKey(x){return 'c:'+x.code.toLowerCase()};function witnessIdOf(r){return r.id};
function styleString(x){return x};function toast(){};function say(){};
let args;async function call(...x){args=x;return {ok:true,message:'ok'}};
''' + section + '''
(async()=>{await printWitness();console.log(JSON.stringify(args));})();
'''
        args = json.loads(subprocess.check_output(['node','-e',script], text=True))
        self.assertEqual(args[3:5], ['NEW','40'])

    def test_witness_uses_same_canvas_with_independent_elements(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('function renderPosition(data)'):js.index('function selectedElement()')]
        self.assertIn("data.kind === 'witness'", section)
        nudge = js[js.index('function nudgeElement('):js.index('/* ۱.۴۳.۱: کلیدهای مکان‌نما')]
        self.assertNotIn("if (POS.kind === 'witness') return false", nudge)


if __name__ == '__main__':
    unittest.main()
