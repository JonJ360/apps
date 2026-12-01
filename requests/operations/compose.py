"""Local-only capability connector. URI contains ONLY canonical request UUID.

No install, mail send, source filing, COM fallback, or credential CLI flags.
See compose-README.md for the reviewed configuration contract.
"""
import ctypes
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
from urllib.parse import urlsplit
import uuid

from notifier import decrypt_dpapi, run_lock

LINK_BASE = 'https://jonj360.github.io/apps/requests/'
SMTP = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+")


def parse_uri(value):
    match = re.fullmatch(r'requests360://compose/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})', value)
    if not match or str(uuid.UUID(match[1])) != match[1]:
        raise ValueError('Unsupported compose URI')
    return match[1]


def root_path():
    return Path(os.environ['LOCALAPPDATA']) / 'hermes' / 'requests-compose'


def local_path(value):
    path = Path(value).resolve()
    root = root_path().resolve()
    if not path.is_relative_to(root):
        raise ValueError('Connector data must remain under local application data')
    return path


def write_new(path, value):
    with Path(path).open('x', encoding='utf-8', newline='\n') as handle:
        handle.write(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2))
        handle.flush()
        os.fsync(handle.fileno())


def load_config():
    config = json.loads((root_path() / 'config.json').read_text(encoding='utf-8-sig'))
    parsed = urlsplit(config['origin'])
    if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or parsed.path not in ('', '/') or parsed.port not in (None, 443)):
        raise ValueError('Invalid API origin')
    if not isinstance(config['public_key'], str) or not config['public_key']:
        raise ValueError('Public API key required')
    for field in ('outlook_python', 'helper_dir'):
        if not Path(config[field]).is_absolute() or not Path(config[field]).exists():
            raise ValueError('Approved Outlook environment unavailable')
    config['review_config'] = str(local_path(config['review_config']))
    config['encrypted_key_path'] = str(local_path(config['encrypted_key_path']))
    return config


def fetch_task(config, request_id):
    token = decrypt_dpapi(config['encrypted_key_path'])
    if not re.fullmatch('[a-f0-9]{64}', token):
        raise ValueError('Invalid capability')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs): return None
    req = urllib.request.Request(config['origin'].rstrip('/') + '/rest/v1/rpc/req_compose',
        data=json.dumps({'p_token': token, 'p_id': request_id}).encode('utf-8'),
        headers={'apikey': config['public_key'], 'Content-Type': 'application/json'}, method='POST')
    with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as response:
        body = response.read(65537)
    if len(body) > 65536: raise ValueError('Oversize response')
    return validate_task(json.loads(body), request_id)


def validate_task(task, request_id):
    fields = {'id', 'title', 'instructions', 'recipient', 'status', 'expires_at', 'token'}
    if not isinstance(task, dict) or set(task) != fields or task['id'] != request_id:
        raise ValueError('Invalid compose response')
    if (task['status'] not in ('open', 'in_progress', 'needs_clarification')
            or not isinstance(task['title'], str) or not 1 <= len(task['title']) <= 200
            or any(c in task['title'] for c in '\r\n\x00')
            or not isinstance(task['instructions'], str) or len(task['instructions']) > 10000
            or '\x00' in task['instructions'] or not isinstance(task['recipient'], str)
            or not re.fullmatch('[a-f0-9]{64}', task['token'])):
        raise ValueError('Unavailable task')
    if task['expires_at'] is not None:
        expiry = datetime.fromisoformat(task['expires_at'].replace('Z', '+00:00'))
        if expiry <= datetime.now(timezone.utc): raise ValueError('Expired task')
    return task


