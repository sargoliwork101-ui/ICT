"""Offline distribution and first-run database regression tests."""
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'Code'))
import desktop_api

class OfflineDeliveryTest(unittest.TestCase):
    def test_fresh_database_login_and_existing_password_survives(self):
        with tempfile.TemporaryDirectory() as temp:
            path = os.path.join(temp, 'nested', 'ict_printer.db')
            api = desktop_api.DesktopApi(path)
            self.assertTrue(api.database['created'])
            self.assertTrue(api.login('admin', 'admin')['ok'])
            api._store.set_password('admin', 'newpass')
            api.shutdown()
            existing = desktop_api.DesktopApi(path)
            self.assertFalse(existing.database['created'])
            self.assertFalse(existing.login('admin', 'admin')['ok'])
            self.assertTrue(existing.login('admin', 'newpass')['ok'])
            existing.shutdown()

    def test_database_failure_is_explicit_and_does_not_continue(self):
        with mock.patch.object(desktop_api.db_setup, 'ensure_database', return_value={'ok': False, 'message': 'permission denied'}), \
             mock.patch.object(desktop_api.storage, 'PrintHistory') as history:
            with self.assertRaisesRegex(RuntimeError, 'permission denied'):
                desktop_api.DesktopApi('/not-writable/test.db')
            history.assert_not_called()

    def test_combined_builder_checks_both_stages_and_offline_runtime(self):
        bat = (ROOT / 'Build-All.bat').read_text(encoding='utf-8')
        self.assertIn('WebView2RuntimeInstallerX64.exe', bat)
        self.assertIn('call "Build-Exe.bat"', bat)
        self.assertIn('call "Build-Installer.bat"', bat)
        self.assertGreaterEqual(bat.count('if errorlevel 1'), 2)
        setup = (ROOT / 'Packaging' / 'ICTPrinter.iss').read_text(encoding='utf-8')
        self.assertIn('WebView2RuntimeInstallerX64.exe', setup)
        self.assertIn('ewWaitUntilTerminated', setup)
        self.assertIn('Check: CanLaunchApp', setup)
        self.assertIn('Result := RuntimeInstallSucceeded', setup)
        self.assertIn('ResultCode = 0', setup)

    def test_offline_wheels_include_explicit_pythonnet(self):
        bat = (ROOT / 'Packaging' / 'Download-Offline-Deps.bat').read_text(encoding='utf-8')
        self.assertIn('pythonnet', bat)
        self.assertIn('--only-binary=:all:', bat)

    def test_webview2_auto_download_helper_and_wiring(self):
        helper = (ROOT / 'Packaging' / 'Download-WebView2.bat').read_text(encoding='utf-8')
        self.assertIn('https://go.microsoft.com/fwlink/?linkid=2124701', helper)
        self.assertIn('WebView2RuntimeInstallerX64.exe.part', helper)
        self.assertIn('curl.exe -fL -C -', helper)
        self.assertIn('MAX_TRIES=5', helper)
        self.assertIn('choice /c YN /n /m "Try downloading again?', helper)
        self.assertIn(':start_attempts', helper)
        self.assertIn('Progress was saved at %WV2_TMP%', helper)
        self.assertIn('52428800', helper)
        self.assertIn('Get-AuthenticodeSignature', helper)
        self.assertIn('Microsoft Corporation', helper)
        self.assertIn('--no-pause', helper)
        self.assertIn('move /y "%WV2_TMP%" "%WV2_OUT%"', helper)
        for name in ('Build-All.bat', 'Build-Installer.bat'):
            bat = (ROOT / name).read_text(encoding='utf-8')
            self.assertIn('call "Packaging\\Download-WebView2.bat" --no-pause', bat)
            self.assertIn('if errorlevel 1', bat)

if __name__ == '__main__':
    unittest.main()
