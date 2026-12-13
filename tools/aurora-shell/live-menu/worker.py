#!/usr/bin/python3
"""Root-owned bridge: authenticated request -> detached system service.
No sudoers/polkit rules, arbitrary commands or changes to package validation.
"""
import argparse, fcntl, json, os, re, runpy, shutil, stat, subprocess, sys, tempfile
from download import select, download
from pathlib import Path
HERE=Path(__file__).resolve().parent
PYTHON='/usr/bin/python3'
SYSTEMCTL='/usr/bin/systemctl'
SYSTEMD_RUN='/usr/bin/systemd-run'
UNIT='tabletos-aurora-native-live.service'
RESULT=Path('/run/tabletos-aurora-native-result.json')
QUEUE_LOCK=Path('/run/lock/tabletos-aurora-native-queue.lock')
MODES=('check','install','rollback')


def require(ok,message):
    if not ok:raise RuntimeError(message)


def command(mode):
    require(mode in MODES,'Unknown action')
    return [SYSTEMD_RUN,'--unit='+UNIT,'--collect','--property=Type=exec','--property=StandardInput=null','--property=StandardOutput=journal','--property=StandardError=journal','--property=TimeoutStartSec=60s','--description=TabletOS Aurora native transition','--',PYTHON,str(HERE/'worker.py'),'--worker',mode]


def queue(mode):
    require(os.geteuid()==0,'Administrator authorization required')
    args=command(mode)
    fd=os.open(QUEUE_LOCK,os.O_CREAT|os.O_NOFOLLOW|os.O_RDWR,0o600)
    with os.fdopen(fd,'a') as lock:
        st=os.fstat(lock.fileno());require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022,'Unsafe queue lock')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p=subprocess.run([SYSTEMCTL,'is-active','--quiet',UNIT],timeout=10)
        require(p.returncode in (3,4),'An Aurora operation is already running or systemd is unavailable')
        publish(mode,'running','queued')
        try:subprocess.run(args,check=True,timeout=60)
        except Exception:
            publish(mode,'failed','queue-failed');raise
    print('Aurora operation queued in '+UNIT,flush=True)


def publish(mode,status,detail,**progress):
    # Public status deliberately contains fixed labels, not paths or credentials.
    fd,name=tempfile.mkstemp(prefix='.tabletos-aurora-',dir=RESULT.parent)
    try:
        with os.fdopen(fd,'w') as f:json.dump({'action':mode,'status':status,'detail':detail,**progress},f);f.write('\n');f.flush();os.fsync(f.fileno())
        os.chmod(name,0o644);os.replace(name,RESULT)
    finally:Path(name).unlink(missing_ok=True)


def start_graphics():
    subprocess.run([SYSTEMCTL,'daemon-reload'],check=True,timeout=40)
    subprocess.run([SYSTEMCTL,'reset-failed','phosh.service'],check=False,timeout=15)
    subprocess.run([SYSTEMCTL,'start','--no-block','phosh.service'],check=True,timeout=30)


def transition(mode):
    require(os.geteuid()==0,'Administrator required')
    require(mode in MODES,'Unknown action')
    # Only the root-owned detached system service may use the noninteractive path.
    require(bool(os.environ.get('INVOCATION_ID')),'Run through the authorized systemd queue')
    command(mode)
    api=runpy.run_path(str(HERE/'install.py'),run_name='aurora_live_library')
    g=api['install'].__globals__
    started=False
    original=g['transaction']
    def wrapped(*args,**kwargs):
        nonlocal started
        started=True
        publish(mode,'running','package-transaction')
        return original(*args,**kwargs)
    # Explicit GUI confirmation + administrator authentication happened BEFORE queuing.
    # Everything else in the previous installer, including exact package checks,
    # original official archive SHA, signed rollback DEBs and APT simulation, is unchanged.
    g['console']=lambda:None
    g['confirm']=lambda message:print('Authorized request:',message,flush=True)
    g['transaction']=wrapped
    publish(mode,'running','verification-and-backup')
    try:
        api['target'](companion_required=mode!='rollback');api['safe_state']()
        with (api['STATE']/'lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:
                if mode=='rollback':api['rollback']()
                else:
                    publish(mode,'running','checking-release')
                    info=select(api['api'])
                    print('Official verified release run',info['run_id'],'attempt',info['attempt'],flush=True)
                    require(shutil.disk_usage(api['STATE']).free>=max(1024**3,4*info['size']),'Not enough free space for ZIP and rollback')
                    with tempfile.TemporaryDirectory(prefix='download-',dir=api['STATE']) as td:
                        def progress(n,total):publish(mode,'running','downloading',downloaded=n,total=total,run_id=info['run_id'])
                        progress(0,info['size'])
                        archive=download(info,Path(td),progress)
                        publish(mode,'running','verification-and-backup',run_id=info['run_id'])
                        if mode=='install' and not (api['STATE']/'backup.json').exists():
                            # Fresh images clean the signed APT indexes. Refresh indexes only.
                            # The existing exact-version download and simulation remain mandatory.
                            print(api['run'](['/usr/bin/apt-get','-o','APT::Update::Error-Mode=any','update'],timeout=600),flush=True)
                        api['install'](archive,check=mode=='check')
            except Exception:
                if mode=='install' and started:
                    print('Installation interrupted; attempting exact local stock rollback',file=sys.stderr,flush=True)
                    try:
                        api['rollback']()
                        start_graphics()
                        publish(mode,'failed-restored','original-phosh-restored')
                    except Exception as error:
                        print('Automatic rollback failed:',error,file=sys.stderr,flush=True)
                        publish(mode,'failed','console-recovery-required')
                    return 1
                raise
        if mode!='check' and started:start_graphics()
        publish(mode,'success','check-passed' if mode=='check' else 'session-restart-requested' if started else 'already-current' if mode=='install' else 'already-restored')
        return 0
    except Exception as error:
        print('STOP:',error,file=sys.stderr,flush=True)
        publish(mode,'failed','console-recovery-required' if started else 'verification-failed')
        return 1


def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--queue',choices=MODES);g.add_argument('--worker',choices=MODES);a=p.parse_args()
    if a.queue:queue(a.queue);return 0
    return transition(a.worker)

if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:print('STOP:',error,file=sys.stderr);sys.exit(1)
