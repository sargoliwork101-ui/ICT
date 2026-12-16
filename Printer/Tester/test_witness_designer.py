"""Witness label parity: persistence, preview, manual and automatic printing."""
import json
import os
import unittest
from pathlib import Path
from unittest import mock
from test_position_bridge import PositionBase
import app_core
import label_elements

UI = Path(__file__).resolve().parent.parent / 'ui'

class TestWitnessDesigner(PositionBase):
    def setUp(self):
        super().setUp()
        self.sample = self.witness.store.save({'code':'W-1','title':'Board',
            'template':'{title}\n{code}', 'part_barcode':'SN-2601-0042'})['sample']
        self.sid = self.sample['id']
        self.els = [dict(id='line_1', type='text', text='{title}', x_mm=3, y_mm=1),
                    dict(id='line_2', type='text', text='{code}', x_mm=-2, y_mm=0)]

    def test_save_is_per_witness_survives_form_save_and_copy(self):
        other = self.witness.store.save({'code':'W-2','template':'other'})['sample']
        self.assertTrue(self.bridge.save_elements('witness', self.els, None, self.sid, 'W-1')['ok'])
        row = self.witness.store.get(self.sid)
        self.assertEqual(label_elements.parse_elements(row['elements'])[0]['x_mm'], 3)
        self.assertFalse(self.witness.store.get(other['id'])['elements'])
        self.witness.store.save({'id':self.sid,'code':'W-1','template':'{title}\n{code}'})
        self.assertTrue(self.witness.store.get(self.sid)['elements'])
        self.witness.store.save({'id': self.sid, 'code': 'W-1', 'template': '{title}',
                                 'print_on_pass': False, 'print_on_fail': True})
        clone = self.witness.store.copy(self.sid)['sample']
        self.assertEqual(clone['elements'], self.witness.store.get(self.sid)['elements'])
        self.assertEqual((clone['print_on_pass'], clone['print_on_fail']), (0, 1))

    def test_status_checkboxes_filter_automatic_witness_matching(self):
        import witness_match
        report = os.path.join(os.path.dirname(__file__), 'sample_data', 'witness_sample.txt')
        text = Path(report).read_text(encoding='utf8')
        parsed = app_core.ict_parser.parse_ict_text(text)
        self.assertIsNotNone(witness_match.match_text(text, parsed, self.witness.store, 'PASS'))
        self.witness.store.save({'id': self.sid, 'code': 'W-1', 'template': '{code}',
                                 'part_barcode': 'SN-2601-0042',
                                 'print_on_pass': False, 'print_on_fail': True})
        row = self.witness.store.get(self.sid)
        self.assertEqual(row['print_on_pass'], 0)
        self.assertEqual(row['print_on_fail'], 1)
        self.assertIsNone(witness_match.match_text(text, parsed, self.witness.store, 'PASS'))
        self.assertIsNotNone(witness_match.match_text(text, parsed, self.witness.store, 'FAIL'))
        fake = mock.Mock()
        result, outcome = app_core.process_report(report, self.history, 'POSTEK', 'PASS', 'FAIL',
            witness_store=self.witness.store, printer_module=fake)
        self.assertNotEqual(result, 'witness')
        self.assertEqual(outcome.get('status'), 'PASS')
        self.assertEqual(fake.print_label.call_count, 1)

    def test_preview_and_manual_and_auto_use_same_saved_layout(self):
        self.assertTrue(self.bridge.save_elements('witness', self.els, None, self.sid, 'W-1')['ok'])
        preview = self.bridge.preview('witness', sample_id=self.sid)
        self.assertEqual([(e['rendered_text'],e['x_mm']) for e in preview['elements']], [('Board',3),('W-1',-2)])
        fake = mock.Mock(); self.witness.printer_module = fake
        self.assertTrue(self.witness.print_sheet(self.sid)['ok'])
        manual = fake.print_label.call_args.kwargs['elements']
        self.assertEqual([(e['text'],e['x_mm']) for e in manual], [('Board',3),('W-1',-2)])
        fake.reset_mock()
        report=os.path.join(os.path.dirname(__file__),'sample_data','witness_sample.txt')
        result,_=app_core.process_report(report,self.history,'POSTEK','PASS','FAIL',witness_store=self.witness.store,printer_module=fake)
        self.assertEqual(result,'witness')
        self.assertEqual(fake.print_label.call_args.kwargs['elements'],manual)

    def test_unsaved_preview_print_does_not_write_layout(self):
        fake=mock.Mock(); self.witness.printer_module=fake
        self.assertTrue(self.bridge.print_current('witness',sample_id=self.sid,elements=self.els)['ok'])
        self.assertEqual(fake.print_label.call_args.kwargs['elements'][0]['x_mm'],3)
        self.assertFalse(self.witness.store.get(self.sid)['elements'])

    def test_render_mode_survives_save_and_is_used_by_manual_auto_preview(self):
        self.witness.store.save({'id':self.sid,'code':'W-1','title':'Board','template':'{code}',
                                 'part_barcode':'SN-2601-0042','render_mode':'qr'})
        self.assertEqual(self.witness.store.get(self.sid)['render_mode'],'qr')
        self.assertEqual(self.bridge.preview('witness',sample_id=self.sid)['render_mode'],'qr')
        fake=mock.Mock();self.witness.printer_module=fake
        self.assertTrue(self.witness.print_sheet(self.sid)['ok'])
        self.assertEqual(fake.print_label.call_args.kwargs['render_mode'],'qr')
        fake.reset_mock()
        report=os.path.join(os.path.dirname(__file__),'sample_data','witness_sample.txt')
        result,_=app_core.process_report(report,self.history,'POSTEK','P','F',witness_store=self.witness.store,printer_module=fake)
        self.assertEqual(result,'witness');self.assertEqual(fake.print_label.call_args.kwargs['render_mode'],'qr')

    def test_live_mode_and_elements_are_not_persisted_by_preview_print(self):
        fake = mock.Mock(); self.witness.printer_module = fake
        preview = self.bridge.preview('witness', sample_id=self.sid, render_mode='qr')
        self.assertEqual(preview['render_mode'], 'qr')
        self.assertTrue(self.bridge.print_current('witness', sample_id=self.sid, render_mode='qr')['ok'])
        self.assertEqual(fake.print_label.call_args.kwargs['render_mode'], 'qr')
        self.assertEqual(self.witness.store.get(self.sid)['render_mode'], 'text')

    def test_whole_label_mode_takes_priority_over_saved_elements(self):
        self.bridge.save_elements('witness', self.els, None, self.sid, 'W-1')
        self.assertFalse(self.bridge.preview('witness', sample_id=self.sid, render_mode='qr')['elements'])
        source = (UI.parent / 'Code' / 'printing.py').read_text(encoding='utf8')
        self.assertIn('parsed_els = _le.parse_elements(elements) if mode == _codes.MODE_TEXT else []', source)

    def test_live_mode_preview_print_and_commit_all_label_kinds(self):
        for kind in ('pass', 'fail', 'witness'):
            with self.subTest(kind=kind):
                kw = {'sample_id': self.sid} if kind == 'witness' else {}
                fake = mock.Mock()
                self.bridge.printer_module = fake
                self.witness.printer_module = fake
                self.assertEqual(self.bridge.preview(kind, render_mode='qr', **kw)['render_mode'], 'qr')
                self.assertTrue(self.bridge.print_current(kind, render_mode='qr', **kw)['ok'])
                self.assertEqual(fake.print_label.call_args.kwargs['render_mode'], 'qr')
                before = self.witness.store.get(self.sid)['render_mode'] if kind == 'witness' else self.history.get_kv(kind + '_render_mode', 'text')
                self.assertEqual(before, 'text')
                self.assertTrue(self.bridge.commit(kind, render_mode='barcode', **kw)['ok'])
                after = self.witness.store.get(self.sid)['render_mode'] if kind == 'witness' else self.history.get_kv(kind + '_render_mode', 'text')
                self.assertEqual(after, 'barcode')
                self.assertFalse(self.bridge.commit(kind, render_mode='invalid', **kw)['ok'])

    def test_witness_commands_are_unique_and_use_real_witness_values(self):
        import witness_bridge, templates_text
        entries = self.witness.list()['commands']
        tokens = [item['token'] for item in entries]
        self.assertEqual(len(tokens), len(set(tokens)))
        for token in ('{code}', '{title}', '{barcode}', '{date}', '{time}', '{USER}',
                      '{USER-CODE}', '{barcode,2,10}', '{date,short}', '{date,compact}',
                      '{time,short}', 'QR{{barcode}}', 'BARCODE{{barcode}}', 'R{90}'):
            self.assertIn(token, tokens)
        self.assertNotIn('{serial}', tokens)  # same part barcode as {barcode}
        ctx = witness_bridge.sheet_context('W-1', 'Board', user_code='42', username='ali', barcode='AB1234567890')
        for token in tokens:
            kind, inner, rotation = label_elements.parse_line_directive(token)
            if token == 'R{90}':
                self.assertEqual(rotation, 90)
            elif kind in ('qr', 'barcode'):
                self.assertEqual(templates_text.render_template(inner, ctx, variables=witness_bridge.SHEET_KEYS), 'AB1234567890')
            else:
                self.assertNotEqual(templates_text.render_template(token, ctx, variables=witness_bridge.SHEET_KEYS), token)

    def test_individual_font_and_style_survive_witness_all_print_paths(self):
        elements = [dict(id='line_1',type='text',text='{title}',font_px=21,style='bold',style_override=True),
                    dict(id='line_2',type='text',text='{code}',font_px=35,style='italic',style_override=True)]
        self.bridge.save_elements('witness', elements, None, self.sid, 'W-1')
        expected = [('bold',21),('italic',35)]
        preview = self.bridge.preview('witness', sample_id=self.sid, style='underline')
        self.assertEqual([(e['style'],e['font_px']) for e in preview['elements']], expected)
        fake = mock.Mock(); self.witness.printer_module = fake
        self.assertTrue(self.bridge.print_current('witness', sample_id=self.sid, style='underline', elements=elements)['ok'])
        self.assertEqual([(e['style'],e['font_px']) for e in fake.print_label.call_args.kwargs['elements']], expected)
        self.assertTrue(self.witness.print_sheet(self.sid)['ok'])
        self.assertEqual([(e['style'],e['font_px']) for e in fake.print_label.call_args.kwargs['elements']], expected)
        report=os.path.join(os.path.dirname(__file__),'sample_data','witness_sample.txt')
        result,_=app_core.process_report(report,self.history,'POSTEK','P','F',witness_store=self.witness.store,printer_module=fake)
        self.assertEqual(result, 'witness')
        self.assertEqual([(e['style'],e['font_px']) for e in fake.print_label.call_args.kwargs['elements']], expected)

    def test_copy_counts_are_independent_and_used_by_all_print_paths(self):
        other = self.witness.store.save({'code':'W-2','template':'other','copies':4})['sample']
        self.assertTrue(self.bridge.commit('witness',sample_id=self.sid,copies=3)['ok'])
        self.assertEqual(self.witness.store.get(self.sid)['copies'],3)
        self.assertEqual(self.witness.store.get(other['id'])['copies'],4)
        self.assertEqual(self.witness.store.copy(self.sid)['sample']['copies'],3)
        fake=mock.Mock(); self.witness.printer_module=fake
        self.assertTrue(self.witness.print_sheet(self.sid)['ok']); self.assertEqual(fake.print_label.call_count,3)
        fake.reset_mock(); self.assertTrue(self.bridge.print_current('witness',sample_id=self.sid,copies=2)['ok'])
        self.assertEqual(fake.print_label.call_count,2);self.assertEqual(self.witness.store.get(self.sid)['copies'],3)
        fake.reset_mock(); report=os.path.join(os.path.dirname(__file__),'sample_data','witness_sample.txt')
        result,_=app_core.process_report(report,self.history,'POSTEK','P','F',witness_store=self.witness.store,printer_module=fake)
        self.assertEqual(result,'witness');self.assertEqual(fake.print_label.call_count,3)
        self.assertFalse(self.bridge.commit('witness',sample_id=self.sid,copies=0)['ok'])

    def test_pass_fail_copies_apply_to_manual_preview_and_automatic_print(self):
        fake=mock.Mock(); self.bridge.printer_module=fake;self.main.printer_module=fake
        for kind, copies in (('pass',3),('fail',2)):
            self.assertTrue(self.bridge.commit(kind,copies=copies)['ok'])
            self.assertEqual(self.history.get_kv(kind+'_copies'),str(copies))
            fake.reset_mock();self.assertTrue(self.main.print_test(kind)['ok']);self.assertEqual(fake.print_label.call_count,copies)
            fake.reset_mock();self.assertTrue(self.bridge.print_current(kind,copies=4)['ok']);self.assertEqual(fake.print_label.call_count,4)
            self.assertEqual(self.history.get_kv(kind+'_copies'),str(copies))
        report=os.path.join(os.path.dirname(__file__),'sample_data','pass_sample.txt')
        self.assertTrue(os.path.isfile(report))
        fake.reset_mock();result,_=app_core.process_report(report,self.history,'POSTEK','P','F',printer_module=fake)
        self.assertEqual(result,'printed');self.assertEqual(fake.print_label.call_count,3)
        report=os.path.join(os.path.dirname(__file__),'sample_data','fail_sample.txt')
        fake.reset_mock();result,_=app_core.process_report(report,self.history,'POSTEK','P','F',printer_module=fake)
        self.assertEqual(result,'printed');self.assertEqual(fake.print_label.call_count,2)

    def test_partial_failure_is_reported_without_repeating_completed_pass(self):
        import printing
        self.assertTrue(self.bridge.commit('pass',copies=3)['ok'])
        fake=mock.Mock(); fake.print_label.side_effect=[None,RuntimeError('paper jam')]
        report=os.path.join(os.path.dirname(__file__),'sample_data','pass_sample.txt')
        result,parsed=app_core.process_report(report,self.history,'POSTEK','P','F',printer_module=fake)
        self.assertIn('1', parsed['print_error']); self.assertEqual(result,'failed'); self.assertEqual(fake.print_label.call_count,2)
        fake.reset_mock();result,_=app_core.process_report(report,self.history,'POSTEK','P','F',printer_module=fake)
        self.assertEqual(result,'duplicate');self.assertEqual(fake.print_label.call_count,0)
        with self.assertRaisesRegex(ValueError,'تعداد'):
            printing.parse_copies('101')

    def test_existing_database_upgrade_preserves_samples(self):
        import sqlite3
        from witness_store import WitnessStore
        path=os.path.join(self.tmp.name,'old.db')
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE witness_samples(id INTEGER PRIMARY KEY, code TEXT, template TEXT, title TEXT, font_px TEXT, offset_x_mm TEXT, offset_y_mm TEXT, part_barcode TEXT, style TEXT, created_at TEXT, updated_at TEXT)")
            db.execute("INSERT INTO witness_samples VALUES(1,'OLD','original','name','','3','2','BC','bold','old','old')")
        store=WitnessStore(path); row=store.get(1)
        self.assertEqual((row['template'],row['offset_x_mm'],row['elements'],row['render_mode'],row['copies']),('original','3','','text',1))
        self.assertEqual((row['print_on_pass'], row['print_on_fail']), (1, 1))

    def test_witness_variables_and_multiline_qr_stay_live_after_move(self):
        template='QR{\n{code}\n{barcode}\n}\n{title}'
        self.witness.store.save({'id':self.sid,'code':'W-1','title':'Board','template':template,'part_barcode':'SN-2601-0042'})
        preview=self.bridge.preview('witness',sample_id=self.sid)
        self.assertEqual(preview['elements'][0]['rendered_text'],'W-1\nSN-2601-0042')
        moved=preview['elements'];moved[0]['x_mm']=4
        self.bridge.save_elements('witness',moved,None,self.sid,'W-1')
        reopened=self.bridge.preview('witness',sample_id=self.sid)
        self.assertEqual((reopened['elements'][0]['rendered_text'],reopened['elements'][0]['x_mm']),('W-1\nSN-2601-0042',4))
        fake=mock.Mock();self.witness.printer_module=fake;self.assertTrue(self.witness.print_sheet(self.sid)['ok'])
        self.assertEqual((fake.print_label.call_args.kwargs['elements'][0]['text'],fake.print_label.call_args.kwargs['elements'][0]['x_mm']),('W-1\nSN-2601-0042',4))

    def test_gdi_selects_whole_qr_instead_of_elements_or_directives(self):
        import printing, codes
        printer = mock.Mock(); printer.GetDefaultPrinter.return_value = 'POSTEK'
        ui = mock.Mock(); dc = ui.CreateDC.return_value
        dc.GetDeviceCaps.return_value = 320
        with mock.patch.object(printing, '_load_win32', return_value=(printer, ui, mock.Mock())), \
             mock.patch.object(printing, 'create_label_font', return_value=(None, [])), \
             mock.patch.object(printing, 'debug_log'), \
             mock.patch.object(codes, 'draw_code_on_dc') as draw_code, \
             mock.patch.object(label_elements, 'draw_elements_on_dc') as draw_elements:
            printing.print_label('POSTEK', 'QR{hello}', render_mode='qr', elements=self.els)
        draw_code.assert_called_once()
        draw_elements.assert_not_called()

    def test_ui_exposes_witness_designer_and_print_mode(self):
        html=(UI/'index.html').read_text(encoding='utf8');js=(UI/'app.js').read_text(encoding='utf8')
        self.assertIn('id="mode-witness"',html)
        self.assertIn('id="wit-print-pass"', html)
        self.assertIn('id="wit-print-fail"', html)
        self.assertIn("print_on_pass: $('wit-print-pass').checked", js)
        self.assertIn("print_on_fail: $('wit-print-fail').checked", js)
        self.assertNotIn("if (POS.kind === 'witness') return false;",js)
        self.assertNotIn("if (POS.kind === 'witness') wrap.style.pointerEvents = 'none';",js)

if __name__ == '__main__': unittest.main()
