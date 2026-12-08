#!/usr/bin/env python3
"""Regression tests against actual upstream updater and real DEB archives."""
from pathlib import Path
import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
from overlay import updater_overlay,ui_overlay,build_channel,populate_package,EXTRA,CONFIG,CONFFILES,MARK

def load(name,p):
    spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def base_source():
    if (ROOT/'common/tablet-shell/tabletos-update').exists():
        base=(ROOT/'common/tablet-shell/tabletos-update').read_text()
        F=load('forky_image',ROOT/'tools/forky/prepare-forky.py')
        base=F.updater_runtime_overlay(base)
        base=base.replace("PERFORMANCE_IMAGE_FILE.read_text().strip() == '0.6.6'","PERFORMANCE_IMAGE_FILE.read_text().strip() == '0.7.1'")
        base=base.replace('def latest(installed):\n',"def latest(installed):\n    # Forky has its own image channel. Stable shell OTA is intentionally disabled.\n    if Path('/usr/share/tabletos/distribution-suite').read_text().strip() == 'forky':\n        raise RuntimeError('Forky Edition: aktualizacje obrazu sa oddzielne od OTA Stable. Uzyj wydania miix-forky.')\n",1)
        return base,(ROOT/'common/tablet-shell/tabletos-update-ui').read_text()
    if '--fixture' not in sys.argv:raise RuntimeError('Run from source checkout; --fixture only for portable tests')
    return (HERE/'fixture-updater.py').read_text(),(HERE/'fixture-ui.py').read_text()

FIXTURE='--fixture' in sys.argv
if FIXTURE:sys.argv.remove('--fixture')
# Keep fixture usage explicit even after unittest consumes argv.
if FIXTURE:
    def base_source():return (HERE/'fixture-updater.py').read_text(),(HERE/'fixture-ui.py').read_text()

