"""Regression tests for pywin32 DEVMODE objects, without Windows or a printer."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'Code'))
import printing


class TestPyDevmode(unittest.TestCase):
    def setUp(self):
        self.dm = SimpleNamespace(PaperSize=1, PaperWidth=999, PaperLength=888,
                                  Fields=0x400, DriverExtra=b'private')
        self.win = Mock()
        self.win.OpenPrinter.return_value = 'handle'
        self.win.GetPrinter.return_value = {'pDevMode': self.dm}
        self.load = patch.object(printing, '_load_win32', return_value=(self.win, Mock(), Mock()))
        self.platform = patch.object(printing.sys, 'platform', 'win32')
        self.load.start()
        self.platform.start()
        self.addCleanup(self.load.stop)
        self.addCleanup(self.platform.stop)

    def test_print_job_accepts_object_devmode(self):
        patched, level = printing._build_custom_devmode_buffer('POSTEK', 16, 10)
        self.assertIs(patched, self.dm)
        self.assertEqual(level, 8)
        self.assertEqual((patched.PaperSize, patched.PaperWidth, patched.PaperLength), (256, 160, 100))
        self.assertEqual(patched.DriverExtra, b'private')
        self.assertTrue(patched.Fields & printing.DM_PAPERWIDTH)
        self.assertIs(self.win.SetPrinter.call_args.args[2]['pDevMode'], self.dm)
        self.win.ClosePrinter.assert_called_once_with('handle')

    def test_settings_accepts_object_devmode(self):
        self.assertEqual(printing.set_custom_paper_size('POSTEK', 16, 10), 8)
        self.assertEqual((self.dm.PaperWidth, self.dm.PaperLength), (160, 100))
        self.assertIs(self.win.SetPrinter.call_args.args[2]['pDevMode'], self.dm)

    def test_no_devmode_reports_useful_error(self):
        self.win.GetPrinter.return_value = {'pDevMode': None}
        with self.assertRaisesRegex(RuntimeError, 'DEVMODE') as ctx:
            printing._build_custom_devmode_buffer('POSTEK', 16, 10)
        self.assertNotIn('None', str(ctx.exception))


if __name__ == '__main__':
    unittest.main()
