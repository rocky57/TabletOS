#!/usr/bin/python3
"""Trusted CI only: publish original ZIPs AFTER the complete official lab passes."""
import hashlib,json,os,re,subprocess,sys,tempfile,zipfile
from pathlib import Path
from download import REPO,run_identity,artifact,require


def gh_api(path):
    return json.loads(subprocess.check_output(['gh','api','repos/'+REPO+path],text=True,timeout=60))


def fetch(a,dest):
    url=f'https://api.github.com/repos/{REPO}/actions/artifacts/{a["id"]}/zip'
    # curl strips Authorization on cross-host redirects (no --location-trusted).
    subprocess.run(['curl','--fail','--silent','--show-error','--location','--proto','=https','--proto-redir','=https','--max-time','1200','--max-filesize',str(2*1024**3),'--header','Authorization: Bearer '+os.environ['GH_TOKEN'],'--header','Accept: application/vnd.github+json','--output',str(dest),url],check=True,timeout=1230)
    h=hashlib.sha256()
    with dest.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    require('sha256:'+h.hexdigest()==a['digest'],'Downloaded original artifact SHA-256 mismatch')
    print('PASS: original GitHub artifact',a['name'],h.hexdigest(),flush=True)


def main():
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY','').lower()==REPO.lower() and os.environ.get('GITHUB_REF')=='refs/heads/main','Trusted official main CI only')
    raw=os.environ.get('AURORA_RUN_ID','');require(re.fullmatch(r'[1-9][0-9]{0,20}',raw),'Invalid run id');rid=int(raw)
    sha,attempt=run_identity(gh_api('/actions/runs/'+raw),rid)
    tag=f'aurora-native-dev2-{rid}-{attempt}'
    with tempfile.TemporaryDirectory(prefix='aurora-publish-') as td:
        folder=Path(td);files=[]
        for prefix in ('aurora-native-packages-','aurora-native-corresponding-source-'):
            name=prefix+raw;a=artifact(gh_api('/actions/runs/'+raw+'/artifacts?per_page=100&name='+name),name)
            dest=folder/(name+'.zip');fetch(a,dest)
            if prefix=='aurora-native-packages-':
                with zipfile.ZipFile(dest) as z:
                    require('phosh_0.59.0-1+tabletosaurora080.2_amd64.deb' in z.namelist() and 'phosh-common_0.59.0-1+tabletosaurora080.2_all.deb' in z.namelist(),'Artifact is not the expected dev2 package family')
            files.append(str(dest))
        # Never overwrite a release or publish an untested build. No artifact is executed.
        subprocess.run(['gh','release','create',tag,*files,'--repo',REPO,'--target',sha,'--draft','--prerelease','--latest=false','--title',f'Aurora Native 0.8.0-dev2 - tested lab {rid}.{attempt}','--notes',f'Experimental native shell packages only; not a TabletOS OTA or disk image. Official completed lab run {rid}, attempt {attempt}, commit {sha}. Original Actions ZIPs, including corresponding GPL source. Requires matching Forky 0.7.21 and exact offline Phosh rollback backup.'],check=True,timeout=1200)
        subprocess.run(['gh','release','edit',tag,'--repo',REPO,'--draft=false','--latest=false'],check=True,timeout=60)
    print('PASS: public experimental Aurora ZIP published',tag)

if __name__=='__main__':main()
