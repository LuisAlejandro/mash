#!/bin/bash
# Repackage the Linux payload as a Fedora RPM.
#
#   build-rpm.sh dist/letsmash-<version>-linux-<amd64|arm64>.tar.gz
#
# Runs on Fedora (anything with rpmbuild) of the payload's architecture: the
# payload is built by packaging/build-linux.sh on Ubuntu, and this only places
# its files. Writes dist/letsmash-<version>-linux-<arch>.rpm, named like the
# .deb release assets. Does not install anything.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"

payload="${1:?usage: build-rpm.sh <letsmash-version-linux-arch.tar.gz>}"
[ -f "$payload" ] || {
  echo "no such payload: $payload" >&2
  exit 1
}
payload="$(cd "$(dirname "$payload")" && pwd)/$(basename "$payload")"
name="$(basename "$payload")"
[[ "$name" =~ ^letsmash-([0-9]+\.[0-9]+\.[0-9]+)-linux-(amd64|arm64)\.tar\.gz$ ]] || {
  echo "$name is not a letsmash payload archive" >&2
  exit 1
}
version="${BASH_REMATCH[1]}"
debarch="${BASH_REMATCH[2]}"
case "$debarch" in
amd64) rpmarch=x86_64 ;;
arm64) rpmarch=aarch64 ;;
esac
command -v rpmbuild >/dev/null 2>&1 || {
  echo "missing rpmbuild; install rpm-build" >&2
  exit 1
}

top="$(mktemp -d)"
trap 'rm -rf "$top"' EXIT
mkdir -p "$top/SOURCES"
cp "$payload" "$top/SOURCES/"

# The container lifecycle test upgrades an earlier packaging revision.
release=1
if [ "${MASH_TEST_REVISION:-}" = 0.1 ]; then release=0.1; fi
rpmbuild -bb --target "$rpmarch" \
  --define "mash_release $release" \
  --define "_topdir $top" \
  --define "mash_version $version" \
  --define "mash_payload $name" \
  "$root/packaging/linux/rpm/letsmash.spec"

mkdir -p "$root/dist"
dest="$root/dist/letsmash-$version-linux-$debarch.rpm"
cp "$top/RPMS/$rpmarch/letsmash-$version-$release.$rpmarch.rpm" "$dest"
echo "built $dest"
