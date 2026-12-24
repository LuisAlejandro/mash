# Linux release checklist

Two buckets, and every capability from the plan's R32 list appears in exactly
one of them. The automated bucket runs on ordinary hosted runners; the manual
bucket is the honest remainder and blocks publication until a maintainer records
it on the release.

Automated evidence is produced by `packaging/tests/linux-session-smoke.sh`, run
twice (xorg and wayland) per architecture for the `.deb` on Ubuntu and the `.rpm`
in a Fedora container, and for `letsmash-bin` in an Arch container (x86_64), in
`artifacts.yml`. It proves the app
starts inside a synthetic session, seeds `~/.mash`, reaches that session's
display, claims the packaged app-id, and exits without leaving a server behind.

## Automated on hosted runners

| Capability | How it is proven |
| --- | --- |
| Launch and relaunch | launcher runs under Xvfb and weston headless; asserts it reaches the display and leaves no process |
| Seeding | Clean pre-setup HOME gets core skills, configs, agent directory and shims; `test_seed_ownership.sh` covers optional-suite opt-in and opt-out |
| Shutdown | no Herdr process outlives the launcher |
| Package identity | `StartupWMClass` equals the class the terminal seeds |
| Keymap integrity | `test_linux_defaults.py`: no Command chords, no bare Ctrl+letter, no duplicates, action families present |
| Keybinding modes | `test_keybinding_modes.py` and `test_native_keybindings.py`: an installation without a mode keeps today's Cursor-style output, Native leaves Herdr on its stock Ctrl+B prefix (Mash's extras on free prefix keys), Mash Terminal without Mash keybinds, Fresh on its default keymap and Pi on its own keys, a cancelled setup leaves no mode, and a hand-edited config survives the next release. `test_menu_chords.py` checks both modes' menus. The live pass is `keybinding-modes-gui-pass.md` |
| GTK window startup | `linux-session-smoke.sh`: no GTK template-child error or panic while opening Mash under Xorg and Wayland; source-only Blueprint compilation cannot prove a window instantiates |
| Terminal input wiring | `linux-session-smoke.sh` reads Ghostty's effective config: mouse reporting and clipboard access remain enabled, with Ctrl+Shift+C/V bound to copy/paste; real delivery is checked below |
| Notifications | delivery mode asserted on the seeded Herdr config |
| Preview and reveal | `test_show_file_internal_only.mjs`: `show_file` uses Fresh for text and Herdr for images, never opens a desktop app when unavailable; the Fresh reveal patch carries a FileManager1 branch |
| Voice model selection | `test-mash-voice-model.sh` plans a model path without a network |
| Tool installation | `mash-tool-install` installs npm, binary and system strategies into `~/.mash` and the shims answer `--version` |
| Package contents | `verify-linux-installed.sh`: checks over metadata, tree, icons, RPATH, linkage and identity, for the `.deb`, the `.rpm` and `letsmash-bin`, each run after its own package manager installed it |
| Fedora and Arch dependencies | The disposable container installs revision 0.1, upgrades to 1, checks RPM requirements or generated .SRCINFO, audits all native libraries before installing compositor tools, launches as an ordinary user and removes the package while preserving a user-edited file. |
| Language fonts | `test_linux_package.py` requires the built `Depends` to carry `fonts-noto-cjk` and `fonts-thai-tlwg`, so a machine without extra font installs has a fallback for ja, ko, zh-CN and th. Ghostty asks fontconfig per missing glyph, so the fonts are the only thing that was missing |
| Repository configuration | `test_linux_package.py` contract-checks `postinst`/`postrm`; a real install is proven by `apt-upgrade-smoke.sh --deb <package>` writing `/etc/apt/sources.list.d/letsmash.sources` |
| Repository trust chain | `apt-upgrade-smoke.sh`: the published index verifies against the keyring the package ships, and apt resolves `letsmash` from `apt.letsma.sh` |
| Upgrade preserves state | `apt-upgrade-smoke.sh` after publication, plus `test_seed_ownership.sh` for the seeded-file rule (edited files kept, untouched defaults refreshed) |

