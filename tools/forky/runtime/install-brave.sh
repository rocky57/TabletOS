#!/usr/bin/env bash
# Fresh CI rootfs only: official Brave repository, not a remote shell installer.
set -Eeuo pipefail
root=$(realpath "${1:?target rootfs}")
[[ $EUID == 0 && $root != / && -f $root/etc/os-release ]]
grep -Eq '^VERSION_CODENAME="?forky"?$' "$root/etc/os-release"
[[ $(chroot "$root" dpkg --print-architecture) == amd64 ]]
python3 - "$root" <<'PY'
import sys, urllib.request, urllib.parse
from pathlib import Path
r=Path(sys.argv[1]); host='brave-browser-apt-release.s3.brave.com'
url='https://'+host+'/brave-browser-archive-keyring.gpg'
with urllib.request.urlopen(url,timeout=60) as f:
 u=urllib.parse.urlsplit(f.geturl())
 if u.scheme!='https' or u.hostname!=host: raise SystemExit('Unexpected key download redirect')
 key=f.read(262145)
if not 128<len(key)<=262144: raise SystemExit('Invalid Brave keyring size')
files={
 'usr/share/keyrings/brave-browser-archive-keyring.gpg':key,
 'etc/apt/sources.list.d/brave-browser-release.sources':('Types: deb\nURIs: https://'+host+'/\nSuites: stable\nComponents: main\nArchitectures: amd64 arm64\nSigned-By: /usr/share/keyrings/brave-browser-archive-keyring.gpg\n').encode(),
 'etc/apt/preferences.d/tabletos-brave':('Package: brave-browser brave-keyring\nPin: origin "'+host+'"\nPin-Priority: 700\n\nPackage: *\nPin: origin "'+host+'"\nPin-Priority: -1\n').encode()}
for name,data in files.items():
 p=r/name;p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists() and p.read_bytes()!=data: raise SystemExit('Refusing to overwrite '+name)
 p.write_bytes(data);p.chmod(0o644)
PY
chroot "$root" apt-get -o APT::Update::Error-Mode=any update
chroot "$root" apt-cache policy brave-browser
