#!/usr/bin/env python3
"""Local-only APT regression; all writes go into a disposable dpkg root."""
import contextlib
import hashlib
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
CI=runpy.run_path(str(HERE/'install-native.py'))
LIVE=runpy.run_path(str(HERE/'live-menu/install.py'))
REQUIRE='--require-real-apt' in sys.argv
if REQUIRE:sys.argv.remove('--require-real-apt')
REAL=(os.geteuid()==0 and sys.platform.startswith('linux') and not os.environ.get('PREFIX','').startswith('/data/data/com.termux') and all(Path('/usr/bin',n).is_file() for n in ('apt-get','dpkg','dpkg-deb','dpkg-query')))
BASE=CI['BASE'];VERSION=CI['VERSION']
NAMES=('tabletos-apt-probe-common','tabletos-apt-probe-shell','tabletos-apt-probe-tweaks')


def shell(args,env=None,check=True):
    p=subprocess.run([str(x) for x in args],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',timeout=90)
    if check and p.returncode:raise AssertionError(f'Command failed ({p.returncode}): {args}\n{p.stdout}')
    return p


class LocalApt(unittest.TestCase):
    def test_exact_local_options_in_both_installers(self):
        opts=CI['LOCAL_APT_OPTIONS']
        self.assertEqual(LIVE['LOCAL_APT_OPTIONS'],opts)
        self.assertEqual(LIVE['APT'],['/usr/bin/apt-get',*opts])
        self.assertNotIn('--no-download',opts)
        for opt in ('Dir::Etc::sourcelist=/dev/null','Dir::Etc::sourceparts=-','Dir::Cache::pkgcache=','Dir::Cache::srcpkgcache=','--no-remove','--no-install-recommends'):
            self.assertIn(opt,opts)
        self.assertNotIn('--allow-unauthenticated',opts)

    def test_failed_command_preserves_original_output(self):
        import io
        output=io.StringIO()
        with contextlib.redirect_stderr(output),self.assertRaises(subprocess.CalledProcessError) as err:
            CI['command']([sys.executable,'-c','import sys; print("real diagnostic"); sys.exit(100)'])
        self.assertEqual(err.exception.returncode,100)
        self.assertIn('real diagnostic',output.getvalue())

    def test_ci_rejects_unexpected_configure(self):
        expected={'phosh':'amd64'}
        plan=f'Inst phosh [{BASE}] ({VERSION} local-deb [amd64])\nConf phosh ({VERSION} local-deb [amd64])'
        CI['verify_plan'](plan,expected)
        for suffix in ('\nConf other (2 local [all])','\nRemv other','\nConf phosh (0.1 local-deb [amd64])'):
            with self.assertRaises(ValueError):CI['verify_plan'](plan+suffix,expected)

    def test_live_simulation_keeps_exact_family_and_rollback(self):
        g=LIVE['simulation'].__globals__
        for current,target,rollback in ((BASE,VERSION,False),(VERSION,BASE,True)):
            old={'phosh':{'version':current,'status':'installed'}}
            new={'phosh':{'version':target,'status':'installed'}}
            def run(args):
                self.assertIn('-s',args);self.assertEqual('--allow-downgrades' in args,rollback)
                self.assertIn('Dir::Etc::sourcelist=/dev/null',args)
                return f'Inst phosh [{current}] ({target} local-deb [amd64])\nConf phosh ({target} local-deb [amd64])'
            with patch.dict(g,{'run':run}):
                args=LIVE['simulation']({'phosh':'/tmp/phosh.deb'},new,old,rollback)
            self.assertIn('-y',args);self.assertNotIn('-s',args);self.assertNotIn('--no-download',args)

    def test_build_container_runs_real_regression(self):
        text=(HERE/'build-native.sh').read_text()
        self.assertIn('test-local-apt.py --require-real-apt',text)
        self.assertLess(text.index('test-local-apt.py'),text.index('dpkg-buildpackage -F'))

    @unittest.skipUnless(REAL,'Requires root and Debian APT/dpkg; CI runs mandatory real test')
    def test_real_three_package_upgrade_and_offline_rollback(self):
        with tempfile.TemporaryDirectory(prefix='tabletos-apt-regression-') as td:
            t=Path(td);t.chmod(0o755);root=t/'root'
            for d in ('var/lib/dpkg','var/lib/apt/lists/partial','var/cache/apt/archives/partial','var/log/apt','etc/apt/empty'):
                (root/d).mkdir(parents=True,exist_ok=True)
            (root/'var/lib/dpkg/status').touch();(root/'etc/apt/sources.list').touch()
            config=t/'apt.conf'
            config.write_text(f'''Dir::Etc::parts "{root}/etc/apt/empty";
Dir::Etc::main "/dev/null";
Dir::Etc::sourcelist "{root}/etc/apt/sources.list";
Dir::Etc::sourceparts "{root}/etc/apt/empty";
Dir::State "{root}/var/lib/apt";
Dir::State::status "{root}/var/lib/dpkg/status";
Dir::Cache "{root}/var/cache/apt";
Dir::Log "{root}/var/log/apt";
DPkg::Options {{ "--root={root}"; "--log={root}/var/log/dpkg.log"; }};
APT::Get::List-Cleanup "false";
''')
            env={**os.environ,'APT_CONFIG':str(config),'LC_ALL':'C','DEBIAN_FRONTEND':'noninteractive'}
            def packages(v):
                out=t/('stock' if v==BASE else 'native');out.mkdir()
                debs=[]
                for n in NAMES:
                    src=t/(n+'-build');(src/'DEBIAN').mkdir(parents=True)
                    marker=src/'usr/share'/n;marker.mkdir(parents=True)
                    (marker/'version').write_text(v+'\n')
                    depends='' if n==NAMES[0] else f'Depends: {NAMES[0]} (= {v})\n'
                    (src/'DEBIAN/control').write_text(f'Package: {n}\nVersion: {v}\nArchitecture: all\nMaintainer: Test <test@example.invalid>\n{depends}Description: Isolated TabletOS APT regression fixture\n')
                    dest=out/(n+'.deb');shell(['/usr/bin/dpkg-deb','--build',src,dest]);debs.append(dest);shutil.rmtree(src)
                return debs
            old=packages(BASE);new=packages(VERSION)
            def apt(opts,actions,debs=(),check=True):
                return shell(['/usr/bin/apt-get',*opts,*actions,*debs],env,check)
            def versions(expected):
                result=shell(['/usr/bin/dpkg-query','--admindir='+str(root/'var/lib/dpkg'),'-W','-f=${Package}\t${Version}\t${db:Status-Status}\n']).stdout
                self.assertEqual(set(result.splitlines()),{f'{n}\t{expected}\tinstalled' for n in NAMES})
                for n in NAMES:self.assertEqual((root/'usr/share'/n/'version').read_text().strip(),expected)
            opts=CI['LOCAL_APT_OPTIONS']
            apt(opts,['-y','install'],old);versions(BASE)
            legacy=['--no-download','--no-remove','--no-install-recommends']
            sim=apt(legacy,['-s','install'],new)
            self.assertIn('Inst '+NAMES[1],sim.stdout)
            # Diagnostic only: a newer APT may fix the upstream local acquisition bug.
            broken=apt(legacy,['-y','install'],new,check=False)
            if broken.returncode:
                print(f'Legacy --no-download result: {broken.returncode}\n{broken.stdout}',flush=True)
                versions(BASE)
            else:
                print('Legacy APT acquisition succeeds on this APT version; validating new transaction regardless.',flush=True)
                apt([*opts,'--allow-downgrades'],['-y','install'],old);versions(BASE)
            plan=apt(opts,['-s','install'],new).stdout
            CI['verify_plan'](plan,{n:'all' for n in NAMES})
            apt(opts,['-y','install'],new);versions(VERSION)
            # Live rollback uses exactly the same repository-disabled options.
            plan=apt([*LIVE['LOCAL_APT_OPTIONS'],'--allow-downgrades'],['-s','install'],old).stdout
            LIVE['verify_plan'](plan,{n:{'version':BASE} for n in NAMES},{n:{'version':VERSION,'status':'installed'} for n in NAMES})
            apt([*LIVE['LOCAL_APT_OPTIONS'],'--allow-downgrades'],['-y','install'],old);versions(BASE)
            self.assertFalse(shell(['/usr/bin/dpkg','--root='+str(root),'--audit']).stdout.strip())
            apt(opts,['check'])
            print('PASS: actual APT and dpkg upgraded exactly three dependent DEBs and restored original packages with no repository sources.',flush=True)

if __name__=='__main__':
    if REQUIRE and not REAL:raise SystemExit('Real Debian root APT/dpkg test required')
    unittest.main(verbosity=2)
