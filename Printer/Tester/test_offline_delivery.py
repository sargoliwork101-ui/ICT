"""Offline distribution and first-run database regression tests."""
import os
import pathlib
import subprocess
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

    def test_combined_build_disables_all_nested_pauses(self):
        bat = (ROOT / 'Build-All.bat').read_text(encoding='utf-8')
        self.assertIn('call "Build-Exe.bat" --no-pause', bat)
        self.assertIn('call "Build-Installer.bat" --no-pause', bat)
        for name in ('Build-Exe.bat', 'Build-Installer.bat'):
            script = (ROOT / name).read_text(encoding='utf-8')
            pauses = [line.strip().lower() for line in script.splitlines()
                      if line.strip().lower().endswith('pause')]
            self.assertTrue(pauses, name)
            for line in pauses:
                self.assertEqual(line, 'if /i not "%~1"=="--no-pause" pause', name)
        installer = (ROOT / 'Build-Installer.bat').read_text(encoding='utf-8')
        self.assertIn('call "Build-Exe.bat" %1', installer)

    @unittest.skipUnless(os.name == 'nt', 'requires Windows cmd.exe')
    def test_nested_build_scripts_finish_without_input_on_windows(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = pathlib.Path(temp)
            # Batch-file stubs need CALL; real Python and ISCC are executables.
            for name in ('Build-Exe.bat', 'Build-Installer.bat'):
                script = (ROOT / name).read_text(encoding='utf-8')
                script = script.replace('python -', 'call python -')
                script = script.replace('"%ISCC%" "Packaging', 'call "%ISCC%" "Packaging')
                (folder / name).write_bytes(script.replace('\n', '\r\n').encode('utf-8'))
            (folder / 'Packaging').mkdir()
            (folder / 'Packaging' / 'WebView2RuntimeInstallerX64.exe').touch()
            (folder / 'python.cmd').write_bytes((
                '@echo off\r\n'
                'if "%FAIL_PYINSTALLER%"=="1" if "%~2"=="PyInstaller" exit /b 1\r\n'
                'if "%~2"=="PyInstaller" if not exist dist mkdir dist\r\n'
                'if "%~2"=="PyInstaller" echo exe>dist\\ICTPrinter.exe\r\n'
                'exit /b 0\r\n').encode('ascii'))
            (folder / 'ISCC.cmd').write_bytes(
                b'@echo off\r\nif "%FAIL_ISCC%"=="1" exit /b 1\r\nexit /b 0\r\n')
            env = os.environ.copy()
            env['PATH'] = temp + os.pathsep + env.get('PATH', '')
            for key in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
                env[key] = temp
            for script, fail_var, expected in (
                ('Build-Exe.bat', None, 0),
                ('Build-Exe.bat', 'FAIL_PYINSTALLER', 1),
                ('Build-Installer.bat', None, 0),
                ('Build-Installer.bat', 'FAIL_ISCC', 1),
                ('Build-Installer.bat', 'FAIL_PYINSTALLER', 1),
            ):
                with self.subTest(script=script, fail_var=fail_var):
                    if script == 'Build-Installer.bat' and fail_var == 'FAIL_PYINSTALLER':
                        (folder / 'dist' / 'ICTPrinter.exe').unlink(missing_ok=True)
                    case_env = env.copy()
                    if fail_var:
                        case_env[fail_var] = '1'
                    result = subprocess.run(
                        ['cmd.exe', '/d', '/c', 'call', script, '--no-pause'],
                        cwd=folder, env=case_env, stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
                    self.assertEqual(result.returncode, expected, result.stdout)
                    self.assertNotIn(b'Press any key', result.stdout)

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
