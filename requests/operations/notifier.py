"""Deterministic 360 Requests notification dispatcher (stdlib only).

Run every two minutes via a script-only Hermes cron wrapper; this module never
installs a schedule. --config (or REQUESTS_NOTIFY_CONFIG) names a local JSON file:
origin, public_key, state_path, target, hermes_executable, encrypted_key_path.
Use absolute local paths outside the repository/OneDrive. encrypted_key_path
otherwise defaults to %LOCALAPPDATA%/Hermes/requests-notify/key.dpapi. Provision
that file with Windows user-scoped DPAPI externally. REQUESTS_NOTIFY_TOKEN is a
test-only override; do not put a production token in a command line or source.

A crash after 'sending' is deliberately fail-closed. Operator reconciliation of
Telegram history is required for sending/uncertain entries: after confirming a
message exists, set state='sent' and receipt to {"message_id":"..."}; only after
proving no delivery occurred may an operator remove the entry to permit retry.
Never remove the journal merely to clear an error. Back up the journal; deleting
it loses the workstation's duplicate-send protection. Only one configured worker
and state path may serve the dispatcher key. Receipts contain no message bodies.
"""
import argparse
from contextlib import closing, contextmanager
import ctypes
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import urllib.request
import uuid

TARGET = 'telegram:-1003932442113:15241'
REVIEW = 'https://jonj360.github.io/apps/requests/?request='


class NotifyError(Exception):
    """Safe, non-sensitive operational failure."""


@contextmanager
def run_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise NotifyError('Dispatcher already running') from None
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def dispatch(state_path, api, delivery):
    """Injected api(action, **kwargs), delivery(message) allow offline tests."""
    state_path = Path(state_path)
    with run_lock(str(state_path) + '.lock'):
        with closing(sqlite3.connect(state_path)) as db:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('CREATE TABLE IF NOT EXISTS journal (event_id INTEGER PRIMARY KEY, state TEXT NOT NULL CHECK(state IN (\'sending\',\'sent\',\'acked\',\'uncertain\')), receipt TEXT)')
            db.commit()
            # Recover unfinished sends even if the API no longer lists them.
            db.execute("UPDATE journal SET state='uncertain' WHERE state='sending'")
            db.commit()
            if db.execute("SELECT 1 FROM journal WHERE state='uncertain' LIMIT 1").fetchone():
                raise NotifyError('Delivery uncertain; operator reconciliation required')
            for event_id, receipt in db.execute("SELECT event_id,receipt FROM journal WHERE state='sent' ORDER BY event_id").fetchall():
                ack(db, api, event_id, json.loads(receipt))
            events = api('list')
            if not isinstance(events, list) or len(events) > 20:
                raise NotifyError('Invalid notification response')
            for event in events:
                message = format_message(event)
                event_id = event['id']
                if db.execute('SELECT 1 FROM journal WHERE event_id=?', (event_id,)).fetchone():
                    continue
                db.execute("INSERT INTO journal(event_id,state) VALUES (?, 'sending')", (event_id,))
                db.commit()  # Write intent BEFORE any subprocess could send.
                try:
                    receipt = clean_receipt(delivery(message))
                except Exception:
                    db.execute("UPDATE journal SET state='uncertain' WHERE event_id=?", (event_id,))
                    db.commit()
                    raise NotifyError('Delivery uncertain; operator reconciliation required') from None
                db.execute("UPDATE journal SET state='sent',receipt=? WHERE event_id=?", (json.dumps(receipt), event_id))
                db.commit()
                ack(db, api, event_id, receipt)


def ack(db, api, event_id, receipt):
    try:
        if api('ack', p_event_id=event_id, p_receipt=receipt) is not True:
            raise ValueError()
    except Exception:
        raise NotifyError('Acknowledgment pending; safe retry next run') from None
    db.execute("UPDATE journal SET state='acked' WHERE event_id=?", (event_id,))
    db.commit()


def clean_receipt(result):
    if not isinstance(result, dict) or result.get('success') is False or result.get('ok') is False or result.get('error'):
        raise NotifyError('Unverified delivery receipt')
    item = result
    # Hermes adapters may return a direct result or an explicit nested result.
    if 'message_id' not in item:
        item = item.get('result')
    if not isinstance(item, dict) or item.get('success') is False or item.get('ok') is False or item.get('error'):
        raise NotifyError('Unverified delivery receipt')
    message_id = item.get('message_id')
    if isinstance(message_id, bool) or not re.fullmatch(r'[1-9][0-9]{0,19}', str(message_id)):
        raise NotifyError('Unverified delivery receipt')
    return {'message_id': str(message_id)}


