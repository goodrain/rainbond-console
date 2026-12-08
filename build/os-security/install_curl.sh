#!/bin/sh
set -eu
role=${1:?build or runtime}
case "$role" in build|runtime) ;; *) exit 1 ;; esac
. /etc/os-release
test "$VERSION_CODENAME" = trixie
base=/usr/local/share/rainbond-os-security
workspace=$(mktemp -d /tmp/rainbond-curl-lock.XXXXXX)
rmdir "$workspace"
python "$base/verify_packages.py" prepare --lock "$base/curl-package-lock.json" --role "$role" --workspace "$workspace"
# Only the preverified local fixed packages come from backports. Ordinary
# dependencies still use the image's authenticated Trixie sources.
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$workspace"/debs/*.deb
python "$base/verify_packages.py" installed --lock "$base/curl-package-lock.json" --role "$role" --workspace "$workspace" --output "$base/curl-installed-provenance.json"
rm -rf "$workspace" /var/lib/apt/lists/*
