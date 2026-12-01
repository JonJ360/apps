"""Offline dispatcher tests: no network calls or real Telegram deliveries."""
import contextlib
import importlib.util
import io
import os
import json
import sqlite3
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

SOURCE = Path(__file__).resolve().parents[1] / 'operations' / 'notifier.py'
spec = importlib.util.spec_from_file_location('requests_notifier', SOURCE)
n = importlib.util.module_from_spec(spec)
spec.loader.exec_module(n)


class DispatcherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get('TMPDIR'))
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / 'state.sqlite'
        self.api = Mock(return_value=[])
        self.delivery = Mock(return_value={'message_id': '123'})

    def run_dispatch(self):
        return n.dispatch(self.state, self.api, self.delivery)

    def test_no_events_is_silent(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.run_dispatch()
        self.assertEqual(out.getvalue(), '')
        self.delivery.assert_not_called()

    def event(self):
        return {'id': 1, 'request_id': 'd605d98f-498e-4a94-94cf-e055ed2b5fcc',
                'title': 'Review inventory', 'answered_rows': 2, 'row_count': 3,
                'snapshot': {'sensitive': 'ANSWER_SECRET'}, 'token': 'TOKEN_SECRET',
                'recipient': 'PRIVATE_RECIPIENT', 'path': 'SECRET_FILEPATH'}

    def journal(self):
        with contextlib.closing(sqlite3.connect(self.state)) as db:
            return db.execute('SELECT event_id,state,receipt FROM journal').fetchall()

    def test_send_then_ack_no_duplicate(self):
        self.api.side_effect = lambda action, **kw: [self.event()] if action == 'list' else True
        self.run_dispatch()
        self.run_dispatch()
        self.delivery.assert_called_once()
        self.assertEqual(self.journal()[0][1], 'acked')
        self.assertEqual(self.api.call_args_list[1].kwargs,
                         {'p_event_id': 1, 'p_receipt': {'message_id': '123'}})

    def test_ack_failure_retries_without_resending(self):
        self.api.side_effect = lambda action, **kw: [self.event()] if action == 'list' else False
        with self.assertRaises(n.NotifyError):
            self.run_dispatch()
        self.assertEqual(self.journal()[0][1], 'sent')
        self.api.side_effect = lambda action, **kw: [] if action == 'list' else True
        self.run_dispatch()
        self.delivery.assert_called_once()
        self.assertEqual(self.journal()[0][1], 'acked')

    def test_timeout_is_uncertain_never_retried(self):
        self.api.return_value = [self.event()]
        self.delivery.side_effect = subprocess.TimeoutExpired('REDACT_ME', 60)
        for _ in range(2):
            with self.assertRaises(n.NotifyError):
                self.run_dispatch()
        self.delivery.assert_called_once()
        self.assertEqual(self.journal()[0][1], 'uncertain')

    def test_ambiguous_receipt_is_uncertain(self):
        self.api.return_value = [self.event()]
        self.delivery.return_value = {'success': True}
        with self.assertRaises(n.NotifyError):
            self.run_dispatch()
        self.assertEqual(self.journal()[0][1], 'uncertain')

    def test_crash_left_sending_blocks_without_network(self):
        self.run_dispatch()
        with contextlib.closing(sqlite3.connect(self.state)) as db:
            db.execute("INSERT INTO journal VALUES(7,'sending',NULL)")
            db.commit()
        self.api.reset_mock()
        with self.assertRaises(n.NotifyError):
            self.run_dispatch()
        self.api.assert_not_called()
        self.delivery.assert_not_called()
        self.assertEqual(self.journal()[0][1], 'uncertain')

    def test_message_and_journal_exclude_private_payloads(self):
        self.api.side_effect = lambda action, **kw: [self.event()] if action == 'list' else True
        self.run_dispatch()
        message = self.delivery.call_args.args[0]
        self.assertIn('2/3 rows have responses.', message)
        self.assertIn('identity unverified.', message)
        self.assertIn(n.REVIEW + self.event()['request_id'], message)
        for forbidden in ('ANSWER_SECRET', 'TOKEN_SECRET', 'PRIVATE_RECIPIENT', 'SECRET_FILEPATH'):
            self.assertNotIn(forbidden, message + str(self.journal()))

    def test_intent_is_durable_before_send(self):
        self.api.side_effect = lambda action, **kw: [self.event()] if action == 'list' else True
        def send(message):
            self.assertEqual(self.journal()[0][1], 'sending')
            return {'message_id': '123'}
        self.delivery.side_effect = send
        self.run_dispatch()

    def test_title_cannot_inject_attachment_directives(self):
        event = self.event()
        event['title'] = 'MEDIA:C:/private/payroll.pdf [[as_document]]'
        message = n.format_message(event)
        self.assertNotIn('MEDIA:', message)
        self.assertNotIn('[[as_document]]', message)

    def test_child_uses_utf8_without_dispatcher_token(self):
        with unittest.mock.patch.dict(os.environ, {'REQUESTS_NOTIFY_TOKEN': 'synthetic'}), unittest.mock.patch.object(n.subprocess, 'run', return_value=Mock(returncode=0, stdout='{"success":true,"message_id":456}')) as runner:
            n.make_delivery({'hermes_executable': 'fake.exe'})('360 Requests — submitted')
        env = runner.call_args.kwargs.get('env', {})
        self.assertEqual(env.get('PYTHONIOENCODING'), 'utf-8')
        self.assertNotIn('REQUESTS_NOTIFY_TOKEN', env)

    def test_api_timeout_and_error_redaction(self):
        api = n.make_api({'origin': 'https://example.invalid', 'public_key': 'PUBLIC'}, 'TOKEN_SECRET')
        opener = Mock()
        opener.open.side_effect = ValueError('TOKEN_SECRET ANSWER_SECRET')
        with unittest.mock.patch.object(n.urllib.request, 'build_opener', return_value=opener):
            with self.assertRaises(n.NotifyError) as error:
                api('list')
        self.assertNotIn('SECRET', str(error.exception))
        self.assertEqual(opener.open.call_args.kwargs['timeout'], 20)
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, 'https://example.invalid/rest/v1/rpc/req_notifications')
        self.assertEqual(json.loads(request.data), {'p_token': 'TOKEN_SECRET', 'p_action': 'list'})

    def test_send_requires_explicit_success(self):
        with unittest.mock.patch.object(n.subprocess, 'run', return_value=Mock(returncode=0, stdout='{"message_id":456}')):
            with self.assertRaises(n.NotifyError):
                n.make_delivery({'hermes_executable': 'fake.exe'})('BODY')

    def test_destination_pinned_and_stdin_only(self):
        with unittest.mock.patch.object(n.subprocess, 'run', return_value=Mock(returncode=0, stdout='{"success":true,"result":{"message_id":456}}')) as runner:
            result = n.make_delivery({'hermes_executable': 'fake.exe', 'target': 'telegram:OTHER'})('BODY')
        self.assertEqual(result, {'message_id': '456'})
        self.assertEqual(runner.call_args.args[0], ['fake.exe', 'send', '--to', n.TARGET, '--json'])
        self.assertEqual(runner.call_args.kwargs['input'], 'BODY')
        self.assertFalse(runner.call_args.kwargs.get('shell', False))

    def test_nonzero_send_is_uncertain(self):
        self.api.return_value = [self.event()]
        with unittest.mock.patch.object(n.subprocess, 'run', return_value=Mock(returncode=1, stdout='SECRET', stderr='SECRET')):
            with self.assertRaises(n.NotifyError) as error:
                n.dispatch(self.state, self.api, n.make_delivery({'hermes_executable': 'fake.exe'}))
        self.assertNotIn('SECRET', str(error.exception))
        self.assertEqual(self.journal()[0][1], 'uncertain')

    def test_receipt_validation(self):
        for value in ({'message_id': True}, {'message_id': 0}, {'message_id': 7, 'success': False}, {'result': {'message_id': 7, 'ok': False}}, [], {'message_id': 'bad'}):
            with self.subTest(value=value), self.assertRaises(n.NotifyError):
                n.clean_receipt(value)
        self.assertEqual(n.clean_receipt({'message_id': 7, 'body': 'secret'}), {'message_id': '7'})

    def test_lock_excludes_overlap(self):
        with n.run_lock(str(self.state) + '.lock'):
            with self.assertRaises(n.NotifyError):
                self.run_dispatch()
        self.delivery.assert_not_called()

    def test_main_failure_is_redacted(self):
        with unittest.mock.patch.object(n, 'load_config', side_effect=ValueError('SECRET')), contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(n.main(['--config', 'unused']), 1)
        self.assertNotIn('SECRET', errors.getvalue())
        self.assertIn('failed', errors.getvalue())

    def test_invalid_target_rejected(self):
        config = {'origin': 'https://example.invalid', 'target': 'telegram:OTHER'}
        path = Path(self.tmp.name) / 'config.json'
        path.write_text(json.dumps(config), encoding='utf-8')
        with self.assertRaises(n.NotifyError):
            n.load_config(path)

    @unittest.skipUnless(os.name == 'nt', 'Windows DPAPI only')
    def test_dpapi_roundtrip(self):
        # Synthetic ephemeral key only; no stored user credentials are read.
        from ctypes import wintypes
        class Blob(n.ctypes.Structure):
            _fields_ = [('cbData', wintypes.DWORD), ('pbData', n.ctypes.POINTER(n.ctypes.c_ubyte))]
        text = b'a' * 64
        buffer = (n.ctypes.c_ubyte * len(text)).from_buffer_copy(text)
        source, output = Blob(len(text), buffer), Blob()
        crypt = n.ctypes.WinDLL('crypt32', use_last_error=True)
        crypt.CryptProtectData.argtypes = [n.ctypes.POINTER(Blob), n.ctypes.c_void_p, n.ctypes.c_void_p, n.ctypes.c_void_p, n.ctypes.c_void_p, wintypes.DWORD, n.ctypes.POINTER(Blob)]
        crypt.CryptProtectData.restype = wintypes.BOOL
        self.assertTrue(crypt.CryptProtectData(n.ctypes.byref(source), None, None, None, None, 1, n.ctypes.byref(output)))
        try:
            path = Path(self.tmp.name) / 'synthetic.dpapi'
            path.write_bytes(n.ctypes.string_at(output.pbData, output.cbData))
        finally:
            kernel = n.ctypes.WinDLL('kernel32')
            kernel.LocalFree.argtypes = [n.ctypes.c_void_p]
            kernel.LocalFree(output.pbData)
        self.assertEqual(n.decrypt_dpapi(path), text.decode())


if __name__ == '__main__':
    unittest.main()
