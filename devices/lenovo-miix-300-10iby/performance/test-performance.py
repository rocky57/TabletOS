#!/usr/bin/env python3
import contextlib, importlib.util, io, pathlib, shutil, subprocess, tempfile, unittest

HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def load(name):
    s=importlib.util.spec_from_file_location(name,HERE/(name+'.py')); m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
A=load('audit-config'); P=load('prepare-ci')

class Performance(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=pathlib.Path(self.tmp.name)
    def test_fragment_contains_boot_and_performance(self):
        c=A.config(HERE/'kernel.config')
        for k in ('EFI_MIXED','EFI_HANDOVER_PROTOCOL','LRU_GEN','LRU_GEN_ENABLED','PREEMPT_DYNAMIC','PREEMPT','PSI','ZRAM_BACKEND_LZ4','CPU_FREQ_GOV_SCHEDUTIL','HZ_250','NO_HZ_IDLE','MODULE_SIG'):
            self.assertEqual(c['CONFIG_'+k],'y',k)
        for k in ('DRM_I915','RTL8723BS','PWM_LPSS_PLATFORM','MMC_SDHCI_ACPI','SND_SOC_INTEL_BYTCR_RT5640_MACH','EXT4_FS','HID_MULTITOUCH'):
            self.assertEqual(c['CONFIG_'+k],'m',k)
        self.assertEqual(c['CONFIG_LOCALVERSION'],'"-tabletos-miix-p1"')
    def make_config(self):
        f=self.p/'config';f.write_text((HERE/'kernel.config').read_text()+''.join('CONFIG_'+k+'=y\n' for k in ('CPU_MITIGATIONS','STACKPROTECTOR','SECCOMP','USER_NS','CGROUPS','MEMCG')));return f
    def test_config_audit_accepts_matching_fixture(self):
        with contextlib.redirect_stdout(io.StringIO()): A.audit(HERE/'kernel.config',self.make_config())
    def test_config_audit_rejects_missing_efi(self):
        f=self.make_config();f.write_text(f.read_text().replace('CONFIG_EFI_MIXED=y','# CONFIG_EFI_MIXED is not set'))
        with contextlib.redirect_stdout(io.StringIO()),self.assertRaisesRegex(ValueError,'EFI_MIXED'): A.audit(HERE/'kernel.config',f)
    def test_config_audit_rejects_wrong_preemption(self):
        f=self.make_config();f.write_text(f.read_text().replace('CONFIG_PREEMPT=y','# CONFIG_PREEMPT is not set'))
        with contextlib.redirect_stdout(io.StringIO()),self.assertRaisesRegex(ValueError,'PREEMPT'): A.audit(HERE/'kernel.config',f)
    def test_config_audit_rejects_missing_security(self):
        f=self.make_config();f.write_text(f.read_text().replace('CONFIG_CPU_MITIGATIONS=y','CONFIG_CPU_MITIGATIONS=n'))
        with contextlib.redirect_stdout(io.StringIO()),self.assertRaisesRegex(ValueError,'CPU_MITIGATIONS'): A.audit(HERE/'kernel.config',f)
    def test_bash_syntax(self):
        for f in HERE.glob('*.sh'): subprocess.run(['bash','-n',str(f)],check=True)
    def fixture(self):
        boot=self.p/'devices/lenovo-miix-300-10iby/boot';boot.mkdir(parents=True)
        (self.p/'TABLETOS_VERSION').write_text('0.5.3\n')
        # Prefer actual source. A minimal fixture is used only when reviewing the
        # portable updater without the full repository. CI always checks actual source.
        for name,fallback in {
            'Install-TabletOS-Miix.sh': '''#!/bin/bash
select_kernel(){
  local r=$1 v
  local -a ks=(vmlinuz-6.12.999-amd64)
  v=${ks[-1]#vmlinuz-}; valid_kernel "$v" || fail 'bad'
  printf '%s\\n' "$v"
}
cat <<GRUB
set default=0
set timeout=3
menuentry 'compat' {
}
GRUB
''',
            'build-sd-image.sh': '''#!/bin/bash
k=${kernels[-1]}; v=${k#vmlinuz-}; [[ -f $root/boot/initrd.img-$v ]]
'''
        }.items():
            source=ROOT/'devices/lenovo-miix-300-10iby/boot'/name
            if source.is_file():shutil.copyfile(source,boot/name)
            else:(boot/name).write_text(fallback)
        fs=self.p/'common/system/build-rootfs.sh';fs.parent.mkdir(parents=True)
        source=ROOT/'common/system/build-rootfs.sh'
        if source.is_file():shutil.copyfile(source,fs)
        else:fs.write_text('#!/bin/bash\npackages=(phosh phoc greetd squeekboard)\n# Assert the session entrypoints exist before publishing the rootfs.\n')
        return boot
    def test_prepare_selects_custom_and_preserves_base(self):
        b=self.fixture();P.prepare(self.p)
        self.assertEqual((self.p/'TABLETOS_VERSION').read_text(),'0.6.3\n')
        for name in ('Install-TabletOS-Miix.sh','build-sd-image.sh'):
            self.assertIn('miix-performance-kernel',(b/name).read_text());subprocess.run(['bash','-n',str(b/name)],check=True)
        self.assertIn('set default=1',(b/'Install-TabletOS-Miix.sh').read_text())
        fs=(self.p/'common/system/build-rootfs.sh').read_text()
        self.assertIn('phosh-core',fs); self.assertIn('install-graphics.sh',fs)
        subprocess.run(['bash','-n',str(self.p/'common/system/build-rootfs.sh')],check=True)
    def test_prepare_rejects_unknown_anchor_without_writing(self):
        b=self.fixture();f=b/'build-sd-image.sh';f.write_text('# incompatible\n');before=(b/'Install-TabletOS-Miix.sh').read_bytes()
        with self.assertRaises(ValueError):P.prepare(self.p)
        self.assertEqual((self.p/'TABLETOS_VERSION').read_text(),'0.5.3\n');self.assertEqual((b/'Install-TabletOS-Miix.sh').read_bytes(),before)
    def test_prepare_rejects_unreviewed_base_version(self):
        b=self.fixture();v=self.p/'TABLETOS_VERSION';v.write_text('0.7.0\n');before=(b/'Install-TabletOS-Miix.sh').read_bytes()
        with self.assertRaises(ValueError):P.prepare(self.p)
        self.assertEqual((b/'Install-TabletOS-Miix.sh').read_bytes(),before)
    def test_ci_gates_and_exact_kernel_marker(self):
        w=(ROOT/'.github/workflows/build-miix-performance.yml').read_text();s=(HERE/'install-rootfs.sh').read_text()
        for test in ('test-uefi.sh','test-split-boot.sh','test-refind-boot.sh'):
            self.assertLess(w.index(test),w.index('      - name: Build Windows-compatible manifest'))
        self.assertIn('needs: image',w);self.assertIn('--prerelease --latest=false',w);self.assertIn('miix-performance-v0.6.3-',w)
        self.assertIn('$(uname -r)',s);self.assertIn('/proc/pressure/memory',s);self.assertIn('/sys/kernel/mm/lru_gen/enabled',s)
        self.assertNotIn('grub-install ',s);self.assertNotIn('efibootmgr ',s);self.assertNotIn('mitigations=off',s)
    def test_gui_integration(self):
        s=(HERE/'install-graphics.sh').read_text(); probe=(HERE/'gui-probe.sh').read_text()
        unit=(HERE/'tabletos-gui-check.service').read_text()
        for item in ('libglib2.0-bin','phosh-core','PAMName=login','XDG_SESSION_TYPE=wayland','offline mask greetd.service','offline enable phosh.service'):
            self.assertIn(item,s)
        for item in ('systemd-detect-virt --vm','mobi.phosh.Shell.service','wayland-info','org.gnome.Shell.Screenshot','TABLETOS_GUI_OK','TABLETOS_GUI_FAILED'):
            self.assertIn(item,probe)
        self.assertIn('ConditionVirtualization=vm',unit); self.assertIn('After=phosh.service',unit)
        self.assertNotIn('start mobi.phosh.Shell.service',probe)
    def test_vm_renderer_limits_and_diagnostics(self):
        start=(HERE/'phosh-start.sh').read_text()
        self.assertIn('if systemd-detect-virt --vm --quiet; then',start)
        self.assertIn('GALLIUM_OVERRIDE_CPU_CAPS=sse4.1 LP_NATIVE_VECTOR_WIDTH=128',start)
        self.assertIn("grep -qw 'tabletos.safegraphics=1'",start)
        self.assertIn('exec /usr/bin/phosh-session',start)
        probe=(HERE/'gui-probe.sh').read_text()
        self.assertIn('TABLETOS_GUI_DIAGNOSTICS_END',probe)
        self.assertIn('dpkg-query -W phosh phoc libgl1-mesa-dri',probe)
        w=(ROOT/'.github/workflows/build-miix-performance.yml').read_text()
        self.assertIn('--cpu-model Westmere --vga std --require-gui',w)
    def test_vm_display_probe_is_diagnostic(self):
        probe=(HERE/'gui-probe.sh').read_text()
        self.assertLess(probe.index('systemd-detect-virt --vm'),probe.index('grim -'))
        for term in ('GSETTINGS_BACKEND=dconf', 'wlopm || true', 'TABLETOS_GUEST_PNG', 'VM idle configuration verified'):
            self.assertIn(term,probe)
        prepare=(HERE/'prepare-ci.py').read_text()
        for pkg in ('dconf-gsettings-backend','wlopm','wlr-randr','grim'):
            self.assertIn(pkg,prepare)

    def test_fresh_home_repaired_before_phosh(self):
        s=(HERE/'install-graphics.sh').read_text()
        for item in ('run chown -hR -- tablet:', 'run runuser -u tablet -- test -w', '/home/tablet/.config/dconf/.write-test.', 'tabletos-launcher.desktop'):
            self.assertIn(item,s)
            self.assertLess(s.index(item),s.index('offline enable phosh.service'))
    def test_lab_only_unlock_and_persisted_settings(self):
        env=(HERE/'vm-lab-env.sh').read_text(); shell=(HERE/'phosh-shell.sh').read_text(); start=(HERE/'phosh-start.sh').read_text()
        self.assertIn('systemd-detect-virt --vm --quiet',env); self.assertIn('/sys/class/dmi/id/product_name',env)
        self.assertIn('TabletOS Virtual Lab',env); self.assertIn('if is_tabletos_lab; then',shell)
        self.assertIn('exec /usr/libexec/phosh "$@" --unlocked',shell)
        self.assertIn('exec /usr/libexec/phosh "$@"',shell)
        self.assertLess(start.index('configure_lab_idle'),start.index('exec /usr/bin/phosh-session'))
        self.assertIn('org.gnome.desktop.screensaver lock-enabled false',env)
    def test_gui_marker_requires_active_output_and_launcher(self):
        s=(HERE/'gui-probe.sh').read_text()
        for item in ('is_tabletos_lab || exit 0','idle_configured == 1','ensure_display_on "$pid"','--mode 1280x800 --scale 1','lab_output_ready "$output"', 'lab_drm_enabled "$output"','pgrep -u "$uid"','graphical-session.target'):
            self.assertIn(item,s)
        self.assertLess(s.index('ensure_display_on "$pid"'),s.index("printf '\\nTABLETOS_GUI_OK"))
        for f in ('vm-lab-env.sh','phosh-shell.sh','phosh-start.sh','gui-probe.sh','install-graphics.sh'):
            subprocess.run(['bash','-n',str(HERE/f)],check=True)
    def test_lab_settings_helper_rejects_nonpersistent_settings(self):
        # No dconf bus, GUI or root needed; exercise shell helper using functions.
        command="""source "$1"
sleep() { :; }
gsettings() {
  case "$*" in
    'set org.gnome.desktop.session idle-delay 0'|'set org.gnome.desktop.screensaver lock-enabled false') return 0 ;;
    'get org.gnome.desktop.session idle-delay') echo "$2" ;;
    'get org.gnome.desktop.screensaver lock-enabled') echo false ;;
    *) return 1 ;;
  esac
}
# Positional arguments of shell functions are local, use exported fixture value.
configure_lab_idle
""".replace('echo "$2"','echo "$FIXTURE_IDLE"')
        import os
        for value,expected in (('uint32 0',0),('uint32 300',1)):
            result=subprocess.run(['bash','-c',command,'test',str(HERE/'vm-lab-env.sh')],env={**os.environ,'FIXTURE_IDLE':value})
            self.assertEqual(result.returncode,expected)

    def test_vm_output_regression_47493067289(self):
        # Report captured on a run where both actual PNGs were identical and
        # displayed the launcher even though wlopm returned Virtual-1 off.
        info = """Virtual-1 "Red Hat, Inc. QEMU Monitor (Virtual-1)"
  Make: Red Hat, Inc.
  Model: QEMU Monitor
  Enabled: yes
  Modes:
    720x1440 px, 59.875999 Hz
    1280x800 px, 74.994003 Hz (preferred, current)
  Position: 0,0
  Transform: normal
  Scale: 1.000000
  Adaptive Sync: disabled
"""
        command = 'source "$1"; lab_output_ready Virtual-1'
        def check(value):
            return subprocess.run(['bash','-c',command,'test',str(HERE/'vm-lab-env.sh')],input=value,text=True).returncode
        self.assertEqual(check(info),0)
        for old,new in (('Enabled: yes','Enabled: no'),('preferred, current','preferred'),('Scale: 1.000000','Scale: 2.000000'),('Transform: normal','Transform: 90')):
            self.assertNotEqual(check(info.replace(old,new)),0,old)
        self.assertNotEqual(check(info.replace('Virtual-1','Virtual-2')),0)
        self.assertNotEqual(check(info+info),0)
        self.assertNotEqual(check(info.replace('Enabled: yes','Enabled: no')+info.replace('Virtual-1','Virtual-2')),0)
        probe=(HERE/'gui-probe.sh').read_text()
        gate=probe[probe.index('ensure_display_on(){'):probe.index('capture_guest(){')]
        self.assertNotIn(' wlopm', '\n'.join(x for x in gate.splitlines() if not x.lstrip().startswith('#')))
        self.assertIn('lab_drm_enabled "$output"',gate)
        self.assertIn('pgrep -u "$uid"',gate)

    def test_vm_drm_connector_requires_connected_enabled(self):
        connector=self.p/'card0-Virtual-1';connector.mkdir()
        (connector/'status').write_text('connected\n')
        (connector/'enabled').write_text('enabled\n')
        command='source "$1"; lab_drm_enabled Virtual-1 "$2"'
        def check():
            return subprocess.run(['bash','-c',command,'test',str(HERE/'vm-lab-env.sh'),str(self.p)]).returncode
        self.assertEqual(check(),0)
        (connector/'enabled').write_text('disabled\n'); self.assertNotEqual(check(),0)
        (connector/'enabled').write_text('enabled\n'); (connector/'status').write_text('disconnected\n'); self.assertNotEqual(check(),0)
        (connector/'status').unlink();self.assertNotEqual(check(),0)
        (connector/'status').write_text('connected\n'); (self.p/'card1-Virtual-1').mkdir()
        (self.p/'card1-Virtual-1/status').write_text('connected\n'); (self.p/'card1-Virtual-1/enabled').write_text('enabled\n')
        self.assertNotEqual(check(),0)

    def test_source_pinned(self):
        s=(HERE/'build-kernel.sh').read_text();self.assertIn('fa3ff5a9ce6f5ada4510bda0d8b891018a0be4b7',s);self.assertIn('FETCH_HEAD^{commit}',s);self.assertIn('KCFLAGS=-mtune=silvermont',s);self.assertNotIn('KCFLAGS=-march=native',s)

if __name__=='__main__':unittest.main(verbosity=2)
