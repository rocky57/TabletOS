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


def test_packages(folder):
    bridge = folder/'bridge/TabletOS-Shell_0.6.7_all.deb'
    performance = folder/'performance/TabletOS-Shell_0.6.8_all.deb'
    ota.validate_deb(bridge,'0.6.7')
    ota.validate_deb(performance,'0.6.8',True)
    for pkg, v, profile in ((bridge,'0.6.7',True),(performance,'0.6.8',False)):
        try: ota.validate_deb(pkg,v,profile)
        except ValueError: pass
        else: raise AssertionError('Wrong payload profile accepted')
    for pkg in (bridge,performance):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)
            subprocess.run(['/usr/bin/dpkg-deb','-x',str(pkg),d],check=True)
            launcher=dest/'usr/bin/tabletos-launcher'
            compile(launcher.read_text(),str(launcher),'exec')
            assert 'aurora-3.1-tablet-experience' in launcher.read_text()
            assert 'AURORA_OTA_CHANNEL_V1' in (dest/'usr/bin/tabletos-update').read_text()
            assert 'AURORA_31_BROWSER_RECOVERY' in (dest/'usr/bin/tabletos-web').read_text()
            if pkg==performance:
                mode=dest/ota.PERFORMANCE_PATH
                assert 'AURORA_31_DOCK_ORIENTATION' in mode.read_text()
                compile(mode.read_text(),str(mode),'exec')
            else: assert not (dest/ota.PERFORMANCE_PATH).exists()
    print('PASS: both real DEBs, payload profile restrictions, Aurora 3.1 contents')


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('packages',nargs='?',type=Path);args=p.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Migration))
    if not result.wasSuccessful(): raise SystemExit(1)
    if args.packages: test_packages(args.packages)
