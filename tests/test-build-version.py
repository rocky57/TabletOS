#!/usr/bin/env python3
import hashlib, importlib.util, io, json, pathlib, subprocess, sys, tempfile, unittest, zipfile
R=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R/'common/system'))
import build_info as B
S=importlib.util.spec_from_file_location('release_version',R/'installers/windows/package_release.py'); P=importlib.util.module_from_spec(S);S.loader.exec_module(P)
Mspec=importlib.util.spec_from_file_location('manifest_version',R/'installers/windows/make_manifest.py'); M=importlib.util.module_from_spec(Mspec);Mspec.loader.exec_module(M)
ENV={'GITHUB_RUN_NUMBER':'42','GITHUB_RUN_ATTEMPT':'1','GITHUB_RUN_ID':'47123456789','GITHUB_SHA':'a'*40}
class BuildVersion(unittest.TestCase):
    def test_single_source_and_new_run(self):
        a=B.metadata(R,ENV); b=B.metadata(R,dict(ENV,GITHUB_RUN_NUMBER='43',GITHUB_RUN_ID='47123456790'))
        v=(R/'TABLETOS_VERSION').read_text().strip()
        self.assertEqual(a['imageVersion'],v); self.assertEqual(a['baseVersion'],'0.4.0');self.assertEqual(a['shellVersion'],v)
        self.assertIn(f'-v{v}-build42-a1-',B.names(a)['miix_artifact']);self.assertIn('-build43-a1-',B.names(b)['miix_artifact'])
        self.assertNotEqual(B.names(a)['arm_file'],B.names(b)['arm_file'])
        self.assertEqual(B.release_identity(a)['tag'],f'miix-v{v}-47123456789-1')
        self.assertIn('build #42.1',B.release_identity(a)['title'])
    def test_rerun_identity(self):
        a=B.metadata(R,ENV);b=B.metadata(R,dict(ENV,GITHUB_RUN_ATTEMPT='2'))
        self.assertEqual(a['buildNumber'],b['buildNumber']);self.assertNotEqual(B.names(a)['miix_artifact'],B.names(b)['miix_artifact']);self.assertIn('-build42-a2-',B.names(b)['arm_artifact']);self.assertNotEqual(B.release_identity(a)['tag'],B.release_identity(b)['tag'])
    def test_incomplete_or_invalid_ci(self):
        for e in ({'GITHUB_RUN_NUMBER':'42'},dict(ENV,GITHUB_RUN_ATTEMPT='0'),dict(ENV,GITHUB_RUN_ID='-1'),dict(ENV,GITHUB_SHA='not-a-commit')):
            with self.assertRaises(ValueError):B.metadata(R,e)
        a=B.metadata(R,{});self.assertEqual(a['commit'],'local');self.assertEqual(a['buildNumber'],0)
        with self.assertRaises(ValueError):B.release_identity(a)
    def test_manifest_build_metadata(self):
        # Real manifest creation with a mocked raw-image digest (the existing suite checks the real GPT/EXT4 parser).
        import uuid
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d);u=str(uuid.uuid4());h=lambda b:hashlib.sha256(b).hexdigest(); k=b'kernel';i=b'initrd';l=b'loader';slot=u+'-test-'+h((h(k)+'\n'+h(i)+'\n').encode())[:12];kit=p/'internal-efi-kit/EFI/TabletOS'/slot;kit.mkdir(parents=True)
            (p/'root-uuid.txt').write_text(u+'\n');(p/'internal-efi-kit/slot.txt').write_text(slot+'\n')
            for name,data in [('vmlinuz',k),('initrd.img',i),('grubia32.efi',l),('loader.sha256',(h(l)+'\n').encode())]:(kit/name).write_bytes(data)
            info=B.metadata(R,ENV);(p/'build-info.json').write_text(json.dumps(info));(p/(M.IMAGE+'.zst')).write_bytes(b'compressed fixture')
            with patch.object(M,'raw_info',return_value={'size':123}):M.build(p,'raw')
            (p/'build-info.json').write_text(json.dumps(B.metadata(R,dict(ENV,GITHUB_RUN_ATTEMPT='2'))))
            with self.assertRaisesRegex(ValueError,'Build identity changed'):M.build(p,'final')
            (p/'build-info.json').write_text(json.dumps(info));M.build(p,'final');manifest=json.loads((p/'WINDOWS-INSTALLER.json').read_text());self.assertEqual(manifest['build'],info);self.assertEqual(manifest['systemVersion'],'0.4.0')
            out=p/'release';idx=P.package(p,out,chunk_size=512);self.assertEqual(idx['build'],info);self.assertEqual(idx['systemVersion'],'0.4.0')
            full=b''.join((out/x['name']).read_bytes() for x in idx['parts']);self.assertEqual(hashlib.sha256(full).hexdigest(),idx['sha256'])
            with zipfile.ZipFile(io.BytesIO(full)) as z:self.assertEqual(json.loads(z.read('WINDOWS-INSTALLER.json'))['build'],info)
    def test_release_uses_producer_metadata_not_publisher_attempt(self):
        import os
        a=B.metadata(R,ENV)
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d);(p/'idx').write_text(json.dumps({'build':a}))
            env=dict(os.environ,**dict(ENV,GITHUB_RUN_ATTEMPT='3'))
            # Publish-only rerun must identify original build attempt.
            args=[sys.executable,str(R/'common/system/build_info.py'),'--release-index',str(p/'idx'),'--github-output',str(p/'out')]
            subprocess.run(args,env=env,check=True,capture_output=True,text=True);self.assertIn('tag='+B.release_identity(a)['tag'],(p/'out').read_text())
            q=subprocess.run(args,env=dict(env,GITHUB_SHA='b'*40),capture_output=True,text=True);self.assertNotEqual(q.returncode,0)
    def test_wiring_and_compatibility(self):
        w=(R/'.github/workflows/build-system.yml').read_text();root=(R/'common/system/build-rootfs.sh').read_text();docker=(R/'common/system/build-rootfs-ci.sh').read_text();shell=(R/'common/tablet-shell/tabletos-launcher').read_text();p=(R/'installers/windows/TabletOSInstaller/Package.cs').read_text()
        self.assertIn('TABLETOS_BASE_VERSION" "$root/usr/share/tabletos/version"',root);self.assertIn('TABLETOS_VERSION" "$root/usr/share/tabletos/image-version"',root)
        for name in ENV:self.assertIn('--env '+name,docker)
        self.assertIn('build-info.json',shell);self.assertIn('image-version',shell);self.assertIn('imageVersion', (R/'common/system/build_info.py').read_text())
        self.assertIn('needs.miix-sd.outputs.artifact',w);self.assertIn('steps.identity.outputs.miix_artifact',w);self.assertLess(w.index('test-split-boot.sh'),w.index('name: ${{ steps.identity.outputs.miix_artifact }}'))
        self.assertIn('test-build-version.py',w)
        # The catalogue supports Classic, Performance and explicit experimental Forky.
        import re
        match=re.search(r'Regex\.Match\(tag,@"([^"]+)"\)',p)
        self.assertIsNotNone(match)
        pattern=match.group(1)
        for tag in ('miix-v0.5.3-123-1','miix-performance-v0.6.6-123-1','miix-forky-v0.7.0-123-1'):
            self.assertIsNotNone(re.fullmatch(pattern,tag),tag)
        for tag in ('ota-v0.6.18','miix-unknown-v0.7.0-123-1','miix-v0.5.3-123'):
            self.assertIsNone(re.fullmatch(pattern,tag),tag)
        self.assertIn('OrderByDescending(r=>r.Key)',p)
        self.assertIn('ThenByDescending(r=>r.Published)',p)
        self.assertIn('M.SystemVersion=="0.4.0"',p)
        self.assertIn('Equals(package.M.Build,index.Build)',p)
        self.assertIn('new image versions and retry builds sort after old ones',(R/'installers/windows/TabletOSInstaller/Program.cs').read_text())
    def test_release_metadata_only_does_not_build_reference_kernels(self):
        import runpy
        choose=runpy.run_path(str(R/'tests/select-targets.py'))['choose']
        metadata='tests/test-build-version.py'; routing='tests/select-targets.py'
        self.assertEqual(choose('push','',[metadata,routing,'']),set())
        self.assertEqual(choose('push','',[metadata]),set())
        self.assertEqual(choose('push','',[routing]),set())
        self.assertEqual(choose('push','',[metadata,routing,'tests/test-windows-installer.py','.github/workflows/build-windows-installer.yml','installers/windows/TabletOSInstaller/Package.cs']),set())
        self.assertEqual(choose('push','',['tests/test-ota.py']),{'miix','x505f','shell'})
        self.assertIn('miix',choose('push','',[metadata,'devices/lenovo-miix-300-10iby/scripts/build-kernel.sh']))
        self.assertIn('x505f',choose('push','',[metadata,'devices/lenovo-x505f/scripts/build-kernel.sh']))
        self.assertEqual(choose('push','',None),{'miix','x505f','shell'})
        self.assertEqual(choose('workflow_dispatch','all'),{'miix','x505f','shell'})
        self.assertEqual(choose('workflow_dispatch','miix'),{'miix'})
if __name__=='__main__':unittest.main(verbosity=2)
