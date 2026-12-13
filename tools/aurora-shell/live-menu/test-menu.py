#!/usr/bin/python3
import hashlib,io,os,runpy,stat,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import download as D
import deploy as I
import menu as M
import worker as W
HERE=Path(__file__).resolve().parent
COMMIT='a'*40
RAW=b'original GitHub ZIP bytes'
DIGEST=hashlib.sha256(RAW).hexdigest()
RID=42
TAG='aurora-native-dev2-42-1'
NAME='aurora-native-packages-42.zip'
URL='https://github.com/'+D.REPO+'/releases/download/'+TAG+'/'+NAME
RUN={'id':42,'name':D.WORKFLOW_NAME,'status':'completed','conclusion':'success','path':D.WORKFLOW,'head_branch':'main','event':'push','head_repository':{'full_name':D.REPO},'repository':{'full_name':D.REPO},'head_sha':COMMIT,'run_attempt':1}
ASSET={'name':NAME,'browser_download_url':URL,'state':'uploaded','digest':'sha256:'+DIGEST,'size':len(RAW)}
REL={'tag_name':TAG,'draft':False,'prerelease':True,'target_commitish':COMMIT,'assets':[ASSET]}
ART={'artifacts':[{'name':NAME[:-4],'expired':False,'digest':'sha256:'+DIGEST,'id':12}]}


def api_fixture(run=RUN,rel=REL,art=ART,ref=COMMIT):
    def api(path):
        if path.startswith('/releases?'):return [dict(rel),{'tag_name':'miix-forky-v0.7.1-100-1','draft':False,'prerelease':True}]
        if '/artifacts?' in path:return art
        if path=='/actions/runs/42':return run
        if path=='/git/ref/tags/'+TAG:return {'object':{'type':'commit','sha':ref}}
        raise AssertionError(path)
    return api


class Response(io.BytesIO):
    def geturl(self):return 'https://release-assets.githubusercontent.com/download'


class Opener:
    def __init__(self,data):self.data=data
    def open(self,request,timeout):return Response(self.data)


