#!/usr/bin/env python3
"""Build a real Forky OTA DEB from an isolated image overlay, not Stable OTA."""
from pathlib import Path
import importlib.util
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
VERSION='0.7.17'
PERF='devices/lenovo-miix-300-10iby/performance'

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

O=load('forky_ota_overlay',HERE/'overlay.py')

def prepare(out):
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()):raise ValueError('Output directory must be empty')
    with tempfile.TemporaryDirectory(prefix='forky-ota-') as tmp:
        stage=Path(tmp)
        for p in ('common/system','common/tablet-shell',PERF,'devices/lenovo-miix-300-10iby/boot','tools/forky','tools/forky-ota'):
            shutil.copytree(ROOT/p,stage/p,ignore=shutil.ignore_patterns('__pycache__','artifacts','.git'))
        for p in ('TABLETOS_VERSION','TABLETOS_BASE_VERSION'):shutil.copy2(ROOT/p,stage/p)
        F=load('forky_image',stage/'tools/forky/prepare-forky.py');F.prepare(stage)
        # Compose LocalSend after the native Forky and Kids overlays.
        load('localsend_ota',ROOT/'tools/localsend-ota.py').prepare(stage)
        shell=stage/'common/tablet-shell'
        (shell/'VERSION').write_text(VERSION+'\n')
        launcher=shell/'tabletos-launcher';text=launcher.read_text()
        text=O.once(text,"MODERN_VERSION = '0.7.1'",f"MODERN_VERSION = '{VERSION}'")
        text=O.once(text,"    except OSError: return '0.7.1'",f"    except OSError: return '{VERSION}'")
        # Do not recreate first-boot state or enable gestures over user preferences.
        compile(text,str(launcher),'exec');launcher.write_text(text)
        build=shell/'build.sh';src=build.read_text()
        src=O.once(src,'DEB="TabletOS-Shell_${VERSION}_all.deb"','python3 "$ROOT/../../tools/forky-ota/overlay.py" package "$STAGE" "$ROOT/../../tools/forky/runtime"\nDEB="TabletOS-Shell_${VERSION}_all.deb"')
        build.write_text(src)
        subprocess.run(['bash',str(build),str(out),'performance'],check=True)
        # Validate using the exact updater that will consume the DEB.
        import runpy
        api=runpy.run_path(str(shell/'tabletos-update'),run_name='forky_ota_validation')
        pkg=out/f'TabletOS-Shell_{VERSION}_all.deb'
        api['validate_deb'](pkg,VERSION,performance=True)
        for name in ('tabletos-update','tabletos-update-terminal'):
            for action in ('kids-install','localsend-install','splash-install','vscode-install'):
                assert action in (shell/name).read_text(),(name,action)
        for action in ('localsend-install','splash-install','vscode-install'):
            assert action in (shell/'tabletos-update-ui').read_text(),action
        print('PASS: real Forky DEB validated by the packaged updater')
        # Kids is a separate package (never broaden the shell allowlist).
        kidsdir=stage/'kids-deb';kidsdir.mkdir()
        subprocess.run(['bash',str(ROOT/'common/kids/build.sh'),str(kidsdir)],check=True)
        kids=kidsdir/'tabletos-kids_2.0.0_all.deb'
        api['validate_kids_deb'](kids)
        dest=out/kids.name;shutil.copy2(kids,dest)
        with (out/'SHA256SUMS').open('a') as f:
            f.write(hashlib.sha256(dest.read_bytes()).hexdigest()+'  '+dest.name+'\n')
        print('PASS: independent Kids DEB validated; legacy OTA allowlist unchanged')
    return pkg

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('build-ota.py OUTPUT')
    prepare(sys.argv[1])
