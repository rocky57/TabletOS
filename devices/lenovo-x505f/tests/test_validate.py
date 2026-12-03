import gzip
import importlib.util
import pathlib
import struct
import tempfile
import unittest

script = pathlib.Path(__file__).resolve().parents[1] / 'scripts/validate-artifacts.py'
spec = importlib.util.spec_from_file_location('validate_artifacts', script)
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)

class FormatTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = pathlib.Path(self.temp.name)
        (self.root / 'reference-dtbs').mkdir()
        header = bytearray(64)
        header[56:60] = b'ARM\x64'
        with gzip.open(self.root / 'Image.gz', 'wb') as f:
            f.write(header)
        (self.root / 'reference-dtbs/test.dtb').write_bytes(struct.pack('>II', 0xD00DFEED, 40) + bytes(32))

    def test_valid_headers(self):
        validator.validate(self.root)

    def test_wrong_image(self):
        with gzip.open(self.root / 'Image.gz', 'wb') as f:
            f.write(bytes(64))
        with self.assertRaises(ValueError):
            validator.validate(self.root)

    def test_wrong_dtb(self):
        (self.root / 'reference-dtbs/test.dtb').write_bytes(bytes(40))
        with self.assertRaises(ValueError):
            validator.validate(self.root)

    def test_missing_dtb(self):
        (self.root / 'reference-dtbs/test.dtb').unlink()
        with self.assertRaises(ValueError):
            validator.validate(self.root)

    def test_corrupt_gzip(self):
        p = self.root / 'Image.gz'
        p.write_bytes(p.read_bytes()[:-5])
        with self.assertRaises((EOFError, OSError)):
            validator.validate(self.root)
