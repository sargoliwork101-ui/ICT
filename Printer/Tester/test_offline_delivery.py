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

    def test_webview2_auto_download_inside_build_all(self):
        self.assertFalse((ROOT / 'Packaging' / 'Download-WebView2.bat').exists())
        bat = (ROOT / 'Build-All.bat').read_text(encoding='utf-8')
        self.assertIn('call :ensure_webview2', bat)
        self.assertIn('https://go.microsoft.com/fwlink/?linkid=2124701', bat)
        self.assertIn('WebView2RuntimeInstallerX64.exe.part', bat)
        self.assertIn('curl.exe -fL -C -', bat)
        self.assertIn('MAX_TRIES=5', bat)
        self.assertIn('choice /c YN /n /m "Try downloading again?', bat)
        self.assertIn(':wv2_start_attempts', bat)
        self.assertIn('Progress was saved at %WV2_TMP%', bat)
        self.assertIn('52428800', bat)
        self.assertIn('Get-AuthenticodeSignature', bat)
        self.assertIn('Microsoft Corporation', bat)
        self.assertIn('move /y "%WV2_TMP%" "%WV2_OUT%"', bat)
        inst = (ROOT / 'Build-Installer.bat').read_text(encoding='utf-8')
        self.assertIn('Build-All.bat', inst)

    def test_build_all_writes_fresh_log_next_to_it(self):
        bat = (ROOT / 'Build-All.bat').read_text(encoding='utf-8')
        self.assertIn('Build-All.log', bat)
        self.assertIn('if /i "%~1"=="--log" goto :main', bat)
        self.assertIn('> "%LOG%" echo', bat)
        self.assertNotIn('Tee-Object', bat)
        self.assertIn('call "%SELF%" --log >> "%LOG%" 2>&1', bat)
        self.assertIn('type "%LOG%"', bat)
        self.assertIn('>CON', bat)
        gitignore = (ROOT.parent / '.gitignore').read_text(encoding='utf-8')
        self.assertIn('Printer/Build-All.log', gitignore)

    def test_build_all_skips_unchanged_cleans_dist_and_times_stages(self):
        bat = (ROOT / 'Build-All.bat').read_text(encoding='utf-8')
        self.assertIn('.build-hash', bat)
        self.assertIn('certutil -hashfile', bat)
        self.assertIn('Nothing changed since last build', bat)
        self.assertIn('rmdir /s /q "dist"', bat)
        self.assertIn('Stopwatch', bat)
        self.assertIn('took %%D seconds', bat)
        gitignore = (ROOT.parent / '.gitignore').read_text(encoding='utf-8')
        self.assertIn('Printer/.build-hash', gitignore)

if __name__ == '__main__':
    unittest.main()
