# TabletOS OTA 0.6.9 Performance (Aurora 3.2)

Install from 0.6.8 using the existing OTA center, then reboot. The DEB retains
exactly the existing Performance file allowlist. It does not install new Debian
packages as part of the OTA transaction and never writes boot/EFI/kernel files.

- Portrait geometry uses the actual monitor, compact widgets and a safe bottom
  margin. The dock has horizontal scrolling on small displays. New dedicated
  app/menu and back touch targets also work by tapping. This is launcher-level
  navigation, not global Wayland input interception.
- Gemini opens the official website. A typed question is copied to the clipboard
  only on submit, then paste it in the Gemini website. No API credentials.
- AuroraTube is an optional MPV/yt-dlp experiment, exposed in the launcher menu.
  Install yt-dlp using Updates; no automatic download, background process,
  or DRM bypass. Upstream YouTube changes can break extraction. Browser remains.
- Brave is offered only if already installed; no third-party APT source or
  removal of Chromium. Real comparative benchmarks remain outstanding.
- Audio packages alsa-ucm-conf and pipewire-alsa are explicit in future rootfs
  builds. On an existing tablet, use Updates > Repair audio if necessary.
- Wi-Fi repair is explicit for the single currently active profile. It disables
  power saving, enables NetworkManager auto-connect and retries, and attempts
  runtime power_save off. It never forces radio on, reloads a module or changes
  arbitrary profiles. Connect first. For continued drops, use Wi-Fi diagnostics;
  driver/runtime SDIO management needs evidence before further changes.
- Quick-settings media spacing is a Phosh change and is not included in this
  launcher-only release. System-wide gestures also remain a separate task.

GitHub Actions publishes only ota-performance-v0.6.9 after tests. Historical
0.6.7 and 0.6.8 releases stay unchanged. Physical touch, rotation, media and
Wi-Fi reliability require device validation. The image build version remains
0.6.6; the launcher displays both image and OTA versions.
