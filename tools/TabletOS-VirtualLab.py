#!/usr/bin/env python3
"""Disposable TabletOS VM on Windows/Linux (Python 3.9+, QEMU, IA32 OVMF)."""
import argparse
import base64
import binascii
import bz2
from collections import Counter
import ctypes
import platform
import string
import urllib.parse
import urllib.request
import hashlib
import json
import os
import pathlib
import re
import shutil
import socket
import stat
import struct
import subprocess
import tempfile
import time
import zipfile
import zlib

KERNEL = '6.12.120-tabletos-miix-p1'
MARKER = 'TABLETOS_BOOT_OK'
GUI_MARKER = 'TABLETOS_GUI_OK'
API = 'https://api.github.com'
REPO = 'rocky57/TabletOS'
INDEX = 'TabletOS-Miix-download.json'
GIB = 1024**3
FIRMWARE_REF = 'v10.1.0'
FIRMWARE_PAIRS = [('OVMF32_CODE_4M.fd', 'OVMF32_VARS_4M.fd'), ('OVMF32_CODE.fd', 'OVMF32_VARS.fd'), ('edk2-i386-code.fd', 'edk2-i386-vars.fd')]
EXTRA_PATHS = []



def executable(name):
    for root in EXTRA_PATHS:
        candidate=root/(name+('.exe' if os.name=='nt' else ''))
        if candidate.is_file(): return str(candidate.resolve())
    p = shutil.which(name)
    if not p:
        roots = []
        if os.name == 'nt':
            roots += [pathlib.Path(os.environ.get(k, default)) / 'qemu' for k, default in
                      [('ProgramFiles', r'C:\Program Files'), ('ProgramFiles(x86)', r'C:\Program Files (x86)'), ('LOCALAPPDATA', str(pathlib.Path.home() / 'AppData/Local'))]]
            roots += [pathlib.Path(os.environ.get('LOCALAPPDATA', str(pathlib.Path.home()))) / 'Programs' / 'qemu', pathlib.Path.home() / 'scoop/apps/qemu/current']
        for root in roots:
            candidate = root / (name + ('.exe' if os.name == 'nt' else ''))
            if candidate.is_file():
                p = str(candidate.resolve()); break
    if not p:
        hint = 'Install QEMU from https://www.qemu.org/download/ or provide --qemu-dir.' if name.startswith('qemu') else 'Install zstd (Debian/Ubuntu: sudo apt install zstd) or enable automatic dependency download.'
        raise RuntimeError('Missing executable: ' + name + '. ' + hint)
    return p


def fetch(url, limit, destination=None, size=None, digest=None):
    """HTTPS only; bounded streaming, atomic destination, verified expected digest."""
    if urllib.parse.urlsplit(url).scheme != 'https':
        raise ValueError('HTTPS required')
    request = urllib.request.Request(url, headers={'User-Agent':'TabletOS-VirtualLab/1.2','Accept':'application/vnd.github+json' if url.startswith(API+'/') else '*/*'})
    partial = None
    if destination:
        fd, name = tempfile.mkstemp(prefix=destination.name+'.', suffix='.partial', dir=destination.parent)
        os.close(fd)
        partial = pathlib.Path(name)
    import io
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            if urllib.parse.urlsplit(response.geturl()).scheme != 'https':
                raise ValueError('Insecure download redirect')
            with (partial.open('wb') if partial else io.BytesIO()) as f:
                h=hashlib.sha256(); n=0; last=0
                for block in iter(lambda: response.read(1024*1024), b''):
                    n+=len(block)
                    if n>limit: raise ValueError('Download exceeds bound')
                    h.update(block); f.write(block)
                    if destination and n-last>=64*1024**2:
                        print(f'  {destination.name}: {n/GIB:.2f} GiB',flush=True);last=n
                if size is not None and n!=size: raise ValueError('Download size mismatch: '+url)
                if digest is not None and h.hexdigest()!=digest: raise ValueError('Download SHA256 mismatch: '+url)
                if not partial: return f.getvalue()
        partial.replace(destination)
        return destination
    finally:
        if partial: partial.unlink(missing_ok=True)


def api(path):
    return json.loads(fetch(API+path, 24*1024**2))


def asset_url(asset, repo):
    url=asset['browser_download_url']; u=urllib.parse.urlsplit(url)
    if u.scheme!='https' or u.netloc.lower()!='github.com' or not u.path.lower().startswith('/'+repo.lower()+'/releases/download/') or u.query or u.fragment:
        raise ValueError('Unexpected public release asset URL')
    return url


def asset_digest(asset):
    d=asset.get('digest')
    if d is None: return None
    if not isinstance(d,str) or not d.startswith('sha256:') or not valid_digest(d[7:]): raise ValueError('Invalid GitHub asset digest')
    return d[7:]


def release_assets(release):
    assets=release.get('assets',[])
    return {a['name']:a for a in assets if a.get('state','uploaded')=='uploaded'}


