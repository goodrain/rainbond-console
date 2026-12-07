#!/bin/sh
set -eu
source=$1
work=$2
output=$3
mkdir -p "$work" "$output"
cd "$work"
export DEB_BUILD_MAINT_OPTIONS=hardening=+bindnow
eval "$(dpkg-buildflags --export=sh)"
triplet=$(dpkg-architecture -qDEB_HOST_MULTIARCH)
"$source/configure" --prefix=/usr --with-shared --without-normal --without-profile --without-debug \
    --without-ada --without-tests --with-progs --enable-widec --with-gpm \
    --disable-rpath --disable-relink --disable-stripping --enable-const --enable-pc-files \
    --enable-symlinks --disable-setuid-environ --disable-root-access --disable-termcap \
    --with-default-terminfo-dir=/etc/terminfo --with-terminfo-dirs=/etc/terminfo:/lib/terminfo:/usr/share/terminfo \
    --with-ticlib=tic --with-termlib=tinfo --with-versioned-syms --disable-wattr-macros \
    --disable-pkg-ldflags --enable-overwrite --with-xterm-kbs=del --libdir="/usr/lib/$triplet"
# Build support libraries only inside this build stage; ship no rebuilt library or terminfo database.
make -j2 libs
make -C progs -j2 infocmp
install -m755 progs/infocmp "$output/infocmp"
cp include/ncurses_cfg.h "$output/ncurses_cfg.h"
dpkg-buildflags --export=sh > "$output/dpkg-buildflags.txt"
