#!/usr/bin/env python3
"""Portable tests; no network, actual APT transaction or chroot required."""
import hashlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('localsend_installer',HERE/'install-localsend.py')
L=importlib.util.module_from_spec(spec);spec.loader.exec_module(L)

class LocalSend(unittest.TestCase):
    def test_assets_and_https_redirect(self):
        for arch,suffix in (('amd64','x86-64'),('arm64','arm-64')):
            name,url,digest=L.asset(arch)
            self.assertEqual(name,f'LocalSend-1.19.0-linux-{suffix}.deb')
            self.assertTrue(url.endswith('/v1.19.0/'+name))
            self.assertRegex(digest,r'^[0-9a-f]{64}$')
            L.validate_url(url)
        self.assertNotEqual(L.asset('amd64')[2],L.asset('arm64')[2])
        for url in ('http://github.com/a','https://github.com.evil.example/a','https://user@github.com/a'):
            with self.assertRaises(ValueError):L.validate_url(url)
        L.validate_url('https://release-assets.githubusercontent.com/a')

    def test_verified_copy(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'asset';data=b'fixture'
            self.assertEqual(L.copy_verified(io.BytesIO(data),p,hashlib.sha256(data).hexdigest()),len(data))
            self.assertEqual(p.read_bytes(),data)

    def test_corrupt_and_oversize_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'asset'
            for digest,limit in (('0'*64,100),(hashlib.sha256(b'bad').hexdigest(),2)):
                with self.assertRaises(ValueError):L.copy_verified(io.BytesIO(b'bad'),p,digest,limit)
                self.assertFalse(p.exists())

    def test_metadata(self):
        for v in ('1.19.0','1.19.0+65','1.19.0-1'):
            L.validate_metadata('localsend','amd64',v,'amd64')
        for p,a,v in (('other','amd64','1.19.0'),('localsend','arm64','1.19.0'),('localsend','amd64','1.18.2')):
            with self.assertRaises(ValueError):L.validate_metadata(p,a,v,'amd64')

    def test_apt_new_packages_only(self):
        good='Inst libayatana-appindicator3-1 (0.5.94-1 Debian:stable [amd64])\nInst localsend (1.19.0 local-deb [amd64])\nConf localsend (1.19.0 local-deb [amd64])\n'
        L.validate_plan(good,'1.19.0')
        for bad in (good+'Remv phosh [0.59]\n',good+'Purg phoc [0.59]\n',good+'Inst libc6 [2.41] (2.42 Debian [amd64])\n',good.replace('1.19.0','1.18.2'),'',good+'Inst broken\n',good+good):
            with self.assertRaises(ValueError):L.validate_plan(bad,'1.19.0')

    def test_existing_download_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'asset';p.write_bytes(b'original')
            with self.assertRaises(FileExistsError):
                L.copy_verified(io.BytesIO(b'replacement'),p,'0'*64)
            self.assertEqual(p.read_bytes(),b'original')

    def test_simulation_blocks_real_install(self):
        # Exercise the actual install orchestrator without a real chroot/APT.
        for suite,arch in (('trixie','amd64'),('forky','amd64'),('trixie','arm64')):
            for blocked in (False,True):
                with self.subTest(suite=suite,arch=arch,blocked=blocked), tempfile.TemporaryDirectory() as d:
                    root=Path(d)
                    for f,data in (('usr/sbin/policy-rc.d','exit 101'),('usr/share/tabletos/version','0.4.0'),('usr/share/tabletos/distribution-suite',suite),('usr/share/applications/localsend.desktop','[Desktop Entry]')):
                        p=root/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(data)
                    (root/'var/tmp').mkdir(parents=True)
                    calls=[]
                    def run(args,capture=False):
                        args=list(map(str,args));calls.append(args)
                        if args[0]=='/usr/bin/dpkg-deb':
                            return {'Package':'localsend','Architecture':arch,'Version':'1.19.0'}[args[-1]]
                        self.assertEqual(args[:2],['/usr/sbin/chroot',str(root)])
                        cmd=args[2:]
                        if cmd[0]=='/bin/sh':return suite
                        if cmd[0]=='/usr/bin/dpkg':return arch
                        if cmd[:2]==['/usr/bin/apt-get','-s']:
                            self.assertIn('--no-remove',cmd)
                            return 'Inst localsend (1.19.0 local-deb ['+arch+'])\n'+('Remv phosh [0.59]\n' if blocked else '')
                        if cmd[:2]==['/usr/bin/apt-get','-y']:
                            self.assertIn('--no-remove',cmd)
                            return None
                        if cmd[:2]==['/usr/bin/dpkg-query','-W']:return 'installed 1.19.0'
                        if cmd[:2]==['/usr/bin/dpkg-query','-L']:return '/opt/localsend_app/localsend_app\n/usr/share/applications/localsend.desktop\n'
                        if cmd[0]=='/usr/bin/ldd':return 'libc.so.6 => /lib/libc.so.6\n'
                        if cmd[0]=='/usr/bin/test' or cmd==['/usr/bin/apt-get','check']:return None
                        self.fail('unexpected command '+repr(cmd))
                    def download(a,p):
                        self.assertEqual(a,arch);p.write_bytes(b'fixture')
                    with patch.object(L.os,'geteuid',return_value=0),patch.object(L,'run',side_effect=run),patch.object(L,'download',side_effect=download):
                        if blocked:
                            with self.assertRaises(ValueError):L.install(root,arch)
                        else:L.install(root,arch)
                    self.assertEqual(sum(c[2:4]==['/usr/bin/apt-get','-y'] for c in calls),0 if blocked else 1)
                    self.assertEqual(list((root/'var/tmp').iterdir()),[])

    def test_common_rootfs_integration(self):
        s=(HERE/'build-rootfs.sh').read_text()
        call='python3 "$repo/common/system/install-localsend.py" "$root" "$arch"'
        self.assertEqual(s.count(call),1)
        self.assertLess(s.index('run apt-get install -y --no-install-recommends "${packages[@]}"'),s.index(call))
        manifest='> "$root/usr/share/tabletos-packages.tsv"'
        self.assertEqual(s.count(manifest),1)
        self.assertLess(s.index(call),s.index(manifest))
        self.assertLess(s.index(call),s.index('run apt-get clean'))

if __name__=='__main__':unittest.main(verbosity=2)