def choose_release(channel='latest', tag=None):
    if tag:
        releases=[api('/repos/'+REPO+'/releases/tags/'+urllib.parse.quote(tag,safe=''))]
    else:
        releases=[]
        for page in range(1,101):
            batch=api(f'/repos/{REPO}/releases?per_page=100&page={page}')
            if not isinstance(batch,list): raise ValueError('Unexpected GitHub release response')
            releases+=batch
            if len(batch)<100: break
        else: raise RuntimeError('Too many releases to enumerate reliably; use --release TAG')
    candidates=[]
    for r in releases:
        name=r.get('tag_name','')
        if r.get('draft') or not r.get('published_at') or not re.fullmatch(r'miix-(?:performance-)?v[0-9]+\.[0-9]+\.[0-9]+-[0-9]+-[0-9]+',name): continue
        perf=name.startswith('miix-performance-')
        if channel=='performance' and not perf or channel=='standard' and perf: continue
        assets=release_assets(r)
        if INDEX in assets and 'TabletOS-Miix.zip.part001' in assets: candidates.append(r)
    if not candidates: raise RuntimeError('No published Miix image release found (drafts and installers excluded)')
    return max(candidates,key=lambda r:(r['published_at'],r.get('id',0)))


def read_index(data):
    if len(data)>1024**2: raise ValueError('Index too large')
    j=json.loads(data)
    if not isinstance(j,dict): raise ValueError('Invalid index object')
    if j.get('schema')!=1 or j.get('device')!='MIIX-300-10IBY' or not isinstance(j.get('parts'),list) or not 1<=len(j['parts'])<=64:
        raise ValueError('Not a TabletOS Miix download index')
    if not valid_digest(j.get('sha256')) or type(j.get('size')) is not int or not 0<j['size']<=64*GIB:
        raise ValueError('Invalid ZIP size or digest')
    for i,part in enumerate(j['parts'],1):
        name=f'TabletOS-Miix.zip.part{i:03}'
        if not isinstance(part,dict) or part.get('name')!=name or not valid_digest(part.get('sha256')) or type(part.get('size')) is not int or not 0<part['size']<=GIB:
            raise ValueError('Invalid ZIP part: '+name)
    if sum(p['size'] for p in j['parts'])!=j['size']: raise ValueError('ZIP part total mismatch')
    return j


def release_plan(channel,tag):
    release=choose_release(channel,tag); assets=release_assets(release); a=assets[INDEX]
    if type(a.get('size')) is not int or not 0<a['size']<=1024**2: raise ValueError('Invalid index asset size')
    data=fetch(asset_url(a,REPO),1024**2,size=a['size'],digest=asset_digest(a))
    index=read_index(data)
    build=index.get('build')
    if build is not None:
        prefix='miix-performance-v' if release['tag_name'].startswith('miix-performance-') else 'miix-v'
        if not isinstance(build,dict) or prefix+str(build.get('imageVersion'))+'-'+str(build.get('runId'))+'-'+str(build.get('buildAttempt'))!=release['tag_name']:
            raise ValueError('Release tag does not match image build identity')
    for part in index['parts']:
        a=assets.get(part['name'])
        if not a or a.get('size')!=part['size'] or asset_digest(a) not in (None,part['sha256']):
            raise ValueError('Incomplete or inconsistent release: '+part['name'])
        asset_url(a,REPO)
    return release,index,data


def file_matches(path,size,digest):
    if not path.is_file() or path.is_symlink() or path.stat().st_size!=size: return False
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()==digest


def space(path,needed):
    free=shutil.disk_usage(path).free
    if free<needed: raise RuntimeError(f'Insufficient free space at {path}: {free/GIB:.1f} GiB free, {needed/GIB:.1f} GiB needed. Use --work-dir on a larger disk.')


def fixed_drive_roots():
    if os.name=='nt':
        for letter in string.ascii_uppercase:
            root=letter+':\\'
            if ctypes.windll.kernel32.GetDriveTypeW(root)==3: yield pathlib.Path(root)


def select_storage(requested,minimum):
    if requested:
        p=pathlib.Path(requested).expanduser().resolve();p.mkdir(parents=True,exist_ok=True);space(p,minimum);return p
    candidates=list(fixed_drive_roots())+[pathlib.Path.home(),pathlib.Path.cwd(),pathlib.Path(tempfile.gettempdir())]
    ranked=[]
    for base in candidates:
        try: ranked.append((shutil.disk_usage(base).free,base))
        except OSError: continue
    for free,base in sorted(ranked,key=lambda a:a[0],reverse=True):
        if free<minimum: continue
        p=base/'TabletOS-VirtualLab-data'
        try:
            p.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=p): pass
            return p.resolve()
        except OSError: continue
    raise RuntimeError(f'No writable disk with {minimum/GIB:.1f} GiB free. Use --work-dir PATH.')


def download_image(plan,storage):
    release,index,data=plan
    if type(release.get('id')) is not int or release['id']<=0: raise ValueError('Invalid release ID')
    cache=storage/'downloads'/str(release['id'])
    cache.mkdir(parents=True,exist_ok=True)
    assets=release_assets(release)
    for part in index['parts']:
        target=cache/part['name']
        if file_matches(target,part['size'],part['sha256']):
            print('Cached and verified:',part['name'],flush=True);continue
        space(storage,part['size']+GIB)
        print('Downloading:',part['name'],flush=True)
        fetch(asset_url(assets[part['name']],REPO),part['size'],target,part['size'],part['sha256'])
    target=cache/INDEX
    target.write_bytes(data)
    return target


