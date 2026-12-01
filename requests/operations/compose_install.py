"""Explicit local provisioning/registration; never executed on import.

provision --config-source LOCAL_JSON: generate random user-DPAPI compose capability,
write LOCALAPPDATA config and key with exclusive creation, print ONLY its SHA256.
Parent provisions that hash as req_notification_keys(name='compose').
register: explicitly install HKCU URI protocol using configured approved Python.
"""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys

from compose import root_path, local_path, write_new, load_config


def protect(token):
    if os.name != 'nt': raise RuntimeError('Windows user DPAPI required')
    class Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]
    data = token.encode('utf-8')
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source, output = Blob(len(data), buffer), Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    crypt.CryptProtectData.argtypes = [ctypes.POINTER(Blob), wintypes.LPCWSTR, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    crypt.CryptProtectData.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]; kernel.LocalFree.restype = ctypes.c_void_p
    if not crypt.CryptProtectData(ctypes.byref(source), '360 Requests compose', None, None, None, 1, ctypes.byref(output)):
        raise RuntimeError('DPAPI protection failed')
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        ctypes.memset(buffer, 0, len(data))
        ctypes.memset(output.pbData, 0, output.cbData)
        kernel.LocalFree(output.pbData)


def provision(source):
    root = root_path(); root.mkdir(parents=True, exist_ok=True)
    config = json.loads(local_path(source).read_text(encoding='utf-8-sig'))
    key = local_path(config.get('encrypted_key_path', str(root / 'key.dpapi')))
    config['encrypted_key_path'] = str(key)
    local_path(config['review_config'])
    if (root / 'config.json').exists() or key.exists():
        raise RuntimeError('Existing configuration preserved; no replacement')
    token = secrets.token_hex(32)
    encrypted = protect(token)
    with key.open('xb') as handle:
        handle.write(encrypted); handle.flush(); os.fsync(handle.fileno())
    write_new(root / 'config.json', config)
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def protocol_command(python, script):
    for path in (python, script):
        if not Path(path).is_absolute() or not Path(path).is_file() or '"' in str(path):
            raise ValueError('Exact existing executable/script paths required')
    return f'"{python}" "{script}" "%1"'


def register():
    import winreg
    config = load_config()
    protocol_python = Path(config['outlook_python']).with_name('pythonw.exe')
    if not protocol_python.is_file(): protocol_python = Path(config['outlook_python'])
    command = protocol_command(protocol_python, Path(__file__).with_name('compose.py').resolve())
    base = r'Software\Classes\requests360'
    # Do not take over another existing handler, even if its command is malformed.
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + r'\shell\open\command') as key:
            if winreg.QueryValue(key, '') != command: raise RuntimeError('Existing handler preserved')
    except FileNotFoundError:
        pass
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as key:
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, 'URL:360 Requests compose')
        winreg.SetValueEx(key, 'URL Protocol', 0, winreg.REG_SZ, '')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r'\shell\open\command') as key:
        winreg.SetValueEx(key, '', 0, winreg.REG_SZ, command)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + r'\shell\open\command') as key:
        if winreg.QueryValue(key, '') != command: raise RuntimeError('Registry readback mismatch')
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base) as key:
        if winreg.QueryValueEx(key, 'URL Protocol') != ('', winreg.REG_SZ): raise RuntimeError('Protocol readback mismatch')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['provision', 'register'])
    parser.add_argument('--config-source')
    args = parser.parse_args(argv)
    try:
        if args.action == 'provision':
            if not args.config_source: raise ValueError('Local config source required')
            print(json.dumps({'compose_sha256': provision(args.config_source)}))
        else:
            if args.config_source: raise ValueError('No provisioning during register')
            register(); print('360 Requests protocol registration verified')
        return 0
    except Exception:
        print('360 Requests installation blocked; existing configuration preserved.', file=sys.stderr)
        return 1


if __name__ == '__main__': raise SystemExit(main())
