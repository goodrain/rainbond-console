#!/bin/sh
# A native builder only; no runtime installation or final tar/cp CLI execution.
# Configure may compile/run ordinary conftest probes using the newly built
# libacl. Do not run this script during the local source-only peer review.
set -eu
acl_tar_sources=$1
acl_tar_work=$2
acl_tar_output=$3
acl_tar_helpers=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
for acl_tar_path in "$acl_tar_sources" "$acl_tar_work" "$acl_tar_output"; do
    case "$acl_tar_path" in /*) ;; *) exit 1 ;; esac
done
CC=cc
export CC
python3 "$acl_tar_helpers/prepare_source.py" verify "$acl_tar_sources"
test ! -e "$acl_tar_work"
test ! -e "$acl_tar_output"
mkdir -p "$acl_tar_work/acl" "$acl_tar_work/tar" "$acl_tar_work/coreutils" "$acl_tar_output/libacl"
acl_tar_triplet=$(dpkg-architecture -qDEB_HOST_MULTIARCH)
case "$acl_tar_triplet" in x86_64-linux-gnu|aarch64-linux-gnu) ;; *) exit 1 ;; esac
export DEB_BUILD_MAINT_OPTIONS=hardening=+all
acl_tar_flags=$(dpkg-buildflags --export=sh)
eval "$acl_tar_flags"
cd "$acl_tar_work/acl"
"$acl_tar_sources/acl-2.4.0/configure" --prefix=/usr \
    --libdir="/usr/lib/$acl_tar_triplet" --disable-static --enable-shared --disable-rpath
# No getfacl/setfacl/chacl target is built or distributed.
make -j2 libacl.la
make install-libLTLIBRARIES install-data-local DESTDIR="$acl_tar_work/stage"
cd "$acl_tar_work/tar"
export DEB_BUILD_MAINT_OPTIONS=hardening=+all,future=+lfs
export DEB_CFLAGS_MAINT_APPEND='-Wall -Wno-analyzer-null-argument'
eval "$(dpkg-buildflags --export=sh)"
CPPFLAGS="$CPPFLAGS -I$acl_tar_work/stage/usr/include"
LDFLAGS="$LDFLAGS -L$acl_tar_work/stage/usr/lib/$acl_tar_triplet"
export CPPFLAGS LDFLAGS
# Restrict configure's normal tests to the just-built additive-ABI library.
LD_LIBRARY_PATH="$acl_tar_work/stage/usr/lib/$acl_tar_triplet"
export LD_LIBRARY_PATH
"$acl_tar_sources/tar-1.35+dfsg/configure" --prefix=/usr RSH=/usr/bin/rsh \
    --libexecdir=/usr/sbin --enable-backup-scripts --with-lzma=xz \
    --disable-silent-rules --with-posix-acls --enable-acl
# Configure must not silently disable ACL handling.
python3 - "$acl_tar_work/tar/config.h" <<'PY'
from pathlib import Path
import re,sys
text=Path(sys.argv[1]).read_text()
for macro in ['HAVE_POSIX_ACLS','USE_ACL','HAVE_ACL_LIBACL_H']:
 pattern = r'^#define '+macro+(r'(?:[ \t]+1|[ \t]+/\*\*/|[ \t]*)[ \t]*$' if macro=='HAVE_POSIX_ACLS' else r' 1$')
 if not re.search(pattern,text,re.M):raise SystemExit('Required ACL configure feature missing: '+macro)
PY
make -C gnu -j2 all
make -C lib -j2 all
make -C src -j2 tar
install -m755 src/tar "$acl_tar_output/tar"
cp -a "$acl_tar_work/stage/usr/lib/$acl_tar_triplet/"libacl.so* "$acl_tar_output/libacl/"
printf '%s\n' "$acl_tar_flags" > "$acl_tar_output/acl-dpkg-buildflags.txt"
dpkg-buildflags --export=sh > "$acl_tar_output/tar-dpkg-buildflags.txt"
cp "$acl_tar_work/acl/include/config.h" "$acl_tar_output/acl-config.h"
cp "$acl_tar_work/tar/config.h" "$acl_tar_output/tar-config.h"
cp "$acl_tar_sources/source-provenance.json" "$acl_tar_output/source-provenance.json"
cp "$acl_tar_sources/acl-signature.log" "$acl_tar_output/acl-source-signature.log"
# Build only cp from the exact original Trixie coreutils source and patches.
cd "$acl_tar_work/coreutils"
export DEB_BUILD_MAINT_OPTIONS=hardening=+all
export DEB_CFLAGS_MAINT_APPEND='-DSYSLOG_SUCCESS -DSYSLOG_FAILURE -DSYSLOG_NON_ROOT'
eval "$(dpkg-buildflags --export=sh)"
CPPFLAGS="$CPPFLAGS -I$acl_tar_work/stage/usr/include"
LDFLAGS="$LDFLAGS -L$acl_tar_work/stage/usr/lib/$acl_tar_triplet"
export CPPFLAGS LDFLAGS
"$acl_tar_sources/coreutils-9.7/configure" --prefix=/usr --disable-rpath --enable-systemd \
    --enable-install-program=arch --with-openssl=auto-gpl-compat \
    --with-packager=Debian --with-packager-version=9.7-3
python3 - "$acl_tar_work/coreutils/lib/config.h" <<'PYCP'
from pathlib import Path
import re,sys
text=Path(sys.argv[1]).read_text()
for macro in ['USE_ACL','USE_XATTR','HAVE_ACL_SET_FD']:
 if not re.search(r'^#define '+macro+r' 1$',text,re.M):raise SystemExit('Required cp configure feature missing: '+macro)
PYCP
make -j2 -f Makefile -f "$acl_tar_helpers/coreutils-cp-prerequisites.mk" rainbond-cp-prerequisites
make -j2 src/cp
install -m755 src/cp "$acl_tar_output/cp"
dpkg-buildflags --export=sh > "$acl_tar_output/cp-dpkg-buildflags.txt"
cp lib/config.h "$acl_tar_output/cp-config.h"
# Only inspect ELF metadata here. A must separately run the approved normal
# functionality checks and verify all final actual rootfs paths before adoption.
python3 "$acl_tar_helpers/record-build.py" "$acl_tar_output"
