#!/usr/bin/env python3
"""Build legacy-compatible OTA bridge and a separate Miix Performance update."""
import argparse
import hashlib
import importlib.util
import pathlib
import shutil
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PERF = pathlib.Path('devices/lenovo-miix-300-10iby/performance')
BRIDGE = '0.6.7'
PERFORMANCE = '0.6.29'
# AURORA_0615_PACKAGE
# AURORA_0614_PACKAGE
# AURORA_0613_PACKAGE
# AURORA_0612_PACKAGE
# AURORA_0611_PACKAGE
# AURORA_0610_PACKAGE: publish new version only.
# AURORA_069_PACKAGE: old released artifacts are immutable.


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def prepare_launcher(base, modern):
    # Keep the original classic launcher for non-Performance devices. A classic
    # image may see the legacy bridge, because the old updater had no channels.
    text = modern.modern_launcher(base)
    old = "    if '--classic' in sys.argv: return create_classic_window()"
    new = ("    if '--classic' in sys.argv: return create_classic_window()\n"
           "    if '--smoke-test' not in sys.argv and not Path('/usr/lib/tabletos/performance/mode_manager.py').is_file():\n"
           "        return create_classic_window()")
    if text.count(old) != 1:
        raise ValueError('Modern launcher dispatch changed')
    text = text.replace(old, new, 1)
    compile(text, 'OTA tabletos-launcher', 'exec')
    return text


def build(out):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for folder in ('performance',):
        if (out/folder).exists() and any((out/folder).iterdir()):
            raise ValueError('Output already contains files: '+str(out/folder))
    source = ROOT/PERF
    modern = load('prepare_ci', source/'prepare-ci.py')
    localsend = load('localsend_ota', ROOT/'tools/localsend-ota.py')
    launcher = (ROOT/'common/tablet-shell/tabletos-launcher').read_text()
    for folder, version, profile in (('performance', PERFORMANCE, 'performance'),):
        with tempfile.TemporaryDirectory(prefix='aurora-ota-') as tmp:
            stage = pathlib.Path(tmp)
            for path in ('common/tablet-shell', 'common/system'):
                shutil.copytree(ROOT/path, stage/path, ignore=shutil.ignore_patterns('artifacts','__pycache__'))
            dest = stage/PERF
            dest.mkdir(parents=True)
            shutil.copyfile(source/'mode_manager.py', dest/'mode_manager.py')
            shell = stage/'common/tablet-shell'
            (shell/'VERSION').write_text(version+'\n')
            (shell/'tabletos-launcher').write_text(prepare_launcher(launcher, modern))
            # Add the action to the existing OTA payload files, not a new DEB path.
            live = localsend.prepare(stage)
            subprocess.run(['bash', str(shell/'build.sh'), str(out/folder), profile], check=True)
            # Keep Kids separate: existing TabletOS-Shell payload allowlist is unchanged.
            kids_dir=stage/'kids-deb';kids_dir.mkdir()
            subprocess.run(['bash',str(ROOT/'common/kids/build.sh'),str(kids_dir)],check=True)
            kids=kids_dir/'tabletos-kids_2.0.0_all.deb'
            import runpy
            api=runpy.run_path(str(shell/'tabletos-update'),run_name='stable_ota_validation')
            api['validate_kids_deb'](kids)
            shutil.copyfile(kids,out/folder/kids.name)
            with (out/folder/'SHA256SUMS').open('a') as f:
                f.write(hashlib.sha256(kids.read_bytes()).hexdigest()+'  '+kids.name+'\n')
            standalone=out/folder/'Install-LocalSend-TabletOS.py'
            standalone.write_text(live)
            with (out/folder/'SHA256SUMS').open('a') as f:
                f.write(hashlib.sha256(standalone.read_bytes()).hexdigest()+'  '+standalone.name+'\n')
    print('Built Performance OTA '+PERFORMANCE+':', out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=pathlib.Path)
    build(parser.parse_args().output)
