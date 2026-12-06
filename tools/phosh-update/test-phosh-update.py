#!/usr/bin/env python3
"""Portable transaction safety tests plus real DEB inspection on Linux."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('phosh_update',HERE/'phosh-update.py')
U=importlib.util.module_from_spec(spec);spec.loader.exec_module(U)

class Policy(unittest.TestCase):
    def test_allowed_runtime(self):
        for n in ('phosh','phoc','phosh-common','libgmobile0','libdrm2','libpixman-1-0','libwayland-server0','libdisplay-info3'):
            self.assertTrue(U.allowed(n),n)
    def test_protect_core(self):
        for n in ('linux-image-amd64','libc6','libglib2.0-0t64','systemd','libsystemd0','udev','libudev1','firmware-realtek','grub-efi-ia32','refind','efibootmgr','tabletos-shell','squeekboard','gnome-control-center','network-manager','libdrm-dev','libphosh-0.45-dev','../phosh','phosh:arm64'):
            self.assertFalse(U.allowed(n),n)
    def test_parse_forward(self):
        self.assertEqual(U.plan_ops('Inst phosh [0.46.0-3] (0.59.0-1+tabletos13.1 local [amd64])\nInst libdisplay-info3:amd64 (0.3.0-1+tabletos13.1 local [amd64])\nConf phosh'),{'phosh':('0.46.0-3',U.TARGET),'libdisplay-info3':(None,'0.3.0-1+tabletos13.1')})
    def test_forward_removals_rejected(self):
        for plan in ('Remv phosh [0.46.0-3]','Purg phoc [0.46.0-1]'):
            with self.assertRaises(RuntimeError): U.plan_ops(plan)
    def test_core_install_rejected(self):
        for n in ('libc6','systemd','libglib2.0-0t64','linux-image-amd64','gnome-control-center'):
            with self.assertRaises(RuntimeError):U.plan_ops(f'Inst {n} [1] (2 Debian [amd64])')
    def test_duplicate_rejected(self):
        with self.assertRaises(RuntimeError):U.plan_ops('Inst phosh [1] (2)\nInst phosh (2)')
    def test_unparseable_or_foreign(self):
        for line in ('Inst phosh unexpected','Inst phosh:arm64 [1] (2)','Remv phosh'):
            with self.assertRaises((ValueError,RuntimeError)):U.plan_ops(line,True)
    def test_exact_plan(self):
        expected={'phosh':('0.46',U.TARGET)}
        U.compare(expected,expected)
        for plan in ({},{'phosh':('0.46','0.59')},{**expected,'libdrm2':('1','2')}):
            with self.assertRaises(RuntimeError):U.compare(plan,expected)
    def test_rollback_only_exact_allowed_removal(self):
        self.assertEqual(U.plan_ops('Inst phosh [0.59] (0.46)\nRemv libdisplay-info3 [0.3]',True),{'phosh':('0.59','0.46'),'libdisplay-info3':('0.3',None)})
        with self.assertRaises(RuntimeError):U.plan_ops('Remv libc6 [2.41]',True)
    def test_baseline_mismatch(self):
        expected={'phosh':('0.46','0.59')}
        with patch.object(U,'installed',return_value={'phosh':'0.46'}):U.current_matches(expected)
        with patch.object(U,'installed',return_value={'phosh':'0.46.1'}):
            with self.assertRaises(RuntimeError):U.current_matches(expected)
    def test_apt_offline_args(self):
        data={'packages':[{'name':'phosh','old':'0.46','new':{'file':'phosh_new.deb'},'backup':{'file':'phosh_old.deb'}},{'name':'libdisplay-info3','old':None,'new':{'file':'libdisplay-info3.deb'},'backup':None}]}
        fwd=U.apt_args(Path('/tmp/bundle'),data)
        self.assertIn('--no-download',fwd);self.assertIn('--no-remove',fwd);self.assertNotIn('--allow-downgrades',fwd)
        back=U.apt_args(Path('/tmp/bundle'),data,True)
        self.assertIn('--no-download',back);self.assertIn('--allow-downgrades',back);self.assertIn('libdisplay-info3-',back)
        self.assertNotIn('--allow-unauthenticated',back)
    def test_rc3_pins_and_preflight(self):
        pins=(HERE/'sources.txt').read_text()
        self.assertIn('gmobile 0.7.5-1\n',pins)
        self.assertNotIn('gmobile 0.7.4-1',pins)
        text=(HERE/'build-backports.sh').read_text()
        self.assertLess(text.index('prefetch_sources /input/sources.txt /build /out/logs'),text.index('build_one(){'))
        self.assertEqual(text.count('apt-get source --download-only --only-source'),1)
    def test_source_preflight_missing_and_success(self):
        text=(HERE/'build-backports.sh').read_text()
        funcs=text.split('# AURORA_070_RC3_SOURCE_PREFLIGHT\n',1)[1].split('# END_AURORA_070_RC3_SOURCE_PREFLIGHT',1)[0]
        # Exercise the actual Bash functions, but never access APT or the network.
        stub=r'''chown(){ :; }
runuser(){
    [[ ${*:1:7} == '-u builder -- apt-get source --download-only --only-source' ]] || return 8
    case "${@: -1}" in
      missing=*) echo 'source missing' >&2; return 100;;
      nodsc=*) return 0;;
      *) printf 'test source\n' > fixture.dsc;;
    esac
}
'''
        for pins,success in [('a 1\nb 2\n',True),('missing 1\nb 2\n',False),('nodsc 1\nb 2\n',False),('a 1\na 2\n',False),('',False),('../x 1\n',False)]:
            with self.subTest(pins=pins),tempfile.TemporaryDirectory() as d:
                root=Path(d); (root/'build').mkdir(); (root/'logs').mkdir(); (root/'pins').write_text(pins)
                script='set -Eeuo pipefail\n'+stub+funcs+'\nprefetch_sources "$1/pins" "$1/build" "$1/logs"\n'
                p=subprocess.run(['bash','-c',script,'test',d],capture_output=True,text=True)
                self.assertEqual(p.returncode==0,success,p.stdout+p.stderr)
                if 'b 2' in pins: self.assertTrue((root/'build/b/fixture.dsc').is_file(),p.stdout+p.stderr)
                if 'missing' in pins: self.assertIn('source missing',(root/'logs/source-missing.log').read_text())
    def test_rc4_xkb_build_transaction(self):
        text=(HERE/'build-backports.sh').read_text()
        funcs=text.split('# AURORA_070_RC4_XKB_COHERENCE\n',1)[1].split('# END_AURORA_070_RC4_XKB_COHERENCE',1)[0]
        # Execute the actual Bash helper using fake apt/dpkg commands.
        stub=r'''apt-cache(){ :; }
apt-get(){
    printf 'APT %s\n' "$*"
    [[ $* == *--no-remove* ]] || return 90
    [[ $* == *libxkbregistry-dev=1.13.1-1~bpo13+1* ]] || return 91
    [[ $* == *libxkbcommon-x11-dev=1.13.1-1~bpo13+1* ]] || return 92
    [[ $* == *libxkbcommon0=1.13.1-1~bpo13+1* ]] || return 93
    if [[ $1 == -s && ${FAIL_SIM:-0} == 1 ]]; then return 100; fi
    if [[ $1 == -y && ${FAIL_INSTALL:-0} == 1 ]]; then return 101; fi
    return 0
}
dpkg-query(){
    if [[ ${BAD_VERSION:-0} == 1 && ${@: -1} == libxkbregistry0 ]]; then printf '1.7.0-2'; else printf '1.13.1-1~bpo13+1'; fi
}
'''
        for opts,success in [('',True),('FAIL_SIM=1;',False),('FAIL_INSTALL=1;',False),('BAD_VERSION=1;',False)]:
            with self.subTest(opts=opts):
                script='set -Eeuo pipefail\n'+stub+funcs+'\n'+opts+' install_xkb_family "$XKB_VERSION"\n'
                p=subprocess.run(['bash','-c',script],capture_output=True,text=True)
                self.assertEqual(p.returncode==0,success,p.stdout+p.stderr)
                if opts=='FAIL_SIM=1;':self.assertNotIn('APT -y',p.stdout)
                if success:
                    self.assertIn('PASS: coherent Debian backports XKB family',p.stdout)
                    self.assertIn('APT -s',p.stdout);self.assertIn('APT -y',p.stdout)
        self.assertIn("XKB_VERSION='"+U.XKB_BACKPORT_VERSION+"'",text)
        self.assertLess(text.index('install_xkb_family "$XKB_VERSION"'),text.index('build_one(){'))
    def test_rc4_xkb_runtime_only(self):
        expected={'libxkbcommon0','libxkbcommon-x11-0','libxkbregistry0'}
        targets=U.xkb_targets({'libxkbcommon0':'1.7.0-2','libxkbcommon-dev':'1.7.0-2','libc6':'2.41'})
        self.assertEqual(set(targets),expected)
        self.assertEqual(set(targets.values()),{U.XKB_BACKPORT_VERSION})
        self.assertTrue(all(U.allowed(n) for n in targets))
        self.assertEqual(set(U.xkb_targets({'libxkbcommon-tools':'1.7.0-2'})),expected|{'libxkbcommon-tools'})
    def test_rc4_xkb_resolved_plan(self):
        targets=U.xkb_targets({});old={n:'1.7.0-2' for n in targets}
        ops={n:(old[n],v) for n,v in targets.items()}
        U.verify_xkb_plan(old,targets,ops)
        U.verify_xkb_plan(targets,targets,{})
        for bad in ({},{**ops,'libxkbregistry0':('1.7.0-2','1.7.0-2')},{**ops,'libxkbregistry0':('1.7.0-2',None)}):
            with self.assertRaises(RuntimeError):U.verify_xkb_plan(old,targets,bad)
    def test_rc5_wayland_protocol_api(self):
        text=(HERE/'build-backports.sh').read_text()
        pins=(HERE/'sources.txt').read_text().splitlines()
        self.assertIn('wayland-protocols 1.50-1',pins)
        self.assertLess(pins.index('wayland-protocols 1.50-1'),pins.index('phoc 0.59.0-1'))
        self.assertLess(pins.index('wayland-protocols 1.50-1'),pins.index('phosh 0.59.0-1'))
        funcs=text.split('# AURORA_070_RC5_WAYLAND_PROTOCOLS\n',1)[1].split('# END_AURORA_070_RC5_WAYLAND_PROTOCOLS',1)[0]
        # Fake APT and scanner; exercise the real build helper and fail closed.
        stub=r'''apt-get(){
  [[ $* == *--no-remove* && $* == *wayland-protocols=1.50-1+tabletos13.1* ]] || return 90
  if [[ $1 == -s && ${FAIL_SIM:-0} == 1 ]]; then return 91; fi
  if [[ $1 == -y && ${FAIL_INSTALL:-0} == 1 ]]; then return 92; fi
  return 0
}
dpkg-query(){ if [[ ${BAD_VERSION:-0} == 1 ]]; then printf 1.47; else printf 1.50-1+tabletos13.1; fi; }
pkg-config(){ if [[ $1 == --modversion ]]; then printf 1.50; else printf '%s' "$FAKE_ROOT"; fi; }
wayland-scanner(){
  [[ $1 == server-header && -r $2 ]] || return 93
  cp "$FAKE_ROOT/header" "$3"
}
'''
        # Build a representative generated header, then remove a required token.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); xml=root/'unstable/text-input/text-input-unstable-v3.xml'
            xml.parent.mkdir(parents=True); xml.write_text('<protocol/>')
            tokens=['enum zwp_text_input_v3_action','ZWP_TEXT_INPUT_V3_ACTION_NONE','ZWP_TEXT_INPUT_V3_ACTION_SUBMIT','ZWP_TEXT_INPUT_V3_ERROR_INVALID_ACTION','ZWP_TEXT_INPUT_V3_ACTION_SINCE_VERSION','ZWP_TEXT_INPUT_V3_LANGUAGE_SINCE_VERSION','ZWP_TEXT_INPUT_V3_PREEDIT_HINT_SINCE_VERSION','enum zwp_text_input_v3_preedit_hint','zwp_text_input_v3_send_action','zwp_text_input_v3_send_language','zwp_text_input_v3_send_preedit_hint','(*show_input_panel)','(*hide_input_panel)','(*set_available_actions)']
            for opts,success in [('',True),('BAD_VERSION=1;',False),('FAIL_SIM=1;',False),('FAIL_INSTALL=1;',False),('missing',False)]:
                with self.subTest(opts=opts):
                    (root/'header').write_text('\n'.join(tokens[:-1] if opts=='missing' else tokens))
                    script='set -Eeuo pipefail\nFAKE_ROOT=$1\n'+stub+funcs+'\n'+('' if opts=='missing' else opts)+' install_wayland_protocols\n'
                    result=subprocess.run(['bash','-c',script,'test',d],capture_output=True,text=True)
                    self.assertEqual(result.returncode==0,success,result.stdout+result.stderr)
                    if success: self.assertIn('PASS: wayland-protocols',result.stdout)
    def test_rc6_pidfd_compat(self):
        s=(HERE/'build-backports.sh').read_text()
        self.assertLess(s.index('verify_pidfd_getpid 2>&1'),s.index('prefetch_sources /input/sources.txt /build /out/logs'))
        self.assertLess(s.index('python3 /input/patch-wlls.py'),s.index('dpkg-buildpackage -us -uc -b'))
        self.assertIn('wlls-backport.patch',s)
        self.assertIn('if [[ $package == phoc ]]; then',s)
        self.assertIn('cc -std=gnu11 -Wall -Wextra -Werror',s)
        p=subprocess.run([sys.executable,str(HERE/'patch-wlls.py'),'--self-test'],capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
    def test_rc7_gcr_alias_exact_and_version_preserved(self):
        text=(HERE/'build-backports.sh').read_text()
        funcs=text.split('# AURORA_070_RC7_GCR_COMPAT\n',1)[1].split('# END_AURORA_070_RC7_GCR_COMPAT',1)[0]
        stub=r'''apt-cache(){
  [[ $* == 'show libgcr-3-dev' ]] || return 90
  if [[ ${MISSING_PACKAGE:-0} == 1 ]]; then return 91; fi
  printf 'Package: libgcr-3-dev\nVersion: 3.41.2-3\n'
}
'''
        control='Source: phosh\nBuild-Depends: libgtk-3-dev, gir1.2-gcr-3-dev (>= 3.28),\n gir1.2-gcr-3-dev:any, gir1.2-gcr-3-dev-extra\n\nPackage: gir1.2-phosh-0-dev\nDepends: gir1.2-gcr-3-dev, ${misc:Depends}\n'
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'control'
            for opts,contents,success in [('',control,True),('MISSING_PACKAGE=1;',control,False),('', 'Source: phosh\nBuild-Depends: gir1.2-gcr-3-dev-extra\n',False)]:
                with self.subTest(opts=opts,success=success):
                    p.write_text(contents)
                    script='set -Eeuo pipefail\n'+stub+funcs+'\n'+opts+' patch_phosh_gcr_control "$1"\n'
                    result=subprocess.run(['bash','-c',script,'test',str(p)],capture_output=True,text=True)
                    self.assertEqual(result.returncode==0,success,result.stdout+result.stderr)
                    if success:
                        self.assertEqual(p.read_text(),control.replace('gir1.2-gcr-3-dev (','libgcr-3-dev (').replace('gir1.2-gcr-3-dev:any','libgcr-3-dev:any').replace('gir1.2-gcr-3-dev,','libgcr-3-dev,'))
                        self.assertIn('PASS: Phosh GCR package alias replaced (3 exact tokens)',result.stdout)
                        self.assertIn('--- a/debian/control',result.stdout)
                    else:self.assertEqual(p.read_text(),contents)
    def test_rc7_gcr_real_api_gate(self):
        text=(HERE/'build-backports.sh').read_text()
        funcs=text.split('# AURORA_070_RC7_GCR_COMPAT\n',1)[1].split('# END_AURORA_070_RC7_GCR_COMPAT',1)[0]
        stub=r'''dpkg-query(){
  case "$1" in
    -W) if [[ $2 == *Status* ]]; then
          if [[ ${BAD_STATUS:-0} == 1 ]]; then printf 'not-installed'; else printf installed; fi
        else printf 3.41.2-3; fi;;
    -L) printf '%s/Gcr-3.gir\n' "$FAKE_ROOT"; [[ ${BAD_OWNER:-0} == 1 ]] || printf '%s/GcrUi-3.gir\n' "$FAKE_ROOT"; return 0;;
    *) return 90;;
  esac
}
pkg-config(){
  [[ $2 == gcr-3 ]] || return 91
  [[ ${BAD_PC:-0} != 1 ]] || return 92
  if [[ $1 == --modversion ]]; then printf 3.41.2; fi
  return 0
}
'''
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for opts,success in [('',True),('BAD_STATUS=1;',False),('BAD_PC=1;',False),('BAD_OWNER=1;',False),('missing',False)]:
                with self.subTest(opts=opts):
                    (root/'Gcr-3.gir').write_text('<repository/>')
                    p=root/'GcrUi-3.gir';p.write_text('<repository/>')
                    if opts=='missing':p.unlink()
                    script='set -Eeuo pipefail\nFAKE_ROOT=$1\n'+stub+funcs+'\n'+('' if opts=='missing' else opts)+' verify_phosh_gcr "$1"\n'
                    result=subprocess.run(['bash','-c',script,'test',d],capture_output=True,text=True)
                    self.assertEqual(result.returncode==0,success,result.stdout+result.stderr)
                    if success:self.assertIn('PASS: libgcr-3-dev',result.stdout)
    def test_rc7_only_phosh_dependency_metadata_and_gate_order(self):
        s=(HERE/'build-backports.sh').read_text()
        self.assertIn('if [[ $package == phosh ]]; then\n    [[ $version == 0.59.0-1 ]]\n    patch_phosh_gcr_control debian/control',s)
        self.assertLess(s.index('patch_phosh_gcr_control debian/control'),s.index('apt-get -s --no-install-recommends --no-remove build-dep ./'))
        self.assertLess(s.index('apt-get -y --no-install-recommends --no-remove build-dep ./'),s.index('verify_phosh_gcr 2>&1'))
        self.assertLess(s.index('verify_phosh_gcr 2>&1'),s.index('dpkg-buildpackage -us -uc -b'))
        self.assertIn('AURORA_070_RC6_PIDFD_COMPAT',s)
        self.assertIn('AURORA_070_RC5_WAYLAND_PROTOCOLS',s)
    def test_rc8_dconf_build_family(self):
        s=(HERE/'build-backports.sh').read_text()
        funcs=s.split('# AURORA_070_RC8_DCONF_BACKPORT\n',1)[1].split('# END_AURORA_070_RC8_DCONF_BACKPORT',1)[0]
        stub=r'''apt-get(){
  [[ $* == *--no-remove* ]] || return 90
  for p in libdconf1 libdconf-dev dconf-gsettings-backend dconf-service dconf-cli; do
    [[ " $* " == *" $p=51.0-2+tabletos13.1 "* ]] || return 91
  done
  if [[ $1 == -s && ${FAIL_SIM:-0} == 1 ]]; then return 92; fi
  if [[ $1 == -y && ${FAIL_INSTALL:-0} == 1 ]]; then return 93; fi
  return 0
}
dpkg-query(){
  if [[ ${BAD_PKG:-0} == 1 && $3 == dconf-service ]]; then printf 'installed 0.40.0-5';
  else printf 'installed 51.0-2+tabletos13.1'; fi
}
pkg-config(){
  case "$1" in
    --modversion) if [[ ${BAD_PC:-0} == 1 ]]; then printf 0.40.0; else printf 51.0; fi;;
    --atleast-version=0.49) [[ ${BAD_API:-0} != 1 && $2 == dconf ]];;
    *) return 94;;
  esac
}
'''
        for opts,success in [('',True),('FAIL_SIM=1;',False),('FAIL_INSTALL=1;',False),('BAD_PKG=1;',False),('BAD_PC=1;',False),('BAD_API=1;',False)]:
            with self.subTest(opts=opts):
                result=subprocess.run(['bash','-c','set -Eeuo pipefail\n'+stub+funcs+'\n'+opts+' install_dconf_family\n'],capture_output=True,text=True)
                self.assertEqual(result.returncode==0,success,result.stdout+result.stderr)
                if success:self.assertIn('PASS: DConf 51.0',result.stdout)
    def test_rc8_phosh_dependency_matrix_reports_all_failures(self):
        s=(HERE/'build-backports.sh').read_text()
        funcs=s.split('# AURORA_070_RC8_DCONF_BACKPORT\n',1)[1].split('# END_AURORA_070_RC8_DCONF_BACKPORT',1)[0]
        stub=r'''pkg-config(){
  if [[ $1 == --modversion ]]; then
    case $2 in dconf) printf 51.0;; *) printf fixture;; esac
    return 0
  fi
  [[ $1 == --exists ]] || return 90
  if [[ ${FAIL_DEPS:-0} == 1 && ( $2 == 'dconf >= 0.49' || $2 == 'libsoup-3.0 >= 3.6' ) ]]; then return 1; fi
  return 0
}
'''
        for opts,success in [('',True),('FAIL_DEPS=1;',False)]:
            result=subprocess.run(['bash','-c','set -Eeuo pipefail\n'+stub+funcs+'\n'+opts+' verify_phosh_pkgconfig\n'],capture_output=True,text=True)
            self.assertEqual(result.returncode==0,success,result.stdout+result.stderr)
            self.assertIn('PASS: gtk4 >= 4.12',result.stdout)
            if not success:
                self.assertIn('FAIL: dconf >= 0.49',result.stderr)
                self.assertIn('FAIL: libsoup-3.0 >= 3.6',result.stderr)
    def test_rc8_dconf_runtime_allowlist_and_plan(self):
        required={'libdconf1','dconf-service','dconf-gsettings-backend'}
        self.assertEqual(set(U.DCONF_RUNTIME_REQUIRED),required)
        for n in required|{'dconf-cli'}:self.assertTrue(U.allowed(n),n)
        for n in ('libdconf-dev','libdconf-doc','libdconf1-dbgsym','dconf-editor','dconf-fake','libglib2.0-0t64','systemd'):
            self.assertFalse(U.allowed(n),n)
        baseline={n:'0.40.0-5' for n in required|{'dconf-cli'}}
        targets=U.dconf_targets(baseline)
        ops={n:(baseline[n],v) for n,v in targets.items()}
        U.verify_dconf_plan(baseline,ops)
        U.verify_dconf_plan(targets,{})
        self.assertEqual(set(U.dconf_targets({})),required)
        for bad in ({},{**ops,'dconf-service':('0.40.0-5','0.40.0-5')},{**ops,'libdconf1':('0.40.0-5',None)}):
            with self.assertRaises(RuntimeError):U.verify_dconf_plan(baseline,bad)
        # Adding an optional sibling also has to be the exact source rebuild.
        with self.assertRaises(RuntimeError):U.verify_dconf_plan({n:targets[n] for n in required},{'dconf-cli':(None,'0.40.0-5')})
        parsed=U.plan_ops('Inst libdconf1 [0.40.0-5] (51.0-2+tabletos13.1 local [amd64])')
        self.assertEqual(parsed,{'libdconf1':('0.40.0-5',U.DCONF_BACKPORT_VERSION)})
    def test_rc8_wiring_and_unchanged_requirements(self):
        pins=(HERE/'sources.txt').read_text().splitlines();s=(HERE/'build-backports.sh').read_text();u=(HERE/'phosh-update.py').read_text()
        self.assertLess(pins.index('dconf 51.0-2'),pins.index('phosh 0.59.0-1'))
        self.assertIn('install_dconf_family 2>&1 | tee /out/logs/dconf-family.log',s)
        self.assertIn('verify_dconf_family 2>&1 | tee /out/logs/phosh-dconf-api.log',s)
        self.assertLess(s.index('apt-get -y --no-install-recommends --no-remove build-dep ./'),s.index('verify_phosh_pkgconfig 2>&1'))
        self.assertLess(s.index('verify_phosh_pkgconfig 2>&1'),s.index('dpkg-buildpackage -us -uc -b'))
        self.assertIn('verify_dconf_plan(baseline,ops)',u)
        self.assertIn('verify_dconf_plan(installed(),expected)',u)
        self.assertIn('verify_dconf_plan(installed(),{})',u)
        self.assertIn('Missing exact DConf source rebuild',u)
        self.assertIn('download(n,old,bundle/\'old\') if old else None',u)
        self.assertNotIn('sed -i.*0.49',s)
    def test_rc9_gnome_packaging_tools(self):
        s=(HERE/'build-backports.sh').read_text()
        funcs=s.split('# AURORA_070_RC9_GNOME_PACKAGING\n',1)[1].split('# END_AURORA_070_RC9_GNOME_PACKAGING',1)[0]
        stub=r'''apt-get(){
  [[ $* == *--no-install-recommends* && $* == *--no-remove* && $* == *gnome-pkg-tools=0.22.13+tabletos13.1* ]] || return 90
  if [[ $1 == -s && ${FAIL_SIM:-0} == 1 ]]; then return 91; fi
  if [[ $1 == -y && ${FAIL_INSTALL:-0} == 1 ]]; then return 92; fi
  return 0
}
dpkg-query(){
  [[ $3 == gnome-pkg-tools ]] || return 93
  if [[ ${OLD_VERSION:-0} == 1 ]]; then printf 'installed 0.22.10';
  elif [[ ${NOT_INSTALLED:-0} == 1 ]]; then printf 'unpacked 0.22.13+tabletos13.1';
  else printf 'installed 0.22.13+tabletos13.1'; fi
}
'''
        for opts,success in [('',True),('FAIL_SIM=1;',False),('FAIL_INSTALL=1;',False),('OLD_VERSION=1;',False),('NOT_INSTALLED=1;',False)]:
            with self.subTest(opts=opts):
                result=subprocess.run(['bash','-c','set -Eeuo pipefail\n'+stub+funcs+'\n'+opts+' install_gnome_packaging_tools\n'],capture_output=True,text=True)
                self.assertEqual(result.returncode==0,success,result.stdout+result.stderr)
                if success:self.assertIn('PASS: CI-only gnome-pkg-tools',result.stdout)

    def test_rc9_dconf_clean_sequence(self):
        s=(HERE/'build-backports.sh').read_text()
        funcs=s.split('# AURORA_070_RC9_GNOME_PACKAGING\n',1)[1].split('# END_AURORA_070_RC9_GNOME_PACKAGING',1)[0]
        stub=r'''DEB_BUILD_OPTIONS=nocheck
DEB_BUILD_PROFILES=nocheck
dpkg-query(){ printf 'installed 0.22.13+tabletos13.1'; }
runuser(){
  [[ $* == '-u builder -- env DEB_BUILD_OPTIONS=nocheck DEB_BUILD_PROFILES=nocheck dh clean --no-act' ]] || return 91
  case ${PLAN:-ok} in
    ok) printf '   dh_auto_clean\n   dh_clean\n';;
    obsolete) printf '   dh_gnome_clean\n   dh_clean\n';;
    missing) printf '   dh_auto_clean\n';;
    error) printf 'fixture error\n'; return 92;;
  esac
}
'''
        for plan,success in [('ok',True),('obsolete',False),('missing',False),('error',False)]:
            with self.subTest(plan=plan):
                result=subprocess.run(['bash','-c','set -Eeuo pipefail\n'+stub+funcs+'\nPLAN='+plan+'; verify_dconf_clean_sequence\n'],capture_output=True,text=True)
                self.assertEqual(result.returncode==0,success,result.stdout+result.stderr)
                if success:self.assertIn('PASS: DConf clean sequence',result.stdout)

    def test_rc9_build_only_wiring(self):
        pins=(HERE/'sources.txt').read_text().splitlines();s=(HERE/'build-backports.sh').read_text()
        self.assertEqual(pins.count('gnome-pkg-tools 0.22.13'),1)
        self.assertLess(pins.index('gnome-pkg-tools 0.22.13'),pins.index('dconf 51.0-2'))
        self.assertIn('install_gnome_packaging_tools 2>&1 | tee /out/logs/gnome-packaging-tools.log',s)
        self.assertLess(s.index('apt-get -y --no-install-recommends --no-remove build-dep ./'),s.index('verify_dconf_clean_sequence 2>&1'))
        self.assertLess(s.index('verify_dconf_clean_sequence 2>&1'),s.index('dpkg-buildpackage -us -uc -b'))
        self.assertFalse(U.allowed('gnome-pkg-tools'))
        self.assertFalse(U.allowed('debhelper'))
        self.assertFalse(U.allowed('libdconf-dev'))
    def test_no_testing_binary_source(self):
        s=(HERE/'build-backports.sh').read_text();self.assertIn('Types: deb-src\nURIs: https://deb.debian.org/debian\nSuites: forky sid',s)
        self.assertNotIn('Types: deb\nURIs: https://deb.debian.org/debian\nSuites: forky',s)
        self.assertIn('phosh 0.59.0-1',(HERE/'sources.txt').read_text());self.assertIn('phoc 0.59.0-1',(HERE/'sources.txt').read_text())
    def test_no_boot_writes_in_installer(self):
        s=(HERE/'phosh-update.py').read_text()
        for n in ('mkfs.','grub-install','efibootmgr','update-initramfs','apt-get dist-upgrade','apt-get autoremove'):
            self.assertNotIn(n,s)
    def test_lab_only_regular_image(self):
        s=(HERE/'lab-image.sh').read_text();self.assertIn('[[ -f $image && ! -L $2',s);self.assertIn('losetup --find --show --partscan "$image"',s)
        self.assertIn('cmp "$out/boot.before" "$out/boot.after"',s)

# AURORA_070_RC11_APT_NO_REMOVE
class RC12DesktopFamily(unittest.TestCase):
    def test_exact_family_and_core_protection(self):
        self.assertTrue(all(U.allowed(n) for n in U.RC12_REQUIRED))
        for n in ('systemd','libc6','libglib2.0-0t64','gnome-control-center',
                  'phosh-core','squeekboard','libgtk-4-1','libgtk-4-dev',
                  'libpms-dev','phosh-osk-stevia-dbgsym'):
            self.assertFalse(U.allowed(n),n)
        U.require_rc12_targets(dict(U.RC12_REQUIRED))
        for n in U.RC12_REQUIRED:
            targets=dict(U.RC12_REQUIRED); targets.pop(n)
            with self.assertRaisesRegex(RuntimeError,'Missing exact RC12'):
                U.require_rc12_targets(targets)
        targets=dict(U.RC12_REQUIRED); targets['phosh-mobile-settings']='0.46.0-1'
        with self.assertRaises(RuntimeError):U.require_rc12_targets(targets)

    def test_no_removal_even_for_new_family(self):
        for n in ('phosh-mobile-settings','xdg-desktop-portal-phosh','gnome-settings-daemon',
                  'gnome-control-center','phosh-core','squeekboard'):
            with self.assertRaises(RuntimeError):U.plan_ops('Remv '+n+' [1]')
        self.assertEqual(U.plan_ops('Inst libpms-1.0-0 (0.59.0-1+tabletos13.1 local [amd64])'),
                         {'libpms-1.0-0':(None,U.TARGET)})

    def test_preflight_before_any_compilation(self):
        source=(HERE/'build-backports.sh').read_text()
        self.assertLess(source.index('dependency-preflight.py /input/sources.txt'),source.index('build_one(){'))
        pins=(HERE/'sources.txt').read_text()
        for n in ('gnome-settings-daemon','phosh-osk-stevia',
                  'phosh-mobile-settings','libnotify','cellbroadcastd'):
            self.assertIn(n+' ',pins)
        self.assertLess(pins.index('phosh-osk-stevia '),pins.index('phosh-mobile-settings '))
        actual_pins={line.split()[0] for line in pins.splitlines() if line.strip() and not line.lstrip().startswith('#')}
        self.assertNotIn('phosh-file-selector',actual_pins)
        self.assertNotIn('xdg-desktop-portal-phosh',actual_pins)


class NoRemovalSolver(unittest.TestCase):
    def setUp(self):
        self.baseline={'phosh':'0.46','phoc':'0.46','squeekboard':'1.0'}
        self.targets={'phosh':U.TARGET,'phoc':U.TARGET}
        self.good='Inst phosh [0.46] ('+U.TARGET+')\nInst phoc [0.46] ('+U.TARGET+')\n'
        self.removal='Remv squeekboard [1.0]\n'+self.good
        self.expected={'phosh':('0.46',U.TARGET),'phoc':('0.46',U.TARGET)}

    def test_strict_primary_success(self):
        with patch.object(U,'lab_apt_probe',return_value=(0,self.good)) as probe:
            self.assertEqual(U.resolve_assembly_plan(self.baseline,self.targets),self.expected)
            probe.assert_called_once_with(self.targets,None,True,None)

    def test_strict_alternative_solver(self):
        with patch.object(U,'lab_apt_probe',side_effect=[(100,''),(0,self.good)]) as probe:
            self.assertEqual(U.resolve_assembly_plan(self.baseline,self.targets),self.expected)
            self.assertEqual(probe.call_args.args,(self.targets,'3.0',True,None))

    def test_diagnostic_never_accepted_and_keep_retry(self):
        with patch.object(U,'lab_apt_probe',side_effect=[(100,'')]*3+[(0,self.removal),(0,self.good)]) as probe:
            self.assertEqual(U.resolve_assembly_plan(self.baseline,self.targets),self.expected)
            self.assertEqual(probe.call_args.args,(self.targets,'3.0',True,{'squeekboard':'1.0'}))
            self.assertEqual(probe.call_args_list[3].args,(self.targets,'3.0',False))

    def test_removal_even_if_solver_reports_success_is_rejected(self):
        with patch.object(U,'lab_apt_probe',return_value=(0,self.removal)),patch.object(U,'report_apt_conflicts') as report:
            with self.assertRaisesRegex(RuntimeError,'No approved removal-free'):
                U.resolve_assembly_plan(self.baseline,self.targets)
            report.assert_called_once_with({'squeekboard'},self.baseline,self.targets)

    def test_no_relaxation_of_package_allowlist(self):
        for extra in ('Remv squeekboard [1.0]','Purg phoc [0.46]', 'Inst systemd [1] (2)', 'Inst phosh:arm64 [1] (2)'):
            with self.assertRaises((RuntimeError,ValueError)):
                U.checked_assembly_plan(self.good+extra,self.baseline,self.targets)
        with self.assertRaises(RuntimeError):U.checked_assembly_plan('Inst phosh [0.46] ('+U.TARGET+')',self.baseline,self.targets)
        with self.assertRaises(RuntimeError):U.checked_assembly_plan(self.good.replace('[0.46]','[0.45]'),self.baseline,self.targets)

    def test_all_probes_are_simulations(self):
        fake=subprocess.CompletedProcess([],0,stdout='fixture plan')
        with patch.object(U.subprocess,'run',return_value=fake) as run:
            for strict in (True,False):
                U.lab_apt_probe(self.targets,'3.0',strict)
                args=run.call_args.args[0]
                self.assertEqual(args[:2],[U.APT,'-s'])
                self.assertEqual('--no-remove' in args,strict)
                self.assertNotIn('-y',args)
                self.assertIn('install',args)
            with self.assertRaises(ValueError):U.lab_apt_probe({'phosh;bad':'1'})
            with self.assertRaises(ValueError):U.lab_apt_probe(self.targets,'--danger')

    def test_forward_install_contract_unchanged(self):
        self.assertIn('--no-remove',U.apt_args(Path('/tmp/bundle'),{'packages':[]}))
        self.assertEqual(U.diagnostic_removals('Remv squeekboard [1.0]\nRemv foo:arm64 [2]'),{'squeekboard'})

class Bundle(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
        (self.p/'new').mkdir();(self.p/'old').mkdir();self.entries=[];self.fake={}
        for n in ('phosh','phoc'):
            new=self.item('new',n,U.TARGET);old=self.item('old',n,'0.46.0-1')
            self.entries.append({'name':n,'old':old['version'],'new':new,'backup':old})
        self.data={'schema':1,'channel':'phosh-070-rc','target':U.TARGET,'packages':self.entries}
        self.save()
        self.patcher=patch.object(U,'deb_fields',side_effect=lambda p:self.fake[str(p)]);self.patcher.start();self.addCleanup(self.patcher.stop)
    def item(self,sub,n,v):
        file=n+'_'+v+'_amd64.deb';p=self.p/sub/file;p.write_bytes((n+v).encode());self.fake[str(p)]=(n,v,'amd64')
        return {'file':file,'name':n,'version':v,'arch':'amd64','size':p.stat().st_size,'sha256':U.sha(p)}
    def save(self,mark=True):
        p=self.p/'manifest.json';p.write_text(json.dumps(self.data))
        if mark:(self.p/'VM-PASSED.json').write_text(json.dumps({'result':'PASS','target':U.TARGET,'manifest_sha256':U.sha(p)}))
    def test_valid(self):
        _,ops,total=U.read_manifest(self.p);self.assertEqual(set(ops),{'phosh','phoc'});self.assertGreater(total,0)
    def test_tamper(self):
        (self.p/'new'/self.entries[0]['new']['file']).write_bytes(b'tampered')
        with self.assertRaises(ValueError):U.read_manifest(self.p)
    def test_no_vm_marker(self):
        (self.p/'VM-PASSED.json').unlink()
        with self.assertRaises(OSError):U.read_manifest(self.p)
        U.read_manifest(self.p,False)
    def test_gate_digest(self):
        self.data['something']='changed';self.save(False)
        with self.assertRaises(ValueError):U.read_manifest(self.p)
    def test_missing_old(self):
        self.entries[0]['backup']=None;self.save()
        with self.assertRaises(ValueError):U.read_manifest(self.p)
    def test_wrong_version(self):
        self.entries.pop();self.save()
        with self.assertRaises(ValueError):U.read_manifest(self.p)
    def test_path_traversal(self):
        self.entries[0]['new']['file']='../outside.deb';self.save()
        with self.assertRaises(ValueError):U.read_manifest(self.p)
    def test_unapproved_pkg(self):
        self.entries[0]['name']='systemd';self.save()
        with self.assertRaises(ValueError):U.read_manifest(self.p)
    def test_duplicate(self):
        self.entries.append(self.entries[0]);self.save()
        with self.assertRaises(ValueError):U.read_manifest(self.p)
    def test_symlink(self):
        p=self.p/'new'/self.entries[0]['new']['file'];q=self.p/'other';p.rename(q)
        try:p.symlink_to(q)
        except OSError:self.skipTest('Filesystem has no symlink support')
        with self.assertRaises(ValueError):U.read_manifest(self.p)

class RealDeb(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('dpkg-deb') and '--portable' not in sys.argv,'Linux DEB tools required')
    def test_real_deb_inspection_and_essential_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);tree=p/'tree';(tree/'DEBIAN').mkdir(parents=True)
            control=tree/'DEBIAN/control';deb=p/'phosh_test_amd64.deb'
            common='Package: phosh\nVersion: '+U.TARGET+'\nArchitecture: amd64\nMaintainer: Test <test@example.org>\nDescription: fixture only\n'
            control.write_text(common);subprocess.run(['dpkg-deb','--build',str(tree),str(deb)],check=True,stdout=subprocess.DEVNULL)
            self.assertEqual(U.metadata(deb)['version'],U.TARGET)
            control.write_text(common+'Essential: yes\n');subprocess.run(['dpkg-deb','--build',str(tree),str(deb)],check=True,stdout=subprocess.DEVNULL)
            with self.assertRaises(ValueError):U.metadata(deb)

if __name__=='__main__':
    if '--portable' in sys.argv:sys.argv.remove('--portable');RealDeb.test_real_deb_inspection_and_essential_rejection=unittest.skip('Portable Termux mode')(RealDeb.test_real_deb_inspection_and_essential_rejection)
    unittest.main(verbosity=2)
