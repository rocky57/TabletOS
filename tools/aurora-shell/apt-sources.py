#!/usr/bin/env python3
"""Enable source indexes using the existing authenticated Forky deb822 stanza.
Never invent another Signed-By, keyring, mirror, or suite. CI build container only.
"""
import argparse
import os
import re
import stat
import tempfile
from pathlib import Path


OFFICIAL_URIS = {"http://deb.debian.org/debian", "https://deb.debian.org/debian"}
ALLOWED_SUITES = {"forky", "forky-updates"}
FIELD = re.compile(r"^([A-Za-z0-9-]+):[ \t]*(.*)$")
TYPES = re.compile(r"^(Types:[ \t]*)[^\r\n]*", re.I | re.M)


def fields(block):
    out = {}
    last = None
    for line in block.splitlines():
        if line.startswith('#') or not line.strip():
            continue
        if line[0].isspace():
            if last is None:
                raise ValueError('Continuation without a deb822 field')
            out[last] += '\n' + line.strip()
            continue
        match = FIELD.fullmatch(line)
        if not match:
            raise ValueError('Malformed deb822 field: ' + line[:60])
        last = match[1].lower()
        if last in out:
            raise ValueError('Duplicate deb822 field: ' + last)
        out[last] = match[2].strip()
    return out


def official(entry):
    if entry.get('enabled', 'yes').lower() == 'no':
        return False
    uris = {u.rstrip('/') for u in entry.get('uris', '').split()}
    suites = set(entry.get('suites', '').split())
    return bool(uris and uris <= OFFICIAL_URIS and 'forky' in suites
                and 'main' in entry.get('components', '').split())


def check_trust(entry):
    if not set(entry['suites'].split()) <= ALLOWED_SUITES:
        raise ValueError('Unexpected suites in the official Forky stanza; review before enabling sources')
    if not entry.get('signed-by', '').strip():
        raise ValueError('Official Forky stanza lacks Signed-By; refusing to change trust configuration')
    if any(entry.get(k, '').lower() in ('yes', 'true', '1') for k in
           ('trusted', 'allow-insecure', 'allow-weak', 'allow-downgrade-to-insecure')):
        raise ValueError('Refusing to enable sources on an insecure stanza')


def plan(apt_dir):
    source_dir = Path(apt_dir) / 'sources.list.d'
    binaries, sources = [], []
    for path in sorted(source_dir.glob('*.sources')):
        if path.is_symlink() or not path.is_file():
            raise ValueError('Unexpected source file: ' + str(path))
        text = path.read_bytes().decode('utf-8')
        blocks = re.split(r'(\r?\n[ \t]*\r?\n)', text)
        for i in range(0, len(blocks), 2):
            entry = fields(blocks[i])
            if not official(entry):
                continue
            types = entry.get('types', '').split()
            if 'deb' in types:
                binaries.append((path, blocks, i, entry))
            if 'deb-src' in types:
                sources.append((path, blocks, i, entry))
    if len(binaries) != 1:
        raise ValueError(f'Expected one official enabled Forky/main binary deb822 stanza; found {len(binaries)}. Inspect sources.list.d; no changes made.')
    path, blocks, i, entry = binaries[0]
    check_trust(entry)
    if sources:
        if len(sources) != 1:
            raise ValueError('Multiple official source stanzas; no changes made')
        check_trust(sources[0][3])
        if sources[0][3]['signed-by'] != entry['signed-by']:
            raise ValueError('Existing source stanza has different Signed-By; no changes made')
        return path, None
    if entry.get('types') != 'deb' or len(TYPES.findall(blocks[i])) != 1:
        raise ValueError('Unexpected Types field; no changes made')
    # Only replace the Types field. Everything else, including comments,
    # embedded keys, URI spelling, components and unrelated stanzas, is kept.
    blocks[i] = TYPES.sub(lambda m: m[1] + 'deb deb-src', blocks[i], count=1)
    return path, ''.join(blocks).encode('utf-8')


def enable(apt_dir):
    path, content = plan(apt_dir)
    if content is None:
        print('PASS: official Forky source indexes already enabled; unchanged:', path)
        return False
    st = path.stat()
    fd, tmp = tempfile.mkstemp(prefix='.tabletos-apt-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(content)
            if (os.fstat(f.fileno()).st_uid, os.fstat(f.fileno()).st_gid) != (st.st_uid, st.st_gid):
                os.fchown(f.fileno(), st.st_uid, st.st_gid)
            os.fchmod(f.fileno(), stat.S_IMODE(st.st_mode))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
    print('PASS: added deb-src to existing authenticated Forky stanza:', path)
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--etc', type=Path, default=Path('/etc/apt'))
    args = parser.parse_args()
    if args.etc.resolve() == Path('/etc/apt') and (os.geteuid() != 0 or not Path('/.dockerenv').exists() or os.environ.get('TABLETOS_AURORA_CI') != 'yes'):
        raise SystemExit('Refuse to modify APT outside the disposable Aurora build container')
    try:
        enable(args.etc)
    except (OSError, ValueError) as err:
        raise SystemExit('APT source preflight failed: ' + str(err))
