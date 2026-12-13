#!/usr/bin/python3
"""Read official Aurora prereleases, download exact original Actions ZIP."""
import hashlib,json,os,re,ssl,stat,time,urllib.request,urllib.parse
from pathlib import Path
REPO='rocky57/TabletOS'
WORKFLOW='.github/workflows/build-aurora-native-lab.yml'
WORKFLOW_NAME='Build TabletOS Aurora Native 0.8.0-dev2 (lab only)'
TAG=re.compile(r'aurora-native-dev2-([1-9][0-9]*)-([1-9][0-9]*)')
SHA=re.compile(r'[a-f0-9]{64}')
MAX_ARCHIVE=1024**3


def require(ok,message):
    if not ok:raise RuntimeError(message)


def run_identity(doc,run_id):
    require(doc.get('id')==run_id and doc.get('status')=='completed' and doc.get('conclusion')=='success','Aurora lab has not completed successfully')
    require(str(doc.get('path','')).split('@',1)[0]==WORKFLOW and doc.get('name')==WORKFLOW_NAME,'Unexpected workflow or release generation')
    require(doc.get('head_branch')=='main' and doc.get('event') in ('push','workflow_dispatch'),'Not an official main-branch build')
    require(all((doc.get(k) or {}).get('full_name','').lower()==REPO.lower() for k in ('repository','head_repository')),'Unexpected repository')
    require(re.fullmatch(r'[a-f0-9]{40}',str(doc.get('head_sha',''))) and type(doc.get('run_attempt')) is int and doc['run_attempt']>0,'Missing build identity')
    return doc['head_sha'],doc['run_attempt']


def artifact(artifacts,name):
    matches=[a for a in artifacts.get('artifacts',[]) if a.get('name')==name and a.get('expired') is False]
    require(len(matches)==1,'Official build artifact missing or expired; run the Aurora lab again')
    a=matches[0];digest=str(a.get('digest',''))
    require(digest.startswith('sha256:') and SHA.fullmatch(digest[7:]) and type(a.get('id')) is int and a['id']>0,'Missing artifact integrity metadata')
    return a


def releases(rows):
    candidates=[]
    for r in rows:
        m=TAG.fullmatch(str(r.get('tag_name','')))
        if m and r.get('draft') is False and r.get('prerelease') is True:
            candidates.append((int(m[1]),int(m[2]),r))
    return sorted(candidates,key=lambda x:(x[0],x[1]),reverse=True)


def release_asset(rel,run_id,attempt):
    tag=f'aurora-native-dev2-{run_id}-{attempt}'
    require(rel.get('tag_name')==tag and rel.get('draft') is False and rel.get('prerelease') is True,'Unexpected release')
    name=f'aurora-native-packages-{run_id}.zip'
    rows=[a for a in rel.get('assets',[]) if a.get('name')==name]
    require(len(rows)==1,'Official ZIP release asset is missing')
    a=rows[0];url=f'https://github.com/{REPO}/releases/download/{tag}/{name}'
    require(a.get('browser_download_url')==url and a.get('state')=='uploaded','Unexpected release download address or state')
    digest=str(a.get('digest',''))
    require(digest.startswith('sha256:') and SHA.fullmatch(digest[7:]),'Missing release SHA-256 digest')
    require(type(a.get('size')) is int and 0<a['size']<=MAX_ARCHIVE,'Invalid release size')
    return a


def select(api):
    rows=[]
    for page in range(1,6):
        part=api('/releases?per_page=50&page='+str(page));require(isinstance(part,list),'Invalid release list')
        rows.extend(part)
        if len(part)<50:break
    candidates=releases(rows)
    require(candidates,'No verified Aurora Native dev2 release. Complete the Aurora lab and its ZIP publication workflow first.')
    # Never silently downgrade to a stale or unverified candidate.
    rid,attempt,rel=candidates[0]
    sha,got_attempt=run_identity(api('/actions/runs/'+str(rid)),rid)
    require(got_attempt==attempt,'Release does not match the completed build attempt')
    ref=api('/git/ref/tags/'+rel['tag_name']).get('object') or {}
    require(ref.get('type')=='commit' and ref.get('sha')==sha,'Release tag does not point to the tested commit')
    a=release_asset(rel,rid,attempt)
    original=artifact(api('/actions/runs/'+str(rid)+'/artifacts?per_page=100&name=aurora-native-packages-'+str(rid)),f'aurora-native-packages-{rid}')
    require(a['digest']==original['digest'],'Release ZIP differs from original Actions artifact')
    return {'run_id':rid,'attempt':attempt,'commit':sha,'name':a['name'],'url':a['browser_download_url'],'size':a['size'],'digest':a['digest'][7:]}


def safe_url(url):
    p=urllib.parse.urlsplit(url)
    return p.scheme=='https' and p.hostname in ('github.com','release-assets.githubusercontent.com','objects.githubusercontent.com','github-releases.githubusercontent.com') and not p.username and not p.password and p.port in (None,443)


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        require(safe_url(newurl),'Unexpected download redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def download(info,folder,progress=lambda *_:None,opener=None):
    require(re.fullmatch(r'aurora-native-packages-[1-9][0-9]*\.zip',info['name']) and safe_url(info['url']) and SHA.fullmatch(info['digest']) and 0<info['size']<=MAX_ARCHIVE,'Invalid download manifest')
    folder=Path(folder);path=folder/info['name'];partial=path.with_suffix('.zip.part')
    require(not path.exists() and not partial.exists(),'Download destination already exists')
    op=opener or urllib.request.build_opener(SafeRedirect())
    start=time.monotonic();last=0;n=0;h=hashlib.sha256()
    try:
        req=urllib.request.Request(info['url'],headers={'User-Agent':'TabletOS-Aurora-native-menu/1','Accept-Encoding':'identity'})
        with op.open(req,timeout=35) as r,partial.open('xb') as f:
            require(safe_url(r.geturl()),'Unexpected final download URL')
            while True:
                require(time.monotonic()-start<1800,'Download time limit exceeded')
                b=r.read(1024*1024)
                if not b:break
                n+=len(b);require(n<=info['size'],'ZIP exceeds official size')
                h.update(b);f.write(b)
                if n-last>=4*1024*1024:progress(n,info['size']);last=n
            f.flush();os.fsync(f.fileno())
        require(n==info['size'] and h.hexdigest()==info['digest'],'Downloaded ZIP size or SHA-256 mismatch')
        os.replace(partial,path);progress(n,n);return path
    finally:partial.unlink(missing_ok=True)