def fetch_firmware(work):
    # Use the official QEMU upstream IA32 pair, pinned to a known release tag.
    # Check Git blob object IDs before decompression; do not execute downloads.
    pair=FIRMWARE_PAIRS[-1]
    files=[]
    for name in pair:
        remote='pc-bios/'+name+'.bz2'
        meta=api('/repos/qemu/qemu/contents/'+remote+'?ref='+FIRMWARE_REF)
        url='https://raw.githubusercontent.com/qemu/qemu/'+FIRMWARE_REF+'/'+remote
        if meta.get('type')!='file' or meta.get('path')!=remote or not re.fullmatch('[a-f0-9]{40}',meta.get('sha','')) or type(meta.get('size')) is not int or not 0<meta['size']<=8*1024**2:
            raise ValueError('Unexpected QEMU firmware metadata')
        raw=fetch(url,8*1024**2,size=meta['size'])
        if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!=meta['sha']:
            raise ValueError('QEMU firmware Git blob mismatch')
        decoder=bz2.BZ2Decompressor();data=decoder.decompress(raw,max_length=8*1024**2+1)
        if not decoder.eof or decoder.unused_data or len(data)>8*1024**2: raise ValueError('Invalid firmware compression')
        f=work/name;f.write_bytes(data);files.append(f)
    if sum(f.stat().st_size for f in files)!=4*1024**2: raise ValueError('Unexpected QEMU flash layout')
    return tuple(files)


def portable_zstd(work):
    try: return executable('zstd')
    except RuntimeError:
        if os.name!='nt': raise
    machine=platform.machine().lower()
    if machine not in ('amd64','x86_64'): raise RuntimeError('Install native zstd and add it to PATH (automatic portable download supports Windows x64 only).')
    release=api('/repos/meta/zstd/releases/latest')
    assets=[a for a in release.get('assets',[]) if re.fullmatch(r'zstd-v?[0-9]+\.[0-9]+\.[0-9]+-win64\.zip',a.get('name',''))]
    if len(assets)!=1: raise RuntimeError('Official zstd win64 ZIP unavailable; install zstd manually.')
    a=assets[0];digest=asset_digest(a)
    if not digest or type(a.get('size')) is not int or not 0<a['size']<=64*1024**2: raise RuntimeError('Official zstd asset has no valid SHA256/size; install zstd manually.')
    archive=work/'zstd-portable.zip'
    repo='facebook/zstd' if urllib.parse.urlsplit(a['browser_download_url']).path.lower().startswith('/facebook/zstd/') else 'meta/zstd'
    fetch(asset_url(a,repo),a['size'],archive,a['size'],digest)
    with zipfile.ZipFile(archive) as z:
        entries=[i for i in z.infolist() if not i.is_dir() and pathlib.PurePosixPath(i.filename).name.lower()=='zstd.exe']
        if len(entries)!=1 or not 0<entries[0].file_size<=32*1024**2: raise ValueError('Unexpected portable zstd ZIP')
        target=work/'zstd.exe'
        with z.open(entries[0]) as src,target.open('xb') as dst: copy_hash(src,dst,entries[0].file_size)
    return str(target)


def regular(path):
    path = pathlib.Path(path).resolve(strict=True)
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError('Expected a regular file, not a physical disk: ' + str(path))
    return path


def copy_hash(src, dst, limit=None, full=None):
    h = hashlib.sha256()
    count = 0
    for block in iter(lambda: src.read(1024 * 1024), b''):
        count += len(block)
        if limit is not None and count > limit:
            raise ValueError('Input exceeds declared size')
        h.update(block)
        if full is not None:
            full.update(block)
        dst.write(block)
    return count, h.hexdigest()


def valid_digest(v):
    return isinstance(v, str) and re.fullmatch('[a-f0-9]{64}', v) is not None


def join_parts(index, work):
    """Use exactly the parts named in the TabletOS release index, verify every hash."""
    j = read_index(index.read_text(encoding='utf-8'))
    space(work,j['size'])
    parts = j['parts']
    target = work / 'TabletOS-Miix.zip'
    full = hashlib.sha256()
    total = 0
    with target.open('xb') as f:
        for i, part in enumerate(parts, 1):
            name = f'TabletOS-Miix.zip.part{i:03}'
            if part.get('name') != name or not valid_digest(part.get('sha256')) or type(part.get('size')) is not int or not 0 < part['size'] <= 1024**3:
                raise ValueError('Invalid ZIP part: ' + name)
            if total + part['size'] > j['size']:
                raise ValueError('ZIP parts exceed declared total')
            source = regular(index.parent / name)
            if source.stat().st_size != part['size']:
                raise ValueError('Wrong part size: ' + name)
            with source.open('rb') as g:
                n, digest = copy_hash(g, f, part['size'], full)
            if n != part['size'] or digest != part['sha256']:
                raise ValueError('Part checksum mismatch: ' + name)
            total += n
    if total != j['size'] or full.hexdigest() != j['sha256']:
        raise ValueError('Combined ZIP checksum mismatch')
    return target


