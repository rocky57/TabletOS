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


if __name__ == '__main__': unittest.main()