class Tests(unittest.TestCase):
    def test_select_latest_official(self):
        a=D.select(api_fixture());self.assertEqual(a['url'],URL);self.assertEqual(a['run_id'],42);self.assertEqual(a['digest'],DIGEST)
        rows=D.releases([REL,{**REL,'tag_name':'aurora-native-dev2-40-3'},{**REL,'tag_name':'aurora-native-dev2-45-1','draft':True},{**REL,'tag_name':'ota-forky-v0.7.99'}]);self.assertEqual([x[0] for x in rows],[42,40])
    def test_reject_untrusted_or_failed_run(self):
        for change in ({'name':'Build TabletOS Aurora Native 0.8.0-dev1 (lab only)'},{'conclusion':'failure'},{'status':'in_progress'},{'head_branch':'other'},{'event':'pull_request'},{'head_repository':{'full_name':'other/repo'}},{'run_attempt':2}):
            with self.assertRaises(RuntimeError):D.select(api_fixture(run={**RUN,**change}))
        with self.assertRaises(RuntimeError):D.select(api_fixture(ref='b'*40))
    def test_reject_expired_or_mismatched_artifact(self):
        for change in ({'expired':True},{'digest':'sha256:'+'b'*64},{'digest':None}):
            with self.assertRaises(RuntimeError):D.select(api_fixture(art={'artifacts':[{**ART['artifacts'][0],**change}]}))
    def test_reject_bad_release_asset(self):
        for change in ({'browser_download_url':'https://example.com/a.zip'},{'size':0},{'size':D.MAX_ARCHIVE+1},{'digest':None},{'state':'new'}):
            with self.assertRaises(RuntimeError):D.select(api_fixture(rel={**REL,'assets':[{**ASSET,**change}]}))
    def test_https_redirect(self):
        self.assertTrue(D.safe_url(URL));self.assertTrue(D.safe_url('https://release-assets.githubusercontent.com/x'))
        for u in ('http://github.com/x','https://github.com.evil.test/x','https://github.com@evil.test/x','https://evil@github.com/x','https://github.com:8080/x'):
            self.assertFalse(D.safe_url(u))
    def test_actual_download_bytes_and_progress(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);calls=[];out=D.download(D.select(api_fixture()),p,lambda n,t:calls.append((n,t)),Opener(RAW))
            self.assertEqual(out.read_bytes(),RAW);self.assertEqual(calls[-1],(len(RAW),len(RAW)));self.assertEqual(list(p.iterdir()),[out])
    def test_corrupt_or_partial_download_never_accepted(self):
        for raw in (b'x'*len(RAW),RAW[:-1],RAW+b'x'):
            with tempfile.TemporaryDirectory() as td:
                with self.assertRaises(RuntimeError):D.download(D.select(api_fixture()),Path(td),opener=Opener(raw))
                self.assertEqual(list(Path(td).iterdir()),[])
    def test_menu_no_manual_zip_no_arbitrary_command(self):
        args,term=M.auth_command('install',which=lambda x:'/usr/bin/'+x)
        self.assertEqual(args[-2:],['--queue','install']);self.assertFalse(term)
        args,term=M.auth_command('rollback',terminal=True,which=lambda x:'/usr/bin/'+x);self.assertTrue(term);self.assertIn('--queue rollback',args[-1])
        self.assertEqual(W.command('install')[-2:],['--worker','install'])
        with self.assertRaises(ValueError):M.auth_command('sh')
        with self.assertRaises(RuntimeError):W.command('sh')
    def test_deploy_idempotent_and_native_entry(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);self.fixture(root)
            old=os.umask(0o002)
            try:
                I.deploy(root)
                before={rel:(root/rel).stat().st_ino for rel in I.files()}
                I.deploy(root)
                self.assertEqual(before,{rel:(root/rel).stat().st_ino for rel in I.files()})
                current=os.umask(0o002);self.assertEqual(current,0o002)
            finally:os.umask(old)
            self.assertIn(b'X-Purism-FormFactor=Workstation;Mobile;', (root/I.ENTRY).read_bytes());self.assertTrue(os.access(root/I.PREFIX/'menu.py',os.X_OK));self.assertIn(b'Pobierz i zainstaluj', (root/I.ENTRY).read_bytes())
            for path in (root/'usr/local',root/I.PREFIX,root/'usr/local/share/applications'):
                self.assertFalse(stat.S_IMODE(path.stat().st_mode)&0o022)
    def test_deploy_reject_group_writable_ancestor(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);self.fixture(root)
            (root/'usr').chmod(0o775)
            with self.assertRaisesRegex(RuntimeError,'Unsafe ownership or permissions'):I.deploy(root)
            self.assertFalse((root/I.ENTRY).exists())
            self.assertEqual(stat.S_IMODE((root/'usr').stat().st_mode),0o775)
    def test_deploy_conflict_and_wrong_image(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);self.fixture(root);p=root/I.ENTRY
            old=os.umask(0o022)
            try:p.parent.mkdir(parents=True);p.write_text('custom')
            finally:os.umask(old)
            with self.assertRaisesRegex(RuntimeError,'Conflicting file'):I.deploy(root)
            self.assertEqual(p.read_text(),'custom');self.assertFalse((root/I.PREFIX).exists())
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);self.fixture(root);(root/'usr/share/tabletos/shell-version').write_text('0.6.27')
            with self.assertRaises(RuntimeError):I.deploy(root)
    @staticmethod
    def fixture(root):
        # Emulate an actual securely owned system rootfs regardless of CI umask.
        old=os.umask(0o022)
        try:
            base=root/'usr/share/tabletos';base.mkdir(parents=True)
            for n,v in [('image-version','0.7.1'),('shell-version','0.7.21'),('distribution-suite','forky')]: (base/n).write_text(v+'\n')
            f=root/I.AUTOSTART;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(I.STOCK_AUTOSTART)
        finally:os.umask(old)
    def test_legacy_autostart_version_guard(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);self.fixture(root);I.deploy(root)
            entry=(root/I.AUTOSTART).read_text();self.assertIn('Exec=/usr/local/lib/tabletos/aurora-native-menu/legacy-home.sh',entry)
            helper=(root/I.PREFIX/'legacy-home.sh').read_text()
            self.assertIn('installed 0.59.0-1+tabletosaurora080.2',helper)
            self.assertIn('exec /usr/bin/tabletos-launcher --home',helper)
            subprocess.run(['sh','-n'],input=helper,text=True,check=True)
    def test_dev1_release_rejected(self):
        older={**REL,'tag_name':'aurora-native-dev1-99-1'}
        self.assertEqual(D.releases([older]),[])
    def test_worker_pipeline_uses_original_validation(self):
        text=(HERE/'worker.py').read_text();self.assertIn("api['install'](archive,check=mode=='check')",text);self.assertLess(text.index('archive=download'),text.index("api['install'](archive"));self.assertIn("api['rollback']()",text);self.assertIn('systemd-run',text)
        src=(HERE/'publish.py').read_text();self.assertIn('aurora-native-corresponding-source-',src);self.assertIn('run_identity(gh_api',src);self.assertIn("'--draft','--prerelease','--latest=false'",src)

if __name__=='__main__':unittest.main(verbosity=2)
