# Mali Odkrywcy 0.1.0

Polish offline starter edition. 30 cards, 10 topics, 4 levels, 3 local profile slots, quiz progress, daily card and saved collection. Topic illustrations are original inline SVGs. Reading links are represented by topic-level institution names, not fact-by-fact reviewed citations. No external content or tracking is loaded. Speech requires a local Polish voice supported by Chromium; eSpeak NG alone does not guarantee this. No physical tablet or GUI validation yet. Quiz questions are currently shared across age groups.

Install on TabletOS with `sudo apt install --no-install-recommends ./tabletos-kids_0.1.0_all.deb` (Chromium already required by standard images). Open Mali Odkrywcy from Phosh applications. No root launcher, no autostart, no EFI/kernel changes. Uninstall with `sudo apt remove tabletos-kids`; browser profile remains in the user's data directory.

For repository integration, run `python3 integrate.py ~/TabletOS` from the extracted source directory, with a clean checkout. Review changes, then commit and push. A separate workflow creates a DEB artifact, while shared fresh rootfs builds install it. No change to existing published OTA artifacts or OTA channels. Verify Forky and Stable build results; browser performance, voice and touch remain physical-device acceptance tests.
