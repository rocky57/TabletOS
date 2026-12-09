#!/usr/bin/env python3
import argparse,unittest,sys
from pathlib import Path
from bios_common import *

class OfflineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b=load(EXACT);cls.d,cls.m,cls.pe=unpack_dxe(cls.b);cls.p,cls.changes=patch_module(cls.m)
    def test_exact_input(self):self.assertEqual(sha(self.m),MODULE_SHA)
    def test_capsule_certificate_present(self):self.assertTrue(self.pe['certificate_present']);self.assertEqual(self.pe['certificate_size'],1416)
    def test_changed_defaults(self):self.assertEqual([default(self.p,q) for q in QUESTIONS],[0,2])
    def test_exact_four_byte_changes(self):self.assertEqual(len(verify_module(self.m,self.p)),4)
    def test_unchanged_dxe(self):self.assertEqual(len(verify_dxe(self.d,self.d[:MODULE]+self.p+self.d[MODULE+MODULE_SIZE:])),4)
    def test_wrong_input(self):
        b=bytearray(self.b);b[0]^=1
        with self.assertRaises(Stop):unpack_dxe(bytes(b))
    def test_bad_module(self):
        with self.assertRaises(Stop):patch_module(self.m[:-1])
    def test_additional_modification(self):
        b=bytearray(self.p);b[10]^=1
        with self.assertRaises(Stop):verify_module(self.m,bytes(b))
    def test_unchanged_module_not_patch(self):
        with self.assertRaises(Stop):verify_module(self.m,self.m)
    def test_changed_outside_module(self):
        b=bytearray(self.d[:MODULE]+self.p+self.d[MODULE+MODULE_SIZE:]);b[-1]^=1
        with self.assertRaises(Stop):verify_dxe(self.d,bytes(b))
    def test_changed_fv_header(self):
        b=bytearray(self.d);b[FV]^=1
        with self.assertRaises(Stop):verify_fv(bytes(b))
    def test_invalid_pe_certificate(self):
        b=bytearray(self.b);p=u32(b,60)+24+96+32;struct.pack_into('<II',b,p,len(b),1416)
        with self.assertRaises(Stop):pe_info(bytes(b))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('bios',type=Path);a=p.parse_args();EXACT=a.bios
    unittest.main(argv=[sys.argv[0]],verbosity=2)