## Manual sign-off before publishing

These need a real compositor and a real human, and claiming them from a headless
runner would be a lie. Record each on the release, with the desktop and session
used.

| Capability | Why it cannot be automated |
| --- | --- |
| Cross-window focus behaviour | a headless compositor has one window; assertions about focus stealing between workspaces need two |
| Keybinding mode end to end | completing setup in each mode needs the wizard, and judging the resulting chords needs real keypresses in Herdr, Fresh and a shell: on a disposable HOME, run setup twice (default, then Native) and run the checks in `keybinding-modes-gui-pass.md` for each: Cursor-style keeps `Ctrl+Shift+T` and `Ctrl+Tab`, Native answers Herdr's `Ctrl+B` prefix and Mash's extras on it, and Pi's header sheet lists the mode's keys |
| Mash Terminal menus and one window | On both GNOME Xorg and Wayland, inspect the titlebar, main menu, and terminal right-click menu: no Ghostty tab/overview, split, command palette, find, Quick Terminal, inspector, Change Title or New Window affordance; the main menu reads "About Mash Terminal". With Mash open, launch it again from the app grid and the dock: the existing window comes forward and no second window or process appears (`pgrep -c mash-terminal` stays 1). Close the window: Mash exits, and the next launch reattaches to the same workspaces |
| Herdr input and clipboard | In a Herdr shell and a Fresh pane, verify mouse clicks, right-click routing, scrolling, selection copy and clipboard paste still work; the headless config check cannot prove event delivery |
| Mash menu items | Open the titlebar main menu: File, Edit, View, Go and Tools submenus and Settings, Reload Configuration, Detach and Mash Help each show their chord. Pick one item per submenu and confirm Herdr does what the shortcut does. With two Mash windows open, an item acts only in the window whose menu was used. Edit Herdr's config and pick Reload Configuration: the change applies without a restart, and Fresh panes are untouched. A chord rebound by the user leaves its menu item inert; that is expected |
| Update notice | On GNOME Xorg and Wayland, install an older `letsmash`, make a newer one the APT candidate (published, or a scratch repository as in `packaging/tests/apt-upgrade-smoke.sh`), and open Mash: one centered popup and one desktop notification name both versions and `sudo apt install --only-upgrade letsmash`, and any key closes the popup. Close Mash and relaunch: nothing appears. Delete `/etc/apt/sources.list.d/letsmash.sources`, run `apt-get update`, and relaunch: nothing appears. The popup is drawn by the attached client and the notification surface is not observable headlessly. On Fedora, verify the notice requires GitHub attestation verification before DNF. On Arch, confirm that only a published AUR update (including pkgrel bumps) triggers a notice. |
| Fedora SELinux | With SELinux enforcing on a real Workstation desktop, exercise the wizard, shell, clipboard, notifications and voice. Check for relevant AVC denials. |
| Distribution upgrades | Upgrade from the previous public RPM or Arch package when available. Verify user-edited files, plugins and workspace state survive upgrade and removal. |
| CUA background input into an occluded window | depends on compositor policy a headless backend does not implement |
| Notification delivery appearance | the session bus is observable, the notification surface is not |
| Font rendering | needs a real GPU/screen to judge, not only fontconfig discovery. On Ubuntu 24.04 choose each of ja, ko, zh-CN and th in the wizard, and confirm the glyphs render there, in a Herdr pane and in Fresh: with Korean, the wizard shows Hangul, not boxes (AE7). The package declares the fonts, so boxes here mean a font or fallback regression, not a missing install |
| Audio capture from a microphone | the harness uses a virtual source; hardware wake-up and permissions are a machine concern |