def format_message(event):
    if not isinstance(event, dict) or type(event.get('id')) is not int or event['id'] <= 0:
        raise NotifyError('Invalid notification response')
    request_id = str(uuid.UUID(event['request_id']))
    title = event.get('title')
    answered, total = event.get('answered_rows'), event.get('row_count')
    if not isinstance(title, str) or not 1 <= len(title) <= 200 or type(answered) is not int or type(total) is not int or not 0 <= answered <= total <= 500:
        raise NotifyError('Invalid notification response')
    # One source-controlled line; no answer/attachment/recipient interpolation.
    title = ''.join(c if c.isprintable() else ' ' for c in title)
    # Hermes send interprets MEDIA: and [[...]] as attachment directives.
    # Treat a request title as display text, NEVER as a local file instruction.
    title = re.sub(r'(?i)media\s*:', 'MEDIA：', title)
    title = title.translate(str.maketrans({'[': '［', ']': '］', '<': '＜', '>': '＞', '`': '｀'}))
    return (f'360 Requests — submitted\n{title}\nSubmission #{event["id"]}\n{answered}/{total} rows have responses. '
            f'Submitted through private link; identity unverified.\nReview: {REVIEW}{request_id}')


def decrypt_dpapi(path):
    if os.name != 'nt':
        raise NotifyError('Windows DPAPI is required')
    from ctypes import wintypes
    class Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]
    encrypted = Path(path).read_bytes()
    buffer = (ctypes.c_ubyte * len(encrypted)).from_buffer_copy(encrypted)
    source, output = Blob(len(encrypted), buffer), Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    crypt.CryptUnprotectData.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    crypt.CryptUnprotectData.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if not crypt.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise NotifyError('Unable to decrypt dispatcher key')
    try:
        return ctypes.string_at(output.pbData, output.cbData).decode('utf-8')
    finally:
        ctypes.memset(output.pbData, 0, output.cbData)
        kernel.LocalFree(output.pbData)


def load_config(path):
    config = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    from urllib.parse import urlsplit
    parsed = urlsplit(config['origin'])
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('', '/'):
        raise NotifyError('Invalid API origin')
    if config.get('target') != TARGET:
        raise NotifyError('Destination must be the approved Telegram topic')
    for key in ('state_path', 'hermes_executable'):
        if not Path(config[key]).is_absolute():
            raise NotifyError('Absolute local paths are required')
    if not Path(config['hermes_executable']).is_file():
        raise NotifyError('Hermes executable unavailable')
    if not isinstance(config.get('public_key'), str) or not config['public_key']:
        raise NotifyError('Public API key unavailable')
    return config


def make_api(config, token):
    def api(action, **kwargs):
        try:
            payload = json.dumps({'p_token': token, 'p_action': action, **kwargs}).encode('utf-8')
            request = urllib.request.Request(config['origin'].rstrip('/') + '/rest/v1/rpc/req_notifications', data=payload, headers={'apikey': config['public_key'], 'Content-Type': 'application/json'}, method='POST')
            # Do not follow redirects carrying tokens or public keys.
            class NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self, *args, **kwargs):
                    return None
            with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as response:
                body = response.read(65537)
            if len(body) > 65536:
                raise ValueError()
            return json.loads(body)
        except Exception:
            raise NotifyError('Notification API unavailable') from None
    return api


def make_delivery(config):
    def deliver(message):
        # No shell and no positional body: message travels only over stdin.
        env = os.environ.copy()
        env.pop('REQUESTS_NOTIFY_TOKEN', None)
        env['PYTHONUTF8'] = '1'
        env['PYTHONIOENCODING'] = 'utf-8'
        result = subprocess.run([config['hermes_executable'], 'send', '--to', TARGET, '--json'], input=message, text=True, encoding='utf-8', capture_output=True, timeout=60, check=False, env=env)
        if result.returncode != 0:
            raise NotifyError('Delivery failed')
        payload = json.loads(result.stdout)
        # Installed Hermes _emit_result treats skipped sends as exit zero too.
        # Require actual success plus a message ID, never a skip/partial receipt.
        if not isinstance(payload, dict) or payload.get('success') is not True or payload.get('skipped') or payload.get('partial_success'):
            raise NotifyError('Unverified delivery receipt')
        return clean_receipt(payload)
    return deliver


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=os.environ.get('REQUESTS_NOTIFY_CONFIG'))
    args = parser.parse_args(argv)
    try:
        if not args.config:
            raise NotifyError('Local dispatcher configuration required')
        config = load_config(args.config)
        token = os.environ.get('REQUESTS_NOTIFY_TOKEN')
        if token is None:
            path = config.get('encrypted_key_path') or str(Path(os.environ['LOCALAPPDATA']) / 'Hermes' / 'requests-notify' / 'key.dpapi')
            if not Path(path).is_absolute():
                raise NotifyError('Absolute encrypted key path required')
            token = decrypt_dpapi(path)
        if not re.fullmatch(r'[a-f0-9]{64}', token):
            raise NotifyError('Invalid dispatcher key')
        dispatch(config['state_path'], make_api(config, token), make_delivery(config))
        return 0
    except Exception:
        # Never print upstream errors, subprocess output, config or credentials.
        print('360 Requests notifier failed; inspect local journal and reconcile uncertain deliveries before retrying.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
