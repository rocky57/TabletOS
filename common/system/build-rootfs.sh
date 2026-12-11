#!/usr/bin/env bash
# CI-only: builds a Debian filesystem in a temporary directory, never a device.
set -Eeuo pipefail
[[ $EUID == 0 ]] || { echo 'Run on Linux CI with sudo'; exit 1; }
arch=${1:?amd64 or arm64}; root=${2:?output root directory}
[[ $arch == amd64 || $arch == arm64 ]] || exit 2
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
[[ ! -e $root ]] || { echo 'Rootfs directory already exists'; exit 1; }
mkdir -p "$root"; root=$(realpath "$root")
[[ $root != / ]] || exit 2
export DEBIAN_FRONTEND=noninteractive
cleanup() {
  for p in run sys proc dev; do
    if mountpoint -q "$root/$p"; then umount -R "$root/$p" || true; fi
  done
}
trap cleanup EXIT
keyring=/usr/share/keyrings/debian-archive-keyring.gpg
[[ -s $keyring ]]
base=(--variant=minbase --include=ca-certificates --arch="$arch" --components=main,non-free-firmware --keyring="$keyring")
case "$arch:$(uname -m)" in
  amd64:x86_64|arm64:aarch64) ;;
  *) echo 'Native architecture required'; exit 2;;
esac
debootstrap "${base[@]}" trixie "$root" https://deb.debian.org/debian
cat > "$root/etc/apt/sources.list" <<'APT'
deb https://deb.debian.org/debian trixie main non-free-firmware
deb https://deb.debian.org/debian trixie-updates main non-free-firmware
deb https://security.debian.org/debian-security trixie-security main non-free-firmware
APT
cat > "$root/usr/sbin/policy-rc.d" <<'POLICY'
#!/bin/sh
exit 101
POLICY
chmod 755 "$root/usr/sbin/policy-rc.d"
mkdir -p "$root/dev" "$root/proc" "$root/sys" "$root/run"
mount --rbind /dev "$root/dev"; mount --make-rslave "$root/dev"
mount -t proc proc "$root/proc"
mount --rbind /sys "$root/sys"; mount --make-rslave "$root/sys"
mount -t tmpfs tmpfs "$root/run"
run() { chroot "$root" /usr/bin/env DEBIAN_FRONTEND=noninteractive "$@"; }
# The slim build container has no systemctl; use the installed target binary.
# Offline unit-file operations only: never contact or start the host systemd.
offline_systemctl() { run /usr/bin/systemctl --root=/ --no-reload "$@"; }
run apt-get update
# Use the packaged mobile session instead of inventing a compositor.
packages=(systemd-sysv systemd-timesyncd dbus-user-session ca-certificates sudo locales network-manager wpasupplicant bluez rfkill iproute2 phosh phoc greetd squeekboard phosh-mobile-settings gnome-session-bin gnome-settings-daemon gnome-keyring gnome-control-center iio-sensor-proxy pipewire pipewire-pulse wireplumber alsa-ucm-conf pipewire-alsa libgl1-mesa-dri mesa-vulkan-drivers mesa-utils libinput-tools xwayland xdg-utils xdg-desktop-portal-gtk python3-gi gir1.2-gtk-3.0 adwaita-icon-theme fonts-dejavu-core fonts-liberation chromium firefox-esr mpv thunar gnome-console v4l-utils vainfo systemd-zram-generator zstd alsa-utils upower polkitd kmod pciutils usbutils iw libcamera-tools xdg-user-dirs)
if [[ $arch == amd64 ]]; then
  packages+=(cloud-guest-utils gdisk linux-image-amd64 initramfs-tools firmware-intel-graphics firmware-intel-sound firmware-intel-misc firmware-misc-nonfree firmware-brcm80211 firmware-realtek firmware-iwlwifi i965-va-driver intel-microcode grub-common grub-efi-ia32-bin)
