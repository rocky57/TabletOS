#!/usr/bin/env python3
"""Basic binary-format checks, not a boot test."""
import gzip
import pathlib
import struct
import sys


def validate(root):
    root = pathlib.Path(root)
    with gzip.open(root / 'Image.gz', 'rb') as f:
        head = f.read(64)
        if len(head) != 64 or head[56:60] != b'ARM\x64':
            raise ValueError('Image.gz does not contain an ARM64 Linux Image header')
        # Read through the stream so gzip integrity is also checked.
        while f.read(1024 * 1024):
            pass
    dtbs = sorted((root / 'reference-dtbs').glob('*.dtb'))
    if not dtbs:
        raise ValueError('No reference DTBs')
    for p in dtbs:
        data = p.read_bytes()
        if len(data) < 40:
            raise ValueError(f'Truncated DTB: {p.name}')
        magic, size = struct.unpack_from('>II', data)
        if magic != 0xD00DFEED or size < 40 or size > len(data):
            raise ValueError(f'Invalid DTB header: {p.name}')
    print(f'PASS: gzip integrity, ARM64 Image header, {len(dtbs)} reference DTB header(s)')

if __name__ == '__main__':
    validate(sys.argv[1])
