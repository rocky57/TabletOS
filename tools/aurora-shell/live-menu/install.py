#!/usr/bin/python3
"""TabletOS 0.7.21 -> Aurora Native dev2. Explicit local package transaction.
Requires a successful official lab artifact and an offline stock DEB backup.
No firmware, bootloader, kernel, user settings or disk partition writes.
"""
import argparse, contextlib, fcntl, hashlib, io, json, os, re, shutil, stat, subprocess, sys, tempfile, urllib.request, zipfile
from pathlib import Path
BASE='0.59.0-1'
VERSION=BASE+'+tabletosaurora080.2'
PREVIOUS_VERSION=BASE+'+tabletosaurora080.1'
NATIVE_VERSIONS=(PREVIOUS_VERSION,VERSION)
COMPANION='0.7.21'
MARK=b'Aurora Shell 0.8.0-dev2 native app grid ready'
REPO='rocky57/TabletOS'
WORKFLOW='.github/workflows/build-aurora-native-lab.yml'
WORKFLOW_NAME='Build TabletOS Aurora Native 0.8.0-dev2 (lab only)'
STATE=Path('/var/lib/tabletos/aurora-native-live')
# Only local DEBs and installed dependency versions are available to this transaction.
# Keep APT local acquisition enabled; --no-download breaks local path resolution.
LOCAL_APT_OPTIONS=['--no-remove','--no-install-recommends','-o','Dir::Etc::sourcelist=/dev/null','-o','Dir::Etc::sourceparts=-','-o','Dir::Cache::pkgcache=','-o','Dir::Cache::srcpkgcache=','-o','Dpkg::Use-Pty=0']
APT=['/usr/bin/apt-get',*LOCAL_APT_OPTIONS]
FMT='${Package}\t${db:Status-Status}\t${source:Package}\t${source:Version}\t${Architecture}\t${Version}\n'
DEB_NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+~-]*\.deb')
PKG_NAME=re.compile(r'[a-z0-9][a-z0-9+.-]*')
ENV={**os.environ,'LC_ALL':'C','PATH':'/usr/sbin:/usr/bin:/sbin:/bin'}
MAX_ARCHIVE=1024**3


def require(ok,message):
    if not ok: raise RuntimeError(message)