fi
run apt-get install -y --no-install-recommends "${packages[@]}"
run test -x /usr/bin/systemctl || { echo "Missing systemctl in target rootfs" >&2; exit 1; }
# No default password. Local first-boot console permits the physical owner to set one.
run useradd -m -s /bin/bash tablet
run passwd -l tablet
run usermod -aG sudo tablet
run passwd -l root
printf 'tabletos\n' > "$root/etc/hostname"
printf '127.0.0.1 localhost\n127.0.1.1 tabletos\n::1 localhost ip6-localhost ip6-loopback\n' > "$root/etc/hosts"
printf 'en_US.UTF-8 UTF-8\npl_PL.UTF-8 UTF-8\n' > "$root/etc/locale.gen"
run locale-gen
printf 'LANG=pl_PL.UTF-8\n' > "$root/etc/default/locale"
ln -snf /usr/share/zoneinfo/Europe/Warsaw "$root/etc/localtime"
printf 'Europe/Warsaw\n' > "$root/etc/timezone"
# Install the same versioned DEB used by OTA, including its dpkg ownership metadata.
mkdir -p "$root/var/tmp/tabletos-build"
bash "$repo/common/tablet-shell/build.sh" "$root/var/tmp/tabletos-build"
shell_version=$(cat "$repo/common/tablet-shell/VERSION")
run dpkg -i "/var/tmp/tabletos-build/TabletOS-Shell_${shell_version}_all.deb"
# TABLETOS_KIDS_010
bash "$repo/common/kids/build.sh" "$root/var/tmp/tabletos-build/kids"
run dpkg -i "/var/tmp/tabletos-build/kids/tabletos-kids_2.0.0_all.deb"
run test -x /usr/bin/tabletos-kids

rm -rf "$root/var/tmp/tabletos-build"
install -D -m644 "$repo/common/tablet-shell/tabletos-home.desktop" "$root/etc/xdg/autostart/tabletos-home.desktop"
if [[ $arch == amd64 ]]; then
  miix="$repo/devices/lenovo-miix-300-10iby/system"
  install -D -m644 "$miix/90-miix-wifi.conf" "$root/etc/NetworkManager/conf.d/90-miix-wifi.conf"
  # AURORA_0615_FRESH_IMAGE: install before initramfs generation, never on host.
  install -D -m644 "$miix/92-tabletos-rtl8723bs.conf" "$root/etc/modprobe.d/92-tabletos-rtl8723bs.conf"
  install -D -m644 "$miix/tabletos-sd-expand.service" "$root/etc/systemd/system/tabletos-sd-expand.service"
  offline_systemctl enable tabletos-sd-expand.service
  offline_systemctl is-enabled tabletos-sd-expand.service
  install -m755 "$miix/miix-hardware-report.sh" "$root/usr/bin/tabletos-miix-hardware-report"
  install -m755 "$repo/devices/lenovo-miix-300-10iby/boot/Install-TabletOS-Miix.sh" "$root/usr/sbin/tabletos-sync-boot"
  mkdir -p "$root/boot/efi"
fi
# Keep the old base marker for existing OTA clients and split-boot tools.
install -D -m644 "$repo/TABLETOS_BASE_VERSION" "$root/usr/share/tabletos/version"
install -D -m644 "$repo/TABLETOS_VERSION" "$root/usr/share/tabletos/image-version"
python3 "$repo/common/system/build_info.py" --output "$root/usr/share/tabletos/build-info.json"
mkdir -p "$root/etc/greetd" "$root/etc/systemd" "$root/etc/skel/.config" "$root/home/tablet/.config"
cat > "$root/etc/greetd/config.toml" <<'GREET'
[terminal]
vt = 7
[default_session]
command = "/usr/sbin/agreety --cmd /usr/bin/phosh-session"
user = "_greetd"
[initial_session]
command = "/usr/bin/phosh-session"
user = "tablet"
GREET
# Debian's standalone Phosh display service and greetd must not both own the seat.
if [[ -f "$root/usr/lib/systemd/system/phosh.service" || -f "$root/etc/systemd/system/phosh.service" ]]; then
  offline_systemctl disable phosh.service
