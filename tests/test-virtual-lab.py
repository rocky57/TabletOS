#!/usr/bin/env python3
"""Portable Virtual Lab tests: no QEMU, firmware, network or device writes."""
import argparse
import base64
import bz2
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
import unittest
from unittest import mock
import zipfile
import zlib

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('virtual_lab', ROOT / 'tools/TabletOS-VirtualLab.py')
LAB = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LAB)


class LabTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / 'work'
        self.work.mkdir()

    def test_lab_smbios_is_explicit_and_capture_diagnostics_complete(self):
        disk=self.root/'disk.qcow2'; code=self.root/'code.fd'
        cmd=LAB.vm_command('qemu',disk,code,None,self.work,self.root,12345,argparse.Namespace(accel='tcg',headless=True))
        self.assertEqual(cmd[cmd.index('-smbios')+1],'type=1,product=TabletOS Virtual Lab')
        report={}; LAB.record_gui_diagnostics(report,'TABLETOS_GUI_CAPTURE_DIAGNOSTICS_END\n')
        self.assertTrue(report['gui_diagnostics_complete'])

    def test_std_gpu_default_for_gui(self):
        disk=self.root/'disk.img'; code=self.root/'code.fd'
        cmd=LAB.vm_command('qemu', disk, code, None, self.work, self.root, 12345,
                           argparse.Namespace(accel='tcg', headless=True, require_gui=True))
        self.assertEqual(cmd[cmd.index('-vga')+1], 'std')

    def test_guest_png_diagnostic(self):
        ppm=self.root/'guest.ppm'; png=self.root/'fixture.png'
        ppm.write_bytes(b'P6\n2 1\n255\n'+b'\x00'*3+b'\xff'*3)
        LAB.ppm_to_png(ppm,png)
        data=png.read_bytes()
        line='TABLETOS_GUEST_PNG '+hashlib.sha256(data).hexdigest()+' '+base64.b64encode(data).decode()+'\r\n'
        report={}
        LAB.save_guest_capture(line,self.work,report)
        self.assertEqual((self.work/'guest-screen.png').read_bytes(),data)
        self.assertEqual(report['guest_screenshot_size'],[2,1])
        self.assertNotIn('gui_ready',report)
        (self.work/'guest-screen.png').unlink()
        report={}
        LAB.save_guest_capture(line.replace(hashlib.sha256(data).hexdigest(),'0'*64),self.work,report)
        self.assertIn('guest_screenshot_error',report)
        self.assertFalse((self.work/'guest-screen.png').exists())

    def test_exact_kernel_and_marker(self):
        good = 'Linux version ' + LAB.KERNEL + ' (gcc)\r\nTABLETOS_BOOT_OK\r\n'
        self.assertEqual(LAB.boot_status(good, LAB.KERNEL), (True, True))
        self.assertEqual(LAB.boot_status(good.replace(LAB.KERNEL, LAB.KERNEL+'-wrong'), LAB.KERNEL), (False, True))
        self.assertEqual(LAB.boot_status(good.replace('TABLETOS_BOOT_OK', 'echo TABLETOS_BOOT_OK'), LAB.KERNEL), (True, False))

    def test_raw_input_remains_original(self):
        source = self.root / 'image.img'
        source.write_bytes(b'raw sample')
        self.assertEqual(LAB.extract_image(source, self.work), source.resolve())
        self.assertEqual(source.read_bytes(), b'raw sample')
        self.assertFalse(any(self.work.iterdir()))

    def test_reject_directory(self):
        with self.assertRaises(ValueError):
            LAB.regular(self.work)

    def zip(self, wrong=False, multiple=False):
        p = self.root / 'release.zip'
        data = b'raw test'
        name = 'TabletOS.img'
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr(name, data)
            if multiple:
                z.writestr('other.img', data)
            z.writestr('WINDOWS-INSTALLER.json', json.dumps({'device': 'MIIX-300-10IBY', 'files': {name: {'size': len(data), 'sha256': ('0'*64 if wrong else hashlib.sha256(data).hexdigest())}}}))
        return p, data

    def test_verified_zip(self):
        p, data = self.zip()
        self.assertEqual(LAB.extract_image(p, self.work).read_bytes(), data)

    def test_zip_digest_mismatch(self):
        p, _ = self.zip(wrong=True)
        with self.assertRaisesRegex(ValueError, 'checksum'):
            LAB.extract_image(p, self.work)

    def test_reject_multiple_images(self):
        p, _ = self.zip(multiple=True)
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            LAB.extract_image(p, self.work)

    def installer_zip(self, compressed, raw, extra=None, manifest=True, wrong_raw=False):
        """Use exactly the path layout from installers/windows/package_release.py."""
        name = 'TabletOS-Miix300-v0.4-SD.img.zst'
        root = 'd40cb3a7-22cd-4c30-ba5d-0bc0b67788b7'
        slot = root + '-' + LAB.KERNEL + '-0123456789ab'
        base = 'internal-efi-kit/EFI/TabletOS/' + slot + '/'
        files = {name: compressed, 'root-uuid.txt':root.encode(),
                 'internal-efi-kit/slot.txt':slot.encode(), base+'vmlinuz':b'kernel',
                 base+'initrd.img':b'not a disk', base+'grubia32.efi':b'loader',
                 base+'loader.sha256':b'loader hash'}
        m = dict(schema=1, device='MIIX-300-10IBY', systemVersion='0.4.0',
                 rootUuid=root, slot=slot,
                 raw=dict(size=len(raw), sha256='0'*64 if wrong_raw else hashlib.sha256(raw).hexdigest()),
                 files={n:dict(size=len(b),sha256=hashlib.sha256(b).hexdigest()) for n,b in files.items()})
        p=self.root/'installer.zip'
        with zipfile.ZipFile(p, 'w') as z:
            # Write the initrd first: selection cannot depend on ZIP entry order.
            for n,b in sorted(files.items(),key=lambda x: not x[0].endswith('/initrd.img')): z.writestr(n,b)
            if manifest: z.writestr('WINDOWS-INSTALLER.json',json.dumps(m))
            if extra: z.writestr(*extra)
        return p, name, base+'initrd.img'

    def test_installer_zip_with_boot_kit(self):
        raw=b'raw SD payload';compressed=b'compressed SD payload'
        p,name,initrd=self.installer_zip(compressed,raw)
        def decompress(cmd,check):
            self.assertEqual(Path(cmd[-1]).read_bytes(),compressed)
            Path(cmd[-2]).write_bytes(raw)
        report={}
        with mock.patch.object(LAB,'portable_zstd',return_value='zstd'),mock.patch.object(LAB.subprocess,'run',side_effect=decompress) as run:
            self.assertEqual(LAB.extract_image(p,self.work,report).read_bytes(),raw)
            run.assert_called_once()
        self.assertEqual(report['selected_image'],name)
        self.assertEqual(report['ignored_boot_files'],[initrd])
        self.assertEqual(report['manifest_kernel'],LAB.KERNEL)
        self.assertEqual(set(x.name for x in self.work.iterdir()),{'input.img.zst','disk.img'})

    def test_installer_zip_wrong_raw_hash(self):
        raw=b'raw SD payload';p,_,_=self.installer_zip(b'compressed',raw,wrong_raw=True)
        def decompress(cmd,check): Path(cmd[-2]).write_bytes(raw)
        with mock.patch.object(LAB,'portable_zstd',return_value='zstd'),mock.patch.object(LAB.subprocess,'run',side_effect=decompress):
            with self.assertRaisesRegex(ValueError,'Raw image checksum mismatch'): LAB.extract_image(p,self.work)

    def test_legacy_zip_boot_kit_ignored(self):
        p,name,initrd=self.installer_zip(b'zst',b'raw',manifest=False)
        with zipfile.ZipFile(p) as z:
            entry,ignored=LAB.disk_zip_entry(z)
            self.assertEqual(entry.filename,name);self.assertEqual(ignored,[initrd])

    def test_boot_kit_only_rejected(self):
        p=self.root/'boot.zip'
        with zipfile.ZipFile(p,'w') as z: z.writestr('internal-efi-kit/EFI/TabletOS/slot/initrd.img',b'boot')
        with self.assertRaisesRegex(ValueError,'found 0'): LAB.extract_image(p,self.work)

    def test_second_real_disk_still_rejected(self):
        p,_,_=self.installer_zip(b'zst',b'raw',extra=('other.img',b'another disk'))
        with self.assertRaisesRegex(ValueError,'found 2'): LAB.extract_image(p,self.work)

    def test_manifest_must_bind_disk(self):
        p=self.root/'unlisted.zip'
        with zipfile.ZipFile(p,'w') as z:
            z.writestr('TabletOS.img',b'disk');z.writestr('WINDOWS-INSTALLER.json',json.dumps(dict(device='MIIX-300-10IBY',files={})))
        with self.assertRaisesRegex(ValueError,'not listed'): LAB.extract_image(p,self.work)

    @unittest.skipUnless(__import__('shutil').which('zstd'),'native zstd unavailable (portable tests still run)')
    def test_real_compressed_installer(self):
        # Real Zstandard round trip, in addition to the portable mocked case.
        raw=b'actual compressed SD fixture'*4096
        compressed=LAB.subprocess.run(['zstd','-q','-c'],input=raw,stdout=LAB.subprocess.PIPE,check=True).stdout
        p,name,initrd=self.installer_zip(compressed,raw)
        report={}
        self.assertEqual(LAB.extract_image(p,self.work,report,offline=True).read_bytes(),raw)
        self.assertEqual(report['selected_image'],name)
        self.assertEqual(report['ignored_boot_files'],[initrd])

    def test_zip_does_not_extract_traversal(self):
        p = self.root / 'release.zip'
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr('../../escaped.img', b'bytes')
        target = LAB.extract_image(p, self.work)
        self.assertEqual(target, self.work / 'input.img')
        self.assertEqual(target.read_bytes(), b'bytes')
        self.assertFalse((self.root / 'escaped.img').exists())

    def parts(self):
        p, data = self.zip()
        b = p.read_bytes()
        parts = []
        for i, block in enumerate((b[:len(b)//2], b[len(b)//2:]), 1):
            name = f'TabletOS-Miix.zip.part{i:03}'
            (self.root / name).write_bytes(block)
            parts.append({'name': name, 'size': len(block), 'sha256': hashlib.sha256(block).hexdigest()})
        index = self.root / 'TabletOS-Miix-download.json'
        index.write_text(json.dumps({'schema': 1, 'device': 'MIIX-300-10IBY', 'systemVersion': '0.4.0', 'size': len(b), 'sha256': hashlib.sha256(b).hexdigest(), 'parts': parts}))
        return index, data

    def canonical_parts(self):
        raw=b'canonical SD'; digest=hashlib.sha256(raw).hexdigest()
        build=dict(imageVersion='0.6.4',baseVersion='0.4.0',shellVersion='0.6.4',buildNumber=9,buildAttempt=1,runId=100,commit='a'*40)
        path=self.root/'canonical.zip'
        manifest=dict(device='MIIX-300-10IBY',systemVersion='0.4.0',build=build,files={'disk.img':dict(size=len(raw),sha256=digest)},raw=dict(size=len(raw),sha256=digest))
        with zipfile.ZipFile(path,'w') as z:
            z.writestr('disk.img',raw);z.writestr('WINDOWS-INSTALLER.json',json.dumps(manifest))
        data=path.read_bytes(); parts=[]
        for n,b in enumerate((data[:len(data)//2],data[len(data)//2:]),1):
            name=f'TabletOS-Miix.zip.part{n:03}';(self.root/name).write_bytes(b);parts.append(dict(name=name,size=len(b),sha256=hashlib.sha256(b).hexdigest()))
        j=dict(schema=1,device='MIIX-300-10IBY',systemVersion='0.4.0',build=build,parts=parts,size=len(data),sha256=hashlib.sha256(data).hexdigest())
        index=self.root/LAB.INDEX;index.write_text(json.dumps(j));return index,path,raw,j

    def test_canonical_merge_matches_original_and_all_inputs(self):
        index,path,raw,j=self.canonical_parts();dest=self.root/'TabletOS-Miix.zip'
        self.assertEqual(LAB.merge_package(index,dest),dest);self.assertEqual(dest.read_bytes(),path.read_bytes())
        for n,arg in enumerate((self.root,index,self.root/j['parts'][0]['name'],dest)):
            work=self.work/str(n);work.mkdir();report={}
            self.assertEqual(LAB.extract_image(arg,work,report).read_bytes(),raw)
            self.assertEqual(report['package_sha256'],j['sha256']);self.assertEqual(report['image_build'],j['build'])
        # A previously verified full ZIP can be used without its transport chunks.
        for p in j['parts']: (self.root/p['name']).unlink()
        self.assertEqual(LAB.merge_package(index,dest),dest)

    def test_merge_without_os_link_on_termux(self):
        index,path,raw,j=self.canonical_parts();dest=self.root/'merged.zip'
        # Do not mutate Python's real os module. Simulate an Android build
        # where os.link does not exist at all.
        from types import SimpleNamespace
        with mock.patch.object(LAB,'os',SimpleNamespace(name='posix')):
            self.assertEqual(LAB.merge_package(index,dest),dest)
        self.assertEqual(dest.read_bytes(),path.read_bytes())
        self.assertTrue(LAB.file_matches(dest,j['size'],j['sha256']))

    def test_merge_hardlink_rejected_by_filesystem(self):
        from types import SimpleNamespace
        for i,error in enumerate((PermissionError('unsupported'),NotImplementedError('unsupported'))):
            index,path,raw,j=self.canonical_parts();dest=self.root/f'merged-{i}.zip'
            fake=SimpleNamespace(name='posix',link=mock.Mock(side_effect=error))
            with mock.patch.object(LAB,'os',fake):
                self.assertEqual(LAB.merge_package(index,dest),dest)
            self.assertEqual(dest.read_bytes(),path.read_bytes())

    def test_merge_fallback_does_not_overwrite_destination_race(self):
        from types import SimpleNamespace
        index,path,raw,j=self.canonical_parts();dest=self.root/'merged.zip'
        def concurrent_destination(src,dst):
            dst.write_bytes(b'other writer');raise FileExistsError(str(dst))
        fake=SimpleNamespace(name='posix',link=concurrent_destination)
        with mock.patch.object(LAB,'os',fake):
            with self.assertRaises(FileExistsError):LAB.merge_package(index,dest)
        self.assertEqual(dest.read_bytes(),b'other writer')

    def test_merge_fallback_removes_only_failed_new_copy(self):
        from types import SimpleNamespace
        index,path,raw,j=self.canonical_parts();dest=self.root/'merged.zip'
        with mock.patch.object(LAB,'os',SimpleNamespace(name='posix')),mock.patch.object(LAB,'file_matches',return_value=False):
            with self.assertRaisesRegex(ValueError,'copy checksum mismatch'):
                LAB.merge_package(index,dest)
        self.assertFalse(dest.exists())
        self.assertEqual(path.read_bytes(),b''.join((self.root/p['name']).read_bytes() for p in j['parts']))

    def test_merge_never_overwrites_or_publishes_corrupt_parts(self):
        index,path,raw,j=self.canonical_parts();dest=self.root/'TabletOS-Miix.zip';dest.write_bytes(b'old')
        with self.assertRaisesRegex(ValueError,'Existing ZIP'):LAB.merge_package(index,dest)
        self.assertEqual(dest.read_bytes(),b'old');dest.unlink()
        part=self.root/j['parts'][0]['name'];part.write_bytes(b'X'*part.stat().st_size)
        with self.assertRaisesRegex(ValueError,'Part checksum'):LAB.merge_package(index,dest)
        self.assertFalse(dest.exists())

    def test_manifest_build_identity_mismatch(self):
        index,path,raw,j=self.canonical_parts();j['build']['runId']=999;index.write_text(json.dumps(j))
        with self.assertRaisesRegex(ValueError,'different builds'):LAB.merge_package(index,self.root/'TabletOS-Miix.zip')
        with self.assertRaisesRegex(ValueError,'different builds'):LAB.extract_image(index,self.work)

    def test_release_default_same_order_as_installer(self):
        old,_,_=self.release('miix-performance-v0.6.3-999-1','2026-12-05T12:00:00Z',1)
        classic,_,_=self.release('miix-v0.5.3-999-1','2026-12-05T12:00:00Z',2)
        new,_,_=self.release('miix-performance-v0.6.4-100-2','2026-12-05T10:00:00Z',3)
        with mock.patch.object(LAB,'api',return_value=[old,classic,new]):self.assertEqual(LAB.choose_release(),new)

    def test_display_backend_and_version_preflight(self):
        exe=self.work/('qemu-system-x86_64.exe' if LAB.os.name=='nt' else 'qemu-system-x86_64');exe.touch()
        img=exe.with_name('qemu-img.exe' if LAB.os.name=='nt' else 'qemu-img');img.touch()
        def process(cmd,**kwargs):
            text='sdl\ngtk\n' if cmd[1]=='-display' else 'QEMU emulator version 10.1.0\n'
            return LAB.subprocess.CompletedProcess(cmd,0,text,'')
        args=argparse.Namespace(display_backend='sdl',headless=False);report={}
        with mock.patch.object(LAB,'executable',return_value=str(exe)),mock.patch.object(LAB.subprocess,'run',side_effect=process):
            self.assertEqual(LAB.qemu_preflight(args,report),(str(exe),str(img)))
            self.assertEqual(report['display_backend'],'sdl')
            args.headless=True;LAB.qemu_preflight(args,report);self.assertEqual(report['display_backend'],'none')
        def bad(cmd,**kwargs):return LAB.subprocess.CompletedProcess(cmd,1,'','missing DLL')
        with mock.patch.object(LAB,'executable',return_value=str(exe)),mock.patch.object(LAB.subprocess,'run',side_effect=bad):
            with self.assertRaisesRegex(RuntimeError,'preflight failed'):LAB.qemu_preflight(args,{})

    def test_split_index(self):
        index, data = self.parts()
        self.assertEqual(LAB.extract_image(index, self.work).read_bytes(), data)

    def test_split_corrupt_part(self):
        index, _ = self.parts()
        part = self.root / 'TabletOS-Miix.zip.part001'
        b = part.read_bytes()
        part.write_bytes(bytes([b[0]^1])+b[1:])
        with self.assertRaisesRegex(ValueError, 'Part checksum'):
            LAB.extract_image(index, self.work)

    def test_split_wrong_order_or_name(self):
        index, _ = self.parts()
        j = json.loads(index.read_text())
        j['parts'].reverse()
        index.write_text(json.dumps(j))
        with self.assertRaisesRegex(ValueError, 'Invalid ZIP part'):
            LAB.extract_image(index, self.work)

    def test_split_bad_full_hash(self):
        index, _ = self.parts()
        j = json.loads(index.read_text()); j['sha256'] = '0'*64
        index.write_text(json.dumps(j))
        with self.assertRaisesRegex(ValueError, 'Combined ZIP checksum'):
            LAB.extract_image(index, self.work)

    def test_firmware_pair_auto_companion(self):
        code = self.root / 'OVMF32_CODE_4M.fd'; code.write_bytes(b'CODE')
        vars_file = self.root / 'OVMF32_VARS_4M.fd'; vars_file.write_bytes(b'VARS')
        self.assertEqual(LAB.firmware_paths(code, None), (code, vars_file))
        vars_file.unlink()
        with self.assertRaisesRegex(ValueError, 'matching'):
            LAB.firmware_paths(code, None)

    def test_vm_uses_overlay_and_copied_vars(self):
        code = self.root / 'OVMF32_CODE_4M.fd'; code.write_bytes(b'CODE')
        vars_file = self.root / 'OVMF32_VARS_4M.fd'; vars_file.write_bytes(b'VARS')
        disk = self.work / 'overlay.qcow2'
        cmd = LAB.vm_command('qemu', disk, code, vars_file, self.work, self.root, 12345, argparse.Namespace(accel='tcg', headless=True))
        self.assertIn('if=none,id=sd,format=qcow2,file='+str(disk), cmd)
        self.assertIn('virtio-blk-pci,drive=sd,bootindex=1', cmd)
        self.assertIn('none', cmd[cmd.index('-nic')+1:cmd.index('-nic')+2])
        self.assertIn('if=pflash,format=raw,readonly=on,file='+str(code), cmd)
        self.assertIn('if=pflash,format=raw,file='+str(self.work/'vars.fd'), cmd)
        self.assertEqual((self.work/'vars.fd').read_bytes(), vars_file.read_bytes())
        (self.work/'vars.fd').write_bytes(b'changed')
        self.assertEqual(vars_file.read_bytes(), b'VARS')
        self.assertEqual(cmd[cmd.index('-m')+1], '2048')
        self.assertEqual(cmd[cmd.index('-smp')+1], '4')
        self.assertEqual(cmd[cmd.index('-cpu')+1], 'Westmere')
        for accel, model, expected in [('tcg','max','max'),('kvm',None,'host')]:
            c=LAB.vm_command('qemu', disk, code, vars_file, self.work, self.root, 12345, argparse.Namespace(accel=accel, headless=True, cpu_model=model, vga='virtio'))
            self.assertEqual(c[c.index('-cpu')+1],expected)
            self.assertEqual(c[c.index('-vga')+1],'virtio')
        self.assertEqual(LAB.drive_path('a,b'), 'a,,b')

    def test_real_png_encoding(self):
        ppm = self.root/'s.ppm'; png = self.root/'s.png'
        pixels = b'\x0a\x20\xff\xff\x00\x00'
        ppm.write_bytes(b'P6\n# test\n2 1\n255\n'+pixels)
        self.assertEqual(LAB.ppm_to_png(ppm, png), (2,1))
        b = png.read_bytes(); self.assertEqual(b[:8], b'\x89PNG\r\n\x1a\n')
        pos = 8; tags = []
        while pos < len(b):
            n = struct.unpack_from('>I', b, pos)[0]; tag = b[pos+4:pos+8]; data = b[pos+8:pos+8+n]
            self.assertEqual(zlib.crc32(tag+data)&0xffffffff, struct.unpack_from('>I', b, pos+8+n)[0])
            tags.append(tag)
            if tag == b'IDAT': self.assertEqual(zlib.decompress(data), b'\x00'+pixels)
            pos += n+12
        self.assertEqual(tags, [b'IHDR',b'IDAT',b'IEND'])

    def test_truncated_screenshot_not_valid(self):
        ppm = self.root/'s.ppm'; png = self.root/'s.png'
        ppm.write_bytes(b'P6\n2 1\n255\n\x00')
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            LAB.ppm_to_png(ppm, png)
        self.assertFalse(png.exists())

    def test_capture_qmp(self):
        qmp = mock.Mock()
        def dump(command, **args):
            self.assertEqual(command, 'screendump')
            Path(args['filename']).write_bytes(b'P6\n1 1\n255\n\x01\x02\x03')
        qmp.call.side_effect = dump
        self.assertEqual(LAB.capture(qmp, self.root, 'screen'), (1,1))
        self.assertTrue((self.root/'screen.png').is_file())
        self.assertFalse((self.root/'screen.partial.ppm').exists())

    def test_qmp_handshake_event_and_command(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close); self.addCleanup(b.close)
        a.settimeout(3); b.settimeout(3)
        requests = []
        def server():
            with b.makefile('rwb') as f:
                f.write(b'{"QMP":{}}\n');f.flush()
                requests.append(json.loads(f.readline()))
                f.write(b'{"return":{}}\n');f.flush()
                requests.append(json.loads(f.readline()))
                f.write(b'{"event":"RESUME"}\n{"return":{"running":true}}\n');f.flush()
        t = threading.Thread(target=server, daemon=True);t.start()
        q = LAB.QMP(a)
        try: self.assertEqual(q.call('query-status'), {'running':True})
        finally: q.close();t.join(3)
        self.assertEqual([x['execute'] for x in requests], ['qmp_capabilities','query-status'])

    def test_missing_dependency_still_reported(self):
        out = self.root/'out'
        with mock.patch.object(LAB, 'run_vm', side_effect=RuntimeError('QEMU missing')), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(LAB.main(['unused.img','--output',str(out)]),2)
        report = json.loads((out/'report.json').read_text())
        self.assertEqual(report['result'],'ERROR');self.assertFalse(report['desktop_verified'])

    def test_pass_requires_post_marker_capture(self):
        def fake_run(a,out,r):
            (out/'screen.png').write_bytes(b'fixture only')
            r.update(kernel_seen=True,boot_marker_seen=True,post_boot_capture=False)
        out = self.root/'out'
        with mock.patch.object(LAB,'run_vm',side_effect=fake_run),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(LAB.main(['unused.img','--output',str(out)]),2)
        r = json.loads((out/'report.json').read_text()); self.assertTrue(r['boot_ok']);self.assertEqual(r['result'],'INCONCLUSIVE')

    def test_pass_does_not_claim_desktop(self):
        def fake_run(a,out,r):
            (out/'screen.png').write_bytes(b'fixture only')
            r.update(kernel_seen=True,boot_marker_seen=True,post_boot_capture=True)
        out = self.root/'out'
        with mock.patch.object(LAB,'run_vm',side_effect=fake_run),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(LAB.main(['unused.img','--output',str(out)]),0)
        r = json.loads((out/'report.json').read_text());self.assertEqual(r['result'],'PASS');self.assertFalse(r['desktop_verified'])

    def test_gui_marker_exact_line(self):
        self.assertTrue(LAB.gui_status('TABLETOS_GUI_OK\r\n'))
        self.assertFalse(LAB.gui_status('echo TABLETOS_GUI_OK\n'))

    def test_serial_login_prompt_marker_regression(self):
        serial = 'Debian GNU/Linux 13 tabletos ttyS0\n\ntabletos login: TABLETOS_GUI_OK\n'
        self.assertTrue(LAB.gui_status(serial))
        self.assertTrue(LAB.gui_status('\x1b[0mtabletos login: TABLETOS_GUI_OK\r\n'))
        self.assertFalse(LAB.gui_status('tabletos login: echo TABLETOS_GUI_OK\n'))
        self.assertFalse(LAB.gui_status('tabletos login: TABLETOS_GUI_OK_EXTRA\n'))
        self.assertFalse(LAB.gui_status(serial+'tabletos login: TABLETOS_GUI_FAILED\n'))
        self.assertEqual(LAB.boot_status('Linux version '+LAB.KERNEL+'\ntabletos login: TABLETOS_BOOT_OK\n', LAB.KERNEL), (True, True))

    def test_inactive_output_placeholder_rejected(self):
        w,h=720,1440
        p=self.root/'inactive.ppm'
        raw=bytearray(w*h*3)
        # Reproduce the geometry of QEMU's tiny centered placeholder text.
        for y in range(706,719):
            for x in range(240,469,3):
                k=(y*w+x)*3;raw[k:k+3]=b'\xaa'*3
        p.write_bytes(f'P6\n{w} {h}\n255\n'.encode()+raw)
        self.assertTrue(LAB.nonuniform_frame(p,(w,h)))
        self.assertFalse(LAB.frame_signal(p,(w,h))['usable'])

    def test_content_bearing_frame_accepted(self):
        w,h=128,80
        p=self.root/'content.ppm'
        raw=b''.join((b'\x10\x20\x30' if x<64 else b'\x88\x99\xaa') for y in range(h) for x in range(w))
        p.write_bytes(f'P6\n{w} {h}\n255\n'.encode()+raw)
        self.assertTrue(LAB.frame_signal(p,(w,h))['usable'])

    def test_gui_gate_rejects_boot_only_and_pre_gui_capture(self):
        for i, evidence in enumerate(({}, {'gui_marker_seen':True}, {'post_gui_capture':True})):
            def fake_run(a,out,r):
                (out/'screen.png').write_bytes(b'fixture only')
                r.update(kernel_seen=True,boot_marker_seen=True,post_boot_capture=True,**evidence)
            out=self.root/('gui'+str(i))
            with mock.patch.object(LAB,'run_vm',side_effect=fake_run),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(LAB.main(['unused.img','--require-gui','--output',str(out)]),2)
            self.assertFalse(json.loads((out/'report.json').read_text())['gui_ready'])

    def test_gui_gate_accepts_post_gui_capture(self):
        def fake_run(a,out,r):
            (out/'screen.png').write_bytes(b'fixture only')
            r.update(kernel_seen=True,boot_marker_seen=True,post_boot_capture=True,gui_marker_seen=True,post_gui_capture=True,frame_nonuniform=True,frame_usable=True,consecutive_gui_frames=2)
        out=self.root/'gui-pass'
        with mock.patch.object(LAB,'run_vm',side_effect=fake_run),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(LAB.main(['unused.img','--require-gui','--output',str(out)]),0)
        r=json.loads((out/'report.json').read_text()); self.assertTrue(r['gui_ready']);self.assertFalse(r['desktop_verified'])

    def test_gui_failure_overrides_ready_marker(self):
        serial='TABLETOS_GUI_OK\nllvmpipe-3[609]: segfault at 123\nTABLETOS_GUI_FAILED\nTABLETOS_GUI_DIAGNOSTICS_END\n'
        self.assertFalse(LAB.gui_status(serial))
        report={}; LAB.record_gui_diagnostics(report,serial)
        self.assertTrue(report['gui_failed']); self.assertTrue(report['gui_diagnostics_complete'])
        self.assertEqual(report['llvmpipe_segfaults'],1)

    def test_uniform_frame_rejected(self):
        p=self.root/'frame.ppm'; p.write_bytes(b'P6\n2 1\n255\n'+b'\x00'*6)
        self.assertFalse(LAB.nonuniform_frame(p,(2,1)))
        p.write_bytes(b'P6\n2 1\n255\n'+b'\xff\x00\x00'*2)
        self.assertFalse(LAB.nonuniform_frame(p,(2,1)))
        p.write_bytes(b'P6\n2 1\n255\n'+b'\x00'*3+b'\xff'*3)
        self.assertTrue(LAB.nonuniform_frame(p,(2,1)))

    def test_gui_gate_rejects_crashed_or_uniform_final_frame(self):
        for i, overrides in enumerate(({'frame_nonuniform':False},{'frame_usable':False},{'consecutive_gui_frames':1},{'gui_failed':True},{'llvmpipe_segfaults':3})):
            def fake_run(a,out,r):
                (out/'screen.png').write_bytes(b'fixture only')
                r.update(kernel_seen=True,boot_marker_seen=True,post_boot_capture=True,gui_marker_seen=True,post_gui_capture=True,frame_nonuniform=True,frame_usable=True,consecutive_gui_frames=2)
                r.update(overrides)
            out=self.root/('bad-frame'+str(i))
            with mock.patch.object(LAB,'run_vm',side_effect=fake_run),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(LAB.main(['unused.img','--require-gui','--output',str(out)]),2)
            self.assertFalse(json.loads((out/'report.json').read_text())['gui_ready'])

    def test_reject_old_output(self):
        (self.work/'screen.png').write_bytes(b'stale')
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc:
            LAB.main(['unused.img','--output',str(self.work)])
        self.assertEqual(exc.exception.code,2)
        self.assertEqual((self.work/'screen.png').read_bytes(),b'stale')

    def test_workflow_keeps_boot_gates(self):
        s = (ROOT/'.github/workflows/build-miix-performance.yml').read_text()
        lab = s.index('Virtual Lab - capture')
        for gate in ('test-uefi.sh','test-split-boot.sh','test-refind-boot.sh'):
            self.assertLess(s.index(gate),lab)
        pkg=s.index('      - name: Build canonical installer ZIP')
        upload=s.index('name: TabletOS-Miix-Performance-v0.6.6-run')
        self.assertLess(pkg,lab);self.assertLess(lab,upload)
        gate=s[lab:s.index('      - uses: actions/upload-artifact@v4',lab)]
        self.assertNotIn('continue-on-error: true',gate);self.assertIn('--require-gui',gate)
        self.assertIn('miix-perf-release/TabletOS-Miix-download.json',gate);self.assertIn('--offline --firmware-source installed',gate)
        self.assertIn('miix-virtual-lab-${{ github.run_id }}-${{ github.run_attempt }}',s)
        self.assertIn('python3 tests/test-virtual-lab.py',s)


    def release(self, tag='miix-performance-v0.6.1-100-1', published='2026-12-04T10:00:00Z', ident=42):
        index,_=self.parts(); j=json.loads(index.read_text())
        import re
        m=re.fullmatch(r'miix-(?:performance-)?v(\d+\.\d+\.\d+)-(\d+)-(\d+)',tag)
        j['build']=dict(imageVersion=m[1],baseVersion='0.4.0',shellVersion=m[1],buildNumber=1,runId=int(m[2]),buildAttempt=int(m[3]),commit='a'*40)
        index.write_text(json.dumps(j))
        assets=[]
        for name in [LAB.INDEX]+[p['name'] for p in j['parts']]:
            b=(self.root/name).read_bytes()
            assets.append(dict(name=name,state='uploaded',size=len(b),digest='sha256:'+hashlib.sha256(b).hexdigest(),browser_download_url=f'https://github.com/{LAB.REPO}/releases/download/{tag}/{name}'))
        return dict(tag_name=tag,published_at=published,id=ident,draft=False,prerelease=True,assets=assets),j,index.read_bytes()

    def test_latest_uses_version_and_includes_prerelease(self):
        newest,_,_=self.release()
        older,_,_=self.release('miix-v0.5.3-200-1','2026-12-03T10:00:00Z',43)
        installer=dict(newest,tag_name='windows-installer-v0.5.8',published_at='2026-12-05T00:00:00Z')
        draft=dict(newest,draft=True,published_at='2026-12-06T00:00:00Z')
        with mock.patch.object(LAB,'api',return_value=[older,installer,draft,newest]):
            self.assertEqual(LAB.choose_release(),newest)
            self.assertEqual(LAB.choose_release('standard'),older)
            self.assertEqual(LAB.choose_release('performance'),newest)

    def test_release_explicit_tag(self):
        r,_,_=self.release()
        with mock.patch.object(LAB,'api',return_value=r) as api:
            self.assertEqual(LAB.choose_release(tag=r['tag_name']),r)
            self.assertIn('/releases/tags/',api.call_args.args[0])

    def test_release_plan_validates_assets(self):
        r,j,data=self.release()
        with mock.patch.object(LAB,'choose_release',return_value=r),mock.patch.object(LAB,'fetch',return_value=data):
            self.assertEqual(LAB.release_plan('latest',None),(r,j,data))
            r['assets'].pop()
            with self.assertRaisesRegex(ValueError,'Incomplete'):
                LAB.release_plan('latest',None)

    def test_release_wrong_build_identity_rejected(self):
        r,j,data=self.release()
        j['build']={'imageVersion':'9.9.9','runId':5,'buildAttempt':1}
        with mock.patch.object(LAB,'choose_release',return_value=r),mock.patch.object(LAB,'fetch',return_value=json.dumps(j).encode()):
            with self.assertRaisesRegex(ValueError,'build identity'): LAB.release_plan('latest',None)

    def test_cache_reuses_valid_parts_and_replaces_corrupt(self):
        r,j,data=self.release()
        def download(url,limit,destination,size,digest):
            b=(self.root/destination.name).read_bytes()
            self.assertEqual(hashlib.sha256(b).hexdigest(),digest)
            destination.write_bytes(b)
            return destination
        with mock.patch.object(LAB,'fetch',side_effect=download) as f, mock.patch.object(LAB,'space'):
            path=LAB.download_image((r,j,data),self.work)
            self.assertEqual(f.call_count,2)
            self.assertEqual(LAB.download_image((r,j,data),self.work),path)
            self.assertEqual(f.call_count,2)
            (path.parent/j['parts'][0]['name']).write_bytes(b'bad')
            LAB.download_image((r,j,data),self.work)
            self.assertEqual(f.call_count,3)

    def test_fetch_atomic_digest_rejection(self):
        class Response(io.BytesIO):
            def geturl(self): return 'https://github.com/asset'
        target=self.work/'asset';target.write_bytes(b'old')
        with mock.patch.object(LAB.urllib.request,'urlopen',return_value=Response(b'new')):
            with self.assertRaisesRegex(ValueError,'SHA256'):
                LAB.fetch('https://github.com/asset',3,target,3,'0'*64)
        self.assertEqual(target.read_bytes(),b'old')
        self.assertEqual(list(self.work.iterdir()),[target])

    def test_firmware_download_pair_verified(self):
        names=LAB.FIRMWARE_PAIRS[-1]
        raw={names[0]:bz2.compress(b'C'*3653632),names[1]:bz2.compress(b'V'*540672)}
        def api(path):
            name=next(n for n in names if n+'.bz2' in path); b=raw[name]
            return dict(type='file',path='pc-bios/'+name+'.bz2',sha=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest(),size=len(b))
        def fetch(url,*a,**kw): return raw[next(n for n in names if n+'.bz2' in url)]
        with mock.patch.object(LAB,'api',side_effect=api),mock.patch.object(LAB,'fetch',side_effect=fetch):
            c,v=LAB.fetch_firmware(self.work)
            self.assertEqual(c.stat().st_size+v.stat().st_size,4*1024**2)
            self.assertEqual(c.read_bytes()[:1],b'C')
        with mock.patch.object(LAB,'api',side_effect=api),mock.patch.object(LAB,'fetch',return_value=b'wrong'):
            with self.assertRaisesRegex(ValueError,'blob mismatch'): LAB.fetch_firmware(self.work)

    def test_auto_firmware_uses_installed_without_api(self):
        args=argparse.Namespace(firmware_source='auto',firmware=None,vars=None,offline=False)
        code=self.root/'OVMF32_CODE_4M.fd';v=self.root/'OVMF32_VARS_4M.fd'
        code.write_bytes(b'code');v.write_bytes(b'vars');report={}
        with mock.patch.object(LAB,'firmware_paths',return_value=(code,v)) as local, mock.patch.object(LAB,'fetch_firmware',side_effect=AssertionError('unexpected API')):
            self.assertEqual(LAB.select_firmware(args,self.work,report),(code,v))
            local.assert_called_once_with(None,None,self.work,True)
        self.assertEqual(report['firmware_source'],'local')

    def test_missing_installed_firmware_never_fetches_offline(self):
        for mode,offline in [('installed',False),('auto',True)]:
            args=argparse.Namespace(firmware_source=mode,firmware=None,vars=None,offline=offline)
            with mock.patch.object(LAB,'firmware_paths',side_effect=RuntimeError('IA32 OVMF not found')), mock.patch.object(LAB,'fetch_firmware',side_effect=AssertionError('unexpected API')):
                with self.assertRaisesRegex(RuntimeError,'OVMF not found'): LAB.select_firmware(args,self.work,{})

    def test_auto_firmware_falls_back_only_when_missing(self):
        args=argparse.Namespace(firmware_source='auto',firmware=None,vars=None,offline=False)
        pair=(self.root/'code',self.root/'vars');report={}
        with mock.patch.object(LAB,'firmware_paths',side_effect=RuntimeError('IA32 OVMF not found')), mock.patch.object(LAB,'fetch_firmware',return_value=pair) as remote:
            self.assertEqual(LAB.select_firmware(args,self.work,report),pair)
            remote.assert_called_once_with(self.work)
        self.assertEqual(report['firmware_source'],'qemu/'+LAB.FIRMWARE_REF)
        with mock.patch.object(LAB,'firmware_paths',side_effect=ValueError('bad firmware')), mock.patch.object(LAB,'fetch_firmware',side_effect=AssertionError('unexpected API')):
            with self.assertRaisesRegex(ValueError,'bad firmware'): LAB.select_firmware(args,self.work,{})

    def test_explicit_upstream_firmware(self):
        args=argparse.Namespace(firmware_source='qemu',firmware=None,vars=None,offline=False)
        pair=(self.root/'code',self.root/'vars');report={}
        with mock.patch.object(LAB,'firmware_paths',side_effect=AssertionError('unexpected local')), mock.patch.object(LAB,'fetch_firmware',return_value=pair):
            self.assertEqual(LAB.select_firmware(args,self.work,report),pair)
        self.assertEqual(report['firmware_source'],'qemu/'+LAB.FIRMWARE_REF)

    def test_metadata_token_not_forwarded_to_asset_or_redirect(self):
        class Response(io.BytesIO):
            def geturl(self): return 'https://api.github.com/repos/example/example'
        captured=[]
        def opener(request,**kw):
            captured.append(request);return Response(b'{}')
        with mock.patch.dict(LAB.os.environ,{'GH_TOKEN':'test-only-token'}), mock.patch.object(LAB.urllib.request,'urlopen',side_effect=opener):
            LAB.api('/repos/example/example')
            LAB.fetch('https://raw.githubusercontent.com/qemu/qemu/v10.1.0/example',16)
        self.assertEqual(captured[0].get_header('Authorization'),'Bearer test-only-token')
        self.assertIsNone(captured[1].get_header('Authorization'))
        redirected=LAB.urllib.request.HTTPRedirectHandler().redirect_request(captured[0],None,302,'Found',{},'https://example.org/redirect')
        self.assertIsNone(redirected.get_header('Authorization'))

    def test_rate_limit_error_identifies_metadata_stage(self):
        err=LAB.urllib.error.HTTPError(LAB.API+'/repos/qemu/qemu/contents/firmware',403,'rate limit exceeded',{'X-RateLimit-Remaining':'0','X-RateLimit-Reset':'12345'},None)
        with mock.patch.object(LAB,'fetch',side_effect=err):
            with self.assertRaisesRegex(RuntimeError,'rate limit.*qemu/qemu.*reset epoch 12345'): LAB.api('/repos/qemu/qemu/contents/firmware')

    def test_ci_local_artifact_retests_are_offline(self):
        workflow=(ROOT/'.github/workflows/build-miix-performance.yml').read_text()
        self.assertNotIn('--firmware-source qemu',workflow)
        for name in ('Virtual Lab - capture','Retest saved diagnostic image without recompiling'):
            step=workflow.split(name,1)[1].split('      - ',1)[0]
            self.assertIn('--offline --firmware-source installed',step)
            self.assertIn('--require-gui',step)
        step=workflow.split('Test a published performance release without rebuilding',1)[1].split('      - ',1)[0]
        self.assertIn('--firmware-source installed',step)
        self.assertIn('GH_TOKEN: ${{ github.token }}',step)

    def test_edk2_companion_auto(self):
        c=self.root/'edk2-i386-code.fd';v=self.root/'edk2-i386-vars.fd';c.write_bytes(b'code');v.write_bytes(b'vars')
        self.assertEqual(LAB.firmware_paths(c,None),(c,v))

    def test_work_dir_and_space_check(self):
        with mock.patch.object(LAB.shutil,'disk_usage',return_value=LAB.shutil._ntuple_diskusage(20,5,15)):
            self.assertEqual(LAB.select_storage(self.work,10),self.work)
            with self.assertRaisesRegex(RuntimeError,'Insufficient'): LAB.select_storage(self.work,16)

    def test_manifest_kernel_detected_and_raw_verified(self):
        data=b'raw image';p=self.root/'image.zip';root='abcd1234-1234-1234-1234-123456789012';kernel='6.13.4-tabletos-miix-p2';digest=hashlib.sha256(data).hexdigest()
        manifest=dict(device='MIIX-300-10IBY',rootUuid=root,slot=root+'-'+kernel+'-0123456789ab',raw=dict(size=len(data),sha256=digest),files={'image.img':dict(size=len(data),sha256=digest)})
        with zipfile.ZipFile(p,'w') as z: z.writestr('image.img',data);z.writestr('WINDOWS-INSTALLER.json',json.dumps(manifest))
        report={}; self.assertEqual(LAB.extract_image(p,self.work,report).read_bytes(),data);self.assertEqual(report['manifest_kernel'],kernel)

    def test_live_report_and_qmp_heartbeat(self):
        report = {'stage': 'vm-running'}
        qmp = mock.Mock()
        qmp.call.side_effect = [[], {}]
        LAB.diagnostic_sample(qmp, self.root, report, {'running': True})
        LAB.live_report(self.root, report)
        self.assertIn('last_qmp_heartbeat', json.loads((self.root/'live-report.json').read_text()))
        self.assertTrue(json.loads((self.root/'heartbeat.jsonl').read_text())['query-status']['running'])
        report['stage'] = 'updated'
        LAB.live_report(self.root, report)
        self.assertEqual(json.loads((self.root/'live-report.json').read_text())['stage'], 'updated')
        self.assertFalse((self.root/'live-report.tmp').exists())

    def test_static_frame_is_only_a_hint(self):
        report = {}
        LAB.track_frame(report, 'a', 100)
        self.assertFalse(report['frame_static_hint'])
        LAB.track_frame(report, 'a', 161)
        self.assertTrue(report['frame_static_hint'])
        LAB.track_frame(report, 'b', 162)
        self.assertFalse(report['frame_static_hint'])
        self.assertEqual(report['frame_unchanged_seconds'], 0)
        self.assertNotIn('gui_ready', report)

    def test_software_display_and_alternate_vga(self):
        args = argparse.Namespace(accel='tcg', headless=False, effective_display='sdl', vga='qxl')
        cmd = LAB.vm_command('qemu', self.root/'disk.img', self.root/'code.fd', None,
                             self.work, self.root, 12345, args)
        self.assertEqual(cmd[cmd.index('-display')+1], 'sdl,gl=off')
        self.assertEqual(cmd[cmd.index('-vga')+1], 'qxl')

    def test_diagnostic_bundle_excludes_disk_and_cache(self):
        (self.root/'report.json').write_text('{}')
        (self.root/'serial.log').write_text('boot')
        (self.root/'overlay.qcow2').write_bytes(b'disk')
        with zipfile.ZipFile(LAB.diagnostic_zip(self.root)) as z:
            self.assertEqual(set(z.namelist()), {'report.json', 'serial.log'})

    def test_no_argument_defaults_to_download(self):
        def fake_run(a,out,r):
            self.assertIsNone(a.image);self.assertEqual(a.channel,'performance');r['error']='fixture'
        with mock.patch.object(LAB,'run_vm',side_effect=fake_run),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(LAB.main(['--output',str(self.root/'results')]),2)

    def test_offline_cannot_download_latest(self):
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as exc: LAB.main(['--offline'])
        self.assertEqual(exc.exception.code,2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
