# TabletOS Launcher 0.5.1

GTK3 application for Phosh with large touch tiles, clock, RAM and battery status,
settings shortcuts and local read-only diagnostics. The OS image installs an XDG
autostart entry (`--home`), which can be disabled in the launcher. The standalone
DEB does not change autostart settings. Phosh remains the compositor and session;
this is not a custom shell replacement. Autostart and real touch are subject to
physical device validation. Web media shortcuts depend on browser support.

## OTA 0.5.2

The package now also installs an update center, public GitHub release updater and Debian package update helper. The runtime package version is read from `/usr/share/tabletos/shell-version`. See `docs/TABLETOS-OTA-v0.5.2.md` for bootstrap and safety boundaries.


## Clean baseline OTA (Trixie 0.6.27 / Forky 0.7.15)

- Native Phosh is the default Home on Miix Performance. The existing autostart command exits without creating the Aurora window. Aurora remains manually launchable; optional opt-in is the `tabletos/aurora-autostart` file in the user's XDG configuration directory. The old `no-autostart` setting takes precedence. Classic devices keep their previous behavior.
- AuroraTube is separately available from the native application list. Current support, performance, Kids and update applications remain available; no DEB allowlist paths are added.
- After installing the cumulative OTA and restarting, open **Aktualizacje TabletOS > Reset profilu TabletOS**. This explicitly archives only six named legacy launcher settings, and selects all-apps mode in Phosh (current or older schema). No broad removal of ~/.config, browsers, Thunar, personal documents, or Wi-Fi settings. Restore from the named backup, with conflict checks. Run as the normal graphical user.
- OTA repair reinstalls the exact installed version from the existing verified release channel. Existing checksum, path allowlist, package metadata and APT plan guards remain. Missing conffiles may be restored; modified conffiles are not forcibly replaced. No downgrade or history rewrite. `sudo tabletos-update reinstall-shell`; inspect with `tabletos-update recovery-status`. Cache clean is explicit/after installation, not APT autoremove.
- CLI for user-profile maintenance: `tabletos-update-ui --reset-preview`, `tabletos-update-ui --reset-profile`, `tabletos-update-ui --restore-profile /absolute/path/to/baseline-backup`.
- This is a cumulative shell reset, not a factory image or Debian distribution reinstall. Boot, partitions, drivers, passwords, package selections, and kernel/EFI remain untouched. Future releases remain on the existing monotonic channel. A full factory cleanup requires separate disk backup and image reinstall.


### LocalSend diagnostics (0.6.28 / 0.7.16)
Use Updates > LocalSend: startup and network diagnostics, or `tabletos-update-ui --localsend-report` as the graphical user. Close LocalSend before active tests. The Forky support archive includes a passive localsend.json snapshot. The probe does not reconfigure firewall, graphics or packages; no raw app logs, transfers or IP addresses are exported.


### Native Phosh gestures (0.6.29 / 0.7.17)
Native Home remains the default. The existing XDG autostart launches a lightweight, single-instance gesture agent instead of the Aurora window on eligible Miix images. Bottom swipe invokes a configured Phosh overview shortcut; right swipe hides OSK or sends Alt+Left to supported browsers/file managers, Escape otherwise. Center long press requests OSK. No raw input capture, no root, no input on locked/unknown screen, no new DEB paths. Disable from Updates > Gesty Aurora w natywnym Phosh. If dependencies are missing, install the existing gesture packages via Updates. The Forky support archive includes fixed-enum native-gestures.json. Physical gesture validation required.


### AuroraTube AV compatibility (0.6.30 / 0.7.18)
Default VA-API copy decode with OpenGL rendering. Software decode is limited to 480p; original Auto GPU mode is available for comparison. Audio output selection is local to MPV (auto, PipeWire, PulseAudio, ALSA). Log retained after normal exit, not only errors. No global audio/graphics settings, kernel changes or new package paths.
