#!/usr/bin/env python3
"""Derive a separate native Aurora laboratory from the existing audited Forky workflow."""
from pathlib import Path
import argparse
import os
import shutil

MARK='Aurora Shell 0.8.0-dev2 native app grid ready'
PERF='devices/lenovo-miix-300-10iby/performance'
WORKFLOW='.github/workflows/build-aurora-native-lab.yml'
HEADER='''name: Build TabletOS Aurora Native 0.8.0-dev2 (lab only)
run-name: "Aurora Native 0.8.0-dev2 / build #${{ github.run_number }} / ${{ github.sha }}"
on:
  push:
    paths:
      - 'tools/aurora-shell/**'
      - '.github/workflows/build-aurora-native-lab.yml'
  workflow_dispatch:
    inputs:
      force_kernel:
        description: Bypass exact kernel cache
        type: boolean
        default: false
      keep_failed_image:
        description: Retain failed image for diagnostic retest
        type: boolean
        default: false
permissions:
  contents: read
concurrency:
  group: tabletos-aurora-native-lab-${{ github.ref }}
  cancel-in-progress: false
jobs:
  aurora-native:
    runs-on: ubuntu-24.04
    timeout-minutes: 120
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - name: Validate native source transformations and laboratory contract
        run: |
          python3 tools/aurora-shell/test-aurora.py --repository
          python3 tools/aurora-shell/test-experience.py --require-cc
          python3 tools/aurora-shell/live-menu/test-menu.py
          python3 tools/aurora-shell/live-menu/install.py --self-test
      - name: Rebuild signed Debian Phosh source with native Aurora changes
        run: |
          mkdir -p "$RUNNER_TEMP/aurora-native"
          set -o pipefail
          docker run --rm --platform linux/amd64 --env TABLETOS_AURORA_CI=yes \\
            --mount "type=bind,source=$GITHUB_WORKSPACE/tools/aurora-shell,target=/input,readonly" \\
            --mount "type=bind,source=$RUNNER_TEMP/aurora-native,target=/out" \\
            debian:forky-slim bash /input/build-native.sh 2>&1 | tee "$RUNNER_TEMP/aurora-native-console.log"
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: aurora-native-build-logs-${{ github.run_id }}
          path: |
            ${{ runner.temp }}/aurora-native/logs/
            ${{ runner.temp }}/aurora-native-console.log
          if-no-files-found: warn
          retention-days: 30
      - uses: actions/upload-artifact@v4
        with:
          name: aurora-native-packages-${{ github.run_id }}
          path: ${{ runner.temp }}/aurora-native/packages/
          if-no-files-found: error
          retention-days: 30
      - uses: actions/upload-artifact@v4
        with:
          name: aurora-native-corresponding-source-${{ github.run_id }}
          path: ${{ runner.temp }}/aurora-native/source/
          if-no-files-found: error
          retention-days: 30
'''


def once(s,old,new):
    if s.count(old)!=1:raise ValueError('Workflow anchor changed: '+repr(old[:100]))
    return s.replace(old,new,1)


def derive(src):
    if src.count('\njobs:\n')!=1 or src.count('\n  publish-preview:\n')!=1:raise ValueError('Unexpected Forky workflow shape')
    jobs=src.split('\njobs:\n',1)[1].split('\n  publish-preview:\n',1)[0].rstrip()+'\n'
    jobs=once(jobs,'  kernel:\n    runs-on:', '  kernel:\n    needs: aurora-native\n    runs-on:')
    jobs=once(jobs,'  image:\n    needs: kernel','  image:\n    needs: [kernel, aurora-native]')
    jobs=once(jobs,'          python3 tools/forky/slim-profile.py "$GITHUB_WORKSPACE"','          python3 tools/forky/slim-profile.py "$GITHUB_WORKSPACE"\n          python3 tools/aurora-shell/lab.py --prepare "$GITHUB_WORKSPACE"')
    jobs=once(jobs,'      - name: Add performance kernel alongside Debian kernel and build image','''      - uses: actions/download-artifact@v4
        with:
          name: aurora-native-packages-${{ github.run_id }}
          path: ${{ runner.temp }}/aurora-native-packages
      - name: Install native Aurora into fresh rootfs before kernel and image
        run: |
          set -o pipefail
          sudo --preserve-env=GITHUB_RUN_ID unshare --mount --propagation private bash tools/aurora-shell/install-native.sh "$RUNNER_TEMP/rootfs-miix" "$RUNNER_TEMP/aurora-native-packages" 2>&1 | tee "$RUNNER_TEMP/aurora-native-install.log"
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: aurora-native-install-log-${{ github.run_id }}
          path: ${{ runner.temp }}/aurora-native-install.log
          if-no-files-found: warn
          retention-days: 30
      - name: Add performance kernel alongside Debian kernel and build image''')
    jobs=once(jobs,'          cp "$GITHUB_WORKSPACE/tools/forky/README.md" "$RUNNER_TEMP/miix-perf-release/README-FORKY.md"','''          cp "$GITHUB_WORKSPACE/tools/forky/README.md" "$RUNNER_TEMP/miix-perf-release/README-FORKY.md"
          cp "$GITHUB_WORKSPACE/tools/aurora-shell/README.md" "$RUNNER_TEMP/miix-perf-release/README-AURORA-LAB.md"''')
    jobs=jobs.replace('miix-forky-', 'miix-aurora-native-')
    # Do NOT change the shared exact compiled-kernel cache identity.
    jobs=jobs.replace('miix-aurora-native-downloads-v1-', 'miix-forky-downloads-v1-')
    jobs=jobs.replace('TabletOS-Miix-Forky-v0.7.1-run','TabletOS-Aurora-Native-Lab-v0.8.0-dev2-run')
    for token in ('--require-gui','test-uefi.sh','test-split-boot.sh','test-refind-boot.sh','kernel-cache.py verify','test-stability.py --repository','test-app-catalog.py --repository','0.7.21','install-native.sh'):
        if token not in jobs:raise ValueError('Missing inherited gate '+token)
    if 'gh release' in jobs or 'contents: write' in jobs:raise ValueError('Lab must never publish an OTA/release')
    return HEADER+jobs


