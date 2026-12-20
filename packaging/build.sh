#!/usr/bin/env bash
# Build and unpack both packages as a normal user on Debian/Ubuntu.
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(python3 -B -c 'from watcher import __version__; print(__version__)')
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
python3 -B -m tools.build
app="$PWD/dist/the-watcher.pyz"
deb="dist/the-watcher_${version}-1_all.deb"
rpm="dist/the-watcher-${version}-1.noarch.rpm"
mkdir -p "$tmp/deb/DEBIAN"
install -Dm755 "$app" "$tmp/deb/usr/bin/the-watcher"
install -Dm644 LICENSE "$tmp/deb/usr/share/doc/the-watcher/copyright"
cat > "$tmp/deb/DEBIAN/control" <<CONTROL
Package: the-watcher
Version: $version-1
Section: net
Priority: optional
Architecture: all
Maintainer: The Watcher contributors <187840651+a1bext@users.noreply.github.com>
Depends: python3 (>= 3.10)
Suggests: libnotify-bin
Homepage: https://github.com/a1bext/the-watcher
Description: Local Linux terminal monitor for TCP usage and new peers
 View current-user sockets with IP masking and session-only history.
CONTROL
dpkg-deb --root-owner-group --build "$tmp/deb" "$deb"
mkdir -p "$tmp/rpmbuild/SOURCES"
cp "$app" LICENSE "$tmp/rpmbuild/SOURCES/"
rpmbuild --define "_topdir $tmp/rpmbuild" --define "app_version $version" \
  -bb packaging/the-watcher.spec
cp "$tmp/rpmbuild/RPMS/noarch/$(basename "$rpm")" "$rpm"

# Exercise the actual installed layouts, without changing the build machine.
dpkg-deb -x "$deb" "$tmp/check-deb"
mkdir -p "$tmp/check-rpm"
rpm2cpio "$rpm" | (cd "$tmp/check-rpm" && cpio -idm --quiet)
for extracted in "$tmp/check-deb" "$tmp/check-rpm"; do
  exe="$extracted/usr/bin/the-watcher"
  test -x "$exe"
  cmp "$exe" "$app"
  test "$("$exe" --version)" = "the-watcher $version"
  "$exe" --demo --json | python3 -m json.tool >/dev/null
done
(cd dist && sha256sum the-watcher.pyz "$(basename "$deb")" "$(basename "$rpm")" > SHA256SUMS)
