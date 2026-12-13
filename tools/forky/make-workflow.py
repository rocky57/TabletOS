#!/usr/bin/env python3
"""Derive a separate Forky workflow, retaining the existing audited VM gates."""
from pathlib import Path
import sys

HEADER='''name: Build TabletOS Miix Forky 0.7.1 Slim (experimental)
run-name: "Miix Forky 0.7.1 Slim / build #${{ github.run_number }} / ${{ github.sha }}"
on:
  push:
    paths:
      - 'tools/forky/**'
      - '.github/workflows/build-miix-forky.yml'
  workflow_dispatch:
    inputs:
      force_kernel:
        description: Bypass the exact compiled kernel cache
        type: boolean
        default: false
      keep_failed_image:
        description: Retain a failed image for diagnostic retest
        type: boolean
        default: false
permissions:
  contents: read
concurrency:
  group: tabletos-forky-${{ github.ref }}
  cancel-in-progress: false
'''


def once(text, old, new):
    if text.count(old)!=1: raise ValueError('Unexpected stable workflow anchor: '+repr(old[:180]))
    return text.replace(old,new,1)


def derive(src):
    # Keep the full build and publish jobs, but not the Stable retest catalogue.
    if src.count('\njobs:\n')!=1 or src.count('\n  test-existing-image:')!=1:
        raise ValueError('Unexpected Stable workflow shape')
    t=src[src.index('\njobs:\n')+1:src.index('\n  test-existing-image:')]+'\n'
    t=once(t,"    if: github.event_name != 'workflow_dispatch' || inputs.mode == 'build'\n",'')
    t=once(t,'          python3 devices/lenovo-miix-300-10iby/performance/prepare-ci.py "$GITHUB_WORKSPACE"\n          python3 devices/lenovo-miix-300-10iby/performance/prepare-package-cache.py "$GITHUB_WORKSPACE"',
        '          python3 tools/forky/test-forky.py\n          python3 tools/forky/test-slim-profile.py --repository\n          python3 tools/forky/test-stability.py --repository\n          python3 tools/forky/test-app-catalog.py --repository\n          python3 tools/forky/prepare-forky.py "$GITHUB_WORKSPACE"\n          python3 tools/forky/slim-profile.py "$GITHUB_WORKSPACE"')
    # Kernel job retains identical recipes and key for sharing compiled kernels.
    t=t.replace('miix-debian13-downloads-v1-','miix-forky-downloads-v1-')
    t=t.replace('miix-performance-kernel-${{','miix-forky-kernel-${{').replace('miix-performance-source-${{','miix-forky-source-${{')
    t=t.replace('miix-modern-ui-preview-${{','miix-forky-base-ui-preview-${{').replace('miix-performance-config-diagnostic-${{','miix-forky-config-diagnostic-${{')
    t=t.replace('miix-virtual-lab-${{','miix-forky-virtual-lab-${{').replace('miix-diagnostic-image-${{','miix-forky-diagnostic-image-${{').replace('miix-performance-boot-logs-${{','miix-forky-boot-logs-${{')
    t=t.replace('TabletOS-Miix-Performance-v0.6.6-run','TabletOS-Miix-Forky-v0.7.1-run')
    t=once(t,'          bash common/system/build-rootfs-ci.sh amd64 "$RUNNER_TEMP/rootfs-miix"', '''          set -o pipefail
          bash common/system/build-rootfs-ci.sh amd64 "$RUNNER_TEMP/rootfs-miix" 2>&1 | tee "$RUNNER_TEMP/forky-rootfs.log"
          test "$(cat "$RUNNER_TEMP/rootfs-miix/usr/share/tabletos/distribution-suite")" = forky
          test "$(cat "$RUNNER_TEMP/rootfs-miix/usr/share/tabletos/image-version")" = 0.7.1
          test "$(cat "$RUNNER_TEMP/rootfs-miix/usr/share/tabletos/shell-version")" = 0.7.21
          test "$(cat "$RUNNER_TEMP/rootfs-miix/usr/share/tabletos/build-profile")" = forky-slim-v1
          test "$(cat "$RUNNER_TEMP/rootfs-miix/usr/share/tabletos/stability-profile")" = forky-stability-0.7.20
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: miix-forky-rootfs-log-${{ github.run_id }}-${{ github.run_attempt }}
          path: ${{ runner.temp }}/forky-rootfs.log
          if-no-files-found: warn
          retention-days: 7''')
    t=once(t,'          cp kernel-config.txt "$RUNNER_TEMP/miix-perf-release/"', '''          cp kernel-config.txt packages.tsv build-info.json "$RUNNER_TEMP/miix-perf-release/"
          cp "$GITHUB_WORKSPACE/tools/forky/README.md" "$RUNNER_TEMP/miix-perf-release/README-FORKY.md"''')
    t=once(t,"assert b['imageVersion']=='0.6.6' and b['commit']", "assert b['imageVersion']=='0.7.1' and b['shellVersion']=='0.7.21' and b['commit']")
    t=once(t,'miix-performance-v0.6.6-{b[', 'miix-forky-v0.7.1-{b[')
    # Preserve the draft -> upload -> prerelease publication and GUI dependency.
    old=next((x for x in t.splitlines() if 'gh release create "$TAG"' in x),None)
    if old is None: raise ValueError('Missing draft release publication')
    t=once(t,old,'''          gh release create "$TAG" --repo "$GITHUB_REPOSITORY" --target "$GITHUB_SHA" --draft --prerelease --latest=false --title "TabletOS Miix Forky Slim v0.7.1 / build #${BUILD}.${ATTEMPT}" --notes 'Experimental fresh Debian Forky Slim image. Brave, KDE Connect, native Phosh, bounded persistent journal, expanded support ZIP; no Chromium, Firefox or LocalSend in the clean image. Shell 0.7.21 with native Google and multimedia catalog. Original PNG tiles. Native Debian Phosh/Phoc/Stevia packages, existing Miix kernel, verified IA32 and x64 boot, split boot, rEFInd, and mandatory QEMU GUI framebuffer. Physical hardware not yet validated. Not a Stable OTA or in-place distribution upgrade. Download the index and all ZIP parts together; use a spare SD. Kernel corresponding source and actual package versions included.' ''')
    # More time to keep the tested installer parts available than for transient kernel artifacts.
    marker='          name: TabletOS-Miix-Forky-v0.7.1-run${{ github.run_id }}'
    start=t.index(marker);end=t.index('\n      - ',start)
    t=t[:start]+t[start:end].replace('retention-days: 1','retention-days: 7')+t[end:]
    result=(HEADER+"\n".join(line.rstrip() for line in t.splitlines())).rstrip("\n")+"\n"
    for token in ('--require-gui','test-uefi.sh','test-split-boot.sh','test-refind-boot.sh','kernel-cache.py verify','--draft --prerelease --latest=false','needs: image','miix-forky-v0.7.1-'):
        if token not in result: raise ValueError('Required gate missing: '+token)
    if 'miix-debian13-downloads-v1-' in result or 'inputs.mode' in result or 'ota-performance-v' in result:
        raise ValueError('Unwanted Stable workflow dependency')
    return result


if __name__=='__main__':
    root=Path(sys.argv[1]).resolve(); source=root/'.github/workflows/build-miix-performance.yml'; dest=root/'.github/workflows/build-miix-forky.yml'
    text=derive(source.read_text())
    if dest.exists() and dest.read_text()!=text: raise SystemExit('Existing Forky workflow differs; inspect rather than overwrite.')
    dest.write_text(text)
    print('PASS: isolated Forky workflow derived from current Stable build gates')
