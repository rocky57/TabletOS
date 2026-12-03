# TabletOS Launcher 0.5.1

GTK3 application for Phosh with large touch tiles, clock, RAM and battery status,
settings shortcuts and local read-only diagnostics. The OS image installs an XDG
autostart entry (`--home`), which can be disabled in the launcher. The standalone
DEB does not change autostart settings. Phosh remains the compositor and session;
this is not a custom shell replacement. Autostart and real touch are subject to
physical device validation. Web media shortcuts depend on browser support.

## OTA 0.5.2

The package now also installs an update center, public GitHub release updater and Debian package update helper. The runtime package version is read from `/usr/share/tabletos/shell-version`. See `docs/TABLETOS-OTA-v0.5.2.md` for bootstrap and safety boundaries.
