#!/usr/bin/env python3
import hashlib, importlib.util, io, json, pathlib, tempfile, unittest, zipfile, ast
R=pathlib.Path(__file__).resolve().parents[1]
S=importlib.util.spec_from_file_location('release',R/'installers/windows/package_release.py'); P=importlib.util.module_from_spec(S);S.loader.exec_module(P)
class ReleaseTests(unittest.TestCase):
    def fixture(self, path):
        slot='552de311-18a7-45f8-a4c8-340898ac8995-kernel-123456789abc'
        base='internal-efi-kit/EFI/TabletOS/'+slot+'/'
        names=['TabletOS-Miix300-v0.4-SD.img.zst','root-uuid.txt','internal-efi-kit/slot.txt']+[base+n for n in ('vmlinuz','initrd.img','grubia32.efi','loader.sha256')]
        files={}
        for n in names:
            p=path/n;p.parent.mkdir(parents=True,exist_ok=True);data=(n+'\n').encode()*3;p.write_bytes(data);files[n]={'size':len(data),'sha256':hashlib.sha256(data).hexdigest()}
        (path/'WINDOWS-INSTALLER.json').write_text(json.dumps({'schema':1,'device':'MIIX-300-10IBY','systemVersion':'0.4.0','slot':slot,'files':files}))
        return names
    def test_split_reassemble_verify(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);src=root/'src';src.mkdir();names=self.fixture(src);out=root/'release';i=P.package(src,out,chunk_size=512)
            self.assertGreater(len(i['parts']),1);self.assertEqual(i,json.loads((out/P.INDEX).read_text()));chunks=[]
            for k,part in enumerate(i['parts'],1):
                self.assertEqual(part['name'],f'TabletOS-Miix.zip.part{k:03}');b=(out/part['name']).read_bytes();self.assertEqual(len(b),part['size']);self.assertEqual(hashlib.sha256(b).hexdigest(),part['sha256']);chunks.append(b)
            data=b''.join(chunks);self.assertEqual(len(data),i['size']);self.assertEqual(hashlib.sha256(data).hexdigest(),i['sha256'])
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                self.assertEqual(set(z.namelist()),set(names+['WINDOWS-INSTALLER.json']));self.assertIsNone(z.testzip())
                for n in names:self.assertEqual(z.read(n),(src/n).read_bytes())
    def test_changed_input_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);src=root/'src';src.mkdir();names=self.fixture(src);(src/names[0]).write_bytes(b'changed');out=root/'release'
            with self.assertRaisesRegex(ValueError,'checksum'): P.package(src,out)
            self.assertFalse(out.exists())
    def test_release_gates(self):
        system=(R/'.github/workflows/build-system.yml').read_text();win=(R/'.github/workflows/build-windows-installer.yml').read_text()
        self.assertIn('publish-miix-release:\n    needs: miix-sd',system);self.assertIn('publish-release:\n    needs: windows',win)
        for s in (system,win):
            self.assertIn('contents: write',s);self.assertIn('GH_TOKEN: ${{ github.token }}',s);self.assertLess(s.index('gh release upload'),s.index('gh release edit'));self.assertIn('--draft --prerelease',s)
        self.assertLess(system.index('test-split-boot.sh'),system.index('publish-miix-release:'));self.assertLess(win.index('--self-test'),win.index('publish-release:'))
    def test_no_download_token(self):
        source=(R/'installers/windows/TabletOSInstaller/Package.cs').read_text();program=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text()
        for x in ('AuthenticationHeaderValue','Authorization','actions/artifacts/','string token'):self.assertNotIn(x,source)
        self.assertNotIn('TextBox token',program);self.assertIn('GitHub.Download(path,Append)',program);self.assertIn('Export IMG for Rufus',program);self.assertIn('Export checksum mismatch',program);self.assertIn('package.Validate(log)',source);self.assertIn('Release ZIP checksum mismatch',source)
    def test_lock_fail_closed(self):
        s=(R/'installers/windows/TabletOSInstaller/Storage.cs').read_text();self.assertIn('const int attempts=12',s);self.assertIn('RetryableLockError(error)',s);self.assertIn('Thread.Sleep(1000)',s);self.assertLess(s.index('if(!write){'),s.index('LockVolume(h,path,log)'));self.assertLess(s.index('LockVolume(h,path,log)'),s.index('Io(h,0x90020'));self.assertIn('Checks.Require(writable,',s);self.assertNotIn('FSCTL_ALLOW_EXTENDED_DASD_IO',s)
        r=(R/'installers/windows/TabletOSInstaller/Refind.cs').read_text();self.assertIn('card.VerifyRoot(p,log);Shell.Recheck(selected)',r)
    def test_launcher(self):
        src=(R/'common/tablet-shell/tabletos-launcher').read_text();tree=ast.parse(src);self.assertIn('def system_status()',src);self.assertIn('def diagnostics(window)',src);self.assertIn('PREF.exists()',src);self.assertIn('Gtk.main()',src)
        self.assertIn('Exec=tabletos-launcher --home',(R/'common/tablet-shell/tabletos-home.desktop').read_text());self.assertIn('/etc/xdg/autostart/tabletos-home.desktop',(R/'common/system/build-rootfs.sh').read_text())
if __name__=='__main__':unittest.main(verbosity=2)
