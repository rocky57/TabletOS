#!/usr/bin/env python3
import os, pathlib, subprocess, tempfile, unittest, struct, hashlib
R=pathlib.Path(__file__).resolve().parents[1]
S=R/'devices/lenovo-miix-300-10iby/boot/Install-TabletOS-Miix.sh'
UUID='b3fa7721-2db0-4d34-a480-4c2645120101'
K='6.12.99-amd64'
class SplitBoot(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.p=pathlib.Path(self.tmp.name)
        self.r=self.p/'root'; self.bin=self.p/'bin'; self.bin.mkdir()
        for path in ['boot','usr/share/tabletos',f'lib/modules/{K}']: (self.r/path).mkdir(parents=True,exist_ok=True)
        (self.r/'usr/share/tabletos/version').write_text('0.4.0\n')
        (self.r/f'boot/vmlinuz-{K}').write_bytes(b'test kernel')
        (self.r/f'boot/initrd.img-{K}').write_bytes(b'test initrd')
        (self.r/f'lib/modules/{K}/modules.dep').write_text('')
        configs=['CONFIG_X86_64','CONFIG_EFI_MIXED','CONFIG_EFI_STUB','CONFIG_MMC','CONFIG_MMC_BLOCK','CONFIG_MMC_SDHCI','CONFIG_MMC_SDHCI_ACPI','CONFIG_MMC_SDHCI_PCI','CONFIG_EXT4_FS']
        (self.r/f'boot/config-{K}').write_text(''.join(f'{c}=y\n' for c in configs))
        # Stub build tools only; test the real validation, manifest and staging code.
        pe=bytearray(128);pe[0:2]=b'MZ';struct.pack_into('<I',pe,60,64);pe[64:70]=b'PE\x00\x00\x4c\x01'
        self.pe=self.p/'mock.efi';self.pe.write_bytes(pe)
        self.stub('lsinitramfs','#!/bin/sh\necho lib/modules/test.ko\n')
        self.stub('grub-mkstandalone',f'''#!/bin/sh
while [ "$#" -gt 0 ]; do if [ "$1" = -o ]; then shift; cp '{self.pe}' "$1"; exit; fi; shift; done
exit 1
''')
        self.kit=self.p/'kit'; self.dest=self.p/'staged';self.env=dict(os.environ,PATH=str(self.bin)+':'+os.environ['PATH'])
    def stub(self,name,s):
        f=self.bin/name; f.write_text(s); f.chmod(0o755)
    def call(self,*args,ok=True):
        q=subprocess.run(['bash',str(S),*map(str,args)],env=self.env,capture_output=True,text=True)
        if ok: self.assertEqual(q.returncode,0,q.stdout+q.stderr)
        else: self.assertNotEqual(q.returncode,0,q.stdout+q.stderr)
        return q
    def kit_build(self): self.call('--build-kit',self.r,UUID,self.kit)
    def test_build_stage_exact(self):
        self.kit_build(); slot=(self.kit/'slot.txt').read_text().strip(); cfg=(self.kit/'grub.cfg').read_text()
        self.assertIn(f'/EFI/TabletOS/{slot}/vmlinuz',cfg); self.assertIn(f'root=UUID={UUID}',cfg); self.assertNotIn('--fs-uuid',cfg)
        self.call('--stage-kit',self.r,UUID,self.kit,self.dest)
        self.assertEqual((self.dest/'vmlinuz').read_bytes(),b'test kernel');self.assertEqual((self.dest/'grubia32.efi').read_bytes(),self.pe.read_bytes())
    def test_wrong_uuid_rejected(self):
        self.kit_build(); self.call('--stage-kit',self.r,UUID[:-1]+'2',self.kit,self.dest,ok=False); self.assertFalse(self.dest.exists())
    def test_modified_kernel_rejected(self):
        self.kit_build(); (self.r/f'boot/vmlinuz-{K}').write_bytes(b'changed');self.call('--stage-kit',self.r,UUID,self.kit,self.dest,ok=False)
    def test_mismatched_loader_rejected(self):
        self.kit_build(); (self.kit/'grubia32.efi').write_bytes(b'changed');self.call('--stage-kit',self.r,UUID,self.kit,self.dest,ok=False)
    def test_missing_modules_rejected(self):
        (self.r/f'lib/modules/{K}/modules.dep').unlink();self.call('--build-kit',self.r,UUID,self.kit,ok=False)
    def test_missing_initrd_module_rejected(self):
        p=self.r/f'boot/config-{K}';p.write_text(p.read_text().replace('CONFIG_MMC_SDHCI_ACPI=y','CONFIG_MMC_SDHCI_ACPI=m'));self.call('--build-kit',self.r,UUID,self.kit,ok=False)
    def test_hyphenated_initrd_module_accepted(self):
        p=self.r/f'boot/config-{K}';p.write_text(p.read_text().replace('CONFIG_MMC_SDHCI_ACPI=y','CONFIG_MMC_SDHCI_ACPI=m'));self.stub('lsinitramfs','#!/bin/sh\necho lib/modules/kernel/drivers/mmc/host/sdhci-acpi.ko.zst\n');self.kit_build()
    def test_wrong_efi_arch_rejected(self):
        self.kit_build(); p=self.kit/'grubia32.efi'; b=bytearray(p.read_bytes());b[68:70]=b'\x64\x86';p.write_bytes(b);(self.kit/'loader.sha256').write_text(hashlib.sha256(b).hexdigest()+'\n');self.call('--stage-kit',self.r,UUID,self.kit,self.dest,ok=False)
    def test_refind_preserves_config_and_idempotent(self):
        a=self.p/'refind.conf';b=self.p/'new.conf';c=self.p/'again.conf'; original=b'# Existing\r\nscanfor internal,external # preserve\r\nmenuentry "Ubuntu" {\r\n  loader /EFI/ubuntu/grubia32.efi\r\n}\r\n';a.write_bytes(original);slot=UUID+'-'+K+'-abc123'
        self.call('--render-refind',a,b,slot);self.call('--render-refind',b,c,slot);self.assertEqual(b.read_bytes(),c.read_bytes());self.assertEqual(a.read_bytes(),original);self.assertIn(b'scanfor internal,external,manual # preserve',b.read_bytes());self.assertIn(b'loader /EFI/ubuntu/grubia32.efi',b.read_bytes())
    def test_refind_rejects_partial_stanza(self):
        a=self.p/'refind.conf';b=self.p/'new.conf';slot=UUID+'-'+K+'-abc123';a.write_text('# BEGIN TABLETOS '+slot+'\n');self.call('--render-refind',a,b,slot,ok=False);self.assertFalse(b.exists())
    def test_offline_systemctl_routing(self):
        source=(R/'common/system/build-rootfs.sh').read_text()
        lines=source.splitlines()
        helper=next(x for x in lines if x.startswith('offline_systemctl()'))
        runner=next(x for x in lines if x.startswith('run()'))
        # Execute the real helper and chroot wrapper, but intercept chroot itself.
        probe='root="/tmp/TabletOS test root"\nchroot() { printf "%s\\n" "$@"; }\n'+runner+'\n'+helper+'\noffline_systemctl enable greetd.service NetworkManager.service\n'
        result=subprocess.run(['bash','-euc',probe],check=True,capture_output=True,text=True)
        self.assertEqual(result.stdout.splitlines(),['/tmp/TabletOS test root','/usr/bin/env','DEBIAN_FRONTEND=noninteractive','/usr/bin/systemctl','--root=/','--no-reload','enable','greetd.service','NetworkManager.service'])
        self.assertNotIn('systemctl --root="$root"',source)
        self.assertIn('run test -x /usr/bin/systemctl',source)
        for command in ('disable phosh.service','enable greetd.service NetworkManager.service','set-default graphical.target','mask getty@tty2.service','enable tabletos-admin-setup.service','enable tabletos-boot-marker.service','is-enabled "$service"','get-default'):
            self.assertIn('offline_systemctl '+command,source)
        self.assertNotIn('offline_systemctl start ',source)
        self.assertNotIn('offline_systemctl restart ',source)
    def test_offline_systemctl_propagates_failure(self):
        source=(R/'common/system/build-rootfs.sh').read_text()
        helper=next(x for x in source.splitlines() if x.startswith('offline_systemctl()'))
        probe='run() { return 127; }\n'+helper+'\noffline_systemctl enable greetd.service\necho UNREACHABLE\n'
        result=subprocess.run(['bash','-ec',probe],capture_output=True,text=True)
        self.assertEqual(result.returncode,127)
        self.assertNotIn('UNREACHABLE',result.stdout)
    def test_workflow_gates_publication(self):
        w=(R/'.github/workflows/build-system.yml').read_text();self.assertLess(w.index('test-split-boot.sh'),w.index('name: ${{ steps.identity.outputs.miix_artifact }}'));self.assertIn('test-uefi.sh',w);self.assertIn('${{ steps.identity.outputs.arm_artifact }}',w)
    def test_no_destructive_commands(self):
        s=S.read_text();self.assertNotIn('grub-install ',s);self.assertNotIn('efibootmgr ',s);self.assertNotIn('mkfs.',s);self.assertIn('ro,noload',s);self.assertIn('answer == INSTALL',s)
if __name__=='__main__':unittest.main(verbosity=2)
