#!/usr/bin/env python3
"""Portable integration tests: use disposable copies of the actual checkout."""
from pathlib import Path
import hashlib
import importlib.util
import shutil
import subprocess
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def load(name):
    p=HERE/(name+'.py'); spec=importlib.util.spec_from_file_location(name,p)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

F=load('prepare-forky'); W=load('make-workflow')
PERF=F.PERF

class Forky(unittest.TestCase):
    def test_strict_anchor(self):
        for bad in ('missing','anchor anchor'):
            with self.assertRaises(ValueError):F.once(bad,'anchor','changed')
        self.assertEqual(F.once('a anchor b','anchor','changed'),'a changed b')

    def test_workflow_channel_and_boot_gates(self):
        stable=(ROOT/'.github/workflows/build-miix-performance.yml').read_text()
        forky=(ROOT/'.github/workflows/build-miix-forky.yml').read_text()
        self.assertEqual(forky,W.derive(stable))
        self.assertTrue(forky.endswith("\n"))
        self.assertFalse(forky.endswith("\n\n"), "Unexpected blank line at EOF")
        self.assertIn("- 'tools/forky/**'",forky)
        self.assertNotIn('inputs.mode',forky)
        self.assertIn('miix-forky-downloads-v1-',forky)
        self.assertNotIn('miix-debian13-downloads-v1-',forky)
        self.assertIn('miix-forky-v0.7.0-',forky)
        self.assertIn('--draft --prerelease --latest=false',forky)
        for token in ('kernel-cache.py verify','debian-config.sh','test-uefi.sh','test-split-boot.sh','test-refind-boot.sh','--require-gui','needs: image','miix-forky-rootfs-log-'):
            self.assertIn(token,forky)
        self.assertNotIn('tools/phosh-update/',forky)

    def test_actual_disposable_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            clone=Path(tmp)/'checkout';clone.mkdir()
            dirs=('common/system','common/tablet-shell',str(PERF),'devices/lenovo-miix-300-10iby/boot')
            for name in dirs:
                shutil.copytree(ROOT/name,clone/name,ignore=shutil.ignore_patterns('__pycache__','artifacts','.git'))
            for name in ('TABLETOS_VERSION','TABLETOS_BASE_VERSION'):
                shutil.copy2(ROOT/name,clone/name)
            tracked=[ROOT/'common/system/build-rootfs.sh',ROOT/'TABLETOS_VERSION',ROOT/'common/tablet-shell/VERSION',ROOT/PERF/'mode_manager.py',ROOT/PERF/'kernel.config']
            before={p:hashlib.sha256(p.read_bytes()).digest() for p in tracked}
            F.prepare(clone)
            self.assertEqual((clone/'TABLETOS_VERSION').read_text().strip(),'0.7.0')
            self.assertEqual((clone/'TABLETOS_BASE_VERSION').read_text(),(ROOT/'TABLETOS_BASE_VERSION').read_text())
            self.assertEqual((clone/'common/tablet-shell/VERSION').read_text().strip(),'0.7.0')
            fs=(clone/'common/system/build-rootfs.sh').read_text()
            # Shared LocalSend installer survives the Forky rootfs overlay.
            self.assertEqual(fs.count('python3 "$repo/common/system/install-localsend.py" "$root" "$arch"'),1)
            self.assertEqual(fs.count('> "$root/usr/share/tabletos-packages.tsv"'),1)
            self.assertLess(fs.index('install-localsend.py'),fs.index('> "$root/usr/share/tabletos-packages.tsv"'))
            self.assertLess(fs.index('install-localsend.py'),fs.index('run apt-get clean'))
            self.assertIn('debootstrap "${base[@]}" forky',fs)
            self.assertIn('--keyring="$keyring"',fs)
            self.assertNotIn('debootstrap "${base[@]}" trixie',fs)
            self.assertNotIn('trixie-security',fs)
            self.assertNotIn('trixie-updates',fs)
            self.assertIn('deb https://deb.debian.org/debian forky main non-free-firmware',fs)
            self.assertNotIn('--no-check-gpg',fs)
            self.assertNotIn('--allow-unauthenticated',fs)
            self.assertIn('phosh-osk-stevia xdg-desktop-portal-phosh',fs)
            self.assertNotIn('/usr/bin/squeekboard',fs)
            self.assertIn('FORKY_CANDIDATE',fs);self.assertIn('FORKY_INSTALLED',fs)
            self.assertIn('dpkg --compare-versions "$candidate" ge 0.59.0',fs)
            self.assertIn('run apt-get -s --no-remove',fs)
            self.assertIn('i965-va-driver',fs)
            self.assertIn('firmware-realtek',fs)
            self.assertIn('build.sh" "$root/var/tmp/tabletos-build" performance',fs)
            self.assertIn('debian:forky-slim',(clone/'common/system/build-rootfs-ci.sh').read_text())
            self.assertIn('TABLETOS_FORKY_NATIVE_GUI_READY',(clone/PERF/'gui-probe.sh').read_text())
            self.assertIn('$modern_ver == 0.7.0',(clone/PERF/'gui-probe.sh').read_text())
            self.assertIn("MODERN_VERSION = '0.7.0'",(clone/'common/tablet-shell/tabletos-launcher').read_text())
            self.assertIn('AURORA_0618_LANDSCAPE_EDGE',(clone/'common/tablet-shell/tabletos-launcher').read_text())
            self.assertIn('Forky Edition: aktualizacje obrazu',(clone/'common/tablet-shell/tabletos-update').read_text())
            for name in ('build-kernel.sh','kernel-cache.py','kernel.config','debian-config.sh','mode_manager.py','phosh-vt-start.conf'):
                self.assertEqual((clone/PERF/name).read_bytes(),(ROOT/PERF/name).read_bytes(),name)
            engine=(clone/PERF/'perf_engine.py').read_text()
            self.assertEqual(engine,F.performance_engine_overlay((ROOT/PERF/'perf_engine.py').read_text()))
            self.assertIn('require_forky_image()',engine)
            self.assertIn("version='0.6.6'",engine)
            self.assertIn("!= 'forky'",engine)
            self.assertIn('Wymagany TabletOS Forky 0.7.0', (clone/'common/tablet-shell/tabletos-update').read_text())
            # Keep the performance state schema unchanged; check the image guard.
            self.assertIn("s.get('version')=='0.6.6'",(clone/PERF/'install-userspace.sh').read_text())
            for name in ('install-rootfs.sh','install-userspace.sh','install-graphics.sh','install-tablet-experience.sh'):
                text=(clone/PERF/name).read_text()
                self.assertIn('== 0.7.0 && $(cat "$root/usr/share/tabletos/distribution-suite") == forky',text)
            self.assertEqual(before,{p:hashlib.sha256(p.read_bytes()).digest() for p in tracked})
            with self.assertRaises(ValueError):F.prepare(clone)

    def test_runtime_image_guards_and_protocol(self):
        import ast
        def function(source, name, ns):
            tree=ast.parse(source)
            matches=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name]
            self.assertEqual(len(matches),1,name)
            exec(compile(ast.Module(body=matches,type_ignores=[]),'<guard-test>','exec'),ns)
            return ns[name]
        engine=F.performance_engine_overlay((ROOT/PERF/'perf_engine.py').read_text())
        self.assertIn('    require_forky_image()\n',engine)
        self.assertIn("monotonic=now, version='0.6.6'",engine)
        self.assertIn("if os.geteuid() != 0:",engine)
        for ver,suite,ok in (('0.7.0','forky',True),('0.6.6','trixie',False),('0.7.0','trixie',False),('0.7.0','',False),('0.8.0','forky',False)):
            vals={'/usr/share/tabletos/image-version':ver,'/usr/share/tabletos/distribution-suite':suite}
            check=function(engine,'require_forky_image',{'read':lambda p:vals.get(p,'')})
            if ok:check()
            else:
                with self.assertRaises(RuntimeError):check()
        original=(ROOT/'common/tablet-shell/tabletos-update').read_text()
        updater=F.updater_runtime_overlay(original)
        for os_id,suite,marker,perf,base,ok in (
                ('debian','forky','forky',True,'0.4.0',True),
                ('debian','trixie','forky',True,'0.4.0',False),
                ('debian','forky','trixie',True,'0.4.0',False),
                ('debian','forky','forky',False,'0.4.0',False),
                ('ubuntu','forky','forky',True,'0.4.0',False),
                ('debian','forky','forky',True,'0.5.0',False)):
            vals={'/usr/share/tabletos/version':base,'/etc/os-release':'ID='+os_id+'\nVERSION_CODENAME='+suite+'\n','/usr/share/tabletos/distribution-suite':marker}
            class FakePath:
                def __init__(self,p):self.p=p
                def is_file(self):return self.p in vals
                def read_text(self):return vals[self.p]
            check=function(updater,'check_os',{'Path':FakePath,'performance_image':lambda:perf})
            if ok:check()
            else:
                with self.assertRaises(RuntimeError):check()
        tube=next(n for n in ast.parse(updater).body if isinstance(n,ast.FunctionDef) and n.name=='tube_install')
        body=ast.get_source_segment(updater,tube)
        self.assertIn('yt-dlp/forky',body)
        self.assertIn('quickjs/forky',body)
        self.assertIn('--no-remove',body)
        self.assertNotIn('trixie',body)
        self.assertNotIn('brave_new_file',body)
        self.assertEqual(body.count('apt_simulate(args)'),2)
        self.assertIn('if not performance_image()',body)

    def test_overlay_ci_only(self):
        import os,sys
        env={k:v for k,v in os.environ.items() if k!='GITHUB_ACTIONS'}
        p=subprocess.run([sys.executable,str(HERE/'prepare-forky.py'),str(ROOT)],env=env,capture_output=True,text=True)
        self.assertNotEqual(p.returncode,0)
        self.assertIn('disposable GitHub Actions',p.stderr)

if __name__=='__main__':unittest.main(verbosity=2)
