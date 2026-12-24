#!/bin/bash
# Render the AUR recipe for letsmash-bin from a built payload.
#
#   render.sh dist/letsmash-<version>-linux-amd64.tar.gz <outdir>
#
# Writes <outdir>/PKGBUILD. The AUR also needs .SRCINFO, which only makepkg
# can write faithfully, so it is generated on Arch (`makepkg --printsrcinfo`),
# where the recipe is also built and tested before it is published.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

payload="${1:?usage: render.sh <letsmash-version-linux-amd64.tar.gz> <outdir>}"
out="${2:?usage: render.sh <payload> <outdir>}"
name="$(basename "$payload")"
[[ "$name" =~ ^letsmash-([0-9]+\.[0-9]+\.[0-9]+)-linux-amd64\.tar\.gz$ ]] || {
  echo "$name is not an x86_64 letsmash payload archive" >&2
  exit 1
}
version="${BASH_REMATCH[1]}"
sha="$( (sha256sum "$payload" 2>/dev/null || shasum -a 256 "$payload") | awk '{print $1}')"
maintainer="${MASH_MAINTAINER:-Luis Alejandro Martínez Faneyth <luis@letsma.sh>}"

mkdir -p "$out"
sed -e "s#@VERSION@#$version#" -e "s#@SHA256@#$sha#" -e "s#@MAINTAINER@#$maintainer#" \
  "$here/PKGBUILD.in" >"$out/PKGBUILD"
echo "rendered $out/PKGBUILD for letsmash-bin $version"
