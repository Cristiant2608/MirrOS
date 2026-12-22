from importlib.metadata import PackageNotFoundError
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from mirros._versions import MOBILE_VERSION
from mirros.diagnostics import collect_report, run_doctor_checks, write_report


class DiagnosticTests(unittest.TestCase):
    def test_default_report_never_queries_usb_or_exports_environment_and_paths(self):
        with patch('mirros.device.list_connected_devices') as discover, \
             patch.dict(os.environ, {'WAYLAND_DISPLAY':'private-display', 'SECRET':'secret-fixture'}), \
             patch('mirros.diagnostics.shutil.which', return_value='/home/private-user/tool'):
            report = collect_report()
        discover.assert_not_called()
        exported = json.dumps(report)
        for private in ('private-display', 'secret-fixture', 'private-user'):
            self.assertNotIn(private, exported)
        self.assertIs(report['desktop']['wayland'], True)
        self.assertEqual(report['usb'], {'status':'not_probed'})

    def test_usb_exports_only_count_and_discards_exception_details(self):
        with patch('mirros.device.list_connected_devices', return_value=['private-serial']):
            report = collect_report(True)
        self.assertEqual(report['usb'], {'status':'ok', 'device_count':1})
        self.assertNotIn('private-serial', json.dumps(report))
        with patch('mirros.device.list_connected_devices', side_effect=RuntimeError('/home/private-serial')):
            report = collect_report(True)
        self.assertEqual(report['usb'], {'status':'unavailable'})
        self.assertNotIn('private-serial', json.dumps(report))

    def test_output_is_private_and_cannot_replace_an_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'report.json'
            write_report({'schema_version':1}, path)
            self.assertEqual(json.loads(path.read_text()), {'schema_version':1})
            if os.name != 'nt':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                write_report({'replacement':True}, path)
            self.assertEqual(json.loads(path.read_text()), {'schema_version':1})

    def test_recent_errors_allowlist_and_bound_history(self):
        from mirros.diagnostics import clear_diagnostic_errors, record_diagnostic_error
        clear_diagnostic_errors()
        self.addCleanup(clear_diagnostic_errors)
        record_diagnostic_error('/home/private-user/secret-udid')
        for _ in range(25):
            record_diagnostic_error('transport_closed')
        report = collect_report()
        self.assertEqual(len(report['recent_errors']), 20)
        self.assertTrue(all(item['code'] == 'transport_closed' for item in report['recent_errors']))
        self.assertNotIn('private-user', json.dumps(report))


class LegacyDiagnosticTests(unittest.TestCase):
    def run_diagnostic(self, **discovery):
        import contextlib
        import io
        from mirros.runner import run_mirros
        output = io.StringIO()
        with patch('mirros.runner.find_browser', return_value='/home/private-user/chromium'), \
             patch('mirros.runner.shutil.which', return_value='/home/private-user/chromium'), \
             patch('mirros.runner.check_usbmuxd_socket', return_value=True), \
             patch('mirros.runner.list_connected_devices', **discovery), \
             contextlib.redirect_stdout(output):
            code = run_mirros(diagnose=True)
        return code, output.getvalue()

    def test_legacy_diagnose_reports_count_without_serial_or_browser_path(self):
        code, text = self.run_diagnostic(return_value=['private-serial'])
        self.assertEqual(code, 0)
        self.assertIn('USB Devices: 1', text)
        self.assertNotIn('private-serial', text)
        self.assertNotIn('private-user', text)

    def test_legacy_diagnose_discards_sensitive_exception_message(self):
        code, text = self.run_diagnostic(side_effect=RuntimeError('private-serial /home/private-user'))
        self.assertEqual(code, 1)
        self.assertIn('RuntimeError', text)
        self.assertNotIn('private-serial', text)
        self.assertNotIn('private-user', text)


