#!/usr/bin/env python3
"""Migration contract; real package validation is mandatory in Linux CI."""
import argparse
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('ota', str(ROOT/'common/tablet-shell/tabletos-update'))
spec = importlib.util.spec_from_loader('ota', loader)
ota = importlib.util.module_from_spec(spec)
loader.exec_module(ota)


def release(tag):
    v = tag.rsplit('v', 1)[1]
    names = [f'TabletOS-Shell_{v}_all.deb', 'SHA256SUMS']
    return {'tag_name':tag, 'draft':False, 'assets':[{'name':n,'state':'uploaded','size':20,'browser_download_url':ota.asset_url(tag,n)} for n in names]}


class Migration(unittest.TestCase):
    def test_channel_migration(self):
        rs = [release('ota-v0.5.3'), release('ota-v0.6.7'), release('ota-performance-v0.6.8')]
        self.assertEqual(ota.choose_release(rs,'0.6.6',True)['version'],'0.6.7')
        self.assertEqual(ota.choose_release(rs,'0.6.6',False)['version'],'0.6.7')
        self.assertEqual(ota.choose_release(rs,'0.6.7',True)['tag'],'ota-performance-v0.6.8')
        self.assertIsNone(ota.choose_release(rs,'0.6.7',False))
        self.assertIsNone(ota.choose_release(rs+[release('ota-v0.7.0')],'0.6.8',True))
        self.assertEqual(ota.choose_release(rs+[release('ota-v0.7.0')],'0.6.7',False)['version'],'0.7.0')
        self.assertIsNone(ota.choose_release([release('ota-performance-v0.6.8')],'0.6.6',True))

    def test_keyboard_rotation_release(self):
        rs=[release('ota-performance-v0.6.15'),release('ota-performance-v0.6.16')]
        self.assertEqual(ota.choose_release(rs,'0.6.15',True)['version'],'0.6.16')
        self.assertIsNone(ota.choose_release(rs,'0.6.15',False))
        self.assertIsNone(ota.choose_release(rs,'0.6.16',True))

    def test_localsend_release(self):
        rs=[release('ota-performance-v0.6.16'),release('ota-performance-v0.6.17')]
        self.assertEqual(ota.choose_release(rs,'0.6.16',True)['version'],'0.6.17')
        self.assertIsNone(ota.choose_release(rs,'0.6.16',False))
        self.assertIsNone(ota.choose_release(rs,'0.6.17',True))

    def test_device_eligibility(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); image=p/'image'; kernel=p/'kernel'; mode=p/'mode'
            with patch.object(ota,'PERFORMANCE_IMAGE_FILE',image), patch.object(ota,'PERFORMANCE_KERNEL_FILE',kernel), patch.object(ota,'PERFORMANCE_MODE_FILE',mode):
                self.assertFalse(ota.performance_image())
                image.write_text('0.6.6\n');kernel.write_text('6.12.120-tabletos-miix-p1\n');mode.touch()
                self.assertTrue(ota.performance_image())
                image.write_text('0.5.3\n');self.assertFalse(ota.performance_image())
                image.write_text('0.6.6\n');mode.unlink();self.assertFalse(ota.performance_image())

    def test_strict_payload_contract(self):
        p=Path('fixture.deb')
        with patch.object(ota,'command',side_effect=['tabletos-shell','0.6.7','all']), patch.object(ota,'tar_members') as tar:
            ota.validate_deb(p,'0.6.7')
            self.assertEqual(tar.call_args.args[2],ota.ALLOWED)
            self.assertEqual(tar.call_args.args[3],ota.ALLOWED)
        with patch.object(ota,'command',side_effect=['tabletos-shell','0.6.8','all']), patch.object(ota,'tar_members') as tar:
            ota.validate_deb(p,'0.6.8',True)
            self.assertEqual(tar.call_args.args[2],ota.ALLOWED|{ota.PERFORMANCE_PATH})
            self.assertEqual(tar.call_args.args[3],ota.ALLOWED|{ota.PERFORMANCE_PATH})