def run(args, cwd=None, timeout=600,stream=False):
    if stream:
        print('Executing:',repr([str(x) for x in args]),flush=True)
        subprocess.run([str(x) for x in args],cwd=cwd,env={**ENV,'DEBIAN_FRONTEND':'noninteractive'},timeout=timeout,check=True)
        return ''
    p=subprocess.run([str(x) for x in args],cwd=cwd,env=ENV,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',timeout=timeout)
    if p.returncode: raise RuntimeError('Command failed: '+str(args[0])+'\n'+p.stdout[-8000:])
    return p.stdout


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def api(path):
    request=urllib.request.Request('https://api.github.com/repos/'+REPO+path,headers={'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'TabletOS-Aurora-live/1'})
    with urllib.request.urlopen(request,timeout=25) as r:
        require(r.geturl().startswith('https://api.github.com/'),'Unexpected API redirect')
        data=r.read(8*1024*1024+1)
    require(len(data)<=8*1024*1024,'GitHub API response too large')
    return json.loads(data)


def verify_run(run_id,doc,artifacts,digest):
    require(doc.get('id')==run_id and doc.get('status')=='completed' and doc.get('conclusion')=='success','Wait for the WHOLE Aurora Native Lab workflow to finish successfully.')
    require(str(doc.get('path','')).split('@',1)[0]==WORKFLOW and doc.get('name')==WORKFLOW_NAME,'Unexpected workflow or release generation')
    require(doc.get('head_branch')=='main' and (doc.get('head_repository') or {}).get('full_name','').lower()==REPO.lower(),'Build must be from the official main branch')
    require((doc.get('repository') or {}).get('full_name','').lower()==REPO.lower(),'Unexpected repository')
    name='aurora-native-packages-'+str(run_id)
    matches=[a for a in artifacts.get('artifacts',[]) if a.get('name')==name and a.get('expired') is False]
    require(len(matches)==1,'Official package artifact missing or expired')
    a=matches[0]
    require(a.get('digest')=='sha256:'+digest,'ZIP digest does not match GitHub (keep the original downloaded ZIP).')
    return {'run_id':run_id,'head_sha':doc.get('head_sha'),'artifact_id':a.get('id'),'sha256':digest}


def read_manifest(raw):
    result={}
    for line in raw.splitlines():
        m=re.fullmatch(r'([a-f0-9]{64})  ([A-Za-z0-9][A-Za-z0-9_.+~-]*\.deb)',line)
        require(m and m[2] not in result,'Malformed SHA256SUMS')
        result[m[2]]=m[1]
    require(result,'Empty package manifest')
    return result


def unpack(archive,out):
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist();names=[i.filename for i in infos]
        require(len(names)<=100 and len(names)==len(set(names)),'Duplicate or too many ZIP entries')
        require('SHA256SUMS' in names and all(n=='SHA256SUMS' or DEB_NAME.fullmatch(n) for n in names),'Unexpected ZIP member (use original packages artifact)')
        require(sum(i.file_size for i in infos)<=MAX_ARCHIVE,'Artifact too large')
        for i in infos:
            require(not i.is_dir() and not stat.S_ISLNK(i.external_attr>>16),'Unsafe ZIP member')
        require(z.getinfo('SHA256SUMS').file_size<=65536,'Manifest too large')
        manifest=read_manifest(z.read('SHA256SUMS').decode('ascii'))
        require(set(manifest)==set(names)-{'SHA256SUMS'},'Artifact inventory mismatch')
        for n,d in manifest.items():
            with z.open(n) as src,(out/n).open('xb') as dst:shutil.copyfileobj(src,dst)
            require(sha(out/n)==d,'Invalid package checksum: '+n)
    return manifest


def installed(raw=None):
    if raw is None: raw=run(['/usr/bin/dpkg-query','-W','-f='+FMT])
    family={}
    for line in raw.splitlines():
        row=line.split('\t');require(len(row)==6,'Invalid dpkg inventory')
        name,status,source,sourcever,arch,ver=row
        if source!='phosh' or status not in ('installed','unpacked','half-configured','half-installed','triggers-awaited','triggers-pending'):continue
        require(PKG_NAME.fullmatch(name) and arch in ('amd64','all') and name not in family,'Unsupported Phosh package family')
        family[name]={'version':ver,'source_version':sourcever,'architecture':arch,'status':status}
    require({'phosh','phosh-common'}.issubset(family),'Base Phosh packages missing')
    return family


def metadata(path):
    n,a,v,s=[run(['/usr/bin/dpkg-deb','-f',path,k]).strip() for k in ('Package','Architecture','Version','Source')]
    require(PKG_NAME.fullmatch(n) and a in ('amd64','all') and (s.split()[0]=='phosh' if s else n=='phosh'),'Unexpected DEB metadata: '+path.name)
    return n,a,v


def package_set(folder,expected,exact=True):
    result={}
    for p in sorted(folder.glob('*.deb')):
        require(p.is_file() and not p.is_symlink(),'Unsafe package file')
        n,a,v=metadata(p)
        if n not in expected:
            require(not exact,'Unexpected package '+n);continue
        require(n not in result and a==expected[n]['architecture'] and v==expected[n]['version'],'Package version/architecture mismatch: '+n)
        result[n]=p
    require(set(result)==set(expected),'Missing required Phosh package(s): '+', '.join(sorted(set(expected)-set(result))))
    return result


def verify_plan(plan,targets,current):
    expected={n for n,v in targets.items() if current[n]['version']!=v['version'] or current[n]['status']!='installed'}
    changes=[]
    for line in plan.splitlines():
        require(not line.startswith(('Remv ','Purg ')),'APT wants to remove a package')
        if line.startswith('Inst '):
            m=re.match(r'Inst ([^ ]+)(?: \[[^]]+\])? \(([^ ]+)',line)
            require(m,'Unknown APT plan format: '+line)
            n=m[1].removesuffix(':amd64')
            require(n in targets and m[2]==targets[n]['version'],'Unexpected APT change: '+line)
            changes.append(n)
        elif line.startswith('Conf '):
            m=re.match(r'Conf ([^ ]+) \(([^ ]+)',line)
            require(m and m[1].removesuffix(':amd64') in targets and targets[m[1].removesuffix(':amd64')]['version']==m[2],'Unexpected package configuration: '+line)
    require(len(changes)==len(set(changes)) and expected.issubset(set(changes)) and set(changes).issubset(set(targets)),'APT did not plan the exact required Phosh family transaction')


def console():
    try:name=os.ttyname(0)
    except OSError:name=''
    # Debian sudo can allocate a PTY; SUDO_TTY identifies the original console.
    if name.startswith('/dev/pts/') and os.environ.get('SUDO_USER'):
        name=os.environ.get('SUDO_TTY','')
    require(re.fullmatch(r'/dev/tty[1-6]',name),'Use a real text console (Ctrl+Alt+F3), not a terminal inside Phosh. Verify login first.')


def target(companion_required=False):
    require(os.geteuid()==0,'Administrator required')
    root=Path('/usr/share/tabletos')
    require((root/'distribution-suite').read_text().strip()=='forky' and (root/'image-version').read_text().strip()=='0.7.1','Requires TabletOS Forky image 0.7.1')
    if companion_required:require((root/'shell-version').read_text().strip()==COMPANION,'Install requires companion shell 0.7.21')
    require(run(['/usr/bin/dpkg','--print-architecture']).strip()=='amd64','Miix amd64 only')
    require(Path('/usr/local/bin/tabletos-phosh-shell').is_file(),'Missing original TabletOS session wrapper')


def confirm(message):
    print(message,flush=True)
    require(input('Type TAK to proceed: ').strip()=='TAK','Cancelled; no package change')


def safe_state():
    for p in (STATE.parent,STATE):
        require(not p.is_symlink(),'Refuse symbolic backup directory')
        p.mkdir(mode=0o700 if p==STATE else 0o755,exist_ok=True)
        require(p.is_dir() and p.stat().st_uid==0 and not p.stat().st_mode & 0o022,'Unsafe backup directory')
    STATE.chmod(0o700)


def write_json(path,obj):
    temp=path.with_suffix('.tmp')
    with temp.open('x') as f:json.dump(obj,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(temp,path)


def stock_family(family):
    return {'phosh','phosh-common'}.issubset(family) and all(v['status']=='installed' and v['source_version']==BASE and (v['version']==BASE or re.fullmatch(re.escape(BASE)+r'\+b[0-9]+',v['version'])) for v in family.values())


def verified_transition(current,backup=None):
    # Install only from matching stock or a coherent known Aurora generation.
    if stock_family(current):
        require(backup is None or backup['stock']==current,'Existing stock backup differs from current stock')
        return 'stock'
    require(backup is not None,'Existing Aurora requires the original verified offline Phosh backup')
    require(set(current)==set(backup['stock']),'Installed family differs from backup')
    versions={v['version'] for v in current.values()}
    require(len(versions)==1 and versions.issubset(NATIVE_VERSIONS) and all(v['status']=='installed' and v['source_version']==v['version'] and v['architecture']==backup['stock'][n]['architecture'] for n,v in current.items()),'Unsupported or partially installed native family; use rollback')
    return 'native'


def can_rollback(current,backup):
    return set(current)==set(backup['stock']) and all(v['architecture']==backup['stock'][n]['architecture'] and ((v['version']==backup['stock'][n]['version'] and v['source_version']==BASE) or (v['version'] in NATIVE_VERSIONS and v['source_version']==v['version'])) for n,v in current.items())


def validate_backup():
    data=json.loads((STATE/'backup.json').read_text())
    require(data.get('schema')==1 and stock_family(data['stock']) and set(data['native'])==set(data['stock']),'Invalid offline backup metadata')
    require(all(v['version'] in NATIVE_VERSIONS and v['source_version']==v['version'] and v['architecture']==data['stock'][n]['architecture'] for n,v in data['native'].items()),'Invalid native backup identity')
    stock=package_set(STATE/'stock',data['stock'])
    require({p.name:sha(p) for p in stock.values()}==data['stock_sha256'],'Backup checksum mismatch')
    return data,stock


def simulation(packages,targets,current,rollback=False):
    args=APT+(['--allow-downgrades'] if rollback else [])
    files=[str(packages[n]) for n in sorted(packages)]
    plan=run(args+['-s','install',*files]); print(plan,flush=True);verify_plan(plan,targets,current)
    return args+['-y','install',*files]


def transaction(args,targets):
    # Explicitly stop only the existing graphical session; this is a text console.
    run(['/usr/bin/systemctl','stop','phosh.service'],timeout=90)
    try:
        run(args,timeout=1200,stream=True)
        current=installed();require(set(current)==set(targets) and all(current[n]['version']==v['version'] and current[n]['status']=='installed' for n,v in targets.items()),'Post-install package verification failed')
        require(not run(['/usr/bin/dpkg','--audit']).strip(),'dpkg reports unfinished operations')
        run(['/usr/bin/apt-get','check'])
    except Exception:
        print('Package operation failed. Stay in text console; backup is retained. Use --rollback; if dpkg reports interrupted configuration, inspect its exact error.',file=sys.stderr,flush=True)
        raise


def install(archive,check=False):
    target(companion_required=True)
    if not check:console()
    require(not run(['/usr/bin/dpkg','--audit']).strip(),'Finish existing dpkg transaction first')
    run(['/usr/bin/apt-get','check'])
    old=installed()
    existing=validate_backup() if (STATE/'backup.json').exists() else None
    verified_transition(old,existing[0] if existing else None)
    m=re.fullmatch(r'aurora-native-packages-([0-9]+)(?: \([0-9]+\))?\.zip',archive.name)
    require(m,'Keep the artifact name aurora-native-packages-RUNID.zip')
    run_id=int(m[1]);require(archive.is_file() and not archive.is_symlink() and 0<archive.stat().st_size<=MAX_ARCHIVE,'Invalid original ZIP')
    require(shutil.disk_usage(STATE).free>=max(1024**3,3*archive.stat().st_size),'Not enough free space for staged packages and rollback')
    with tempfile.TemporaryDirectory(prefix='prepare-',dir=STATE) as tmp:
        tmp=Path(tmp);source=tmp/'artifact.zip'
        # Read a regular source file, with a bounded copy into root-owned staging.
        fd=os.open(archive,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f,source.open('xb') as out:
            st=os.fstat(f.fileno());require(stat.S_ISREG(st.st_mode) and 0<st.st_size<=MAX_ARCHIVE,'Invalid original ZIP')
            remaining=MAX_ARCHIVE
            while remaining:
                chunk=f.read(min(1024*1024,remaining))
                if not chunk:break
                out.write(chunk);remaining-=len(chunk)
            require(not f.read(1),'ZIP grew during copy')
        proof=verify_run(run_id,api('/actions/runs/'+str(run_id)),api('/actions/runs/'+str(run_id)+'/artifacts?per_page=100&name=aurora-native-packages-'+str(run_id)),sha(source))
        print('PASS: successful official lab run and GitHub ZIP digest',proof,flush=True)
        pkgs=tmp/'packages';pkgs.mkdir();unpack(source,pkgs)
        new={n:{**v,'version':VERSION,'source_version':VERSION,'status':'installed'} for n,v in old.items()}
        selected=package_set(pkgs,new,exact=False)
        native=tmp/'native';native.mkdir();run(['/usr/bin/dpkg-deb','-x',selected['phosh'],native]);binary=native/'usr/libexec/phosh'
        require(binary.is_file() and not binary.is_symlink() and MARK in binary.read_bytes(),'Compiled Aurora marker missing')
        simulation(selected,new,old)
        if check:print('PASS: dry run. No system package changed.');return
        if old==new:
            require(MARK in Path('/usr/libexec/phosh').read_bytes(),'Installed Aurora marker missing')
            print('PASS: Aurora dev2 already installed; nothing changed.');return
        # Download the exact installed signed-archive packages, never a newer substitute.
        if existing:
            data,stock=existing
            verified_transition(old,data)
            confirm('Use the original verified stock backup; the current session will close. Do not overwrite original Phosh DEBs.')
            data={**data,'native':new,'build':proof}
            write_json(STATE/'backup.json',data)
        else:
            backup=tmp/'stock';backup.mkdir()
            for n,v in sorted(old.items()):
                print('Backup',n,v['version'],flush=True)
                print(run(['/usr/bin/apt-get','download',n+'='+v['version']],cwd=backup),flush=True)
            stock=package_set(backup,old)
            dest=STATE/'stock';require(not dest.exists(),'Existing backup directory: review --status')
            data={'schema':1,'stock':old,'native':new,'stock_sha256':{p.name:sha(p) for p in stock.values()},'build':proof}
            confirm('Only the installed Phosh package family will change. Current session will close. No disk wipe, kernel/EFI/user profile changes.')
            os.rename(backup,dest)
            write_json(STATE/'backup.json',data)
        validate_backup();os.sync()
        print('PASS: exact stock DEBs stored offline in '+str(STATE/'stock'),flush=True)
        args=simulation(selected,new,installed());transaction(args,new)
        require(MARK in Path('/usr/libexec/phosh').read_bytes(),'Installed Aurora marker missing')
        print('PASS: Aurora Native dev2 installed. Restart with sudo reboot. Backup retained. Rollback: same script --rollback.',flush=True)


def rollback():
    target();console();data,stock=validate_backup();current=installed()
    require(can_rollback(current,data),'Installed package family changed outside this upgrade. Manual review required.')
    if all(current[n]['version']==v['version'] and current[n]['status']=='installed' for n,v in data['stock'].items()):
        print('Stock Phosh already installed. Backup kept.');return
    args=simulation(stock,data['stock'],current,rollback=True)
    confirm('Restore exact original Phosh packages from local backup; internet not required.')
    args=simulation(stock,data['stock'],installed(),rollback=True);transaction(args,data['stock'])
    print('PASS: stock Phosh restored. sudo reboot. Backup retained.',flush=True)


def self_test():
    import unittest
    class Tests(unittest.TestCase):
        def test_family(self):
            r=installed('phosh\tinstalled\tphosh\t'+BASE+'\tamd64\t'+BASE+'\nphosh-common\tinstalled\tphosh\t'+BASE+'\tall\t'+BASE+'\nother\tinstalled\tother\t1\tall\t1\n');self.assertEqual(set(r),{'phosh','phosh-common'})
        def test_upgrade_generations_preserves_stock(self):
            original={'phosh':{'version':BASE,'source_version':BASE,'architecture':'amd64','status':'installed'},'phosh-common':{'version':BASE,'source_version':BASE,'architecture':'all','status':'installed'}}
            previous={n:{**v,'version':PREVIOUS_VERSION,'source_version':PREVIOUS_VERSION} for n,v in original.items()}
            current={n:{**v,'version':VERSION,'source_version':VERSION} for n,v in original.items()}
            backup={'stock':original,'native':previous}
            self.assertEqual(verified_transition(original),'stock')
            self.assertEqual(verified_transition(previous,backup),'native')
            self.assertEqual(verified_transition(current,backup),'native')
            with self.assertRaises(RuntimeError):verified_transition(previous)
            mixed={**previous,'phosh':current['phosh']}
            with self.assertRaises(RuntimeError):verified_transition(mixed,backup)
            self.assertTrue(can_rollback(mixed,backup));self.assertTrue(can_rollback(original,backup))
            self.assertFalse(can_rollback({**mixed,'phosh':{**mixed['phosh'],'version':'other'}},backup))
            self.assertTrue(stock_family(backup['stock']))
        def test_manifest(self):self.assertEqual(read_manifest('a'*64+'  phosh.deb\n'),{'phosh.deb':'a'*64})
        def test_manifest_reject(self):
            for s in ('a'*64+'  ../x.deb','a'*64+'  x.deb\n'+'a'*64+'  x.deb','bad'):
                with self.assertRaises(RuntimeError):read_manifest(s)
        def test_zip(self):
            with tempfile.TemporaryDirectory() as td:
                p=Path(td);d=p/'out';d.mkdir();raw=b'dummy';z=p/'a.zip'
                with zipfile.ZipFile(z,'w') as f:f.writestr('x.deb',raw);f.writestr('SHA256SUMS',hashlib.sha256(raw).hexdigest()+'  x.deb\n')
                unpack(z,d);self.assertEqual((d/'x.deb').read_bytes(),raw)
        def test_zip_traversal(self):
            with tempfile.TemporaryDirectory() as td:
                p=Path(td);z=p/'a.zip'
                with zipfile.ZipFile(z,'w') as f:f.writestr('../x.deb',b'x');f.writestr('SHA256SUMS','a'*64+'  x.deb')
                with self.assertRaises(RuntimeError):unpack(z,p)
        def test_plan(self):
            current={'phosh':{'version':BASE,'status':'installed'}};new={'phosh':{'version':VERSION}};verify_plan('Inst phosh ['+BASE+'] ('+VERSION+' local [amd64])\nConf phosh ('+VERSION+' local [amd64])',new,current)
            verify_plan('Inst phosh ['+VERSION+'] ('+BASE+' local [amd64])',{'phosh':{'version':BASE}},{'phosh':{'version':VERSION,'status':'installed'}})
            for bad in ('Remv libc6','Inst libc6 (1)','Conf libc6 (1)','Inst phosh (1)',''):
                with self.assertRaises(RuntimeError):verify_plan(bad,new,current)
        def test_provenance(self):
            doc={'id':42,'name':WORKFLOW_NAME,'status':'completed','conclusion':'success','path':WORKFLOW,'head_branch':'main','head_repository':{'full_name':REPO},'repository':{'full_name':REPO}}
            art={'artifacts':[{'name':'aurora-native-packages-42','expired':False,'digest':'sha256:'+'a'*64,'id':11}]}
            self.assertEqual(verify_run(42,doc,art,'a'*64)['artifact_id'],11)
            for changed in ({'conclusion':'failure'},{'status':'in_progress'},{'head_branch':'test'},{'path':'other'}):
                with self.assertRaises(RuntimeError):verify_run(42,{**doc,**changed},art,'a'*64)
            with self.assertRaises(RuntimeError):verify_run(42,doc,art,'b'*64)
    res=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests));return 0 if res.wasSuccessful() else 1


def main():
    ap=argparse.ArgumentParser(description='TabletOS Aurora native dev2, no-wipe installer');g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--install',type=Path);g.add_argument('--check',type=Path);g.add_argument('--rollback',action='store_true');g.add_argument('--status',action='store_true');g.add_argument('--self-test',action='store_true');a=ap.parse_args()
    if a.self_test:return self_test()
    target();safe_state()
    with (STATE/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if a.status:
            print(json.dumps({'packages':installed(),'backup':(STATE/'backup.json').is_file()},indent=2));return 0
        if a.rollback:rollback()
        else:install((a.install or a.check).absolute(),check=bool(a.check))
    return 0

if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired,zipfile.BadZipFile) as e:
        print('STOP: '+str(e),file=sys.stderr);sys.exit(1)
