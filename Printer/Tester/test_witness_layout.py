"""Regression tests for witness form layout and its action controls."""
import re
import json
import subprocess
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parent.parent / 'ui'


class TestWitnessLayout(unittest.TestCase):
    def setUp(self):
        self.css = (UI / 'style.css').read_text(encoding='utf-8')
        self.html = (UI / 'index.html').read_text(encoding='utf-8')
        self.js = (UI / 'app.js').read_text(encoding='utf-8')

    def test_witness_editor_wider_without_changing_users(self):
        self.assertRegex(self.css, r'#view-witness\s*\{[^}]*grid-template-columns\s*:\s*minmax\(0,\s*3fr\)\s+minmax\(0,\s*2fr\)')
        self.assertRegex(self.css, r'#view-users\s*\{[^}]*grid-template-columns\s*:\s*minmax\(0,\s*3fr\)\s+minmax\(0,\s*2fr\)')
        self.assertRegex(self.css, r'#view-users,#view-witness\s*\{[^}]*grid-template-columns\s*:\s*1fr')

    def test_witness_has_its_own_command_section(self):
        section = self.html[self.html.index('id="view-witness"'):self.html.index('id="view-settings"')]
        self.assertIn('id="wit-vars"', section)
        self.assertLess(section.index('id="wit-template"'), section.index('id="wit-vars"'))
        self.assertNotIn('id="wit-slice-note"', section)
        self.assertIn('id="wit-template"', section)
        self.assertIn('id="btn-wit-preview"', section)

    def test_common_controls_and_shared_consistency_rule(self):
        for token in ('id="wit-font"', 'id="style-pos"', 'id="btn-wit-preview"', 'id="btn-wit-print"'):
            self.assertIn(token, self.html)
        root = UI.parent.parent
        for path in (root / 'WORK_RULES.md', root / 'Printer' / 'WORK_RULES.md'):
            self.assertIn('یکسان‌سازی بخش‌های چاپ لیبل', path.read_text(encoding='utf-8'))

    def test_witness_footer_shows_position_and_font_style_beside_actions(self):
        section = self.html[self.html.index('id="wit-meta"'):self.html.index('class="form-actions wit-actions"')]
        foot = section[section.index('class="foot-left"'):section.index('class="foot-actions"')]
        self.assertIn('id="off-wit"', foot)
        self.assertIn('class="offset panel-summary" id="sum-wit"', foot)
        self.assertIn('id="btn-wit-preview"', section)
        self.assertIn('id="btn-wit-print"', section)
        self.assertIn('summaryText(', self.js[self.js.index('function updateWitnessSummary()'):self.js.index('function setWitnessOffset(')])

    def test_summary_updates_when_witness_or_saved_position_changes(self):
        start = self.js.index('function updateWitnessSummary()')
        end = self.js.index('/* Enter در فیلد بارکد', start)
        script = r"""
const nodes = {'off-wit': {}, 'sum-wit': {}, 'wit-font': {value:'26'}};
function $(id) { return nodes[id]; }
function summaryText(font, style) { return font + ':' + style; }
const WITNESS = {offset:[1,2], style:'bold'};
""" + self.js[start:end] + r"""
updateWitnessSummary();
const first = [nodes['off-wit'].textContent, nodes['sum-wit'].textContent];
WITNESS.style = 'italic'; nodes['wit-font'].value = '32'; setWitnessOffset(-3.5, 4);
console.log(JSON.stringify([first, [nodes['off-wit'].textContent, nodes['sum-wit'].textContent]]));
"""
        first, second = json.loads(subprocess.check_output(['node', '-e', script], text=True))
        self.assertIn('X=1mm Y=2mm', first[0]); self.assertEqual(first[1], '26:bold')
        self.assertIn('X=-3.5mm Y=4mm', second[0]); self.assertEqual(second[1], '32:italic')

    def test_actions_fill_row_in_three_equal_columns(self):
        block = re.search(r'\.wit-actions\s*\{([^}]+)\}', self.css).group(1)
        self.assertRegex(block, r'display\s*:\s*grid')
        self.assertRegex(block, r'grid-template-columns\s*:\s*repeat\(3,\s*minmax\(0,\s*1fr\)\)')
        btns = self.html[self.html.index('<div class="form-actions wit-actions">'):]
        btns = btns[:btns.index('</div>')]
        for action in ('save', 'copy', 'delete'):
            self.assertIn('id="btn-wit-' + action + '"', btns)
        self.assertIn("$('wit-form').addEventListener('submit', saveWitness)", self.js)
        self.assertIn("$('btn-wit-copy').addEventListener('click', () => copyWitness())", self.js)
        self.assertIn("$('btn-wit-delete').addEventListener('click', deleteWitness)", self.js)

    def test_controls_under_template_use_available_width(self):
        self.assertRegex(self.css, r'#wit-meta\s*\{[^}]*padding\s*:\s*0')
        self.assertRegex(self.css, r'#wit-meta\s+\.foot-left\s*\{[^}]*flex\s*:\s*1\s+1\s+175px')


if __name__ == '__main__':
    unittest.main()
