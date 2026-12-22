"""Regression tests for print panel controls and position save/close behavior."""
import json
import subprocess
import unittest
from pathlib import Path
from html.parser import HTMLParser

UI = Path(__file__).resolve().parent.parent / 'ui'


def node(source):
    return subprocess.check_output(['node', '-e', source], text=True).strip()


class TestPrintPanel(unittest.TestCase):
    def test_both_panels_keep_compact_position(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        for kind in ('pass', 'fail'):
            self.assertIn('id="off-' + kind + '"', html)
            self.assertIn('id="btn-pos-' + kind + '"', html)

    def test_font_is_editable_only_in_preview_for_every_label(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        import re
        for field in ('font-pass', 'font-fail', 'wit-font'):
            tag = re.search(r'<input\b[^>]*id="' + field + r'"[^>]*>', html).group()
            self.assertRegex(tag, r'type="hidden"')
        tag = re.search(r'<input\b[^>]*id="pos-font"[^>]*>', html).group()
        self.assertNotIn('type="hidden"', tag)
        self.assertIn('id="btn-pos-pass"', html)
        self.assertIn('id="btn-pos-fail"', html)
        self.assertIn('id="btn-wit-preview"', html)

    def test_whole_label_mode_state_is_preserved_without_visible_control(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        import re
        for kind in ('pass', 'fail', 'witness'):
            self.assertRegex(html, r'<input\s+id="mode-' + kind + r'"\s+type="hidden"')
        modal = html[html.index('id="modal-position"'):]
        self.assertNotIn('id="pos-mode"', modal)
        self.assertIn('id="btn-wit-preview"', html)

    def test_whole_label_mode_selector_removed_but_element_type_remains(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        js = (UI / 'app.js').read_text(encoding='utf-8')
        self.assertNotIn('id="pos-mode"', html)
        self.assertNotIn("$('pos-mode')", js)
        self.assertIn('id="el-type"', html)
        self.assertIn("target.renderMode = $('mode-' + kind).value || 'text'", js)
        self.assertIn('target.renderMode);', js)

    def test_style_controls_exist_only_inside_preview(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        before, modal = html.split('id="modal-position"', 1)
        for kind in ('pass', 'fail', 'witness'):
            self.assertNotIn('data-target="' + kind + '"', before)
        for style in ('bold', 'italic', 'underline', 'strike'):
            self.assertIn('data-style="' + style + '" data-target="pos"', modal)
        for button in ('btn-pos-pass', 'btn-pos-fail', 'btn-wit-preview'):
            self.assertIn('id="' + button + '"', before)

    def test_summary_shares_position_row_and_preview_is_seventy_percent(self):
        import re
        html = (UI / 'index.html').read_text(encoding='utf-8')
        css = (UI / 'style.css').read_text(encoding='utf-8')
        for kind in ('pass', 'fail'):
            panel = html[html.index('class="card panel panel--' + kind + '"'):]
            foot = panel[panel.index('class="foot-left"'):panel.index('class="foot-actions"')]
            self.assertIn('id="off-' + kind + '"', foot)
            self.assertIn('class="offset panel-summary" id="sum-' + kind + '"', foot)
            self.assertNotIn('<p class="panel-summary"', panel[:panel.index('</section>')])
        # ۱.۶۶.۱۰۰ (درخواست صاحب پروژه): پنجرهٔ پیش‌نمایش = ۷۰٪ عرضِ پنجرهٔ برنامه،
        # و سقفِ عمومیِ `.modal-card{max-width:560px}` صریحاً برداشته شده است.
        self.assertRegex(css, r'#modal-position\s+\.pos-modal\s*\{[^}]*width\s*:\s*70vw')
        self.assertRegex(css, r'#modal-position\s+\.pos-modal\s*\{[^}]*max-width\s*:\s*70vw')
        self.assertRegex(css, r'@media\s*\(max-width:\s*900px\)\s*\{\s*#modal-position\s+\.pos-modal\s*\{[^}]*width\s*:\s*calc\(100vw\s*-\s*16px\)')

    def test_users_editor_is_forty_percent_and_actions_are_equal(self):
        css = (UI / 'style.css').read_text(encoding='utf-8')
        import re
        self.assertRegex(css, r'#view-users\s*\{[^}]*grid-template-columns\s*:\s*minmax\(0,\s*3fr\)\s+minmax\(0,\s*2fr\)')
        # ۱.۶۶.۱۱۸ (درخواست صاحب پروژه): «تغییر رمز» در «ذخیره» ادغام شد، پس
        # دو دکمه می‌ماند — هم‌اندازه و هم‌عرض.
        self.assertRegex(css, r'#form\s+\.form-actions\s*\{[^}]*grid-template-columns\s*:\s*repeat\(2,\s*minmax\(0,\s*1fr\)\)')
        html = (UI / 'index.html').read_text(encoding='utf-8')
        section = html[html.index('<form id="form"'):html.index('</form>', html.index('<form id="form"'))]
        for name in ('btn-save', 'btn-delete'):
            self.assertIn('id="' + name + '"', section)
        self.assertNotIn('id="btn-password"', section,
                         'دکمهٔ جداگانهٔ «تغییر رمز» باید حذف شده باشد')
        # کادرهای رمز سرِ جایشان هستند؛ رمز با همان «ذخیره» نوشته می‌شود
        for name in ('f-password', 'f-confirm'):
            self.assertIn('id="' + name + '"', section)
        # ۱.۶۶.۱۲۷ (خواستهٔ صاحب پروژه): خطِ توضیح زیر کادرهای رمز کلاً حذف شد
        # («این خط رو کلا پاک کن»).
        self.assertNotIn('id="f-password-note"', section)

    def test_guide_has_no_extra_question_buttons(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index("  const vars = $('vars');"):js.index('/* ۱.۴۹.۰: تولتیپ')]
        self.assertNotIn('chip-var-help', section)
        self.assertIn('ev.ctrlKey || ev.metaKey', section)
        self.assertIn("openGuideSection('variables', name)", section)
        self.assertIn('navigator.clipboard.writeText(name)', section)

    def test_eye_remains_and_duplicate_designer_buttons_are_removed(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        for kind in ('pass', 'fail'):
            self.assertIn('id="btn-pos-' + kind + '"', html)
            self.assertIn('id="btn-print-' + kind + '"', html)
            self.assertNotIn('id="btn-design-' + kind + '"', html)
        for button in ('btn-el-from-lines', 'btn-el-add', 'btn-el-clear', 'btn-el-del'):
            self.assertNotIn('id="' + button + '"', html)
        for button in ('btn-mode-elements', 'btn-mode-group', 'btn-pos-save', 'btn-pos-print'):
            self.assertIn('id="' + button + '"', html)

    def test_single_mode_still_converts_lines_if_no_elements(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index("if ($('btn-mode-group')) {"):js.index("['el-type', 'el-rot', 'el-text'")]
        script = """
let handlers={}, converted=[], renders=0;
const POS={kind:'pass',elements:[],data:{},groupMode:true};
function $(id){return {addEventListener:(name,fn)=>handlers[id]=fn}};
function splitTemplateToElements(kind){converted.push(kind);POS.elements=[{id:'one'}]};
function renderPosition(){renders++}; function toast(){}; function rememberPositionEdit(){};
""" + section + """
handlers['btn-mode-elements'](); handlers['btn-mode-group']();
console.log(JSON.stringify({converted,renders,group:POS.groupMode}));
"""
        self.assertEqual(json.loads(node(script)), {'converted': ['pass'], 'renders': 1, 'group': True})

    def test_readout_tracks_keyboard_mouse_selection_and_group(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        readout = js[js.index('function updateReadout()'):js.index('function renderPosition(data)')]
        selected = js[js.index('function selectedElement()'):js.index('function renderElementsCanvas(')]
        pointer = js[js.index("window.addEventListener('pointermove', (ev) => {"):js.index("window.addEventListener('pointerup', () => { POS.elDrag = null; });")]
        nudge = js[js.index('function nudgeElement('):js.index('/* ۱.۴۳.۱: کلیدهای مکان‌نما')]
        script = """
const readoutNode={textContent:'',offsetWidth:100,getBoundingClientRect(){return {width:100}},classList:{toggle(){}}};
let pointerMove;
const POS={data:{kind:'pass'},x:0,y:0,scale:2,groupMode:false,selectedEl:'a',
 elements:[{id:'a',x_mm:0,y_mm:0,rotation:0},{id:'b',x_mm:4,y_mm:2,rotation:90}]};
function $(id){return readoutNode}; function signed(n){n=Number(n)||0;return (n>=0?'+':'')+n.toFixed(2)};
const window={addEventListener:(event,fn)=>{if(event==='pointermove')pointerMove=fn}};
function renderPosition(){updateReadout()} function rememberPositionEdit(){}
""" + selected + readout + pointer + nudge + """
nudgeElement('right',false); const keyboard=readoutNode.textContent;
POS.elDrag={id:'a',startX:0,startY:0,origX:.5,origY:0,groupOrig:null};
pointerMove({clientX:2,clientY:-2}); const mouse=readoutNode.textContent;
POS.selectedEl='b'; updateReadout(); const selection=readoutNode.textContent;
POS.groupMode=true; nudgeElement('up',false); const group=readoutNode.textContent;
POS.data.kind='witness'; POS.x=3;POS.y=-2;updateReadout();const witness=readoutNode.textContent;
console.log(JSON.stringify({keyboard,mouse,selection,group,witness}));
"""
        result = json.loads(node(script))
        self.assertIn('X = +0.50', result['keyboard'])
        self.assertIn('X = +1.50', result['mouse'])
        self.assertIn('Y = +1.00', result['mouse'])
        self.assertIn('X = +4.00', result['selection'])
        self.assertIn('Y = +2.50', result['group'])
        self.assertIn('X = +4.00', result['witness'])
        self.assertIn('Y = +2.50', result['witness'])

    def test_designer_undo_restores_individual_geometry_font_and_style(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('function rememberPositionEdit()'):js.index('function renderDesignerPanel()')]
        script = r"""
const font = {value:''}; function $(id) {return font;}
const POS={data:{offset:[0,0]}, x:0,y:0, elements:[{id:'a',font_px:20,style:'bold',x_mm:1}],
 selectedEl:'a', style:'', labelFont:'30', elementsEdited:false};
function renderPosition(){} function paintStyleButtons(){} function queuePreview(){}
""" + section + r"""
rememberPositionEdit(); POS.elements[0].font_px=42; POS.elements[0].style='italic'; POS.elements[0].x_mm=9;
undoPositionEdit(); console.log(JSON.stringify(POS.elements[0]));
"""
        item = json.loads(node(script))
        self.assertEqual((item['font_px'], item['style'], item['x_mm']), (20, 'bold', 1))
        self.assertIn("String(event.key).toLowerCase() === 'z'", js)
        self.assertIn("if (!textInput && undoPositionEdit())", js)

    def test_variable_section_starts_closed_and_keeps_errors_outside(self):
        class Structure(HTMLParser):
            def __init__(self):
                super().__init__()
                self.stack = []
                self.details = None
                self.inside = {}

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if attrs.get('id') == 'print-variable-details':
                    self.details = (tag, attrs)
                if attrs.get('id') in ('vars', 'dt-mode', 'tpl-state'):
                    self.inside[attrs['id']] = 'print-variable-details' in self.stack
                if tag not in ('input', 'use', 'path', 'rect', 'circle', 'meta', 'link', 'br', 'hr'):
                    self.stack.append(attrs.get('id') or tag)

            def handle_startendtag(self, tag, attrs):
                pass

            def handle_endtag(self, tag):
                if self.stack and tag not in ('use', 'input'):
                    self.stack.pop()

        parser = Structure()
        html = (UI / 'index.html').read_text(encoding='utf-8')
        start = html.index('<section class="card vars-card">')
        parser.feed(html[start:html.index('</section>', start) + len('</section>')])
        self.assertEqual(parser.details[0], 'details')
        self.assertNotIn('open', parser.details[1])
        self.assertEqual(parser.inside, {'vars': True, 'tpl-state': False, 'dt-mode': True})

    def test_print_variable_tooltips_do_not_repeat_instructions(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index("  const vars = $('vars');"):js.index('/* ۱.۴۹.۰: تولتیپ')]
        self.assertIn('chip.title = varTooltip(name);', section)
        self.assertIn('navigator.clipboard.writeText(name)', section)
        self.assertIn("openGuideSection('variables', name)", section)
        self.assertNotIn("کلیک = کپی", section)

    def test_save_note_removed_but_errors_remain_visible(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('id="print-note"', html)
        self.assertIn('id="tpl-state"', html)

    def test_autosave_is_silent_on_success_and_reports_failure(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('async function saveTemplates(options)'):js.index('/* ذخیرهٔ خودکار:')]
        script = """
let ok=true, calls=[],saved=0,mark=0,stylesPending=true,templateSaveChain=Promise.resolve(),templateSaveLastOK=true;
const pendingPrintFields=new Set();
function $(id){return {value:''}};function latinDigits(value){return value};
function fontIsValid(){return true};
function panelPayload(){return {pass_font_px:'',fail_font_px:''}};
async function call(){saved++;return {ok,message:ok?'saved':'failed'}};
function applyPrint(){}; function markSaved(){mark++};function tplState(message,success){calls.push([message,success])};
""" + section + """
(async()=>{await saveTemplates({quiet:true});ok=false;await saveTemplates({quiet:true});
console.log(JSON.stringify({calls,saved,mark}));})();
"""
        result = json.loads(node(script))
        self.assertEqual(result['saved'], 2)
        self.assertEqual(result['mark'], 1)
        self.assertFalse(any('خودکار ذخیره شد' in (m or '') for m, _ in result['calls']))
        self.assertIn(['failed', False], result['calls'])

    def test_closing_with_unsaved_offset_warns_before_state_reset(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('function positionDirty()'):js.index('async function openPosition(')]
        section += js[js.index('function closePosition()'):js.index('async function printPositionCurrent(')]
        script = '''
const POS = {data:{}, x:3, y:0, saved:[0,0], savedNow:false};
const dom = {'modal-position':{hidden:false}};
let notices=[];
function $(id){return dom[id]}; function toast(message){notices.push(message)};
''' + section + '''
closePosition(); console.log(JSON.stringify({hidden:dom['modal-position'].hidden,notices}));
'''
        result = json.loads(node(script))
        self.assertTrue(result['hidden'])
        self.assertEqual(len(result['notices']), 1)

    def test_save_failure_keeps_editor_open_and_does_not_commit(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index("$('btn-pos-save').addEventListener"):js.index("$('btn-pos-close').addEventListener")]
        script = '''
let handler, commits=0, closes=0; function validPositionCopies(){return true;}
const POS={elementsEdited:true,target:{kind:'pass'},elements:[{text:'a'}]};
function $(id){return {addEventListener:(type,fn)=>handler=fn}};
async function call(){return {ok:false,message:'failed'}};
function toast(){}; async function commitPosition(){commits++;return true};
function closePosition(){closes++};
''' + section + '''
(async()=>{await handler();console.log(JSON.stringify({commits,closes,edited:POS.elementsEdited}))})();
'''
        result = json.loads(node(script))
        self.assertEqual(result, {'commits': 0, 'closes': 0, 'edited': True})

    def test_no_response_keeps_editor_open(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index("$('btn-pos-save').addEventListener"):js.index("$('btn-pos-close').addEventListener")]
        script = """
let handler, commits=0, closes=0; function validPositionCopies(){return true;}
const POS={elementsEdited:true,target:{kind:'fail'},elements:[{text:'a'}]};
function $(id){return {addEventListener:(type,fn)=>handler=fn}};
async function call(){return null}; function toast(){};
async function commitPosition(){commits++;return true}; function closePosition(){closes++};
""" + section + """
(async()=>{await handler();console.log(JSON.stringify({commits,closes,edited:POS.elementsEdited}))})();
"""
        self.assertEqual(json.loads(node(script)), {'commits': 0, 'closes': 0, 'edited': True})

    def test_unsaved_elements_warn_even_if_offset_unchanged(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index('function positionDirty()'):js.index('async function openPosition(')]
        section += js[js.index('function closePosition()'):js.index('async function printPositionCurrent(')]
        script = """
const POS={data:{},x:0,y:0,saved:[0,0],savedNow:false,elementsEdited:true};
const dom={'modal-position':{hidden:false}};let notices=[];
function $(id){return dom[id]};function toast(message){notices.push(message)};
""" + section + """
closePosition();console.log(JSON.stringify(notices));
"""
        self.assertEqual(len(json.loads(node(script))), 1)

    def test_successful_save_still_commits_and_closes(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        section = js[js.index("$('btn-pos-save').addEventListener"):js.index("$('btn-pos-close').addEventListener")]
        script = '''
let handler, commits=0, closes=0; function validPositionCopies(){return true;}
const POS={elementsEdited:true,target:{kind:'pass'},elements:[{text:'a'}]};
function $(id){return {addEventListener:(type,fn)=>handler=fn}};
async function call(){return {ok:true,message:'saved'}};
function toast(){}; async function commitPosition(){commits++;return true};
function closePosition(){closes++};
''' + section + '''
(async()=>{await handler();console.log(JSON.stringify({commits,closes,edited:POS.elementsEdited}))})();
'''
        self.assertEqual(json.loads(node(script)), {'commits': 1, 'closes': 1, 'edited': False})


if __name__ == '__main__':
    unittest.main()