def recipient_address(label, reviewed):
    mapped = reviewed.get('verified_recipient_map', {}).get(label)
    if mapped is not None and SMTP.fullmatch(mapped):
        if mapped.lower() == 'ben@structuralfab.com': raise ValueError('Retired recipient address')
        return mapped.lower()
    if label.lower() == 'ben@structuralfab.com': raise ValueError('Retired recipient address')
    if SMTP.fullmatch(label): return label.lower()
    # No automatic directory lookup or inferred first-name SMTP.
    import tkinter as tk
    from tkinter import simpledialog
    window = tk.Tk(); window.withdraw()
    try:
        address = simpledialog.askstring('360 Requests recipient',
            'Enter the exact recipient SMTP email address (Cancel creates nothing):', parent=window)
    finally:
        window.destroy()
    if not address or not SMTP.fullmatch(address) or address.lower() == 'ben@structuralfab.com': raise ValueError('Explicit non-retired SMTP required')
    return address.lower()


def fill_literal(template, values):
    # Single replacement pass: user instructions are DATA, never a new template.
    if not isinstance(template, str): raise ValueError('Reviewed template required')
    names = re.findall(r'\{([a-z_]+)\}', template)
    if any(name not in values for name in names): raise ValueError('Unknown template field')
    return re.sub(r'\{([a-z_]+)\}', lambda m: values[m[1]], template)


def render(task, reviewed, address):
    if reviewed.get('template_accepted') is not True:
        raise ValueError('Reviewed template acceptance missing')
    steps = reviewed.get('steps', [])
    if not isinstance(steps, list) or any(not isinstance(s, str) or not s for s in steps):
        raise ValueError('Reviewed generic steps required')
    values = {'title': task['title'], 'instructions': task['instructions'],
              'recipient': address, 'purpose': reviewed.get('purpose', ''),
              'greeting': reviewed.get('verified_greeting_map', {}).get(task['recipient'], ''),
              'steps': '\n'.join(f'{i}. {s}' for i, s in enumerate(steps, 1)),
              'link': LINK_BASE + '#task=' + task['token']}
    template = reviewed['body_template']
    # Guarantee the parent-reviewed structure carries all literal task data.
    for field in ('title', 'instructions', 'link'):
        if '{' + field + '}' not in template: raise ValueError('Incomplete reviewed template')

    body = fill_literal(template, values)
    subject = fill_literal(reviewed.get('subject_template', '{title}'), values)
    if not subject or any(c in subject for c in '\r\n\x00') or values['link'] in subject:
        raise ValueError('Invalid subject')
    details = json.loads(json.dumps(reviewed['voice_evidence']))
    # Only comparisons supplied by the parent are rendered. No invented voice claim.
    for field in ('intent_comparison', 'voice_comparison', 'audience_validation'):
        details[field] = fill_literal(details[field], values)
    if not details.get('evidence'): raise ValueError('Actual evidence required')
    if not any(h.get('kind') == 'sent' for h in details['evidence']) and not details.get('unavailable_evidence'):
        raise ValueError('Missing Sent limitation')
    details['literal_filled_values'] = values
    return subject, body, details


