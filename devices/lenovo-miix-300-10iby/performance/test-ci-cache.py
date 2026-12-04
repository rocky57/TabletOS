#!/usr/bin/env python3
import copy
import hashlib
import importlib.util
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
def load(name):
    s = importlib.util.spec_from_file_location(name, HERE / (name + '.py'))
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
C = load('kernel-cache')
P = load('prepare-package-cache')
W = (ROOT / '.github/workflows/build-miix-performance.yml').read_text()

class CacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup); self.p = pathlib.Path(tmp.name)
        self.base = self.p / 'debian.config'; self.base.write_text('CONFIG_EFI_MIXED=y\n')
        self.os_release = self.p / 'os-release'; self.os_release.write_text('ID=ubuntu\nVERSION_ID=24.04\n')
        self.recipes = self.p / 'recipes'; self.recipes.mkdir()
        for name in C.RECIPES: shutil.copyfile(HERE / name, self.recipes / name)
        def fake(*args):
            if args[1] == '-dumpfullversion': return '13.3.0'
            return 'toolchain fixture ' + ' '.join(args)
        self.fake = fake
        self.data = self.get_inputs()
    def get_inputs(self):
        with mock.patch.object(C, 'command', side_effect=self.fake): return C.inputs(self.base, self.recipes, os_release_path=self.os_release)
    def sums(self, directory):
        (directory / 'SHA256SUMS').write_text(''.join(f'{C.sha(p)}  ./{p.name}\n' for p in sorted(directory.iterdir()) if p.name != 'SHA256SUMS'))
    def bundle(self):
        b = self.p / 'bundle'; (b / 'payload').mkdir(parents=True); (b / 'source').mkdir()
        (b / 'cache-inputs.json').write_bytes(C.canonical(self.data))
        (b / 'payload/kernel.tar.zst').write_bytes(b'fake compressed kernel')
        (b / 'payload/kernel-release.txt').write_text(self.data['release'] + '\n')
        for n in ('kernel.config','audit-config.py','build-kernel.sh'): shutil.copyfile(self.recipes / n, b / 'source' / n)
        shutil.copyfile(self.base, b / 'source/debian-base.config')
        for n in ('config-audit.txt','kernel.config.resolved','COPYING','linux-' + self.data['version'] + '.tar.zst'):
            (b / 'source' / n).write_text('fixture ' + n)
        (b / 'source/build-info.txt').write_text('version={version}\ncommit={source_commit}\nrelease={release}\ncompiler={gcc_version}\n'.format(**self.data))
        self.sums(b / 'payload'); self.sums(b / 'source'); return b
    def test_key_deterministic(self):
        self.assertEqual(C.cache_key(self.data), C.cache_key(self.get_inputs()))
    def test_works_without_host_os_release(self):
        # Android/Termux may lack /etc/os-release. Never read the host in this unit test.
        original = pathlib.Path.read_text
        def guarded(path, *args, **kwargs):
            if str(path) == '/etc/os-release': raise FileNotFoundError('Android host has no /etc/os-release')
            return original(path, *args, **kwargs)
        with mock.patch.object(pathlib.Path, 'read_text', guarded):
            self.assertEqual(self.data, self.get_inputs())
    def test_os_release_change_invalidates(self):
        self.os_release.write_text('ID=ubuntu\nVERSION_ID=26.04\n')
        self.assertNotEqual(C.cache_key(self.data), C.cache_key(self.get_inputs()))
    def test_user_space_change_does_not_change_key(self):
        (self.recipes / 'phosh-start.sh').write_text('new renderer')
        self.assertEqual(C.cache_key(self.data), C.cache_key(self.get_inputs()))
    def test_debian_config_change_invalidates(self):
        self.base.write_text('CONFIG_EFI_MIXED=y\nCONFIG_EXAMPLE=y\n')
        self.assertNotEqual(C.cache_key(self.data), C.cache_key(self.get_inputs()))
    def test_kernel_recipe_change_invalidates(self):
        with (self.recipes / 'kernel.config').open('a') as f: f.write('\nCONFIG_EXAMPLE=y\n')
        self.assertNotEqual(C.cache_key(self.data), C.cache_key(self.get_inputs()))
    def test_toolchain_change_invalidates(self):
        changed = copy.deepcopy(self.data); changed['gcc_version'] = '14.0.0'
        self.assertNotEqual(C.cache_key(self.data), C.cache_key(changed))
    def test_verify_complete(self): self.assertTrue(C.verify(self.bundle(), self.data))
    def test_payload_corruption(self):
        b=self.bundle(); (b/'payload/kernel.tar.zst').write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError,'checksum'): C.verify(b,self.data)
    def test_source_corruption(self):
        b=self.bundle(); (b/'source/COPYING').unlink()
        with self.assertRaises(ValueError): C.verify(b,self.data)
    def test_wrong_recipe_even_with_valid_checksum(self):
        b=self.bundle(); (b/'source/kernel.config').write_text('other config'); self.sums(b/'source')
        with self.assertRaisesRegex(ValueError,'Wrong cached build recipe'): C.verify(b,self.data)
    def test_wrong_release_even_with_valid_checksum(self):
        b=self.bundle(); (b/'payload/kernel-release.txt').write_text('wrong'); self.sums(b/'payload')
        with self.assertRaisesRegex(ValueError,'Wrong cached kernel release'): C.verify(b,self.data)
    def test_wrong_source_commit(self):
        b=self.bundle(); f=b/'source/build-info.txt'; f.write_text(f.read_text().replace(self.data['source_commit'],'0'*40)); self.sums(b/'source')
        with self.assertRaisesRegex(ValueError,'source metadata'): C.verify(b,self.data)
    def test_mismatching_metadata(self):
        b=self.bundle(); changed=copy.deepcopy(self.data); changed['arch']='other'
        with self.assertRaisesRegex(ValueError,'inputs differ'): C.verify(b,changed)
    def test_reject_manifest_traversal(self):
        b=self.bundle(); f=b/'payload/SHA256SUMS'; f.write_text(f.read_text().replace('./kernel.tar.zst','../kernel.tar.zst'))
        with self.assertRaises(ValueError): C.verify(b,self.data)
    def test_reject_symlink(self):
        b=self.bundle(); f=b/'payload/kernel.tar.zst'; f.unlink(); f.symlink_to(self.base)
        with self.assertRaises(ValueError): C.verify(b,self.data)
    def test_cache_restore_save_and_gate_order(self):
        self.assertIn('if: steps.kernel-validate.outputs.reuse != \'true\'',W)
        self.assertNotIn('restore-keys:',W)
        self.assertLess(W.index('Compute exact kernel cache identity'),W.index('Restore compiled kernel'))
        self.assertLess(W.index('Verify the selected kernel bundle'),W.index('Save compiled kernel'))
        self.assertLess(W.index('Save compiled kernel'),W.index('  image:'))
        self.assertLess(W.index('Save Debian package downloads'),W.index('QEMU IA32 and x64 UEFI'))
        self.assertIn('needs: image',W); self.assertNotIn('continue-on-error:',W)
        self.assertIn('--require-gui',W); self.assertNotIn('retention-days: 7',W)
    def test_test_only_no_publish(self):
        self.assertIn("if: github.event_name != 'workflow_dispatch' || inputs.mode == 'build'",W)
        t=W.split('  test-existing-image:',1)[1]
        self.assertIn("inputs.mode == 'test-release' || inputs.mode == 'test-artifact'",t)
        self.assertNotIn('gh release create',t); self.assertNotIn('build-kernel.sh',t)
        self.assertIn('sha256sum -c SHA256SUMS',t)
    def test_package_cache_overlay(self):
        f=self.p/'common/system/build-rootfs.sh'; f.parent.mkdir(parents=True)
        original=ROOT/'common/system/build-rootfs.sh'
        if original.exists(): shutil.copyfile(original,f)
        else: f.write_text('#!/bin/bash\ndebootstrap "${base[@]}" trixie "$root" https://deb.debian.org/debian\nrun apt-get update\nrun apt-get install -y --no-install-recommends "${packages[@]}"\n')
        P.prepare(self.p); s=f.read_text()
        self.assertIn('--cache-dir=/out/tabletos-deb-cache/bootstrap',s);self.assertIn('--download-only install',s)
        self.assertLess(s.index('run apt-get update'),s.index('--download-only install'))
        self.assertNotIn('--allow-unauthenticated',s); self.assertNotIn('--no-check-gpg',s)
        subprocess.run(['bash','-n',str(f)],check=True)
    def test_apt_archive_sha256_not_size_only(self):
        cache=self.p/'apt'; cache.mkdir(); dest=self.p/'dest'
        correct=b'package'; digest=hashlib.sha256(correct).hexdigest()
        idx=f'Package: sample\nVersion: 1:2.0\nArchitecture: amd64\nSize: {len(correct)}\nSHA256: {digest}\n\n'
        target=cache/'sample_1%3a2.0_amd64.deb'; target.write_bytes(b'changed')
        (cache/'wrong-name_1%3a2.0_amd64.deb').write_bytes(correct)
        self.assertEqual(P.restore(cache,dest,idx.splitlines(True)),0)
        target.write_bytes(correct)
        self.assertEqual(P.restore(cache,dest,idx.splitlines(True)),1)
        self.assertEqual((dest/target.name).read_bytes(),correct)
    def test_overlay_fails_closed(self):
        f=self.p/'common/system/build-rootfs.sh';f.parent.mkdir(parents=True);f.write_text('different base script\n')
        with self.assertRaises(ValueError): P.prepare(self.p)
        self.assertEqual(f.read_text(),'different base script\n')

if __name__ == '__main__': unittest.main(verbosity=2)