fi
offline_systemctl enable greetd.service NetworkManager.service
offline_systemctl set-default graphical.target
# Physical console only, no default password, no passwordless sudo or SSH.
install -D -m755 "$repo/common/system/tabletos-admin-setup" "$root/usr/local/sbin/tabletos-admin-setup"
install -D -m644 "$repo/common/system/tabletos-admin-setup.service" "$root/etc/systemd/system/tabletos-admin-setup.service"
offline_systemctl mask getty@tty2.service
offline_systemctl enable tabletos-admin-setup.service
mkdir -p "$root/etc/mpv" "$root/etc/xdg"
printf 'hwdec=auto-safe\n' > "$root/etc/mpv/mpv.conf"
cat > "$root/etc/systemd/zram-generator.conf" <<'ZRAM'
[zram0]
zram-size = min(ram / 2, 1024)
compression-algorithm = lz4
swap-priority = 100
ZRAM
cat > "$root/etc/sysctl.d/90-tabletos.conf" <<'SYSCTL'
vm.swappiness=100
SYSCTL
# Use the standard Phosh UI; launcher and app entries appear in its app grid.
cat > "$root/etc/xdg/mimeapps.list" <<'MIME'
[Default Applications]
x-scheme-handler/http=chromium.desktop
x-scheme-handler/https=chromium.desktop
text/html=chromium.desktop
MIME
# CI marker means multi-user boot reached, NOT that the graphical session works.
cat > "$root/etc/systemd/system/tabletos-boot-marker.service" <<'UNIT'
[Unit]
Description=TabletOS serial boot checkpoint
ConditionPathExists=/dev/ttyS0
After=local-fs.target systemd-user-sessions.service
[Service]
Type=oneshot
ExecStart=/bin/sh -c 'echo TABLETOS_BOOT_OK > /dev/ttyS0'
[Install]
WantedBy=multi-user.target
UNIT
offline_systemctl enable tabletos-boot-marker.service
# Verify persistent service configuration in the target before packaging it.
for service in greetd.service NetworkManager.service tabletos-admin-setup.service tabletos-boot-marker.service; do
  offline_systemctl is-enabled "$service"
done
[[ $(offline_systemctl get-default) == graphical.target ]]
[[ $(readlink "$root/etc/systemd/system/getty@tty2.service") == /dev/null ]]
if [[ $arch == amd64 ]]; then
  printf 'MODULES=most\n' > "$root/etc/initramfs-tools/conf.d/tabletos"
  # Include MMC/SD controller modules if this packaged kernel exposes them.
  for m in mmc_core mmc_block sdhci sdhci_acpi sdhci_pci ext4 virtio_blk; do
    if find "$root/lib/modules" -type f \( -name "$m.ko*" -o -name "${m//_/-}.ko*" \) -print -quit | grep -q .; then echo "$m" >> "$root/etc/initramfs-tools/modules"; fi
  done
  run update-initramfs -u -k all
else
  # Generic ARM64 userspace only. Do not synthesize Lenovo kernel, DTB or boot.img.
  printf '# root filesystem and boot configuration require device-specific integration\n' > "$root/etc/fstab"
fi
# Assert the session entrypoints exist before publishing the rootfs.
for executable in /usr/bin/phosh-session /usr/bin/chromium /usr/bin/squeekboard /usr/sbin/greetd /usr/bin/tabletos-launcher; do
  [[ -x "$root$executable" ]] || { echo "Missing $executable"; exit 1; }
done
# AURORA_LOCALSEND_1190_FRESH_IMAGE
# Install the pinned upstream DEB using only the target suite dependencies.
python3 "$repo/common/system/install-localsend.py" "$root" "$arch"
run dpkg-query -W -f='${Package}\t${Version}\n' > "$root/usr/share/tabletos-packages.tsv"
run apt-get clean
rm -rf "$root/var/lib/apt/lists/"* "$root/var/cache/apt/archives/"*.deb
rm -f "$root/usr/sbin/policy-rc.d"
# Recreate identity on the first real boot.
truncate -s0 "$root/etc/machine-id"
rm -f "$root/var/lib/dbus/machine-id"
ln -s /etc/machine-id "$root/var/lib/dbus/machine-id"
# Ensure filesystems aren't mounted during image construction or tar.
cleanup
trap - EXIT
for p in run sys proc dev; do ! mountpoint -q "$root/$p" || exit 1; done
printf 'Rootfs %s ready: %s\n' "$arch" "$root"