class DoctorCheckTests(unittest.TestCase):
    def _assert_valid_schema(self, checks):
        self.assertIsInstance(checks, list)
        self.assertGreater(len(checks), 0)
        for check in checks:
            self.assertEqual(set(check.keys()), {'id', 'status', 'summary', 'fix'})
            self.assertIsInstance(check['id'], str)
            self.assertIn(check['status'], {'ok', 'warn', 'error'})
            self.assertIsInstance(check['summary'], str)
            self.assertTrue(check['summary'])
            if check['status'] == 'ok':
                self.assertIsNone(check['fix'])
            else:
                self.assertIsInstance(check['fix'], str)
                self.assertTrue(check['fix'])

    def test_linux_all_healthy(self):
        fake_sock = MagicMock()
        fake_sock.__enter__.return_value = fake_sock
        with patch('mirros.diagnostics.sys.platform', 'linux'), \
             patch('mirros.diagnostics.sys.version_info', (3, 12, 3)), \
             patch('mirros.diagnostics.version', return_value=MOBILE_VERSION), \
             patch('mirros.diagnostics.os.path.exists', side_effect=lambda p: p == '/var/run/usbmuxd'), \
             patch('mirros.diagnostics.socket.AF_UNIX', 1, create=True), \
             patch('mirros.diagnostics.socket.socket', return_value=fake_sock), \
             patch('mirros.diagnostics.shutil.which', return_value='/usr/bin/tool'), \
             patch.dict(os.environ, {'WAYLAND_DISPLAY': 'wayland-0'}, clear=False):
            checks = run_doctor_checks()

        self._assert_valid_schema(checks)
        by_id = {c['id']: c for c in checks}
        self.assertEqual(
            set(by_id.keys()),
            {'python', 'pymobiledevice3', 'usbmuxd', 'gstreamer', 'uxplay', 'bluez', 'clipboard'},
        )
        for check in checks:
            self.assertEqual(check['status'], 'ok', msg=check)
            self.assertIsNone(check['fix'])
        fake_sock.settimeout.assert_called_once_with(1.0)
        fake_sock.connect.assert_called_once_with('/var/run/usbmuxd')

    def test_python_below_minimum_reports_error_with_platform_fix(self):
        with patch('mirros.diagnostics.sys.platform', 'linux'), \
             patch('mirros.diagnostics.sys.version_info', (3, 9, 18)), \
             patch('mirros.diagnostics.version', return_value=MOBILE_VERSION), \
             patch('mirros.diagnostics._check_usbmuxd_available', return_value=True), \
             patch('mirros.diagnostics.shutil.which', return_value='/usr/bin/tool'):
            linux_checks = {c['id']: c for c in run_doctor_checks()}

        self.assertEqual(linux_checks['python']['status'], 'error')
        self.assertIn('3.9.18', linux_checks['python']['summary'])
        self.assertIn('package manager', linux_checks['python']['fix'])

        with patch('mirros.diagnostics.sys.platform', 'win32'), \
             patch('mirros.diagnostics.sys.version_info', (3, 9, 18)), \
             patch('mirros.diagnostics.version', return_value=MOBILE_VERSION), \
             patch('mirros.diagnostics._check_usbmuxd_available', return_value=True), \
             patch('mirros.diagnostics.shutil.which', return_value='C:/tool.exe'):
            win_checks = {c['id']: c for c in run_doctor_checks()}

        self.assertEqual(win_checks['python']['status'], 'error')
        self.assertIn('winget', win_checks['python']['fix'])

    def test_pymobiledevice3_missing_and_mismatch(self):
        with patch('mirros.diagnostics.sys.platform', 'linux'), \
             patch('mirros.diagnostics.version', side_effect=PackageNotFoundError('pymobiledevice3')), \
             patch('mirros.diagnostics._check_usbmuxd_available', return_value=True), \
             patch('mirros.diagnostics.shutil.which', return_value='/usr/bin/tool'):
            missing = {c['id']: c for c in run_doctor_checks()}['pymobiledevice3']

        self.assertEqual(missing['status'], 'error')
        self.assertIn(f'pip install pymobiledevice3=={MOBILE_VERSION}', missing['fix'])

        with patch('mirros.diagnostics.sys.platform', 'linux'), \
             patch('mirros.diagnostics.version', return_value='0.0.1'), \
             patch('mirros.diagnostics._check_usbmuxd_available', return_value=True), \
             patch('mirros.diagnostics.shutil.which', return_value='/usr/bin/tool'):
            mismatch = {c['id']: c for c in run_doctor_checks()}['pymobiledevice3']

        self.assertEqual(mismatch['status'], 'error')
        self.assertIn('0.0.1', mismatch['summary'])
        self.assertIn(f'--force-reinstall pymobiledevice3=={MOBILE_VERSION}', mismatch['fix'])

    def test_usbmuxd_linux_unavailable(self):
        with patch('mirros.diagnostics.sys.platform', 'linux'), \
             patch('mirros.diagnostics.version', return_value=MOBILE_VERSION), \
             patch('mirros.diagnostics.os.path.exists', return_value=False), \
             patch('mirros.diagnostics.shutil.which', return_value='/usr/bin/tool'):
            checks = run_doctor_checks()

        self._assert_valid_schema(checks)
        mux = {c['id']: c for c in checks}['usbmuxd']
        self.assertEqual(mux['status'], 'error')
        self.assertIn('systemctl', mux['fix'])

    def test_usbmuxd_windows_reachable_and_unavailable(self):
        fake_conn = MagicMock()
        fake_conn.__enter__.return_value = fake_conn
        with patch('mirros.diagnostics.sys.platform', 'win32'), \
             patch('mirros.diagnostics.version', return_value=MOBILE_VERSION), \
             patch('mirros.diagnostics.socket.create_connection', return_value=fake_conn) as create_conn, \
             patch('mirros.diagnostics.shutil.which', return_value='C:/tool.exe'):
            ok_checks = run_doctor_checks()

        self._assert_valid_schema(ok_checks)
        ok_by_id = {c['id']: c for c in ok_checks}
        self.assertEqual(ok_by_id['usbmuxd']['status'], 'ok')
        self.assertNotIn('bluez', ok_by_id)
        self.assertNotIn('clipboard', ok_by_id)
        create_conn.assert_called_once_with(('127.0.0.1', 27015), timeout=1.0)

        with patch('mirros.diagnostics.sys.platform', 'win32'), \
             patch('mirros.diagnostics.version', return_value=MOBILE_VERSION), \
             patch('mirros.diagnostics.socket.create_connection', side_effect=OSError('refused')), \
             patch('mirros.diagnostics.shutil.which', return_value=None):
            err_checks = run_doctor_checks()

        self._assert_valid_schema(err_checks)
        err_by_id = {c['id']: c for c in err_checks}
        self.assertEqual(err_by_id['usbmuxd']['status'], 'error')
        self.assertIn('Apple Mobile Device Service', err_by_id['usbmuxd']['fix'])
        self.assertEqual(err_by_id['gstreamer']['status'], 'warn')
        self.assertEqual(err_by_id['uxplay']['status'], 'warn')

    def test_linux_optional_tools_missing_are_non_blocking_warnings(self):
        with patch('mirros.diagnostics.sys.platform', 'linux'), \
             patch('mirros.diagnostics.version', return_value=MOBILE_VERSION), \
             patch('mirros.diagnostics._check_usbmuxd_available', return_value=True), \
             patch('mirros.diagnostics.shutil.which', return_value=None), \
             patch.dict(os.environ, {'WAYLAND_DISPLAY': ''}, clear=False):
            checks = run_doctor_checks()

        self._assert_valid_schema(checks)
        by_id = {c['id']: c for c in checks}
        for opt_id in ('gstreamer', 'uxplay', 'bluez', 'clipboard'):
            self.assertEqual(by_id[opt_id]['status'], 'warn', msg=by_id[opt_id])
            self.assertTrue(by_id[opt_id]['fix'])

    def test_linux_clipboard_wayland_and_x11_modes(self):
        def which_only_xclip(name):
            return '/usr/bin/xclip' if name == 'xclip' else None

        with patch('mirros.diagnostics.sys.platform', 'linux'), \
             patch('mirros.diagnostics.version', return_value=MOBILE_VERSION), \
             patch('mirros.diagnostics._check_usbmuxd_available', return_value=True), \
             patch('mirros.diagnostics.shutil.which', side_effect=which_only_xclip), \
             patch.dict(os.environ, {'WAYLAND_DISPLAY': 'private-wayland-socket'}, clear=False):
            wayland_clip = {c['id']: c for c in run_doctor_checks()}['clipboard']

        self.assertEqual(wayland_clip['status'], 'warn')
        self.assertIn('wl-clipboard', wayland_clip['fix'])
        self.assertNotIn('private-wayland-socket', json.dumps(wayland_clip))

        with patch('mirros.diagnostics.sys.platform', 'linux'), \
             patch('mirros.diagnostics.version', return_value=MOBILE_VERSION), \
             patch('mirros.diagnostics._check_usbmuxd_available', return_value=True), \
             patch('mirros.diagnostics.shutil.which', side_effect=which_only_xclip), \
             patch.dict(os.environ, {'WAYLAND_DISPLAY': ''}, clear=False):
            x11_clip = {c['id']: c for c in run_doctor_checks()}['clipboard']

        self.assertEqual(x11_clip['status'], 'ok')
        self.assertIsNone(x11_clip['fix'])

    def test_collect_report_includes_doctor_without_leaking_paths(self):
        with patch('mirros.diagnostics.sys.platform', 'linux'), \
             patch('mirros.diagnostics._check_usbmuxd_available', return_value=True), \
             patch('mirros.diagnostics.shutil.which', return_value='/home/private-user/bin/tool'), \
             patch.dict(os.environ, {'WAYLAND_DISPLAY': 'private-wayland'}, clear=False):
            report = collect_report()

        self.assertIn('doctor', report)
        self._assert_valid_schema(report['doctor'])
        serialized = json.dumps(report)
        self.assertNotIn('private-user', serialized)
        self.assertNotIn('private-wayland', serialized)
