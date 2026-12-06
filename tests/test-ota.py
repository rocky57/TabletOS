#!/usr/bin/env python3
import sys, hashlib, importlib.machinery, importlib.util, json, pathlib, subprocess, tempfile, unittest, os, shutil
from unittest.mock import patch
R=pathlib.Path(__file__).resolve().parents[1]
S=R/'common/tablet-shell'
loader=importlib.machinery.SourceFileLoader('ota',str(S/'tabletos-update'))
spec=importlib.util.spec_from_loader('ota',loader); ota=importlib.util.module_from_spec(spec);loader.exec_module(ota)
# Linux integration tests use host tools; portable tests never invoke dpkg-deb.
# Production keeps fixed Debian paths.
ota.DPKG_DEB=shutil.which('dpkg-deb') or '/usr/bin/dpkg-deb'
ota.STAGING_DIR=tempfile.gettempdir()
ota.SAFE_ENV=dict(os.environ, LC_ALL='C')


def release(v, draft=False):
    tag='ota-v'+v
    return {'tag_name':tag,'draft':draft,'prerelease':True,'assets':[{'name':n,'state':'uploaded','size':50,'browser_download_url':ota.asset_url(tag,n)} for n in ('TabletOS-Shell_'+v+'_all.deb','SHA256SUMS')]}

class PortableOta(unittest.TestCase):
    def test_select_semver_not_date(self):
        a=ota.choose_release([release('0.5.2'),release('0.5.10'),release('0.5.9'),release('0.6.0',True),{'tag_name':'miix-v0.9.9','draft':False}], '0.5.1')
        self.assertEqual(a['version'],'0.5.10')
        self.assertIsNone(ota.choose_release([release('0.5.1'),release('0.5.0')],'0.5.1'))

    def test_wrong_url_incomplete_and_duplicate_assets(self):
        a=release('0.5.2');a['assets'][0]['browser_download_url']='https://example.com/a.deb';b=release('0.5.3');b['assets'].pop();c=release('0.5.4');c['assets'].append(c['assets'][0]);self.assertIsNone(ota.choose_release([a,b,c],'0.5.1'))

    def test_version_validation(self):
        for v in ('0.05.2','0.5.2+foo','../0.5.2','0.5','-1.0.0'):
            with self.assertRaises(ValueError):ota.version(v)

    def test_public_api_pagination(self):
        with patch.object(ota,'fetch',side_effect=[json.dumps([{'draft':True}]*100).encode(),json.dumps([release('0.5.3')]).encode()]) as f:
            self.assertEqual(ota.latest('0.5.1')['version'],'0.5.3');self.assertEqual(f.call_count,2)

    def test_sha_and_digest(self):
        # Pure integrity tests: no DEB tool is needed on Android.
        data=b'example package bytes'; name='TabletOS-Shell_0.5.2_all.deb'
        sha=hashlib.sha256(data).hexdigest();raw=(sha+'  '+name+'\n').encode('ascii')
        self.assertEqual(ota.checksum(raw,name),sha)
        ota.verify_digest({'digest':'sha256:'+sha},sha)
        with self.assertRaises(ValueError):ota.checksum(raw+raw,name)
        with self.assertRaises(ValueError):ota.verify_digest({'digest':'sha256:'+'0'*64},sha)
    def test_apt_plan_safety(self):
        s='Inst firefox-esr [1] (2 Debian:13 [amd64])\nInst linux-image-amd64 [6.12] (6.13 Debian:13 [amd64])\nInst firmware-realtek [1] (2 Debian:13 [all])'
        self.assertEqual(len(ota.operations(s)),3)
        for name in ('linux-image-amd64','firmware-realtek','grub-efi-ia32-bin','initramfs-tools','systemd-boot','tabletos-shell','systemd','udev'):
            self.assertTrue(ota.protected(name))
        self.assertFalse(ota.protected('firefox-esr'))
        with self.assertRaises(RuntimeError):ota.verify_plan(s,{'firefox-esr':'2'})
        with self.assertRaises(RuntimeError):ota.verify_plan('Remv old [1]',{})
        with self.assertRaises(RuntimeError):ota.verify_plan('Inst firefox-esr (2 Debian:13 [amd64])',{'firefox-esr':'2'})
        self.assertEqual(len(ota.verify_plan(s.splitlines()[0],{'firefox-esr':'2'})),1)

    def test_corrupt_download_refused_before_install(self):
        # The checksum gate must reject bytes before invoking dpkg or APT.
        v=(S/'VERSION').read_text().strip();item=ota.choose_release([release(v)],'0.5.1')
        raw=(hashlib.sha256(b'expected contents').hexdigest()+'  '+item['deb']['name']+'\n').encode('ascii');item['sums']['size']=len(raw)
        with patch.object(ota,'local_version',return_value='0.5.1'),patch.object(ota,'latest',return_value=item),patch.object(ota,'fetch',side_effect=[raw,(50,'0'*64)]),patch.object(ota,'dpkg_ready'),patch.object(ota,'command') as c:
            with self.assertRaises(ValueError):ota.apply_update()
            c.assert_not_called()
    def test_workflow_and_image_integration(self):
        w=(R/'.github/workflows/build-ota.yml').read_text();self.assertIn('needs: package',w);self.assertLess(w.index('test-ota.py\n'),w.index('gh release create'));self.assertIn('--draft --prerelease',w);self.assertNotIn('--clobber',w)
        root=(R/'common/system/build-rootfs.sh').read_text();self.assertIn('run dpkg -i',root);self.assertIn('tabletos-home.desktop',root)
        self.assertIn('tabletos-update-ui',(S/'tabletos-launcher').read_text());self.assertNotIn('grub-install ',(S/'tabletos-update').read_text())

        self.assertIn('python3 tests/test-ota.py --portable',w)
        self.assertIn('python3 tests/test-ota.py\n',w)
        self.assertIn('python3 tests/test-ota.py\n',(R/'.github/workflows/build-system.yml').read_text())
    def test_package_source_inputs(self):
        # Check the real source files and intended payload paths without packaging on Android.
        subprocess.run(['bash','-n',str(S/'build.sh')],check=True)
        for name in ('tabletos-launcher','tabletos-update','tabletos-update-ui'):
            p=S/name; compile(p.read_text(),str(p),'exec')
        for p in (S/'tabletos-update-terminal',R/'common/system/tabletos-web',R/'common/system/hardware-report.sh'):
            subprocess.run(['bash','-n',str(p)],check=True)
        scripts={'usr/bin/'+p for p in ('tabletos-launcher','tabletos-update','tabletos-update-ui','tabletos-update-terminal','tabletos-web','tabletos-hardware-report')}
        desktop={ 'usr/share/applications/'+p.name for p in (S/'tabletos.desktop',S/'tabletos-update.desktop',*(R/'common/system/apps').glob('*.desktop')) }
        for path in (S/'tabletos.desktop',S/'tabletos-update.desktop',*(R/'common/system/apps').glob('*.desktop')):
            self.assertIn('[Desktop Entry]',path.read_text())
        self.assertEqual(ota.ALLOWED,scripts|desktop|{'usr/share/tabletos/shell-version'})
        ota.version((S/'VERSION').read_text().strip())


