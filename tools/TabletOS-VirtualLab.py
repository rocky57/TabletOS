#!/usr/bin/env python3
"""Disposable TabletOS VM on Windows/Linux (Python 3.9+, QEMU, IA32 OVMF)."""
import argparse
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


def executable(name):
    p = shutil.which(name)
    if not p and os.name == 'nt':
        candidate = pathlib.Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'qemu' / (name + '.exe')
        if candidate.is_file():
            p = str(candidate)
    if not p:
        raise RuntimeError('Missing executable: ' + name)
    return p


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
    j = json.loads(index.read_text(encoding='utf-8'))
    parts = j['parts']
    if j.get('schema') != 1 or j.get('device') != 'MIIX-300-10IBY' or not isinstance(parts, list) or not 1 <= len(parts) <= 64:
        raise ValueError('Not a TabletOS Miix download index')
    if not valid_digest(j.get('sha256')) or type(j.get('size')) is not int or not 0 < j['size'] <= 64 * 1024**3:
        raise ValueError('Invalid ZIP size or digest')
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


def extract_image(src, work):
    src = regular(src)
    if src.suffix.lower() == '.json':
        src = join_parts(src, work)
    if src.suffix.lower() == '.zip':
        with zipfile.ZipFile(src) as z:
            entries = [i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith(('.img', '.img.zst'))]
            if len(entries) != 1:
                raise ValueError('ZIP must contain exactly one raw image or .img.zst')
            entry = entries[0]
            # Never extract arbitrary names from archives.
            target = work / ('input.img.zst' if entry.filename.lower().endswith('.zst') else 'input.img')
            spec = None
            if 'WINDOWS-INSTALLER.json' in z.namelist():
                manifest = json.loads(z.read('WINDOWS-INSTALLER.json'))
                if manifest.get('device') != 'MIIX-300-10IBY':
                    raise ValueError('Wrong installer device')
                spec = manifest['files'][entry.filename]
                if spec['size'] != entry.file_size or not valid_digest(spec['sha256']):
                    raise ValueError('Image manifest mismatch')
            with z.open(entry) as a, target.open('xb') as b:
                n, digest = copy_hash(a, b, entry.file_size)
            if n != entry.file_size or (spec and digest != spec['sha256']):
                raise ValueError('Image checksum mismatch')
            src = target
    if src.name.lower().endswith('.img.zst'):
        target = work / 'disk.img'
        subprocess.run([executable('zstd'), '-d', '-o', str(target), str(src)], check=True)
        src = target
    if src.suffix.lower() != '.img':
        raise ValueError('Expected .img, .img.zst, ZIP or TabletOS-Miix-download.json')
    return regular(src)


def firmware_paths(code, vars_file):
    if code is None:
        roots = [pathlib.Path('/usr/share/OVMF'), pathlib.Path('/usr/share/edk2/ovmf-ia32'), pathlib.Path('/usr/share/edk2-ovmf/ia32')]
        if os.name == 'nt':
            qemu = pathlib.Path(executable('qemu-system-x86_64')).parent
            roots += [qemu, qemu / 'share', qemu / 'share' / 'qemu']
        for root in roots:
            for code_name, vars_name in [('OVMF32_CODE_4M.fd', 'OVMF32_VARS_4M.fd'), ('OVMF32_CODE.fd', 'OVMF32_VARS.fd')]:
                if (root / code_name).is_file() and (root / vars_name).is_file():
                    return regular(root / code_name), regular(vars_file or root / vars_name)
        raise RuntimeError('IA32 OVMF not found. Specify --firmware CODE and --vars VARS, or a combined IA32 image.')
    code = regular(code)
    if vars_file is None and '_CODE' in code.name:
        companion = code.with_name(code.name.replace('_CODE', '_VARS', 1))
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


