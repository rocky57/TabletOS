#!/usr/bin/env python3
"""Phoc 0.59.0 wlls backport for Debian 13 (glibc >= 2.39).

Only modify the identified upstream example. Keep the original warning, error
return and non-Linux behavior. Emit an exact unified diff for source audit.
"""
import difflib
from pathlib import Path
import sys
import unittest
import tempfile

REPLACEMENTS = (
    ('# include <sys/ioctl.h>\n# include <linux/pidfd.h>',
     '# include <sys/pidfd.h>'),
    ('  struct pidfd_info info;\n\n  if (ioctl (pidfd, PIDFD_GET_INFO, &info) < 0) {',
     '  pid_t pid = pidfd_getpid (pidfd);\n\n  if (pid < 0) {'),
    ('  return info.pid;', '  return pid;'),
)


def transform(source):
    if 'pidfd_get_pid (int32_t pidfd)' not in source:
        raise ValueError('Unexpected wlls function signature')
    if source.count('PIDFD_GET_INFO') != 1 or source.count('ioctl (') != 1:
        raise ValueError('Unexpected ioctl usage; review upstream source')
    for old, new in REPLACEMENTS:
        if source.count(old) != 1:
            raise ValueError('Unexpected wlls source anchor: ' + repr(old))
        source = source.replace(old, new, 1)
    if 'PIDFD_GET_INFO' in source or 'struct pidfd_info' in source:
        raise ValueError('Incomplete wlls compatibility patch')
    return source


def apply(path):
    path = Path(path)
    if not path.is_file() or path.is_symlink():
        raise ValueError('Expected regular wlls.c')
    before = path.read_text()
    after = transform(before)
    diff = ''.join(difflib.unified_diff(before.splitlines(keepends=True),
                                        after.splitlines(keepends=True),
                                        fromfile='a/examples/wlls.c',
                                        tofile='b/examples/wlls.c'))
    if not diff:
        raise ValueError('Empty wlls compatibility diff')
    path.write_text(after)
    return diff


# Representative source with the three verified upstream anchors.
FIXTURE = '''#define _GNU_SOURCE
#ifdef __linux__
# include <sys/ioctl.h>
# include <linux/pidfd.h>
#endif
static pid_t
pidfd_get_pid (int32_t pidfd)
{
#if __linux__
  struct pidfd_info info;

  if (ioctl (pidfd, PIDFD_GET_INFO, &info) < 0) {
    g_warning ("diagnostic", pidfd);
    return -1;
  }

  return info.pid;
#else
  return -1;
#endif
}
'''


class CompatibilityTests(unittest.TestCase):
    def test_patch_preserves_behavior(self):
        patched = transform(FIXTURE)
        self.assertIn('# include <sys/pidfd.h>', patched)
        self.assertIn('pid_t pid = pidfd_getpid (pidfd);', patched)
        self.assertIn('if (pid < 0)', patched)
        self.assertIn('return pid;', patched)
        self.assertEqual(patched.count('return -1;'), 2)
        self.assertIn('g_warning ("diagnostic", pidfd);', patched)
        self.assertIn('#else\n  return -1;', patched)
        self.assertNotIn('PIDFD_GET_INFO', patched)

    def test_unknown_or_partial_source_rejected(self):
        for source in (FIXTURE.replace('return info.pid;', 'return 0;'),
                       FIXTURE.replace('int32_t pidfd', 'int fd'),
                       FIXTURE + '\nPIDFD_GET_INFO\n',
                       transform(FIXTURE)):
            with self.subTest(source=source):
                with self.assertRaises(ValueError):
                    transform(source)

    def test_audit_and_no_partial_write(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'wlls.c'
            path.write_text(FIXTURE)
            diff = apply(path)
            self.assertTrue(diff.startswith('--- a/examples/wlls.c\n+++ b/examples/wlls.c\n'))
            self.assertEqual(path.read_text(), transform(FIXTURE))
            current = path.read_text()
            with self.assertRaises(ValueError):
                apply(path)
            self.assertEqual(path.read_text(), current)


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        unittest.main(argv=[sys.argv[0]], verbosity=2)
    elif len(sys.argv) == 2:
        sys.stdout.write(apply(sys.argv[1]))
    else:
        raise SystemExit('usage: patch-wlls.py <examples/wlls.c> | --self-test')
