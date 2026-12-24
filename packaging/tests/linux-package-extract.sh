# shellcheck shell=bash
# Unpack any letsmash Linux package into a directory, without installing it.
#
#   mash_extract_package <package> <dir>
#
# The .deb, the Fedora .rpm and Arch's letsmash-bin all carry the same payload
# tree, so the audits that read an extracted tree serve all three. Sourced by
# verify-linux-installed.sh and linux-session-smoke.sh.
mash_extract_package() {
  local pkg dir="$2"
  pkg="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
  mkdir -p "$dir"
  case "$pkg" in
  *.deb) dpkg-deb -x "$pkg" "$dir" ;;
  *.rpm) (cd "$dir" && rpm2cpio "$pkg" | cpio -idm --quiet) ;;
  *.pkg.tar.zst) tar --zstd -xf "$pkg" -C "$dir" --exclude='.PKGINFO' --exclude='.BUILDINFO' --exclude='.MTREE' ;;
  *)
    printf 'unknown package format: %s\n' "$pkg" >&2
    return 2
    ;;
  esac
}