def boot_status(serial, expected):
    kernel = re.search(r'Linux version ' + re.escape(expected) + r'(?=\s|$)', serial) is not None
    marker = any(line.strip() == MARKER for line in serial.splitlines())
    return kernel, marker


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
    cmd = [qemu, '-machine', 'q35', '-accel', args.accel, '-cpu', 'max' if args.accel == 'tcg' else 'host', '-smp', '4', '-m', '2048',
           '-drive', f'if=none,id=sd,format=qcow2,file={drive_path(disk)}', '-device', 'virtio-blk-pci,drive=sd,bootindex=1',
           '-vga', 'std', '-device', 'qemu-xhci', '-device', 'usb-tablet', '-nic', 'none', '-monitor', 'none',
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


def read_serial(out):
    p = out / 'serial.log'
    return p.read_text(encoding='utf-8', errors='replace') if p.exists() else ''


def run_vm(args, out, report):
    qemu, imgtool = executable('qemu-system-x86_64'), executable('qemu-img')
    code, vars_file = firmware_paths(args.firmware, args.vars)
    with tempfile.TemporaryDirectory(prefix='tabletos-vm-') as tmp:
        work = pathlib.Path(tmp)
        src = extract_image(args.image, work)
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
                deadline = time.monotonic() + args.seconds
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
                        while time.monotonic() < deadline and proc.poll() is None:
                            report['vm_running'] = bool(qmp.call('query-status')['running'])
                            kernel, marker = boot_status(read_serial(out), args.expect)
                            report.update(kernel_seen=kernel, boot_marker_seen=marker)
                            if kernel and marker and after is None:
                                after = time.monotonic()
                                print('PASS: expected kernel and guest boot marker', flush=True)
                                if args.after_boot is not None:
                                    deadline = min(deadline, after + args.after_boot)
                                try:
                                    capture(qmp, out, 'boot-marker')
                                except (QMPError, ValueError, OSError) as exc:
                                    report['boot_marker_capture_error'] = str(exc)
                            try:
                                report['screenshot_size'] = capture(qmp, out, 'screen')
                                if kernel and marker:
                                    report['post_boot_capture'] = True
                                report.pop('screenshot_error', None)
                            except (QMPError, ValueError, OSError) as exc:
                                report['screenshot_error'] = str(exc)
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
                report['kernel_seen'], report['boot_marker_seen'] = boot_status(read_serial(out), args.expect)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image', type=pathlib.Path, help='Local .img, .img.zst, ZIP or release download JSON with all parts alongside')
    p.add_argument('--firmware', type=pathlib.Path, help='IA32 OVMF CODE or combined firmware (auto-detect common IA32 paths if omitted)')
    p.add_argument('--vars', type=pathlib.Path, help='Matching OVMF VARS template (copied to temporary directory)')
    p.add_argument('--output', type=pathlib.Path, help='New or empty result directory; default creates a unique subdirectory of tabletos-vm-results')
    p.add_argument('--seconds', type=int, default=540, help='Maximum VM run time, excluding extraction')
    p.add_argument('--after-boot', type=int, help='Optionally stop this many seconds after confirmed boot, within the total time limit')
    p.add_argument('--headless', action='store_true')
    p.add_argument('--accel', choices=['tcg', 'kvm'], default='tcg', help='Portable TCG default; Linux KVM optional')
    p.add_argument('--expect', default=KERNEL)
    a = p.parse_args(argv)
    if a.seconds < 10 or (a.after_boot is not None and a.after_boot < 1):
        p.error('Invalid run time')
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
    report = {'expected_kernel': a.expect, 'kernel_seen': False, 'boot_marker_seen': False, 'vm_running': False,
              'desktop_verified': False, 'post_boot_capture': False, 'topology': 'single virtual SD image, IA32 UEFI, not physical Miix/rEFInd split boot'}
    try:
        run_vm(a, out, report)
    except KeyboardInterrupt:
        report['interrupted'] = True
    except (OSError, EOFError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        report['error'] = str(exc)
    finally:
        report['screenshot_saved'] = (out / 'screen.png').is_file()
        report['boot_ok'] = bool(report['kernel_seen'] and report['boot_marker_seen'])
        premature_exit = report.get('qemu_exit_before_cleanup') is not None
        report['result'] = 'ERROR' if report.get('error') or report.get('interrupted') or premature_exit else ('PASS' if report['boot_ok'] and report['screenshot_saved'] and report['post_boot_capture'] else 'INCONCLUSIVE')
        (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(report, indent=2))
        print('Results:', out, '\nInspect screen.png manually: PASS checks kernel, guest marker and capture, not the desktop itself.')
    return 0 if report['result'] == 'PASS' else 2


if __name__ == '__main__':
    raise SystemExit(main())