class DebianPackageOta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(); cls.addClassCleanup(cls.tmp.cleanup)
        cls.out=pathlib.Path(cls.tmp.name); cls.v=(S/'VERSION').read_text().strip()
        if not shutil.which('dpkg-deb'):
            raise RuntimeError('Full DEB integration tests require Debian-compatible dpkg-deb. On Termux run --portable; CI must run the full suite.')
        q=subprocess.run(['bash',str(S/'build.sh'),str(cls.out)],capture_output=True,text=True)
        if q.returncode:
            raise RuntimeError(f'DEB builder exit {q.returncode}:\n{q.stdout}\n{q.stderr}')
        cls.deb=cls.out/f'TabletOS-Shell_{cls.v}_all.deb'
    def test_real_deb_metadata_and_contents(self):
        self.assertEqual(ota.checksum((self.out/'SHA256SUMS').read_bytes(),self.deb.name),hashlib.sha256(self.deb.read_bytes()).hexdigest())
        ota.validate_deb(self.deb,self.v)
        with self.assertRaises(ValueError):ota.validate_deb(self.deb,'0.5.1')

    def test_refuse_maintainer_scripts_and_efi_payload(self):
        for extra in ('DEBIAN/postinst','boot/efi/test'):
            with tempfile.TemporaryDirectory() as d:
                base=pathlib.Path(d);stage=base/'stage';stage.mkdir();subprocess.run(['dpkg-deb','-R',str(self.deb),str(stage)],check=True)
                p=stage/extra;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('#!/bin/sh\nexit 0\n');p.chmod(0o755)
                out=base/'bad.deb';subprocess.run(['dpkg-deb','--root-owner-group','-b',str(stage),str(out)],check=True,stdout=subprocess.DEVNULL)
                with self.assertRaises(ValueError):ota.validate_deb(out,self.v)

    def test_apply_real_package_no_hardware(self):
        item=ota.choose_release([release(self.v)],'0.5.1');raw=(self.out/'SHA256SUMS').read_bytes();data=self.deb.read_bytes()
        item['sums']['size']=len(raw);item['deb']['size']=len(data)
        def fake_fetch(url,limit,dest=None):
            if dest:dest.write_bytes(data);return len(data),hashlib.sha256(data).hexdigest()
            return raw
        real_command=ota.command;commands=[]
        def fake_command(args,capture=False):
            if args[0]==ota.DPKG_DEB:return real_command(args,capture)
            commands.append(args)
            if '-s' in args:return f'Inst tabletos-shell [0.5.1] ({self.v} local [all])'
            return None
        with patch.object(ota,'local_version',side_effect=['0.5.1',self.v]),patch.object(ota,'latest',return_value=item),patch.object(ota,'fetch',side_effect=fake_fetch),patch.object(ota,'dpkg_ready'),patch.object(ota,'confirm'),patch.object(ota,'command',side_effect=fake_command):ota.apply_update()
        # AURORA_0615_APT_CLEAN_TEST: actual install before cache clean.
        self.assertEqual(len(commands),4);self.assertEqual(commands[-2][:3],['/usr/bin/apt-get','--no-remove','-y']);self.assertEqual(commands[-1],['/usr/bin/apt-get','clean'])


if __name__=='__main__':
    if '--portable' in sys.argv:
        sys.argv.remove('--portable')
        print('OTA portable: no dpkg-deb required; 3 real-DEB integration tests remain mandatory in Linux CI.',flush=True)
        unittest.main(defaultTest='PortableOta',verbosity=2)
    else:
        unittest.main(verbosity=2)
