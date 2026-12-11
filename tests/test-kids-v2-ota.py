#!/usr/bin/env python3
import hashlib, pathlib, runpy, tempfile, types, unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
API=runpy.run_path(str(ROOT/'common/tablet-shell/tabletos-update'),run_name='kids_test');FN=API['kids_install'];G=FN.__globals__
class KidsUpgrade(unittest.TestCase):
    def test_upgrade_v1_preserves_other_packages(self):
        with tempfile.TemporaryDirectory() as td:
            data=b'fixture';sha=hashlib.sha256(data).hexdigest();calls=[];versions=iter(['0.1.0','2.0.0']);
            def fetch(url,limit,dest=None):
                self.assertIn('/ota-performance-v0.6.21/',url)
                if dest is None:return (sha+'  '+G['KIDS_NAME']+'\n').encode()
                dest.write_bytes(data);return len(data),sha
            def fakepath(p):
                if str(p) in ('/usr/bin/tabletos-kids','/usr/share/tabletos-kids/index.html'):return types.SimpleNamespace(is_file=lambda:True)
                return pathlib.Path(p)
            def simulate(args):
                self.assertNotIn('--reinstall',args)
                return 'Inst tabletos-kids [0.1.0] (2.0.0 local [all])\n'
            with patch.dict(G,{'performance_image':lambda:True,'kids_installed_version':lambda:next(versions),'dpkg_ready':lambda:None,'STAGING_DIR':td,'Path':fakepath,'fetch':fetch,'validate_kids_deb':lambda p:calls.append('validate'),'apt_simulate':simulate,'confirm':lambda msg:calls.append('confirm'),'command':lambda args:calls.append(args)}):FN()
            self.assertEqual(calls[:2],['validate','confirm']);self.assertEqual(calls[2][:3],['/usr/bin/apt-get','--no-remove','-y']);self.assertNotIn('--reinstall',calls[2])
    def test_refuse_newer_unknown_version(self):
        with patch.dict(G,{'performance_image':lambda:True,'kids_installed_version':lambda:'2.0.1','dpkg_ready':lambda:self.fail('Unexpected package operation')}):
            with self.assertRaises(RuntimeError):FN()
    def test_already_installed_preserved(self):
        with patch.dict(G,{'performance_image':lambda:True,'kids_installed_version':lambda:'2.0.0','Path':lambda p:types.SimpleNamespace(is_file=lambda:True),'dpkg_ready':lambda:self.fail('Unexpected package operation')}):FN()
if __name__=='__main__':unittest.main(verbosity=2)
