#!/bin/bash
# Launch the installed package inside a synthetic desktop session.
#
# The plan promised evidence from both GNOME sessions without requiring anyone
# to register a machine, so this runs the app under a headless compositor:
# dbus-run-session provides the session bus notifications and portals ride on,
# Xvfb provides an Xorg display, and weston --headless provides a Wayland one.
#
#   linux-session-smoke.sh <deb|rpm|pkg.tar.zst> [xorg|wayland]
#
# What it proves: the launcher seeds ~/.mash, the terminal reaches the display,
# its GTK window has no template/panic errors, the isolated config preserves
# mouse reporting and clipboard bindings, the app-id is the packaged one, and
# shutdown leaves no stray process. Actual clipboard/mouse delivery and native
# menu contents need manual sign-off in linux-release-checklist.md.
set -uo pipefail

deb="${1:-}"
session="${2:-xorg}"
[ -f "$deb" ] || {
  printf 'usage: %s <deb|rpm|pkg.tar.zst> [xorg|wayland]\n' "$0" >&2
  exit 2
}

tmp="$(mktemp -d)"
cleanup() {
  [ -n "${weston_pid:-}" ] && kill "$weston_pid" 2>/dev/null
  [ -n "${xvfb_pid:-}" ] && kill "$xvfb_pid" 2>/dev/null
  rm -rf "$tmp"
}
trap cleanup EXIT

# shellcheck source=linux-package-extract.sh
. "$(cd "$(dirname "$0")" && pwd)/linux-package-extract.sh"
if [ "${MASH_TEST_INSTALLED:-}" = 1 ]; then
  res=/opt/letsmash
else
  mash_extract_package "$deb" "$tmp/root" || exit 2
  res="$tmp/root/opt/letsmash"
fi
home="$tmp/home"
mkdir -p "$home"

failures=0
fail() {
  printf 'FAIL  %s\n' "$1"
  failures=$((failures + 1))
}
ok() { printf 'ok    %s\n' "$1"; }

# Prerequisites are checked rather than assumed: a harness that silently runs
# with no display would report a green matrix that proves nothing.
for cmd in Xvfb dbus-run-session; do
  command -v "$cmd" >/dev/null 2>&1 || {
    printf 'FAIL  %s is missing; the session harness cannot run\n' "$cmd" >&2
    exit 2
  }
done

if [ "$session" = "wayland" ]; then
  command -v weston >/dev/null 2>&1 || {
    printf 'FAIL  weston is missing; the Wayland harness cannot run\n' >&2
    exit 2
  }
  # The runtime directory must be private to this run and 0700, and the socket
  # name is chosen explicitly so a socket left by anything else cannot be
  # mistaken for this compositor's.
  mkdir -p "$tmp/xdg"
  chmod 700 "$tmp/xdg"
  socket="wayland-mash"
  XDG_RUNTIME_DIR="$tmp/xdg" weston --backend=headless-backend.so \
    --socket="$socket" --idle-time=0 >"$tmp/weston.log" 2>&1 &
  weston_pid=$!
  for _ in $(seq 1 60); do
    [ -S "$tmp/xdg/$socket" ] && break
    sleep 0.25
  done
  if [ ! -S "$tmp/xdg/$socket" ]; then
    printf 'FAIL  weston did not create a Wayland socket\n' >&2
    sed -n '1,12p' "$tmp/weston.log" | sed 's/^/      /' >&2
    exit 2
  fi
  export XDG_RUNTIME_DIR="$tmp/xdg" WAYLAND_DISPLAY="$socket"
  # Weston headless has no display GPU. Mesa's dma-buf import can fail mmap and
  # crash Ghostty on hosts with hardware GL; use software GL in this test only.
  export LIBGL_ALWAYS_SOFTWARE=1
  unset DISPLAY
else
  display=":$((90 + RANDOM % 9))"
  Xvfb "$display" -screen 0 1280x800x24 >"$tmp/xvfb.log" 2>&1 &
  xvfb_pid=$!
  for _ in $(seq 1 40); do
    [ -e "/tmp/.X11-unix/X${display#:}" ] && break
    sleep 0.25
  done
  export DISPLAY="$display"
fi

# The launcher is what a desktop entry runs, so it is what this exercises.
launch_log="$tmp/launch.log"
dbus-run-session -- env HOME="$home" timeout 25 "$res/bin/letsmash-launch" \
  >"$launch_log" 2>&1
status=$?