def disk_zip_entry(z, manifest=None):
    """The installer includes initrd.img in its EFI kit; that is NOT a disk."""
    entries = []
    ignored = []
    for entry in z.infolist():
        if entry.is_dir() or not entry.filename.lower().endswith(('.img', '.img.zst')):
            continue
        # ZIP paths are POSIX, but tolerate Windows separators for classification.
        path = pathlib.PurePosixPath(entry.filename.replace('\\', '/').lower())
        if 'internal-efi-kit' in path.parts or re.match(r'^(?:initrd|initramfs|vmlinuz)(?:[.\-_]|$)', path.name):
            ignored.append(entry.filename)
            continue
        entries.append(entry)
    if len(entries) != 1:
        names = ', '.join(i.filename for i in entries[:12]) or '(none)'
        raise ValueError('ZIP must contain exactly one SD disk image (excluding EFI boot files); found %d: %s' % (len(entries), names))
    entry = entries[0]
    if manifest is not None:
        # The release packager places the SD payload at archive root. The
        # manifest must explicitly bind it, never guess from an EFI kit file.
        if '/' in entry.filename or '\\' in entry.filename:
            raise ValueError('Installer SD image must be at ZIP root')
        files = manifest.get('files')
        if not isinstance(files, dict) or entry.filename not in files:
            raise ValueError('SD image is not listed in installer manifest: ' + entry.filename)
    return entry, ignored


def extract_image(src, work, report=None, offline=False):
    raw_spec = None
    src = regular(src)
    if src.suffix.lower() == '.json':
        print('Joining and verifying ZIP parts:', src, flush=True)
        src = join_parts(src, work)
    if src.suffix.lower() == '.zip':
        with zipfile.ZipFile(src) as z:
            manifest = None
            manifest_entries = [i for i in z.infolist() if i.filename == 'WINDOWS-INSTALLER.json']
            if manifest_entries:
                if len(manifest_entries) != 1 or manifest_entries[0].file_size > 1024**2:
                    raise ValueError('Ambiguous or oversized installer manifest')
                manifest = json.loads(z.read(manifest_entries[0]))
                if not isinstance(manifest, dict) or manifest.get('device') != 'MIIX-300-10IBY':
                    raise ValueError('Wrong installer device')
            entry, ignored = disk_zip_entry(z, manifest)
            print('Selected SD image:', entry.filename, flush=True)
            if ignored:
                print('Ignoring EFI boot files:', ', '.join(ignored), flush=True)
            if report is not None:
                report['selected_image'] = entry.filename
                report['ignored_boot_files'] = ignored
            # Never extract arbitrary names from archives.
            target = work / ('input.img.zst' if entry.filename.lower().endswith('.zst') else 'input.img')
            spec = None
            if manifest is not None:
                spec = manifest['files'][entry.filename]
                raw_spec = manifest.get('raw')
                if raw_spec is not None and (not isinstance(raw_spec, dict) or type(raw_spec.get('size')) is not int or not 0<raw_spec['size']<=64*GIB or not valid_digest(raw_spec.get('sha256'))): raise ValueError('Invalid raw image manifest')
                if report is not None:
                    report['image_build'] = manifest.get('build')
                    root=manifest.get('rootUuid','');slot=manifest.get('slot','')
                    if re.fullmatch(r'[0-9a-f-]{36}',root) and slot.startswith(root+'-'):
                        match=re.fullmatch(r'([A-Za-z0-9.+~_-]{1,100})-[a-f0-9]{12}',slot[len(root)+1:])
                        if match: report['manifest_kernel']=match.group(1)
                if not isinstance(spec, dict) or type(spec.get('size')) is not int or spec['size'] != entry.file_size or not valid_digest(spec.get('sha256')):
                    raise ValueError('Image manifest mismatch')
            space(work,entry.file_size + (raw_spec['size'] if raw_spec and entry.filename.lower().endswith('.zst') else 0))
            with z.open(entry) as a, target.open('xb') as b:
                n, digest = copy_hash(a, b, entry.file_size)
            if n != entry.file_size or (spec and digest != spec['sha256']):
                raise ValueError('Image checksum mismatch')
            src = target
    if src.name.lower().endswith('.img.zst'):
        target = work / 'disk.img'
        if raw_spec: space(work,raw_spec['size']+GIB)
        print('Decompressing SD disk image:', src, flush=True)
        tool=executable('zstd') if offline else portable_zstd(work)
        subprocess.run([tool, '-d', '-o', str(target), str(src)], check=True)
        src = target
    if src.suffix.lower() != '.img':
        raise ValueError('Expected .img, .img.zst, ZIP or TabletOS-Miix-download.json')
    if raw_spec:
        if not file_matches(src,raw_spec['size'],raw_spec['sha256']): raise ValueError('Raw image checksum mismatch')
        print('PASS: raw SD disk size and SHA256 verified', flush=True)
    return regular(src)