**Blocking:** publication requires every row above to be signed off. If a row
cannot be signed off for an architecture, that architecture must not be
published — a release with an untested platform is worse than a late one.

## Companion macOS check for the same Ghostty trim

This is not a Linux publication gate. On an updated Mash.app, inspect File, View,
Window, Dock, and terminal context menus: there is no New Window anywhere, and
Ghostty tabs, splits, palette, find, Quick Terminal, and inspector are absent.
With Mash open, click its Dock icon and open it from Spotlight: the one window
comes forward and no second window appears. Ask AppleScript to create a `new tab` or `split`; each must fail or do
nothing, without creating another Ghostty surface. Confirm copy/paste and Herdr
mouse input still work in a shell pane and in Fresh.

The app menu reads About Mash, Hide Mash, and Quit Mash, with no Check for Updates,
Make Ghostty the Default Terminal, or Help menu. Edit has no Undo or Redo, and View
and Window have no Change Terminal Title, Float on Top, or Use as Default; Show/Hide
All Terminals remains. Close the Mash window, then press Cmd+Z: nothing reopens, and
the next icon click reattaches to the same workspaces. The bundle carries no
`Sparkle.framework` and its Info.plist no `SU*` keys.

The menu bar adds Go, Tools and Help menus, and File, Edit and View carry Mash's
tab, workspace, pane and annotation commands, each showing its Herdr chord.
Choosing an item, or pressing its shortcut, does the Herdr command exactly once
in that window only. Settings opens Herdr's settings, Reload Configuration
reloads Ghostty and Herdr, and Detach closes the window.

**macOS self-update sign-off (blocking for a macOS release):** Run this in a
disposable logged-in macOS account, never against your own installed Mash.
Install an older Developer ID-signed Mash.app in a writable location, then
publish a newer signed, notarized DMG.

Fixed-to-fixed journey, with both builds carrying this updater: launch the old
app, press `u` at the popup, and confirm. During preparation Mash stays usable
and cancellation changes nothing. After confirmation, reopen Mash repeatedly
from the Dock and Spotlight while it installs: each launch waits and reports
updating rather than failure, and no old-version window appears. When it
finishes, About Mash shows the new version, `lsof -p <pid> -d txt` names the
installed bundle, no process from the previous bundle survives, the one-time
confirmation names the new version, and `~/.mash` workspaces, credentials and
edited files are intact. `~/.mash/local/state/mash-update.log` must show the
phase chain through `confirmed`.

Refusals: a DMG signed by another Team ID, a wrong-version or non-Mash bundle,
and a read-only mounted install must each be refused before Mash closes, with
the installed app still usable. Simulate a failure after exchange (quit the new
app before it reports ready): the recovery copy and log must remain, the state
must read `recovery-required`, and no success must be announced.

Recovery controls: with that failed state, reopen Mash and confirm the recovery
dialog appears outside the hung app. `Retry startup` closes only the failed
instance and relaunches it; `Restore previous` is offered only when both builds
declare the same `MashUpdateDataCompatibility` and the retained copy passes
signature, Gatekeeper and Team ID checks; `Later` changes nothing. No path may
force-kill user work, and a restore must never revert `~/.mash` user data.

Version disagreement: install a newer build, then relaunch while About Mash
still shows the old version (or simulate with `MASH_RUNNING_VERSION`). A manual
check must report `Mash restart required` naming both versions, not
`up to date`, and no re-download must occur.

Legacy transition (also blocking): repeat starting from the released 0.2.1 and
0.2.2 builds. Those outgoing updaters run their own code, so this release
cannot retrofit their launch gating or readiness proof. Record the outcome. If
the old-client race still occurs, publication requires release notes naming it
plus a supported one-time manual reinstall for that population. Builds
predating the updater (including 0.1.1) still need one manual upgrade.

A real notarized pair is required; fixture suites cannot prove Gatekeeper,
real process exit, or About Mash.