def helper(config, script, arguments):
    # Never echo helper output; it includes the private authored link.
    env = os.environ.copy()
    env['PYTHONUTF8'] = '1'; env['PYTHONIOENCODING'] = 'utf-8'
    env['TMPDIR'] = str(root_path() / 'scratch')
    Path(env['TMPDIR']).mkdir(parents=True, exist_ok=True)
    result = subprocess.run([config['outlook_python'], str(Path(config['helper_dir']) / script), *arguments],
        capture_output=True, text=True, encoding='utf-8', timeout=120, env=env, check=False,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        directory = root_path() / 'failures'; directory.mkdir(parents=True, exist_ok=True)
        write_new(directory / (uuid.uuid4().hex + '.json'), {'helper': script, 'returncode': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr})
        raise RuntimeError('Shared helper blocked; reconcile local intent/journal')
    return result


def display(config, manifest):
    saved = json.loads(manifest.read_text(encoding='utf-8'))
    helper(config, 'outlook_draft_action.py', ['display', '--manifest', str(manifest), '--entry-id', saved['entry_id']])


def compose(request_id, config, reviewed, task, run_helper=helper):
    address = recipient_address(task['recipient'], reviewed)
    subject, body, evidence = render(task, reviewed, address)
    audience = {'1': [address], '2': [], '3': []}
    fingerprint = hashlib.sha256(json.dumps([subject, body, audience, reviewed], sort_keys=True).encode()).hexdigest()
    directory = root_path() / 'drafts' / hashlib.sha256(request_id.encode()).hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    intent = directory / 'intent.json'; manifest = directory / 'manifest.json'
    if intent.exists():
        old = json.loads(intent.read_text(encoding='utf-8'))
        if old['candidate_sha256'] != fingerprint:
            raise RuntimeError('Candidate changed; preserve prior draft, operator reconciliation required')
        if not manifest.exists():
            raise RuntimeError('Creation uncertain; inspect saved creation journal, never create blindly')
        saved = json.loads(manifest.read_text(encoding='utf-8'))
        run_helper(config, 'outlook_draft_action.py', ['display', '--manifest', str(manifest), '--entry-id', saved['entry_id']])
        return 'existing_draft_display_requested_not_reviewed'
    write_new(intent, {'state': 'creation_intent', 'candidate_sha256': fingerprint})
    body_path = directory / 'body.txt'; audience_path = directory / 'audience.json'
    evidence_path = directory / 'evidence.json'; review_path = directory / 'review.json'
    write_new(body_path, body); write_new(audience_path, audience); write_new(evidence_path, evidence)
    common = ['--body-file', str(body_path), '--subject', subject,
              '--recipients-file', str(audience_path), '--review', str(review_path)]
    try:
        run_helper(config, 'voice_review.py', ['record', *common, '--evidence-file', str(evidence_path)])
        run_helper(config, 'voice_review.py', ['check', *common])
        run_helper(config, 'outlook_draft_action.py', ['create', '--subject', subject,
            '--body-file', str(body_path), '--recipients-file', str(audience_path),
            '--voice-review', str(review_path), '--manifest', str(manifest)])
        saved = json.loads(manifest.read_text(encoding='utf-8'))
        run_helper(config, 'outlook_draft_action.py', ['display', '--manifest', str(manifest), '--entry-id', saved['entry_id']])
    except Exception:
        # Copy existing shared journal for local diagnosis; never clear/retry creation.
        journal = Path(str(manifest) + '.create.json')
        if journal.exists() and not (directory / 'failure-journal.json').exists():
            write_new(directory / 'failure-journal.json', json.loads(journal.read_text(encoding='utf-8')))
        raise
    return 'draft_display_requested_not_sent'


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    try:
        if len(args) != 1: raise ValueError('One URI required')
        request_id = parse_uri(args[0])
        config = load_config()
        # Kernel/OS lock only; shared mailbox lock is owned solely by helpers.
        with run_lock(root_path() / 'compose.lock'):
            reviewed = json.loads(Path(config['review_config']).read_text(encoding='utf-8-sig'))
            task = fetch_task(config, request_id)
            result = compose(request_id, config, reviewed, task)
            receipts = root_path() / 'receipts'; receipts.mkdir(exist_ok=True)
            write_new(receipts / (uuid.uuid4().hex + '.json'), {'request_id': request_id, 'status': result, 'recorded_at': datetime.now(timezone.utc).isoformat(), 'automatic_send': False})
        return 0
    except Exception:
        print('360 Requests compose blocked. Preserve local intent and creation journals; operator reconciliation may be required.', file=sys.stderr)
        if os.name == 'nt' and len(args) == 1:
            try:
                parse_uri(args[0])
                ctypes.windll.user32.MessageBoxW(None, 'The email could not be prepared. No email was sent. An existing draft may need review, or this request may no longer be active. You can still use Copy recipient link. Local diagnostic records have been retained.', '360 Requests — Outlook handoff', 0x10)
            except Exception: pass
        return 1


if __name__ == '__main__': raise SystemExit(main())
