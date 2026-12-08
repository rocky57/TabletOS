#!/usr/bin/python3 -I
"""One-time password initialization for a fresh local tablet account."""
import fcntl
import getpass
import os
from pathlib import Path
import re
import subprocess
import sys
import time

STATE = Path('/var/lib/tabletos')
PENDING = STATE / 'firstboot-pending'
DONE = STATE / 'admin-configured'
WRITING = STATE / 'firstboot-writing'
RULE = Path('/etc/sudoers.d/94-tabletos-firstboot')
ENV = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C.UTF-8'}


def run(args, **kw):
    return subprocess.run(args, env=ENV, timeout=15, **kw)


def read(args):
    p = run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    return p.stdout.strip() if p.returncode == 0 else ''


def blank_hash(value):
    return value in ('!', '!!', '*')


def account_hash():
    for line in Path('/etc/shadow').read_text().splitlines():
        fields = line.split(':')
        if fields[0] == 'tablet':
            return fields[1]
    raise RuntimeError('Missing tablet account')


def valid_password(value):
    return (len(value.encode('utf-8')) <= 1024 and not any(c in value for c in '\r\n\0')
            and ((value.isascii() and value.isdigit() and len(value) >= 6) or len(value) >= 8))


def active_vt():
    return Path('/sys/class/tty/tty0/active').read_text().strip()


def local_graphical():
    if os.environ.get('SUDO_USER') != 'tablet' or active_vt() != 'tty7':
        return False
    sid = read(['/usr/bin/loginctl', 'show-seat', 'seat0', '-p', 'ActiveSession', '--value'])
    if not re.fullmatch(r'[A-Za-z0-9_-]+', sid):
        return False
    rows = read(['/usr/bin/loginctl', 'show-session', sid, '-p', 'Name', '-p', 'Remote', '-p', 'Active', '-p', 'Type', '-p', 'Seat'])
    props = dict(line.split('=', 1) for line in rows.splitlines() if '=' in line)
    return all(props.get(k) == v for k, v in {'Name':'tablet','Remote':'no','Active':'yes','Type':'wayland','Seat':'seat0'}.items())


def pending():
    return PENDING.is_file() and not DONE.exists() and blank_hash(account_hash())


def finish():
    # Record completion before removing the one-time authorization. Never reset a configured password.
    DONE.touch(mode=0o600, exist_ok=True)
    PENDING.unlink(missing_ok=True)
    RULE.unlink(missing_ok=True)
    for args in (['/usr/bin/systemctl','unmask','getty@tty2.service'],
                 ['/usr/bin/systemctl','daemon-reload'],
                 ['/usr/bin/systemctl','--no-block','start','getty@tty2.service']):
        try: run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError): pass


def main():
    if os.geteuid() != 0 or sys.argv[1:] not in ([], ['--console']):
        return 1
    console = sys.argv[1:] == ['--console']
    if console:
        if os.environ.get('SUDO_USER') or not sys.stdin.isatty():
            return 1
        while pending() and active_vt() != 'tty2':
            time.sleep(1)
        while pending():
            print('TabletOS: awaryjna konfiguracja. Ctrl+Alt+F7 wraca do UI.', flush=True)
            first = getpass.getpass('Nowe haslo: ')
            second = getpass.getpass('Powtorz haslo: ')
            if first == second and valid_password(first): break
            print('Minimum 8 znakow lub 6 cyfr. Hasla musza byc identyczne.', flush=True)
        else: return 0
    else:
        if not pending() or not local_graphical(): return 1
        first = sys.stdin.buffer.read(1025).decode('utf-8')
        if not valid_password(first): return 1
    with (STATE / 'firstboot.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not pending(): return 1
        if console and active_vt() != 'tty2': return 1
        if not console and not local_graphical(): return 1
        # If interrupted, the graphical shell must not restart unlocked until
        # the root pre-start guard reconciles the actual shadow state.
        WRITING.touch(mode=0o600, exist_ok=True)
        try:
            p = run(['/usr/sbin/chpasswd'], input=('tablet:' + first + '\n').encode('utf-8'),
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            hashed = account_hash()
            if p.returncode or not hashed or hashed[0] in ('!', '*'): return 1
            finish()
        finally:
            if DONE.exists() or blank_hash(account_hash()): WRITING.unlink(missing_ok=True)
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except (OSError, ValueError, RuntimeError, EOFError, KeyboardInterrupt, subprocess.SubprocessError): sys.exit(1)