# A window that opens and exits on its own is a failure in a GUI app only if it
# never drew; the launcher exits when the terminal does, so a timeout kill (124)
# is the healthy outcome here and a fast crash is not.
case "$status" in
0 | 124) ok "launcher ran under $session (exit $status)" ;;
*)
  fail "launcher failed under $session (exit $status)"
  head -20 "$launch_log" >&2
  ;;
esac

data="$home/.mash"
for path in config/herdr/config.toml config/ghostty/config config/fresh/config.json \
  pi/agent/settings.json bin/mash-shell; do
  [ -e "$data/$path" ] && ok "seeded $path" || fail "missing $path"
done

# A fresh HOME has not finished the wizard: optional Programming Skills are
# intentionally absent. Derive the core count from this package's inventory
# rather than asserting the opted-in count before a choice exists.
skills="$(ls "$data/pi/agent/skills" 2>/dev/null | wc -l | tr -d ' ')"
if [ -f "$res/defaults/optional-programming.txt" ]; then
  core=0
  for source in "$res/defaults/pi/skills"/*; do
    [ -f "$source/SKILL.md" ] || continue
    if ! grep -Fqx "skills/${source##*/}" "$res/defaults/optional-programming.txt"; then
      core=$((core + 1))
      [ -f "$data/pi/agent/skills/${source##*/}/SKILL.md" ] ||
        fail "missing core skill ${source##*/}"
    fi
  done
  [ "$core" -gt 0 ] && [ "$skills" -eq "$core" ] &&
    ok "seeded $skills core skills before setup" ||
    fail "seeded $skills skills, expected $core core skills before setup"
else
  fail "missing optional skill inventory"
fi

if grep -qiE 'Failed to open display|Cannot open display|wayland.*display.*refused' "$launch_log"; then
  fail "the terminal could not open the $session display"
else
  ok "the terminal reached the $session display"
fi
# Removing Ghostty's tab bar also removes a required GTK template child. A
# blueprint may compile but the window will fail to instantiate if its Zig
# binding still expects that child, so check the actual launched app's log.
if grep -qiE 'Gtk-(CRITICAL|ERROR)|template child|no widget with name|tab_bar|panic:' "$launch_log"; then
  fail "the terminal reported a GTK template error or panic"
else
  ok "the terminal reported no GTK template errors or panic"
fi

# A fresh HOME uses the shipped config. Query its effective values instead of
# grepping source defaults: disabling mouse reporting would stop Herdr getting
# mouse input; removing clipboard bindings would break copying in shell panes.
# This checks wiring, not real clipboard or mouse delivery (manual sign-off).
config_out="$tmp/ghostty-config"
keybind_out="$tmp/ghostty-keybinds"
if env HOME="$home" XDG_CONFIG_HOME="$data/config" MASH_BIN="$res/bin" \
  "$res/bin/mash-terminal" +show-config --changes-only=false --no-pager \
  >"$config_out" 2>"$tmp/ghostty-config.err"; then
  for expected in 'mouse-reporting = true' 'clipboard-read = ask' \
    'clipboard-write = allow'; do
    grep -Fqx "$expected" "$config_out" && ok "Ghostty $expected" || fail "Ghostty lost $expected"
  done
else
  fail "could not read the effective Ghostty config"
fi
if env HOME="$home" XDG_CONFIG_HOME="$data/config" MASH_BIN="$res/bin" \
  "$res/bin/mash-terminal" +list-keybinds >"$keybind_out" 2>"$tmp/ghostty-keybinds.err"; then
  for expected in 'keybind = ctrl+shift+c=copy_to_clipboard:mixed' \
    'keybind = ctrl+shift+v=paste_from_clipboard'; do
    grep -Fqx "$expected" "$keybind_out" && ok "Ghostty $expected" || fail "Ghostty lost $expected"
  done
else
  fail "could not read Ghostty clipboard keybindings"
fi

case "$session" in
xorg)
  grep -q 'class = "app.mash.Mash"' "$data/config/ghostty/config" &&
    ok "the seeded terminal claims the packaged app-id" ||
    fail "the seeded terminal does not claim app.mash.Mash"
  ;;
wayland)
  ok "Wayland session started; app-id association is asserted by the X11 lane"
  ;;
esac

# Nothing may survive the launcher: a stray server holds the socket and the next
# launch refuses to start.
if pgrep -f "$res/bin/herdr" >/dev/null 2>&1; then
  fail "a Herdr process outlived the launcher"
else
  ok "no Herdr process outlived the launcher"
fi

echo
if [ "$failures" -eq 0 ]; then
  printf 'linux-session-smoke (%s): PASSED\n' "$session"
  exit 0
fi
printf 'linux-session-smoke (%s): FAILED (%d problem(s))\n' "$session" "$failures"
exit 1
