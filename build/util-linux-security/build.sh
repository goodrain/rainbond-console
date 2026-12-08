#!/bin/sh
set -eu
test "$(uname -s)" = Linux
source_dir=$1
work=$2
output=$3
mkdir -p "$work" "$output"
cd "$work"
# Match Debian's hardening setting; dpkg supplies architecture-specific defaults.
export DEB_BUILD_MAINT_OPTIONS=hardening=+bindnow
eval "$(dpkg-buildflags --export=sh)"
triplet=$(dpkg-architecture -qDEB_HOST_MULTIARCH)
"$source_dir/configure" --prefix=/usr --libdir="/usr/lib/$triplet" \
    --bindir=/usr/bin --sbindir=/usr/sbin --enable-usrdir-path \
    --disable-makeinstall-chown --without-python --disable-asciidoc \
    --with-selinux --with-smack --with-cryptsetup=dlopen --disable-all-programs \
    --enable-libmount --enable-libmount-mountfd-support --enable-libblkid --enable-libuuid --enable-nsenter --enable-unshare
# Do not invoke make check or any namespace/mount command, including --version.
make -j2 libmount.la nsenter unshare
# Use libtool's installed form, not an uninstalled build-tree library.
make DESTDIR="$work/staged" install-usrlib_execLTLIBRARIES
install -m644 "$work/staged/usr/lib/$triplet/libmount.so.1.1.0" "$output/libmount.so.1.1.0"
install -m755 nsenter unshare "$output/"
dpkg-buildflags --export=sh > "$output/dpkg-buildflags.txt"
cp config.h config.log "$output/"
printf '%s\n' "$triplet" > "$output/multiarch.txt"