class ForkyOTA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base,cls.ui=base_source();cls.src=updater_overlay(cls.base)
        ns={'__name__':'forky_test'};exec(compile(cls.src,'forky-updater','exec'),ns);cls.ns=ns

    def release(self,v,prefix='ota-forky-v',draft=False):
        tag=prefix+v
        names=(f'TabletOS-Shell_{v}_all.deb','SHA256SUMS')
        return {'tag_name':tag,'draft':draft,'assets':[{'name':n,'state':'uploaded','size':128,'browser_download_url':self.ns['asset_url'](tag,n)} for n in names]}

    def test_channels_and_versions(self):
        choose=self.ns['choose_release'];r=self.release
        bad=[r('0.9.9','ota-performance-v'),r('0.7.8','ota-v'),r('0.8.0'),r('0.6.99'),r('0.7.9',draft=True),r('0.7.1')]
        self.assertIsNone(choose(bad,'0.7.1',True))
        self.assertIsNone(choose([r('0.7.2')],'0.7.1',False))
        self.assertIsNone(choose([r('0.7.2')],'0.6.18',True))
        self.assertIsNone(choose([r('0.7.2')],'0.7.2',True))
        self.assertEqual(choose(bad+[r('0.7.2'),r('0.7.3')],'0.7.1',True)['version'],'0.7.3')
        self.assertEqual(choose([r('0.7.2')],'0.7.0',True)['version'],'0.7.2')

    def test_asset_contract(self):
        choose=self.ns['choose_release'];item=self.release('0.7.2')
        item['assets'][0]['browser_download_url']='https://example.org/fake.deb'
        self.assertIsNone(choose([item],'0.7.1',True))
        item=self.release('0.7.2');item['assets'].append(dict(item['assets'][0]))
        self.assertIsNone(choose([item],'0.7.1',True))
        item=self.release('0.7.2');item['assets'][0]['size']=self.ns['MAX_DEB']+1
        self.assertIsNone(choose([item],'0.7.1',True))

    def test_idempotent_and_stable_rejected(self):
        self.assertEqual(updater_overlay(self.src),self.src)
        a=ui_overlay(self.ui);self.assertEqual(ui_overlay(a),a)
        self.assertIn('e.stderr',a);self.assertIn('Experimental',a)
        with self.assertRaises(ValueError):updater_overlay(self.base.replace('Forky Edition: aktualizacje obrazu','Stable'))
        old=self.base.replace("PERFORMANCE_IMAGE_FILE.read_text().strip() == '0.7.1'","PERFORMANCE_IMAGE_FILE.read_text().strip() == '0.7.0'")
        self.assertIn("in ('0.7.0','0.7.1')",updater_overlay(old))
        self.assertIn('X-TabletOS-Channel: forky',build_channel('Architecture: all\nMaintainer: Test'))

    def test_config_contract(self):
        self.assertEqual(set(CONFFILES),{'/etc/sudoers.d/95-tabletos-support','/etc/NetworkManager/conf.d/95-tabletos-forky-wifi.conf','/etc/sysctl.d/95-tabletos-console.conf'})
        self.assertIn('match-device=driver:r8723bs',CONFIG['etc/NetworkManager/conf.d/95-tabletos-forky-wifi.conf'][0])
        self.assertNotIn('pmf=',CONFIG['etc/NetworkManager/conf.d/95-tabletos-forky-wifi.conf'][0])
        self.assertNotIn('firstboot',str(EXTRA));self.assertNotIn('boot/',str(EXTRA))
        if shutil.which('visudo'):
            with tempfile.TemporaryDirectory() as td:
                p=Path(td)/'sudoers';p.write_text(CONFIG['etc/sudoers.d/95-tabletos-support'][0]);p.chmod(0o440)
                subprocess.run(['visudo','-cf',str(p)],check=True,stdout=subprocess.DEVNULL)

    @unittest.skipUnless(Path('/usr/bin/dpkg-deb').is_file(),'Linux dpkg-deb unavailable (Termux: real DEB test runs in CI)')
    def test_real_deb_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);stage=root/'pkg';(stage/'DEBIAN').mkdir(parents=True)
            runtime=ROOT/'tools/forky/runtime'
            if FIXTURE:
                runtime=root/'fixture-runtime';runtime.mkdir()
                for n in ('support-root.py','support-ui.py'):(runtime/n).write_text('#!/usr/bin/python3\npass\n')
            populate_package(stage,runtime)
            def build(channel='forky',version='0.7.2',extra=False,maint=False):
                (stage/'DEBIAN/control').write_text(f'Package: tabletos-shell\nVersion: {version}\nArchitecture: all\nX-TabletOS-Channel: {channel}\nMaintainer: Test <test@example.org>\nDescription: test\n')
                for path in self.ns['ALLOWED']|{self.ns['PERFORMANCE_PATH']}:
                    p=stage/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('fixture\n');p.chmod(0o644)
                if extra:
                    p=stage/'etc/unexpected';p.write_text('bad')
                else:(stage/'etc/unexpected').unlink(missing_ok=True)
                p=stage/'DEBIAN/postinst'
                if maint:p.write_text('#!/bin/sh\nexit 0\n');p.chmod(0o755)
                else:p.unlink(missing_ok=True)
                deb=root/'test.deb';deb.unlink(missing_ok=True)
                subprocess.run(['dpkg-deb','--root-owner-group','--build',str(stage),str(deb)],check=True,stdout=subprocess.DEVNULL)
                return deb
            validate=self.ns['validate_deb'];validate(build(),'0.7.2',True)
            for opts in ({'channel':'trixie'},{'version':'0.7.3'},{'extra':True},{'maint':True}):
                with self.assertRaises(ValueError):validate(build(**opts),'0.7.2',True)
            with self.assertRaises(ValueError):validate(build(),'0.7.2',False)
            (stage/'DEBIAN/conffiles').write_text('/etc/sysctl.d/95-tabletos-console.conf\n')
            with self.assertRaises(ValueError):validate(build(),'0.7.2',True)

if __name__=='__main__':unittest.main(verbosity=2)
