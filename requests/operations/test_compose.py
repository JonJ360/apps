import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
import sys

sys.path.insert(0, str(Path(__file__).parent))

spec = importlib.util.spec_from_file_location('compose', Path(__file__).with_name('compose.py'))
compose = importlib.util.module_from_spec(spec)
if spec.loader and Path(spec.origin).exists(): spec.loader.exec_module(compose)

ID = '12345678-1234-1234-1234-123456789abc'

class ComposeTests(unittest.TestCase):
    def test_helper_requests_no_console_window(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(compose,'root_path',return_value=Path(tmp)), patch.object(compose.subprocess,'run') as run:
            run.return_value.returncode=0
            compose.helper({'outlook_python':sys.executable,'helper_dir':tmp},'unused.py',[])
            self.assertEqual(run.call_args.kwargs.get('creationflags'),getattr(compose.subprocess,'CREATE_NO_WINDOW',0))

    @unittest.skipUnless(sys.platform=='win32','Windows console verification')
    def test_real_helper_has_no_console_and_retains_output(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(compose,'root_path',return_value=Path(tmp)):
            Path(tmp,'probe.py').write_text('import ctypes;print(ctypes.windll.kernel32.GetConsoleWindow())',encoding='utf-8')
            result=compose.helper({'outlook_python':sys.executable,'helper_dir':tmp},'probe.py',[])
            self.assertEqual(result.stdout.strip(),'0')

    def task(self):
        return {'id': ID, 'title': 'Task title', 'instructions': '{link} literal owner instructions',
                'recipient': 'daisy@example.com', 'status': 'open', 'expires_at': None, 'token': 'a'*64}

    def reviewed(self):
        return {'template_accepted': True,
                'body_template': '{greeting}Can you complete the worksheet below?\n\n{title}\n{instructions}\n\n{link}\n\nPlease fill in the chart, attach any supporting documents, and click Submit responses when finished.\n\nThanks!\n',
                'voice_evidence': {'evidence': [{'kind': 'profile', 'path': 'offline-test-only', 'locator': 'test'}],
                    'unavailable_evidence': 'Offline fixture has no Sent examples',
                    'intent_comparison': 'Fixture comparison {title}', 'voice_comparison': 'Fixture only',
                    'audience_validation': 'Fixture address {recipient}'}}

    def test_render_literal_instructions_and_canonical_fragment(self):
        subject, body, evidence = compose.render(self.task(), self.reviewed(), 'daisy@example.com')
        self.assertEqual(subject, 'Task title')
        self.assertIn('{link} literal owner instructions', body)
        self.assertIn('https://jonj360.github.io/apps/requests/#task=' + 'a'*64, body)
        self.assertTrue(body.endswith('Thanks!\n'))
        self.assertEqual(evidence['literal_filled_values']['recipient'], 'daisy@example.com')

    def test_retired_address_never_bypasses_verified_mapping(self):
        self.assertEqual(compose.recipient_address('ben@structuralfab.com',{'verified_recipient_map':{'ben@structuralfab.com':'ben@smionline.com'}}),'ben@smionline.com')
        with self.assertRaises(ValueError):compose.recipient_address('ben@structuralfab.com',{})

    def test_retired_prompt_address_is_also_rejected(self):
        with patch('tkinter.Tk') as tk, patch('tkinter.simpledialog.askstring',return_value='ben@structuralfab.com'):
            with self.assertRaises(ValueError):compose.recipient_address('Unmapped name',{})

    def test_payload_whitelist_status_expiry(self):
        self.assertEqual(compose.validate_task(self.task(), ID), self.task())
        for changed in [{'rows': []}, {'status': 'submitted'}, {'status': 'closed'},
                        {'expires_at': '2000-01-01T00:00:00Z'}, {'id': 'other'}]:
            with self.assertRaises(ValueError): compose.validate_task({**self.task(), **changed}, ID)

    def test_repeated_click_displays_same_identity_and_never_recreates(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(compose, 'root_path', return_value=Path(tmp)):
            calls = []
            def fake(config, script, args):
                calls.append((script, args))
                if args[0] == 'create':
                    Path(args[args.index('--manifest')+1]).write_text(json.dumps({'entry_id': 'saved-exact', 'store_id': 'store'}))
            for _ in range(2): compose.compose(ID, {}, self.reviewed(), self.task(), fake)
            self.assertEqual(sum(args[0] == 'create' for _, args in calls), 1)
            self.assertEqual(sum(args[0] == 'display' for _, args in calls), 2)
            for _, args in calls:
                self.assertFalse(any('a'*64 in arg for arg in args))
            with self.assertRaises(RuntimeError):
                compose.compose(ID, {}, self.reviewed(), {**self.task(), 'title': 'Changed'}, fake)

    def test_uncertain_creation_never_blindly_retries(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(compose, 'root_path', return_value=Path(tmp)):
            calls = []
            def fail(config, script, args):
                calls.append(args[0])
                if args[0] == 'create':
                    manifest = Path(args[args.index('--manifest')+1])
                    Path(str(manifest) + '.create.json').write_text('{"state":"saved_pending_verification","entry_id":"exact"}')
                    raise RuntimeError('simulated uncertain save')
            with self.assertRaises(RuntimeError): compose.compose(ID, {}, self.reviewed(), self.task(), fail)
            with self.assertRaises(RuntimeError): compose.compose(ID, {}, self.reviewed(), self.task(), fail)
            self.assertEqual(calls.count('create'), 1)
            self.assertEqual(len(list(Path(tmp).rglob('failure-journal.json'))), 1)

    def test_verified_recipient_map_and_no_display_name_guessing(self):
        self.assertEqual(compose.recipient_address('Daisy', {'verified_recipient_map': {'Daisy': 'daisy@example.com'}}), 'daisy@example.com')
        self.assertIsNone(compose.SMTP.fullmatch('Daisy <daisy@example.com>'))

    def test_unreviewed_template_blocked(self):
        reviewed = self.reviewed(); reviewed['template_accepted'] = False
        with self.assertRaises(ValueError): compose.render(self.task(), reviewed, 'daisy@example.com')

    def test_sql_scope_is_read_only_and_instruction_column_is_real(self):
        sql = (Path(__file__).parents[1] / 'supabase' / 'compose.sql').read_text()
        body = sql.split('as $$', 1)[1].split('$$;', 1)[0].lower()
        import re
        self.assertFalse(re.search(r'\b(insert|update|delete|merge|truncate|execute)\b', body))
        self.assertIn("'instructions',t.instructions", body)
        self.assertNotIn('answers', body)
        self.assertNotIn('attachments', body)
        self.assertNotIn('history', body)
        self.assertIn("k.name='compose'", body)
        self.assertIn("t.status in ('open','in_progress','needs_clarification')", body)
        self.assertIn('to anon,authenticated;', sql)

    def test_registry_command_is_exactly_quoted_without_installing(self):
        import compose_install
        with tempfile.TemporaryDirectory(prefix='compose command ') as tmp:
            python = Path(tmp) / 'python.exe'; script = Path(tmp) / 'compose.py'
            python.touch(); script.touch()
            self.assertEqual(compose_install.protocol_command(python, script), f'"{python}" "{script}" "%1"')

    def test_protocol_error_is_redacted_and_does_not_load_config(self):
        import contextlib
        import io
        out = io.StringIO()
        with patch.object(compose, 'load_config', side_effect=AssertionError('must not load')):
            with contextlib.redirect_stderr(out):
                self.assertEqual(compose.main(['requests360://compose/' + ID + '?token=secret']), 1)
        self.assertNotIn('secret', out.getvalue())
        self.assertNotIn(ID, out.getvalue())

    def test_strict_uri(self):
        self.assertTrue(hasattr(compose, 'parse_uri'), 'strict URI parser missing')
        self.assertEqual(compose.parse_uri('requests360://compose/' + ID), ID)
        for uri in ['requests360://compose/' + ID + '?x=1', 'mailto:a@b.com',
                    'requests360://compose/' + ID.upper(), 'requests360://compose/' + ID + '/',
                    'requests360://compose/%31' + ID[1:], 'requests360://compose/' + ID + '#x',
                    'requests360://compose/' + ID + '\n']:
            with self.assertRaises(ValueError): compose.parse_uri(uri)

if __name__ == '__main__': unittest.main()
