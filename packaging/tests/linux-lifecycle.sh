#!/bin/bash
# CI only: install two revisions of the real payload in a disposable container.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && -f /.dockerenv && $EUID == 0 ]] || {
  echo 'Only run in a disposable GitHub Actions Docker job.' >&2
  exit 2
}
old="${1:?previous package}"
pkg="${2:?candidate package}"
useradd -m mashcheck
state=/home/mashcheck/.mash/config/ghostty/config
install_pkg() {
  case "$pkg" in
  *.rpm) dnf install -y --setopt=install_weak_deps=False "$1" ;;
  *.pkg.tar.zst) pacman -U --noconfirm "$1" ;;
  *) exit 2 ;;
  esac
}
check_state() {
  grep -qx 'font-size = 17' "$state"
  test "$(stat -c %U "$state")" = mashcheck
}
install_pkg "$old"
test -x /opt/letsmash/bin/letsmash-launch
runuser -u mashcheck -- bash -c 'mkdir -p "$(dirname "$1")"; echo "font-size = 17" >"$1"' _ "$state"
install_pkg "$pkg"
check_state
case "$pkg" in
*.rpm)
  test "$(rpm -q --qf '%{VERSION}-%{RELEASE}' letsmash)" = "$VERSION-1"
  deps="$(rpm -qp --requires "$pkg")"
  grep -q '^libgtk-4\.so' <<<"$deps"
  grep -qx fd-find <<<"$deps"
  ;;
*)
  test "$(pacman -Q letsmash-bin)" = "letsmash-bin $VERSION-1"
  deps="$(awk '$1 == "depends" {print $3}' aur/.SRCINFO)"
  grep -qx fd <<<"$deps"
  ;;
esac
for dep in git zoxide eza fzf bat ripgrep jq git-delta gopls; do
  grep -qx "$dep" <<<"$deps" || { echo "Missing package dependency: $dep" >&2; exit 1; }
done
for cmd in git zoxide eza fzf fd bat rg jq delta gopls wl-copy xdg-open rsync; do
  command -v "$cmd"
done
# Audit linkage before the compositor and its dependencies can mask gaps.
python3 packaging/tests/linux-elf.py /opt/letsmash
case "$pkg" in
*.rpm) dnf install -y patchelf mesa-dri-drivers procps-ng /usr/bin/Xvfb /usr/bin/weston /usr/bin/dbus-run-session ;;
*) pacman -S --needed --noconfirm patchelf xorg-server-xvfb weston dbus procps-ng mesa ;;
esac
./packaging/tests/verify-linux-installed.sh "$pkg"
for session in xorg wayland; do
  runuser -u mashcheck -- env MASH_TEST_INSTALLED=1 ./packaging/tests/linux-session-smoke.sh "$pkg" "$session"
done
case "$pkg" in
*.rpm) dnf remove -y --noautoremove letsmash ;;
*) pacman -R --noconfirm letsmash-bin ;;
esac
check_state
test ! -e /opt/letsmash
test ! -e /usr/share/applications/app.mash.Mash.desktop