def firmware_paths(code, vars_file, work=None, offline=False):
    if code is None:
        roots = [pathlib.Path('/usr/share/OVMF'), pathlib.Path('/usr/share/edk2/ovmf-ia32'), pathlib.Path('/usr/share/edk2-ovmf/ia32'), pathlib.Path('/usr/share/qemu'), pathlib.Path('/usr/share/qemu/firmware')]
        try:
            qemu = pathlib.Path(executable('qemu-system-x86_64')).parent
            roots += [qemu, qemu / 'share', qemu / 'share' / 'qemu', qemu / 'pc-bios']
        except RuntimeError:
            pass
        for root in roots:
            for code_name, vars_name in FIRMWARE_PAIRS:
                if (root / code_name).is_file() and (root / vars_name).is_file():
                    return regular(root / code_name), regular(vars_file or root / vars_name)
        if work is not None and not offline and vars_file is None:
            print('Downloading official IA32 firmware from QEMU '+FIRMWARE_REF,flush=True)
            return fetch_firmware(work)
        raise RuntimeError('IA32 OVMF not found. Specify --firmware CODE and --vars VARS, or a combined IA32 image.')
    code = regular(code)
    if vars_file is None and ('_CODE' in code.name or '-code.fd' in code.name):
        companion = code.with_name(code.name.replace('_CODE','_VARS',1).replace('-code.fd','-vars.fd',1))
        if not companion.is_file():
            raise ValueError('Split OVMF CODE needs matching --vars template')
        vars_file = companion
    return code, regular(vars_file) if vars_file else None


class QMPError(RuntimeError):
    pass


class QMP:
    def __init__(self, sock):
        self.f = sock.makefile('rwb')
        try:
            if 'QMP' not in self.read():
                raise QMPError('Missing QMP greeting')
            self.call('qmp_capabilities')
        except BaseException:
            self.f.close()
            raise

    def close(self):
        self.f.close()

    def read(self):
        line = self.f.readline()
        if not line:
            raise EOFError('QMP disconnected')
        return json.loads(line)

    def call(self, cmd, **args):
        self.f.write((json.dumps({'execute': cmd, 'arguments': args}) + '\n').encode())
        self.f.flush()
        while True:
            r = self.read()
            if 'error' in r:
                raise QMPError(str(r['error']))
            if 'return' in r:
                return r['return']


def serial_marker(serial, marker):
    # The serial getty prints its login prompt without a final newline.
    # Accept only a bare marker or that exact known prefix, never log lines,
    # shell commands or arbitrary substring matches. Strip terminal CSI codes.
    text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', serial)
    pattern = re.compile(r'(?:tabletos login:[ \t]*)?' + re.escape(marker))
    return any(pattern.fullmatch(line.strip()) for line in text.splitlines())


def boot_status(serial, expected):
    kernel = re.search(r'Linux version ' + re.escape(expected) + r'(?=\s|$)', serial) is not None
    return kernel, serial_marker(serial, MARKER)


def gui_failed(serial):
    return serial_marker(serial, 'TABLETOS_GUI_FAILED')


def gui_status(serial):
    return not gui_failed(serial) and serial_marker(serial, GUI_MARKER)


def record_gui_diagnostics(report, serial):
    report['gui_failed'] = gui_failed(serial)
    report['gui_diagnostics_complete'] = (serial_marker(serial, 'TABLETOS_GUI_DIAGNOSTICS_END') or serial_marker(serial, 'TABLETOS_GUI_CAPTURE_DIAGNOSTICS_END'))
    report['llvmpipe_segfaults'] = len(re.findall(r'llvmpipe[^\n]*: segfault', serial))


def nonuniform_frame(path, size):
    # capture() has already parsed and validated the complete binary P6 frame.
    # Reject uniform black (or any single-color) frames, not a visual UI test.
    pixels = size[0] * size[1]
    if pixels < 2:
        return False
    with path.open('rb') as f:
        f.seek(-pixels * 3, 2)
        raw = f.read(pixels * 3)
    return len(raw) == pixels * 3 and raw != raw[:3] * pixels


def frame_signal(path, size):
    """Reject almost-empty frames and QEMU's inactive-output text placeholder.

    This is deliberately a conservative content gate, not visual recognition.
    Sample a fixed grid, quantize colors, then measure how much of the screen
    differs from the dominant color and whether content spans both axes.
    """
    w, h = size
    if w < 32 or h < 32:
        return {'usable': False, 'reason': 'too-small', 'foreground': 0.0, 'span_x': 0.0, 'span_y': 0.0}
    with path.open('rb') as f:
        f.seek(-w * h * 3, 2)
        raw = f.read(w * h * 3)
    if len(raw) != w * h * 3:
        raise ValueError('Incomplete frame for content gate')
    nx, ny = min(96, w), min(96, h)
    samples = []
    for y in range(ny):
        py = (2*y+1)*h//(2*ny)
        for x in range(nx):
            px = (2*x+1)*w//(2*nx)
            pos = (py*w+px)*3
            color = (raw[pos]>>4, raw[pos+1]>>4, raw[pos+2]>>4)
            samples.append((x, y, color))
    background, count = Counter(c for _, _, c in samples).most_common(1)[0]
    fg = [(x,y) for x,y,c in samples if c != background]
    frac = len(fg) / len(samples)
    sx = (max(x for x,_ in fg)-min(x for x,_ in fg)+1)/nx if fg else 0.0
    sy = (max(y for _,y in fg)-min(y for _,y in fg)+1)/ny if fg else 0.0
    usable = frac >= 0.02 and sx >= 0.20 and sy >= 0.20
    return {'usable': usable, 'reason': 'content' if usable else 'sparse-or-inactive-output',
            'foreground': round(frac,5), 'span_x': round(sx,4), 'span_y': round(sy,4)}


