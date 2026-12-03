#!/usr/bin/env python3
import pathlib, subprocess, unittest
R = pathlib.Path(__file__).resolve().parents[1]
class SystemChecks(unittest.TestCase):
    def read(self, rel): return (R / rel).read_text()
    def test_shell_syntax(self):
        for p in [* (R/'common/system').glob('*.sh'), R/'common/system/tabletos-web', * (R/'devices/lenovo-miix-300-10iby/boot').glob('*.sh')]:
            subprocess.run(['bash','-n',str(p)],check=True)
    def test_efi_dual(self):
        s=self.read('devices/lenovo-miix-300-10iby/boot/build-sd-image.sh')
        for token in ['i386-efi BOOTIA32.EFI','x86_64-efi BOOTX64.EFI','CONFIG_EFI_MIXED=y','search --no-floppy --fs-uuid','root=UUID=$uuid','sfdisk --verify']:
            self.assertIn(token,s)
        self.assertNotIn('grub-install',s)
        self.assertNotIn('of=/dev/',s)
    def test_gate(self):
        s=self.read('.github/workflows/build-system.yml')
        self.assertLess(s.index('test-uefi.sh'),s.index('name: ${{ steps.identity.outputs.miix_artifact }}'))
        self.assertIn('${{ steps.identity.outputs.arm_artifact }}',s)
        self.assertIn('permissions:\n  contents: read',s)
    def test_preview_security(self):
        s=self.read('common/system/build-rootfs.sh')
        self.assertIn('passwd -l tablet',s); self.assertIn('passwd -l root',s)
        self.assertNotIn('NOPASSWD',s); self.assertNotIn('openssh-server',s)
        self.assertIn('passwd tablet',self.read('common/system/tabletos-admin-setup'))
        self.assertIn('TTYPath=/dev/tty2',self.read('common/system/tabletos-admin-setup.service'))
    def test_miix_reliability(self):
        base='devices/lenovo-miix-300-10iby/system/'
        self.assertIn('wifi.powersave=2',self.read(base+'90-miix-wifi.conf'))
        self.assertIn('90-miix-wifi.conf',self.read('common/system/build-rootfs.sh'))
        self.assertIn(base+'**',self.read('.github/workflows/build-system.yml'))
        subprocess.run(['bash','-n',str(R/(base+'miix-hardware-report.sh'))],check=True)
        self.assertNotIn('--show-secrets',self.read(base+'miix-hardware-report.sh'))
    def test_native_signed_bootstrap(self):
        s=self.read('common/system/build-rootfs-ci.sh')
        self.assertIn('debian:13-slim',s); self.assertIn('debian-archive-keyring',s)
        self.assertNotIn('--no-check-gpg',s); self.assertNotIn('--no-check-gpg',self.read('common/system/build-rootfs.sh'))
        self.assertIn('ubuntu-24.04-arm',self.read('.github/workflows/build-system.yml'))
    def test_boot_checks(self):
        s=self.read('devices/lenovo-miix-300-10iby/boot/test-uefi.sh')
        self.assertIn('OVMF32 OVMF',s); self.assertIn('snapshot=on',s); self.assertIn('TABLETOS_BOOT_OK',s)
if __name__ == '__main__': unittest.main(verbosity=2)
