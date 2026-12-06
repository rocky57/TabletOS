#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('preflight', HERE / 'dependency-preflight.py')
P = importlib.util.module_from_spec(spec); spec.loader.exec_module(P)


class Preflight(unittest.TestCase):
    def test_rc13_libnotify_source_and_runtime_match(self):
        pins = dict(P.read_pins(HERE / 'sources.txt'))
        self.assertEqual(pins['libnotify'], '0.8.9-1')
        spec = importlib.util.spec_from_file_location('updater', HERE / 'phosh-update.py')
        u = importlib.util.module_from_spec(spec); spec.loader.exec_module(u)
        self.assertEqual(u.RC12_REQUIRED['libnotify4'], pins['libnotify'] + '+tabletos13.1')
        self.assertIn('SOURCE_PIN_UNAVAILABLE_OR_DOWNLOAD_FAILED',
                      (HERE / 'build-backports.sh').read_text())
        self.assertIn('SOURCE_CANDIDATES', (HERE / 'build-backports.sh').read_text())

    def test_exact_pins(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'pins'
            p.write_text('# test\nphosh 0.59.0-1\nphoc 0.59.0-1\n')
            self.assertEqual(P.read_pins(p), [('phosh','0.59.0-1'),('phoc','0.59.0-1')])
            for bad in ('x 1\nx 2\n', '../x 2\n', 'x unknown\n', ''):
                p.write_text(bad)
                with self.assertRaises(ValueError): P.read_pins(p)

    def test_native_gtk_minimum_preserved(self):
        groups = P.normalized_groups('xdg-desktop-portal-phosh', {
            'Build-Depends': 'libgtk-4-dev (>= 4.17), librust-gtk4-dev (>= 0.11.1)'}, lambda _: True)
        self.assertIn('libgtk-4-dev (>= 4.20)', groups)
        self.assertIn('librust-gtk4-dev (>= 0.11.1)', groups)

    def test_alias_is_conditional_and_preserves_versions(self):
        fields = {'Build-Depends': 'libhandy-dev (>= 1.1.90), some-libhandy-dev'}
        self.assertEqual(P.normalized_groups('phosh-osk-stevia', fields, lambda n: n == 'libhandy-1-dev'),
                         ['libhandy-1-dev (>= 1.1.90)', 'some-libhandy-dev'])
        self.assertEqual(P.normalized_groups('phosh-osk-stevia', fields, lambda _: True),
                         ['libhandy-dev (>= 1.1.90)', 'some-libhandy-dev'])

    @unittest.skipUnless(shutil.which('dpkg-checkbuilddeps'), 'Debian tool required')
    def test_planned_versions_profiles_and_architecture(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d)
            P.status_write(a, {'phosh-dev':'0.59.0-1+tabletos13.1'})
            for group in ('phosh-dev (>= 0.59)', 'unavailable <!nocheck>', 'unavailable [arm64]', 'unavailable | phosh-dev'):
                self.assertTrue(P.planned_or_inactive(group, a), group)
            for group in ('phosh-dev (>= 0.60)', 'unavailable', 'unavailable [amd64]'):
                self.assertFalse(P.planned_or_inactive(group, a), group)

    def test_apt_never_installs_or_removes(self):
        with patch.object(P, 'run', return_value=(0, 'fixture')) as run:
            P.apt_sim(['librust-gtk4-dev (>= 0.11.1)'], ['example'])
            args = run.call_args.args[0]
            self.assertEqual(args[:2], ['apt-get','-s'])
            self.assertIn('--no-remove', args)
            self.assertNotIn('-y', args)
            self.assertIn('Conflicts: example', args)

    def test_fail_collects_all_sources_and_individual_blockers(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for n in ('a','b'):
                (root/n).mkdir(); (root/n/'fixture.dsc').touch()
            def dsc(p):
                n=p.parent.name
                return {'Source':n,'Version':'1','Binary':n+'-dev',
                        'Build-Depends':'missing-'+n}
            with patch.object(P,'load_dsc',side_effect=dsc), patch.object(P,'has_package',return_value=False), \
                 patch.object(P,'planned_or_inactive',return_value=False), patch.object(P,'apt_sim',return_value=(1,'blocked\n')), \
                 patch.object(P,'suggest_source') as suggest:
                self.assertEqual(P.inspect([('a','1'),('b','1')],root),1)
                self.assertEqual([x.args[0] for x in suggest.call_args_list],['missing-a','missing-b'])




class RC14Compatibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('rc14_updater',HERE/'phosh-update.py')
        cls.U = importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.U)

    def test_exact_stable_portal_scope(self):
        pins = dict(P.read_pins(HERE/'sources.txt'))
        self.assertEqual(pins['phosh'],'0.59.0-1')
        self.assertEqual(pins['phosh-osk-stevia'],'0.59.0-1')
        self.assertEqual(pins['phosh-mobile-settings'],'0.59.0-1')
        for n in ('phosh-file-selector','xdg-desktop-portal-phosh','gtk4'):
            self.assertNotIn(n,pins)
        self.assertNotIn('pfs-common',self.U.RC12_REQUIRED)
        self.assertNotIn('pfs-common',self.U.RC12_ALLOWED)
        self.assertTrue(self.U.allowed('xdg-desktop-portal-phosh'))
        for n in ('libelf1t64','libdw1t64','libelf-dev','libgtk-4-1','libc6','systemd'):
            self.assertFalse(self.U.allowed(n))

    def test_portal_unchanged_or_newly_installed(self):
        u=self.U;n=u.RC14_PORTAL;v=u.RC14_PORTAL_VERSION
        for baseline in ({n:v},{}):
            targets={};u.select_rc14_portal(baseline,targets)
            self.assertEqual(targets,{n:v})
            u.verify_rc14_portal(baseline,{} if baseline else {n:(None,v)})
        for ops in ({},{n:(None,'0.59.0-1')},{n:(v,None)}):
            with self.assertRaises(RuntimeError):u.verify_rc14_portal({},ops)

    def test_no_portal_downgrade_or_local_replacement(self):
        u=self.U;n=u.RC14_PORTAL;v=u.RC14_PORTAL_VERSION
        for baseline in ({n:'0.59.0-1'},{n:'0.45.0-1'}):
            with self.assertRaises(RuntimeError):u.select_rc14_portal(baseline,{})
        with self.assertRaises(RuntimeError):u.select_rc14_portal({}, {n:v})
        with self.assertRaises(RuntimeError):u.plan_ops('Remv '+n+' ['+v+']')

    def test_elfutils_transaction_and_readback(self):
        import subprocess
        text=(HERE/'build-backports.sh').read_text()
        helper=text.split('# AURORA_070_RC14_ELFUTILS\n',1)[1].split('# END_AURORA_070_RC14_ELFUTILS',1)[0]
        stub=r'''
apt-cache(){ return 0; }
apt-get(){
  printf 'APT_CALL %s\n' "$*"
  [[ $1 == -s || $1 == -y ]] || return 97
  [[ " $* " == *' --no-remove '* ]] || return 98
  [[ " $* " == *' libelf1t64=0.196-1~bpo13+2 '* && " $* " == *' libdw1t64=0.196-1~bpo13+2 '* && " $* " == *' libelf-dev=0.196-1~bpo13+2 '* && " $* " == *' libdw-dev=0.196-1~bpo13+2 '* ]] || return 99
  [[ " $* " == *' libdebuginfod1t64=0.196-1~bpo13+2 '* ]] || return 96
  [[ " $* " != *' elfutils='* ]] || return 95
  if [[ ${FAIL_SIM:-0} == 1 && $1 == -s ]]; then return 100; fi
  return 0
}
dpkg-query(){
  # Bash receives: -W -f=... package
  if [[ $2 == '-f=${db:Status-Status}' ]]; then
    [[ $3 == libdebuginfod1t64 ]] && printf installed
    return 0
  fi
  if [[ ${BAD_VERSION:-0} == 1 && $3 == libdw-dev ]]; then printf 0.192-4
  else printf 0.196-1~bpo13+2; fi
}
'''
        for opts,expected in (('',0),('FAIL_SIM=1 ',1),('BAD_VERSION=1 ',1)):
            p=subprocess.run(['bash','-c','set -Eeuo pipefail\n'+stub+helper+'\n'+opts+'install_elfutils_family "$ELFUTILS_VERSION"'],capture_output=True,text=True)
            self.assertEqual(p.returncode,expected,p.stdout+p.stderr)
            self.assertIn('APT_CALL -s',p.stdout)
            if 'FAIL_SIM' in opts:self.assertNotIn('APT_CALL -y',p.stdout)
            else:self.assertIn('APT_CALL -y',p.stdout)
            if expected==0:self.assertIn('PASS: coherent Debian backports elfutils',p.stdout)

    def test_elfutils_before_preflight_and_vm_gate_retained(self):
        text=(HERE/'build-backports.sh').read_text()
        self.assertLess(text.index('install_elfutils_family "$ELFUTILS_VERSION"'),text.index('python3 /input/dependency-preflight.py'))
        self.assertIn('xdg-desktop-portal-phosh=0.46.0-2',text)
        lab=(HERE/'lab-image.sh').read_text()
        self.assertIn('== 0.46.0-2',lab)
        self.assertIn('recover.py rollback --lab',lab)
        self.assertIn('cmp "$out/boot.before" "$out/boot.after"',lab)
        self.assertIn('--no-remove',self.U.apt_args(Path('/tmp/bundle'),{'packages':[]}))


if __name__ == '__main__': unittest.main()
