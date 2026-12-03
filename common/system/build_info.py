#!/usr/bin/env python3
"""One image version and a reproducible build identity (not an OTA package version)."""
import argparse
import json
import os
import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
SEMVER = re.compile(r'(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\Z')
FIELDS = {'imageVersion','baseVersion','shellVersion','buildNumber','buildAttempt','runId','commit'}


def validate(info):
    if not isinstance(info,dict) or set(info)!=FIELDS:
        raise ValueError('Invalid build metadata fields')
    for key in ('imageVersion','baseVersion','shellVersion'):
        if not isinstance(info[key],str) or not SEMVER.fullmatch(info[key]):
            raise ValueError('Invalid '+key)
    if info['baseVersion']!='0.4.0':
        raise ValueError('Unsupported image format')
    if tuple(map(int,info['imageVersion'].split('.')))<tuple(map(int,info['baseVersion'].split('.'))):
        raise ValueError('Image version predates base')
    numbers=[info[k] for k in ('buildNumber','buildAttempt','runId')]
    if any(type(n) is not int or n<0 or n>2**63-1 for n in numbers):
        raise ValueError('Invalid build number')
    if not isinstance(info['commit'],str):
        raise ValueError('Invalid commit')
    if numbers==[0,0,0] and info['commit']=='local':
        return info
    if not all(numbers) or not re.fullmatch(r'[0-9a-f]{40}',info['commit']):
        raise ValueError('Incomplete GitHub build identity')
    return info


def metadata(repo=REPO, env=None):
    env=os.environ if env is None else env
    keys=('GITHUB_RUN_NUMBER','GITHUB_RUN_ATTEMPT','GITHUB_RUN_ID','GITHUB_SHA')
    ci=any(env.get(k) for k in keys)
    if ci and not all(env.get(k) for k in keys):
        raise ValueError('Partial CI identity')
    values=[env[k] for k in keys[:3]] if ci else ['0','0','0']
    if any(not re.fullmatch(r'[0-9]{1,19}',v) for v in values):
        raise ValueError('Invalid numeric build identity')
    return validate(dict(imageVersion=(repo/'TABLETOS_VERSION').read_text().strip(),
                         baseVersion=(repo/'TABLETOS_BASE_VERSION').read_text().strip(),
                         shellVersion=(repo/'common/tablet-shell/VERSION').read_text().strip(),
                         buildNumber=int(values[0]),buildAttempt=int(values[1]),runId=int(values[2]),
                         commit=env[keys[3]] if ci else 'local'))


def names(info):
    validate(info)
    suffix='v'+info['imageVersion']+'-build'+str(info['buildNumber'])+'-a'+str(info['buildAttempt'])
    return {'version':info['imageVersion'], 'suffix':suffix,
            'miix_artifact':'TabletOS-Miix300-'+suffix+'-SD-QEMU-TESTED',
            'arm_artifact':'TabletOS-X505F-'+suffix+'-ROOTFS-ONLY-NOT-BOOTABLE',
            'arm_file':'TabletOS-X505F-'+suffix+'-ROOTFS-ONLY.tar.zst',
            'boot_logs':'Miix-UEFI-boot-logs-'+suffix}


def load(path):
    return validate(json.loads(path.read_text()))


def release_identity(info):
    validate(info)
    if not info['runId']:
        raise ValueError('Local image cannot be published automatically')
    return {'tag':f"miix-v{info['imageVersion']}-{info['runId']}-{info['buildAttempt']}",
            'title':f"TabletOS Miix v{info['imageVersion']} / build #{info['buildNumber']}.{info['buildAttempt']}",
            'commit':info['commit']}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=pathlib.Path);p.add_argument('--github-output',type=pathlib.Path);p.add_argument('--release-index',type=pathlib.Path);a=p.parse_args()
    if a.release_index:
        info=validate(json.loads(a.release_index.read_text())['build'])
        result=release_identity(info)
        if info['commit']!=os.environ.get('GITHUB_SHA') or info['runId']!=int(os.environ.get('GITHUB_RUN_ID','0')):
            raise ValueError('Release artifact belongs to another commit or workflow run')
    else:
        info=metadata();result=names(info)
    if a.output:
        a.output.write_text(json.dumps(info,indent=2,sort_keys=True)+'\n')
    if a.github_output:
        with a.github_output.open('a') as f:
            for k,v in result.items(): f.write(f'{k}={v}\n')
    print(json.dumps(info,sort_keys=True))