def ppm_to_png(source, target):
    """QEMU emits binary P6 PPM; convert without third-party dependencies."""
    with source.open('rb') as f:
        def token():
            b = f.read(1)
            while b and (b.isspace() or b == b'#'):
                if b == b'#':
                    f.readline()
                b = f.read(1)
            result = bytearray()
            while b and not b.isspace():
                result += b
                if len(result) > 32:
                    raise ValueError('Bad PPM header')
                b = f.read(1)
            if b == b'\r':
                pos = f.tell()
                if f.read(1) != b'\n':
                    f.seek(pos)
            return bytes(result)
        if token() != b'P6':
            raise ValueError('Expected QEMU P6 screenshot')
        width, height, maxval = int(token()), int(token()), int(token())
        if not (1 <= width <= 8192 and 1 <= height <= 8192 and width * height <= 16_777_216 and maxval == 255):
            raise ValueError('Unsupported PPM dimensions/format')
        raw = f.read(width * height * 3 + 1)
        if len(raw) != width * height * 3:
            raise ValueError('Incomplete PPM screenshot')
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    stride = width * 3
    scan = b''.join(b'\x00' + raw[i:i + stride] for i in range(0, len(raw), stride))
    data = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(scan, 3)) + chunk(b'IEND', b'')
    target.write_bytes(data)
    return width, height


def capture(qmp, out, stem):
    partial = out / (stem + '.partial.ppm')
    ppm = out / (stem + '.ppm')
    png = out / (stem + '.png')
    png_tmp = out / (stem + '.partial.png')
    try:
        qmp.call('screendump', filename=str(partial))
        size = ppm_to_png(partial, png_tmp)
        partial.replace(ppm)
        png_tmp.replace(png)
        return size
    finally:
        partial.unlink(missing_ok=True)
        png_tmp.unlink(missing_ok=True)


def drive_path(path):
    # QEMU option-list escaping; subprocess handles spaces and Windows paths.
    return str(path).replace(',', ',,')


def vm_command(qemu, disk, code, vars_file, work, out, port, args):
    cpu = getattr(args, 'cpu_model', None) or ('Westmere' if args.accel == 'tcg' else 'host')
    vga = getattr(args, 'vga', None) or 'std'
    cmd = [qemu, '-machine', 'q35', '-accel', args.accel, '-cpu', cpu, '-smp', '4', '-m', '2048',
           '-drive', f'if=none,id=sd,format=qcow2,file={drive_path(disk)}', '-device', 'virtio-blk-pci,drive=sd,bootindex=1',
           '-smbios', 'type=1,product=TabletOS Virtual Lab', '-vga', vga, '-device', 'qemu-xhci', '-device', 'usb-tablet', '-nic', 'none', '-monitor', 'none',
           '-serial', f'file:{out / "serial.log"}', '-qmp', f'tcp:127.0.0.1:{port},server=on,wait=off', '-no-reboot']
    if vars_file:
        var = work / 'vars.fd'
        shutil.copyfile(vars_file, var)
        cmd += ['-drive', f'if=pflash,format=raw,readonly=on,file={drive_path(code)}', '-drive', f'if=pflash,format=raw,file={drive_path(var)}']
    else:
        cmd += ['-bios', str(code)]
    if args.headless:
        cmd += ['-display', 'none']
    return cmd


def save_guest_capture(serial, out, report):
    """Recover optional guest PNG; checksum and dimensions, never a GUI pass."""
    pattern = r"^TABLETOS_GUEST_PNG ([0-9a-f]{64}) ([A-Za-z0-9+/=]{1,699052})\r?$"
    matches = list(re.finditer(pattern, serial, re.M))
    if not matches:
        return
    try:
        match = matches[-1]
        data = base64.b64decode(match[2], validate=True)
        if not (33 <= len(data) <= 524288) or hashlib.sha256(data).hexdigest() != match[1]:
            raise ValueError('guest PNG checksum or size mismatch')
        if data[:16] != b'\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR' or not data.endswith(b'IEND\xaeB`\x82'):
            raise ValueError('guest PNG header or end marker missing')
        width, height = struct.unpack('>II', data[16:24])
        if not (1 <= width <= 8192 and 1 <= height <= 8192 and width*height <= 16777216):
            raise ValueError('guest PNG dimensions out of range')
        (out/'guest-screen.png').write_bytes(data)
        report['guest_screenshot_saved'] = True
        report['guest_screenshot_size'] = [width, height]
    except (ValueError, binascii.Error, OSError) as exc:
        report['guest_screenshot_error'] = str(exc)


def read_serial(out):
    p = out / 'serial.log'
    return p.read_text(encoding='utf-8', errors='replace') if p.exists() else ''


