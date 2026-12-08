#!/bin/sh
set -eu
role=${1:?build or runtime}
case "$role" in build|runtime) ;; *) exit 1 ;; esac
. /etc/os-release
test "$VERSION_CODENAME" = trixie
base=/usr/local/share/rainbond-os-security
workspace=$(mktemp -d /tmp/rainbond-mariadb-lock.XXXXXX)
rmdir "$workspace"
python "$base/verify_packages.py" prepare --lock "$base/mariadb-package-lock.json" --role "$role" --workspace "$workspace"
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get -o Dpkg::Options::=--force-confold install -y --no-install-recommends "$workspace"/debs/*.deb
# Preserve the previously reviewed single compatibility alias.
if [ ! -e /usr/bin/mysql ]; then ln -s mariadb /usr/bin/mysql; fi
python "$base/verify_packages.py" installed --lock "$base/mariadb-package-lock.json" --role "$role" --workspace "$workspace" --output "$base/mariadb-installed-provenance.json"
rm -rf "$workspace" /var/lib/apt/lists/*
