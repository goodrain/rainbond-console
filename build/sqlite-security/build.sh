#!/bin/sh
set -eu
source_dir=$1
build_dir=$2
install_prefix=$3
stage_dir=${4:-}
mkdir -p "$build_dir"
cd "$build_dir"
# Preserve the feature flags from Debian's sqlite3 build, with the fixed upstream parser.
export CFLAGS='-O2 -fno-strict-aliasing -DSQLITE_SECURE_DELETE -DSQLITE_ENABLE_COLUMN_METADATA -DSQLITE_ENABLE_FTS3 -DSQLITE_ENABLE_FTS3_PARENTHESIS -DSQLITE_ENABLE_RTREE=1 -DSQLITE_SOUNDEX=1 -DSQLITE_ENABLE_UNLOCK_NOTIFY -DSQLITE_ENABLE_DBSTAT_VTAB -DSQLITE_ENABLE_DBPAGE_VTAB -DSQLITE_ALLOW_ROWID_IN_VIEW -DSQLITE_ENABLE_UPDATE_DELETE_LIMIT=1 -DSQLITE_ENABLE_LOAD_EXTENSION -DSQLITE_ENABLE_JSON1 -DSQLITE_LIKE_DOESNT_MATCH_BLOBS -DSQLITE_THREADSAFE=1 -DSQLITE_ENABLE_FTS3_TOKENIZER=1 -DSQLITE_USE_URI=1 -DSQLITE_MAX_SCHEMA_RETRY=25 -DSQLITE_ENABLE_PREUPDATE_HOOK -DSQLITE_ENABLE_SESSION -DSQLITE_ENABLE_STMTVTAB -DSQLITE_STRICT_SUBTYPE=1 -DSQLITE_MAX_VARIABLE_NUMBER=250000'
soname_flag=
if [ "$(uname -s)" = Linux ]; then soname_flag=--soname=legacy; fi
"$source_dir/configure" $soname_flag --prefix="$install_prefix" --libdir="$install_prefix/lib" \
    --disable-tcl --disable-static --update-limit \
    --fts3 --fts4 --fts5 --rtree --session --column-metadata
make -j2
if [ -n "$stage_dir" ]; then
    make DESTDIR="$stage_dir" install
else
    make install
fi
# SQLite3.54 no longer assumes a distro SONAME. Keep the normal ABI0 lookup aliases only after checking the actual ELF SONAME.
if [ "$(uname -s)" = Linux ]; then
    lib_dir="$stage_dir$install_prefix/lib"
    actual_lib=$(find "$lib_dir" -maxdepth 1 -type f -name 'libsqlite3.so*' | head -n 1)
    test -n "$actual_lib"
    readelf -d "$actual_lib" | grep -q 'SONAME.*libsqlite3.so.0'
    actual_name=$(basename "$actual_lib")
    if [ "$actual_name" != libsqlite3.so.0 ]; then ln -sf "$actual_name" "$lib_dir/libsqlite3.so.0"; fi
    if [ "$actual_name" != libsqlite3.so ]; then ln -sf "$actual_name" "$lib_dir/libsqlite3.so"; fi
fi
