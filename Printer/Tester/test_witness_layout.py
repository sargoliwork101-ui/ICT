"""Regression tests for witness form layout and its action controls."""
import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parent.parent / 'ui'


class TestWitnessLayout(unittest.TestCase):
    def setUp(self):
        self.css = (UI / 'style.css').read_text(encoding='utf-8')
        self.html = (UI / 'index.html').read_text(encoding='utf-8')
        self.js = (UI / 'app.js').read_text(encoding='utf-8')

    def test_witness_editor_wider_without_changing_users(self):
        self.assertRegex(self.css, r'#view-witness\s*\{[^}]*grid-template-columns\s*:\s*minmax\(0,\s*1fr\)\s+480px')
        self.assertRegex(self.css, r'#view-users\s*\{[^}]*grid-template-columns\s*:\s*minmax\(0,\s*1fr\)\s+396px')
        self.assertRegex(self.css, r'#view-witness\s*\{[^}]*grid-template-columns\s*:\s*minmax\(0,\s*1fr\)\s+420px')
        self.assertRegex(self.css, r'#view-users,#view-witness\s*\{[^}]*grid-template-columns\s*:\s*1fr')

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