# AURORA_0615_REAL_DEB
def test_packages(folder):
    import ast
    source=(ROOT/'tools/build-aurora-ota.py').read_text()
    versions=[n.value.value for n in ast.parse(source).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PERFORMANCE' for t in n.targets) and isinstance(n.value,ast.Constant)]
    assert len(versions)==1
    v=versions[0]
    package=folder/'performance'/f'TabletOS-Shell_{v}_all.deb'
    ota.validate_deb(package,v,True)
    kids=folder/'performance/tabletos-kids_2.0.0_all.deb'
    ota.validate_kids_deb(kids)
    import hashlib
    assert ota.checksum((folder/'performance/SHA256SUMS').read_bytes(),kids.name)==hashlib.sha256(kids.read_bytes()).hexdigest()
    try: ota.validate_deb(package,v,False)
    except ValueError: pass
    else: raise AssertionError('Performance payload accepted as classic')
    with tempfile.TemporaryDirectory() as d:
        dest=Path(d)
        subprocess.run(['/usr/bin/dpkg-deb','-x',str(package),d],check=True)
        launcher=dest/'usr/bin/tabletos-launcher'
        compile(launcher.read_text(),str(launcher),'exec')
        assert 'AURORA_069_EXPERIENCE' in launcher.read_text()
        assert 'AURORA_0610_CLEAN_HOME' in launcher.read_text()
        assert 'AURORA_0611_NAVIGATION' in launcher.read_text()
        assert 'AURORA_0612_MICROSOFT' in launcher.read_text()
        assert 'AURORA_0612_CAMERA' in launcher.read_text()
        assert 'AURORA_0613_WAKE_UI' in launcher.read_text()
        assert 'AURORA_0614_WIDE_EDGE' in launcher.read_text()
        assert 'AURORA_0618_LANDSCAPE_EDGE' in launcher.read_text()
        assert 'AURORA_0614_BRAVE_UI' in launcher.read_text()
        assert 'AURORA_0614_LOCKSCREEN_DIAGNOSTICS' in launcher.read_text()
        assert 'AURORA_0614_BRAVE_INSTALL' in (dest/'usr/bin/tabletos-update').read_text()
        assert 'AURORA_0614_TUBE_PLAYBACK' in launcher.read_text()
        assert 'AURORA_0614_TUBE_INSTALL' in (dest/'usr/bin/tabletos-update').read_text()
        assert 'AURORA_0615_MAINTENANCE' in (dest/'usr/bin/tabletos-update').read_text()
        assert 'AURORA_0615_MAINTENANCE_UI' in (dest/'usr/bin/tabletos-update-ui').read_text()
        assert 'AURORA_0617_LOCALSEND' in (dest/'usr/bin/tabletos-update').read_text()
        assert 'localsend-install' in (dest/'usr/bin/tabletos-update-ui').read_text()
        assert 'localsend-install' in (dest/'usr/bin/tabletos-update-terminal').read_text()
        for name in ('tabletos-update','tabletos-update-ui','tabletos-update-terminal'):
            for action in ('splash-install','vscode-install'):
                assert action in (dest/'usr/bin'/name).read_text(),(name,action)
        for name in ('tabletos-update','tabletos-update-ui'):
            p=dest/'usr/bin'/name;compile(p.read_text(),str(p),'exec')
        assert 'AURORA_0615_WIFI_READBACK' in (dest/'usr/bin/tabletos-hardware-report').read_text()
        assert 'AURORA_0611_GESTURE_DEPS' in (dest/'usr/bin/tabletos-update').read_text()
        assert 'def modern_nav_button(' not in launcher.read_text()
        assert 'def modern_open_gemini(' not in launcher.read_text()
        assert 'AURORA_069_HARDWARE' in (dest/'usr/bin/tabletos-update').read_text()
        assert 'AURORA_31_BROWSER_RECOVERY' in (dest/'usr/bin/tabletos-web').read_text()
        mode=dest/ota.PERFORMANCE_PATH
        assert 'AURORA_31_DOCK_ORIENTATION' in mode.read_text()
        assert 'AURORA_0613_SMART_WAKE' in mode.read_text()
        assert 'AURORA_0615_LOCK_GUARD' in mode.read_text()
        assert 'AURORA_0616_KEYBOARD_ROTATION' in mode.read_text()
        compile(mode.read_text(),str(mode),'exec')
    generator_path=ROOT/'tools/localsend-ota.py'
    generator_spec=importlib.util.spec_from_file_location('localsend_generator',generator_path)
    generator=importlib.util.module_from_spec(generator_spec);generator_spec.loader.exec_module(generator)
    live=folder/'performance/Install-LocalSend-TabletOS.py'
    assert live.read_text()==generator.render_live((ROOT/'common/system/install-localsend.py').read_text())
    import hashlib
    assert ota.checksum((folder/'performance/SHA256SUMS').read_bytes(),live.name)==hashlib.sha256(live.read_bytes()).hexdigest()
    print(f'PASS: real Performance {v} DEB, unchanged exact payload profile; standalone LocalSend installer verified')


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('packages',nargs='?',type=Path);args=p.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Migration))
    if not result.wasSuccessful(): raise SystemExit(1)
    if args.packages: test_packages(args.packages)
