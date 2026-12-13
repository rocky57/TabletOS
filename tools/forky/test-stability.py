#!/usr/bin/env python3
import json,os,runpy,shutil,struct,subprocess,sys,tempfile,unittest,zlib
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
C=runpy.run_path(str(HERE/'runtime/stability-config.py'))
I=runpy.run_path(str(HERE/'runtime/icon-probe.py'))
REPO='--repository' in sys.argv
if REPO:sys.argv.remove('--repository')


def fixture(r):
    p=r/'usr/share/tabletos';p.mkdir(parents=True);(p/'image-version').write_text('0.7.1\n');(p/'distribution-suite').write_text('forky\n')
    p=r/'etc/systemd/system/phosh.service.d';p.mkdir(parents=True);(p/'90-tabletos.conf').write_text('[Service]\nRestart=on-failure\n')

class Stability(unittest.TestCase):
    def test_config_preserves_original_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);fixture(r)
            C['configure'](r,True);self.assertFalse((r/C['RECOVERY']).exists())
            C['configure'](r);C['configure'](r)
            self.assertIn('Restart=always',(r/C['RECOVERY']).read_text())
            self.assertIn('StartLimitBurst=3',(r/C['RECOVERY']).read_text())
            self.assertIn('Restart=on-failure',(r/'etc/systemd/system/phosh.service.d/90-tabletos.conf').read_text())
            self.assertEqual(os.readlink(r/C['TIMER_LINK']),'../tabletos-kde-refresh.timer')
            self.assertTrue((r/C['TIMER_LINK']).is_file())
            self.assertIn('HandlePowerKey=ignore',(r/C['POWER']).read_text())
            self.assertNotIn('HandleLidSwitch',(r/C['POWER']).read_text())
            policy=json.loads((r/'etc/brave/policies/managed/90-tabletos-memory.json').read_text());self.assertFalse(policy['BackgroundModeEnabled']);self.assertTrue(policy['HighEfficiencyModeEnabled'])
            self.assertFalse((r/C['DRM']).exists())
    def test_refuse_conflict_before_writes(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);fixture(r);p=r/C['POWER'];p.parent.mkdir(parents=True);p.write_text('custom')
            with self.assertRaises(RuntimeError):C['configure'](r)
            self.assertFalse((r/C['RECOVERY']).exists());self.assertEqual(p.read_text(),'custom')
    def test_refuse_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);fixture(r);p=r/'etc/brave';p.symlink_to('/tmp')
            with self.assertRaises(RuntimeError):C['configure'](r)
            self.assertFalse((r/C['RECOVERY']).exists())
    def test_drm_reversible(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);fixture(r);C['drm'](r,True);self.assertEqual((r/C['DRM']).read_bytes(),C['DRM_DATA']);C['drm'](r,False);self.assertFalse((r/C['DRM']).exists())
    def test_wrong_image(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);fixture(r);(r/'usr/share/tabletos/distribution-suite').write_text('trixie\n')
            with self.assertRaises(RuntimeError):C['configure'](r)
    def test_png_pixels(self):
        b=I['icon_png']();self.assertEqual(b[:8],b'\x89PNG\r\n\x1a\n');pos=8;data=b''
        while pos<len(b):
            n=struct.unpack('>I',b[pos:pos+4])[0];kind=b[pos+4:pos+8];payload=b[pos+8:pos+8+n];crc=struct.unpack('>I',b[pos+8+n:pos+12+n])[0];self.assertEqual(crc,zlib.crc32(kind+payload)&0xffffffff)
            if kind==b'IDAT':data+=payload
            pos+=12+n
        self.assertEqual(zlib.decompress(data),(b'\0'+b'\0\0\xff'*16)*16)
    def test_icon_error_classification(self):
        d=I['icon_evidence']("Loader process exited early with status '127' /home/secret/private.svg error while loading shared libraries")
        self.assertEqual(d['loader_exit_codes'],[127]);self.assertIn('loader-exit',d['tags']);self.assertIn('shared-library',d['tags']);self.assertNotIn('secret',str(d))
        self.assertIn('sandbox-disabled',I['icon_evidence']('WARNING: Glycin running without sandbox')['tags'])
    def test_icon_gate_requires_both_tests(self):
        f=I['icon_probe'];g=f.__globals__
        from types import SimpleNamespace
        fake=lambda *a,**kw:SimpleNamespace(returncode=0,stdout='installed 2.0.0')
        for statuses,expected in [([0,0,0],'pass'),([1,0,0],'fail'),([0,0,127],'fail')]:
            values=iter(statuses)
            def run(args,timeout):
                rc=next(values);return {'rc':rc,'tags':[],'loader_exit_codes':[]},'TABLETOS_ICON_DECODE_OK' if rc==0 else ''
            with patch('os.geteuid',return_value=1000),patch('subprocess.run',side_effect=fake),patch.dict(g,{'icon_run':run}):self.assertEqual(f()['status'],expected)
    def test_script_syntax(self):
        for p in (HERE/'runtime').glob('*.sh'):subprocess.run(['bash','-n',str(p)],check=True)
    def test_repo_composition(self):
        if not REPO:self.skipTest('Full checkout required')
        root=HERE.parents[1];s=runpy.run_path(str(HERE/'slim-profile.py'));self.assertGreaterEqual(tuple(map(int,s['SHELL_VERSION'].split('.'))),(0,7,20));self.assertEqual(s['SHELL_VERSION'],runpy.run_path(str(root/'tools/forky-ota/build-ota.py'))['VERSION'])
        d=(HERE/'runtime/slim-diagnostics.py').read_text();self.assertIn("out['icons']=icon_probe(rounds=1)",d)
        probe=s['icon_gate']("#!/bin/bash\n        printf '\\nTABLETOS_GUI_OK\\n'\n")
        self.assertLess(probe.index('TABLETOS_ICON_GATE_OK'),probe.index("printf '\\nTABLETOS_GUI_OK\\n'"));self.assertIn('runuser -u tablet',probe)
        compile(d,'diagnostics','exec');self.assertIn('stability-config.py',(HERE/'runtime/slim-install.sh').read_text())
        for pkg in C['PACKAGES']:
            self.assertTrue(pkg in (HERE/'slim-profile.py').read_text() or pkg in (root/'common/system/build-rootfs.sh').read_text() or pkg in (root/'devices/lenovo-miix-300-10iby/performance/prepare-ci.py').read_text(),pkg)
        for p in (root/'.github/workflows/build-miix-forky.yml',root/'.github/workflows/build-forky-ota.yml'):self.assertIn('test-stability.py --repository',p.read_text())

if __name__=='__main__':unittest.main(verbosity=2)
