#!/usr/bin/env python3
"""Offline regression tests, with optional real Debian APT parsing."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ENABLE = runpy.run_path(str(HERE/'apt-sources.py'))['enable']
REQUIRE_APT = '--require-apt' in sys.argv
if REQUIRE_APT:
    sys.argv.remove('--require-apt')


def stanza(key='pgp', types='deb', uri='http://deb.debian.org/debian/', suite='forky', extra=''):
    return (f'Types: {types}\nURIs: {uri}\nSuites: {suite}\nComponents: main\n'
            f'Signed-By: /usr/share/keyrings/debian-archive-keyring.{key}\n' + extra)


class Sources(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.parts = self.root/'sources.list.d'
        self.parts.mkdir()
        self.path = self.parts/'debian.sources'

    def test_pgp_and_gpg_preserved(self):
        for key in ('pgp','gpg'):
            with self.subTest(key=key):
                original = stanza(key=key)
                self.path.write_text(original)
                self.path.chmod(0o640)
                self.assertTrue(ENABLE(self.root))
                self.assertEqual(self.path.read_text(), original.replace('Types: deb\n','Types: deb deb-src\n',1))
                self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)
                self.assertFalse(ENABLE(self.root))
                self.assertEqual(list(self.parts.iterdir()), [self.path])

    def test_existing_combined(self):
        original = stanza(types='deb deb-src')
        self.path.write_text(original)
        self.assertFalse(ENABLE(self.root))
        self.assertEqual(self.path.read_text(), original)

    def test_existing_separate_source(self):
        self.path.write_text(stanza())
        source = self.parts/'existing.sources'
        source.write_text(stanza(types='deb-src', uri='https://deb.debian.org/debian'))
        self.assertFalse(ENABLE(self.root))
        self.assertEqual(self.path.read_text(), stanza())
        self.assertEqual(source.read_text(), stanza(types='deb-src', uri='https://deb.debian.org/debian'))

    def test_other_stanzas_and_options_preserved(self):
        a = '# Debian official\n'+stanza(extra='Architectures: amd64\n')
        b = stanza(suite='forky-security', uri='http://deb.debian.org/debian-security')
        c = stanza(extra='Enabled: no\n')
        original = a+'\n'+b+'\n'+c
        self.path.write_text(original)
        self.assertTrue(ENABLE(self.root))
        self.assertEqual(self.path.read_text(), original.replace('Types: deb\n','Types: deb deb-src\n',1))

    def test_unexpected_or_unsafe_sources_rejected(self):
        for original in (stanza(uri='https://example.com/debian'), stanza(suite='forky sid'),
                         stanza(extra='Trusted: yes\n'), stanza(extra='Enabled: no\n'),
                         stanza().split('Signed-By:')[0], stanza()+'\n'+stanza()):
            with self.subTest(original=original):
                self.path.write_text(original)
                with self.assertRaises(ValueError):
                    ENABLE(self.root)
                self.assertEqual(self.path.read_text(),original)

    def test_mismatched_existing_source_rejected(self):
        self.path.write_text(stanza())
        src = self.parts/'other.sources'
        src.write_text(stanza(key='gpg',types='deb-src'))
        with self.assertRaises(ValueError):
            ENABLE(self.root)
        self.assertEqual(self.path.read_text(),stanza())

    def test_symlink_rejected(self):
        target = self.root/'original.sources'
        target.write_text(stanza())
        self.path.symlink_to(target)
        with self.assertRaises(ValueError):
            ENABLE(self.root)
        self.assertEqual(target.read_text(),stanza())

    @unittest.skipUnless(REQUIRE_APT, 'Real APT parser gate runs in Debian CI (--require-apt)')
    def test_real_apt_parser_old_failure_new_success(self):
        self.assertIsNotNone(shutil.which('apt-get'))
        lists=self.root/'lists'
        (lists/'partial').mkdir(parents=True)
        args=['apt-get','-o','Dir::Etc::sourcelist=/dev/null',
              '-o','Dir::Etc::sourceparts='+str(self.parts),'-o','Dir::State::lists='+str(lists),
              '-o','Dir::Cache::pkgcache=','-o','Dir::Cache::srcpkgcache=','indextargets']
        def parse():
            return subprocess.run(args,capture_output=True,text=True,timeout=20,env={**os.environ,'LC_ALL':'C'})
        self.path.write_text(stanza())
        old = self.parts/'tabletos-aurora-src.sources'
        old.write_text(stanza(key='gpg',types='deb-src',uri='https://deb.debian.org/debian'))
        result=parse()
        self.assertNotEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('Conflicting values set for option Signed-By',result.stderr)
        old.unlink()
        self.assertTrue(ENABLE(self.root))
        result=parse()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertNotIn('Conflicting values',result.stderr)
        self.assertFalse(ENABLE(self.root))
        print('PASS: actual APT parser reproduced old Signed-By conflict and accepted repaired config')


if __name__=='__main__':
    unittest.main(verbosity=2)