def probe(s):
    anchor=r"        printf '\nTABLETOS_GUI_OK\n'"
    if 'TABLETOS_ICON_GATE_OK' not in s:raise ValueError('Expected existing real icon gate')
    gate='''        # Compiled native Aurora, not the ordinary Phosh binary/launcher overlay.
        if [[ $(cat /usr/share/tabletos/aurora-native-version) != 0.8.0-dev2 ]] ||
           [[ $(dpkg-query -W -f='${Version}' phosh) != 0.59.0-1+tabletosaurora080.2 ]] ||
           ! journalctl -b _SYSTEMD_USER_UNIT=mobi.phosh.Shell.service --no-pager -o cat | grep -F 'Aurora Shell 0.8.0-dev2 native app grid ready' >/dev/null; then
          echo TABLETOS_AURORA_NATIVE_GATE_FAILED
          echo TABLETOS_GUI_FAILED
          exit 1
        fi
        # Runtime proof that each compiled native subsystem was instantiated.
        for marker in 'Aurora native home gestures ready' 'Aurora native window selector ready' 'Aurora native control center ready'; do
          if ! journalctl -b _SYSTEMD_USER_UNIT=mobi.phosh.Shell.service --no-pager -o cat | grep -F "$marker" >/dev/null; then
            echo "TABLETOS_GUI_FAILED: missing $marker"
            exit 1
          fi
        done
        if pgrep -u "$uid" -f '(^|[[:space:]])/usr/bin/tabletos-launcher[[:space:]]+--(home|native-gestures)([[:space:]]|$)' >/dev/null; then
          echo 'TABLETOS_GUI_FAILED: duplicate legacy launcher or gesture agent'
          exit 1
        fi
        echo TABLETOS_AURORA_NATIVE_GATE_OK
        # VM ONLY: guest desktop screenshot was captured by the inherited probe.
        # Request the genuine logind lock, never bypass credentials or unlock.
        sid=''
        while read -r candidate rest; do
          [[ -n $candidate ]] || continue
          if [[ $(loginctl show-session "$candidate" -p Name --value) == tablet && $(loginctl show-session "$candidate" -p Type --value) == wayland ]]; then
            [[ -z $sid ]] || { echo 'TABLETOS_GUI_FAILED: multiple tablet Wayland sessions'; exit 1; }
            sid=$candidate
          fi
        done < <(loginctl list-sessions --no-legend --no-pager)
        if [[ -z $sid ]] || [[ $(as_tablet gsettings get mobi.phosh.shell.lockscreen require-unlock) != true ]] || ! loginctl lock-session "$sid"; then
          echo 'TABLETOS_GUI_FAILED: could not request authenticated lock'
          exit 1
        fi
        locked=no
        for attempt in {1..15}; do
          locked=$(loginctl show-session "$sid" -p LockedHint --value)
          [[ $locked != yes ]] || break
          sleep 1
        done
        if [[ $locked != yes ]] || [[ $(as_tablet systemctl --user show -p MainPID --value mobi.phosh.Shell.service) != "$pid" ]]; then
          echo 'TABLETOS_GUI_FAILED: native lock not confirmed or shell restarted'
          exit 1
        fi
        echo TABLETOS_AURORA_LOCK_GATE_OK
        # Leave VM locked for host framebuffer capture; not an authentication test.
'''
    return once(s,anchor,gate+anchor)


def prepare(root):
    if os.environ.get('GITHUB_ACTIONS')!='true' or root.resolve()==Path('/'):raise ValueError('Disposable CI checkout only')
    p=root/PERF/'gui-probe.sh';p.write_text(probe(p.read_text()))


def generate(root):
    src=root/'.github/workflows/build-miix-forky.yml';out=root/WORKFLOW
    content=derive(src.read_text());out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists() and out.read_text()!=content:raise ValueError('Different existing lab workflow; review instead of overwriting')
    out.write_text(content)
    print('PASS: isolated native Aurora lab workflow generated')

if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--generate',type=Path);g.add_argument('--prepare',type=Path);a=p.parse_args()
    if a.generate:generate(a.generate)
    else:prepare(a.prepare)
