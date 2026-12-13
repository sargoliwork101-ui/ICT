"""Regression: font control tracks explicitly selected label lines while focused."""
import pathlib
import shutil
import subprocess
import unittest

UI = pathlib.Path(__file__).resolve().parent.parent / 'ui'

class SelectedFontUiTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js not installed')
    def test_selecting_lines_refreshes_focused_font_without_modifying_values(self):
        js = (UI / 'app.js').read_text(encoding='utf-8')
        selected = js[js.index('function selectedElement()'):js.index('function renderElementsCanvas(')]
        canvas = js[js.index('function renderElementsCanvas('):js.index('/* تاریخچهٔ محلی')]
        panel = js[js.index('function renderDesignerPanel('):js.index('async function refreshElementsPreview(')]
        script = '''const assert = require('assert');
function make(){return {value:'',hidden:false,disabled:false,style:{},classList:{toggle(){}},
 children:[], addEventListener(name,fn){this[name]=fn}, appendChild(x){this.children.push(x)},setAttribute(){},getAttribute(){return ""}}}
const ids={};function $(id){return ids[id]||(ids[id]=make())};
const document={activeElement:null,querySelectorAll(){return []},createElement(){return make()}};
function el(){return make()} function styleCss(){return ''} function paintStyleButtons(){}
function rememberPositionEdit(){} function renderPosition(){renderDesignerPanel()}
''' + selected + canvas + panel + '''
for (const kind of ['pass','fail','witness']) {
  global.POS={kind,groupMode:false,labelFont:'32',selectedEl:'a',x:0,y:0,data:{page_h_mm:30,dev_h:240},
     elements:[{id:'a',type:'text',font_px:20,text:'one'}, {id:'b',type:'text',font_px:32,text:'two'}]};
  global.SESSION={can:{templates:true,witness:true}};
  $('pos-el-list').children=[]; document.activeElement=$('pos-font');
  renderDesignerPanel(); assert.strictEqual($('pos-font').value,'20',kind+' initial');
  $('pos-font').value='2'; renderDesignerPanel(); assert.strictEqual($('pos-font').value,'2',kind+' preserve typing');
  const stage=make(); renderElementsCanvas(stage,0,0,100,80,1);
  stage.children[1].pointerdown({stopPropagation(){},clientX:0,clientY:0});
  assert.strictEqual($('pos-font').value,'32',kind+' canvas selection');
  assert.deepStrictEqual(POS.elements.map(x=>x.font_px),[20,32]);
  $('pos-el-list').children=[]; renderDesignerPanel();
  $('pos-el-list').children[0].click(); assert.strictEqual($('pos-font').value,'20',kind+' list selection');
  POS.groupMode=true; renderDesignerPanel(); assert.strictEqual($('pos-font').value,'32',kind+' group');
  POS.groupMode=false; renderDesignerPanel(); assert.strictEqual($('pos-font').value,'20',kind+' single');
  POS.elements.push({id:'qr',type:'qr',text:'Q'}); POS.selectedEl='qr'; renderDesignerPanel();
  assert($('pos-font').disabled,kind+' qr disabled');
  POS.selectedEl='b'; renderDesignerPanel(); assert.strictEqual($('pos-font').value,'32',kind+' back from qr');
  assert.deepStrictEqual(POS.elements.slice(0,2).map(x=>x.font_px),[20,32]);
}
'''
        subprocess.run(['node', '-e', script], check=True)

if __name__ == '__main__':
    unittest.main()