def run_vm(args, out, report):
    qemu, imgtool = executable('qemu-system-x86_64'), executable('qemu-img')
    print('QEMU:',qemu,flush=True)
    plan=None
    minimum=2*GIB
    if args.image is None:
        if args.offline: raise ValueError('--offline requires a local image')
        plan=release_plan(args.channel,args.release)
        report['release_tag']=plan[0]['tag_name']
        report['release_published_at']=plan[0]['published_at']
        print('Selected release:',report['release_tag'],flush=True)
        minimum+=3*plan[1]['size']+4*GIB
    elif args.image.suffix.lower()=='.json':
        minimum+=2*read_index(regular(args.image).read_text(encoding='utf-8'))['size']+4*GIB
    storage=select_storage(args.work_dir,minimum)
    report['work_storage']=str(storage)
    print('Work storage:',storage,flush=True)
    with tempfile.TemporaryDirectory(prefix='tabletos-vm-',dir=storage) as tmp:
        work = pathlib.Path(tmp)
        code, vars_file = firmware_paths(args.firmware, args.vars, work, args.offline)
        report['firmware']=[str(code),str(vars_file) if vars_file else None]
        if plan: args.image=download_image(plan,storage)
        src = extract_image(args.image, work, report, args.offline)
        if args.expect is None:
            if plan and not report.get('manifest_kernel'): raise ValueError('Downloaded image lacks exact kernel identity; supply --expect explicitly')
            args.expect=report.get('manifest_kernel',KERNEL)
        report['expected_kernel']=args.expect
        space(work,GIB)
        disk = work / 'overlay.qcow2'
        subprocess.run([imgtool, 'create', '-f', 'qcow2', '-F', 'raw', '-b', str(src), str(disk)], check=True)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        cmd = vm_command(qemu, disk, code, vars_file, work, out, port, args)
        report['command'] = cmd
        with (out / 'qemu.log').open('wb') as log:
            proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
            try:
                hard_deadline = time.monotonic() + args.seconds
                deadline = hard_deadline
                conn = None
                while time.monotonic() < deadline and proc.poll() is None:
                    try:
                        conn = socket.create_connection(('127.0.0.1', port), timeout=1)
                        break
                    except OSError:
                        time.sleep(1)
                if conn is None:
                    raise RuntimeError('QEMU did not expose QMP; see qemu.log')
                with conn:
                    conn.settimeout(10)
                    qmp = QMP(conn)
                    try:
                        after = None
                        announced_boot = False
                        good_frames = 0
                        while time.monotonic() < deadline and proc.poll() is None:
                            report['vm_running'] = bool(qmp.call('query-status')['running'])
                            serial = read_serial(out)
                            kernel, marker = boot_status(serial, args.expect)
                            gui = gui_status(serial)
                            report.update(kernel_seen=kernel, boot_marker_seen=marker, gui_marker_seen=gui)
                            record_gui_diagnostics(report, serial)
                            ready = kernel and marker and gui and not report['llvmpipe_segfaults']
                            if kernel and marker and not announced_boot:
                                announced_boot = True
                                print('Guest boot marker received', flush=True)
                                try:
                                    capture(qmp, out, 'boot-marker')
                                except (QMPError, ValueError, OSError) as exc:
                                    report['boot_marker_capture_error'] = str(exc)
                            # Never retain success from an old screenshot after a later
                            # failed capture, inactive output or missing guest marker.
                            report['post_gui_capture'] = False
                            report['frame_usable'] = False
                            try:
                                report['screenshot_size'] = capture(qmp, out, 'screen')
                                if kernel and marker:
                                    report['post_boot_capture'] = True
                                report['frame_nonuniform'] = nonuniform_frame(out / 'screen.ppm', report['screenshot_size'])
                                report['frame_signal'] = frame_signal(out / 'screen.ppm', report['screenshot_size'])
                                report['frame_usable'] = report['frame_signal']['usable']
                                report['post_gui_capture'] = bool(ready and report['frame_usable'])
                                report.pop('screenshot_error', None)
                            except (QMPError, ValueError, OSError) as exc:
                                report['screenshot_error'] = str(exc)
                                report['frame_nonuniform'] = False
                            good_frames = good_frames + 1 if report['post_gui_capture'] else 0
                            report['consecutive_gui_frames'] = good_frames
                            # Start the short observation window only after two usable
                            # post-GUI captures. If output disappears, continue until
                            # the original deadline rather than publish a blank screen.
                            observed = (good_frames >= 2) if args.require_gui else (kernel and marker)
                            if observed and after is None:
                                after = time.monotonic()
                                print('Guest ready: ' + ('two usable post-GUI frames' if args.require_gui else 'boot marker'), flush=True)
                                if args.after_boot is not None:
                                    deadline = min(hard_deadline, after + args.after_boot)
                            elif args.require_gui and good_frames == 0 and after is not None:
                                after = None
                                deadline = hard_deadline
                            if args.require_gui and report['gui_failed'] and report['gui_diagnostics_complete']:
                                print('FAIL: guest GUI probe failed; diagnostics saved', flush=True)
                                break
                            time.sleep(min(5, max(0, deadline - time.monotonic())))
                    finally:
                        qmp.close()
            finally:
                report['qemu_exit_before_cleanup'] = proc.poll()
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                serial = read_serial(out)
                report['kernel_seen'], report['boot_marker_seen'] = boot_status(serial, args.expect)
                report['gui_marker_seen'] = gui_status(serial)
                record_gui_diagnostics(report, serial)
                save_guest_capture(serial, out, report)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image', nargs='?', type=pathlib.Path, help='Local image or index; omit to download newest published Miix release')
    p.add_argument('--channel', choices=['latest','performance','standard'], default='latest', help='Release selection (default: newest published Miix image including prereleases)')
    p.add_argument('--release', help='Download a specific Miix release tag')
    p.add_argument('--work-dir', type=pathlib.Path, help='Storage for temporary VM files and verified release cache; default selects writable drive with most free space')
    p.add_argument('--qemu-dir', type=pathlib.Path, help='Directory containing QEMU executables')
    p.add_argument('--offline', action='store_true', help='Use local image and installed dependencies only; no downloads')
    p.add_argument('--firmware', type=pathlib.Path, help='IA32 OVMF CODE or combined firmware (auto-detect common IA32 paths if omitted)')
    p.add_argument('--vars', type=pathlib.Path, help='Matching OVMF VARS template (copied to temporary directory)')
    p.add_argument('--output', type=pathlib.Path, help='New or empty result directory; default creates a unique subdirectory of tabletos-vm-results')
    p.add_argument('--seconds', type=int, default=540, help='Maximum VM run time, excluding extraction')
    p.add_argument('--after-boot', type=int, help='Optionally stop this many seconds after confirmed boot, within the total time limit')
    p.add_argument('--headless', action='store_true')
    p.add_argument('--require-gui', action='store_true', help='Require VM guest Phosh/Wayland/D-Bus marker and subsequent real framebuffer capture (v0.6.2+)')
    p.add_argument('--accel', choices=['tcg', 'kvm'], default='tcg', help='Portable TCG default; Linux KVM optional')
    p.add_argument('--cpu-model', choices=['Westmere', 'max', 'host'], help='Default: Westmere for TCG (no AVX), host for KVM; max is diagnostic only')
    p.add_argument('--vga', choices=['std', 'virtio'], help='Override the virtual GPU; default std (Bochs), virtio for comparison')
    p.add_argument('--expect', help='Exact expected kernel; otherwise read image manifest (raw/local legacy default: '+KERNEL+')')
    a = p.parse_args(argv)
    if a.offline and a.image is None: p.error('--offline requires a local image')
    if a.image is not None and a.release: p.error('Choose a local image or --release, not both')
    EXTRA_PATHS.clear()
    if a.qemu_dir: EXTRA_PATHS.insert(0,a.qemu_dir.resolve())
    if a.seconds < 10 or (a.after_boot is not None and a.after_boot < 1):
        p.error('Invalid run time')
    if (a.accel == 'tcg' and a.cpu_model == 'host') or (a.accel == 'kvm' and a.cpu_model == 'max'):
        p.error('CPU model incompatible with accelerator')
    if a.accel == 'kvm' and os.name == 'nt':
        p.error('KVM is Linux only; use TCG on Windows')
    if a.output:
        out = a.output.resolve()
        out.mkdir(parents=True, exist_ok=True)
        if any(out.iterdir()):
            p.error('--output must be a new or empty directory (avoid stale evidence)')
    else:
        base = pathlib.Path('tabletos-vm-results').resolve()
        base.mkdir(parents=True, exist_ok=True)
        out = pathlib.Path(tempfile.mkdtemp(prefix='run-', dir=base))
    report = {'expected_kernel': a.expect or KERNEL, 'kernel_seen': False, 'boot_marker_seen': False, 'vm_running': False,
              'desktop_verified': False, 'gui_failed': False, 'gui_diagnostics_complete': False, 'llvmpipe_segfaults': 0, 'frame_nonuniform': False, 'frame_usable': False, 'consecutive_gui_frames': 0, 'gui_marker_seen': False, 'post_gui_capture': False, 'require_gui': a.require_gui, 'post_boot_capture': False, 'topology': 'single virtual SD image, IA32 UEFI, not physical Miix/rEFInd split boot'}
    try:
        run_vm(a, out, report)
    except KeyboardInterrupt:
        report['interrupted'] = True
    except (OSError, EOFError, ValueError, KeyError, RuntimeError, TypeError, AttributeError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        report['error'] = str(exc)
    finally:
        report['screenshot_saved'] = (out / 'screen.png').is_file()
        report['boot_ok'] = bool(report['kernel_seen'] and report['boot_marker_seen'])
        report['gui_ready'] = bool(report['gui_marker_seen'] and not report['gui_failed'] and not report['llvmpipe_segfaults'] and report['post_gui_capture'] and report['frame_nonuniform'] and report['frame_usable'] and report['consecutive_gui_frames'] >= 2 and report['screenshot_saved'] and report['boot_ok'])
        premature_exit = report.get('qemu_exit_before_cleanup') is not None
        report['result'] = 'ERROR' if report.get('error') or report.get('interrupted') or premature_exit else ('PASS' if report['boot_ok'] and report['screenshot_saved'] and report['post_boot_capture'] and (not a.require_gui or report['gui_ready']) else 'INCONCLUSIVE')
        (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, indent=2))
        print('Results:', out, '\nInspect screen.png manually: GUI PASS requires guest readiness and repeated content-bearing frames; inspect layout manually.' if a.require_gui else '\nInspect screen.png manually: boot-only PASS does not verify desktop.')
    return 0 if report['result'] == 'PASS' else 2


if __name__ == '__main__':
    raise SystemExit(main())
