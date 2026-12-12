#!/usr/bin/env python3
import importlib.util,json,os,runpy,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
S=runpy.run_path(str(HERE/'slim-profile.py'))
D=runpy.run_path(str(HERE/'runtime/slim-diagnostics.py'))
REPO='--repository' in sys.argv
if REPO:sys.argv.remove('--repository')

class Slim(unittest.TestCase):
    def test_ports_no_addresses(self):
        raw='tcp LISTEN 0 128 192.168.1.23:1716 0.0.0.0:* users:(("kdeconnectd",pid=7,fd=8))\nudp UNCONN 0 0 [::]:1716 [::]:*\ntcp LISTEN 0 128 0.0.0.0:443 0.0.0.0:*'
        self.assertEqual(D['slim_ports'](raw),{'tcp':1,'udp':1,'kde_owned':1})
    def test_network_no_ids(self):
        out=D['slim_network'](json.dumps([{'flags':['UP'],'ifname':'wlan0','addr_info':[{'family':'inet','scope':'global','local':'10.0.0.1'}]},{'flags':['UP'],'ifname':'wg0'},{'flags':['UP','LOOPBACK'],'ifname':'lo'}]))
        self.assertEqual(out,{'up_ipv4_interfaces':1,'vpn_like_interfaces':1,'up_nonloopback_interfaces':2})
    def test_process_privacy(self):
        self.assertEqual(D['slim_processes']('brave 1024 1.2 S\nbrave 500 2.0 D\nsecret 100 0.0 S')['brave'],{'count':2,'rss_kib_sum':1524,'lifetime_cpu_percent_sum':3.2,'blocked_D':1})
        self.assertNotIn('secret',str(D['slim_processes']('secret 100 0.0 S')))
    def test_memory_pressure(self):
        self.assertEqual(D['slim_meminfo']('MemTotal: 100 kB\nMemAvailable: 70 kB\nPrivate: 1 kB'),{'MemTotal':100,'MemAvailable':70})
        self.assertEqual(D['slim_pressure']('some avg10=1.20 avg60=2.00 avg300=0.01 total=123')['some']['total'],123)
    def test_strict_anchor(self):
        with self.assertRaises(ValueError):S['once']('a a','a','b')
        with self.assertRaises(ValueError):S['once']('b','a','c')
    def test_kids(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);p=r/'common/kids';p.mkdir(parents=True)
            (p/'build.sh').write_text('Version: 2.0.0\nDepends: chromium\ntabletos-kids_2.0.0_all.deb\ntabletos-kids_2.0.0_all.deb\n')
            (p/'tabletos-kids').write_text('profile=$HOME/tabletos-kids/chromium\nexec chromium --user-data-dir="$profile"\n')
            S['kids'](r);self.assertIn('Depends: brave-browser',(p/'build.sh').read_text());self.assertIn('exec brave-browser',(p/'tabletos-kids').read_text())
    def test_runtime_shell_syntax(self):
        for p in (HERE/'runtime').glob('*.sh'):subprocess.run(['bash','-n',str(p)],check=True)
    def test_rootfs_chroot_checks(self):
        # Portable proof that the final overlay validates the in-image path.
        fixture = """# Use the packaged mobile session instead of inventing a compositor.
fonts-liberation chromium firefox-esr mpv
run dpkg -i /var/tmp/tabletos-build/kids/tabletos-kids_2.0.0_all.deb
for executable in /usr/bin/phosh-session /usr/bin/chromium; do
  [[ -x "$root$executable" ]] || { echo "Missing $executable"; exit 1; }
done
x-scheme-handler/http=chromium.desktop
x-scheme-handler/https=chromium.desktop
text/html=chromium.desktop
python3 "$repo/common/system/install-localsend.py" "$root" "$arch"
"""
        output=S['rootfs'](fixture)
        self.assertIn('run test -x "$executable"',output)
        self.assertNotIn('[[ -x "$root$executable" ]]',output)
        self.assertIn('/usr/bin/brave-browser /usr/bin/kdeconnect-cli',output)
        # The command sent to chroot has a target-absolute path, not host prefix.
        line=next(l for l in output.splitlines() if 'run test -x "$executable"' in l)
        script='set -eu\nroot=/nonexistent-rootfs\nexecutable=/usr/bin/brave-browser\nrun(){ [[ "$1" == test && "$2" == -x && "$3" == /usr/bin/brave-browser ]]; }\n'+line+'\n'
        subprocess.run(['bash','-c',script],check=True)
        install=(HERE/'runtime/slim-install.sh').read_text()
        for item in ('run test -x /usr/bin/brave-browser','run test -x "$executable"','run test -f /usr/share/applications/brave-browser.desktop','run test -x "$p" && run test -f "$p"'):
            self.assertIn(item,install)
        for item in ('[[ -x $root/usr/bin/brave-browser','[[ -x $root$p'):
            self.assertNotIn(item,install)

    def test_prepared_profile_composition(self):
        if not REPO:self.skipTest('Full repository not available in payload-only mode')
        root=HERE.parents[1]
        prep=runpy.run_path(str(root/'tools/forky/prepare-forky.py'))
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp)
            for name in ('common/system','common/tablet-shell','common/kids','tools/forky','tools/forky-ota','devices/lenovo-miix-300-10iby/performance','devices/lenovo-miix-300-10iby/boot'):
                shutil.copytree(root/name,r/name,ignore=shutil.ignore_patterns('__pycache__','artifacts','.git'))
            for name in ('TABLETOS_VERSION','TABLETOS_BASE_VERSION'):shutil.copy2(root/name,r/name)
            prep['prepare'](r)
            S['image'](r)
            self.assertEqual((r/'TABLETOS_VERSION').read_text().strip(),'0.7.1')
            self.assertEqual((r/'common/tablet-shell/VERSION').read_text().strip(),S['SHELL_VERSION'])
            fs=(r/'common/system/build-rootfs.sh').read_text()
            self.assertIn('brave-browser kdeconnect qt6-wayland',fs)
            self.assertNotIn('fonts-liberation chromium firefox-esr',fs)
            self.assertNotIn('python3 "$repo/common/system/install-localsend.py"',fs)
            self.assertIn('runtime/slim-install.sh',fs)
            self.assertIn('run test -x "$executable"',fs)
            self.assertNotIn('[[ -x "$root$executable" ]]',fs)
            self.assertIn('Depends: brave-browser',(r/'common/kids/build.sh').read_text())
            for name in ('common/system/build-rootfs.sh','common/system/tabletos-web','common/tablet-shell/build.sh','common/kids/build.sh','common/kids/tabletos-kids','devices/lenovo-miix-300-10iby/performance/install-graphics.sh','devices/lenovo-miix-300-10iby/performance/gui-probe.sh'):
                subprocess.run(['bash','-n',str(r/name)],check=True)
            api=runpy.run_path(str(r/'common/tablet-shell/tabletos-update'),run_name='slim_test')
            self.assertEqual(api['KIDS_VERSION'],S['KIDS_VERSION'])
            self.assertEqual(api['KIDS_TAG'],'ota-forky-v'+S['SHELL_VERSION'])
            self.assertNotIn('Thunar: napraw menu LocalSend',(r/'common/tablet-shell/tabletos-update-ui').read_text())
            self.assertIn("z.writestr('kdeconnect.json'",(r/'tools/forky/runtime/support-ui.py').read_text())
            self.assertIn("collect('stability'",(r/'tools/forky/runtime/support-root.py').read_text())

if __name__=='__main__':unittest.main(verbosity=2)
