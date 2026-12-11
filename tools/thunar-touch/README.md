# TabletOS Thunar Touch v1

Native GTK3 long press on standard icon, compact and details views. Uses existing selection and native context menu; GtkGestureLongPress uses GTK's long-press time (normally 500 ms) and movement cancellation. No global pointer injection. Hardware touch validation is still required.

The matrix builds an authenticated Debian source package separately in Trixie and Forky, retains the original Debian payload/dependencies, and gives only the rebuilt `thunar` binary package a `+tabletos1` suffix. The source bundle contains original Debian source and the transformation. Never downgrade a different version to install a touch build. If installed Thunar/data versions differ from the build, create a new compatible build/release. The upstream security updates are not pinned or held. A later official package may supersede this patch.

The shell OTA action `thunar-touch-install` validates SHA256, suite, metadata, installed versions and the APT plan. A separate confirmation is required. `thunar-touch-rollback` uses the matching original Debian package if still available. Restart after the package change. Neither action modifies the kernel, EFI or global gestures.

LocalSend menu repair preserves user actions and replaces our own previous entry; the updater UI passes native local paths to the installed LocalSend GUI, not file URIs. The alternate Send To entry is also installed. Re-login or restart after the repair. No automatic transfer or recipient selection.
