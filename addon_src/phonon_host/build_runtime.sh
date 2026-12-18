#!/bin/sh
# Builds the Phonon runtime, ptts_ffi.dll (Windows x64), from a pinned commit of Gradium's xn-ptts, so Fasih can offer a
# runtime of its own instead of an older build. Run it in Git Bash on Windows with Rust (rustup, MSVC toolchain).
#
# Why a pinned commit: every build is then the same engine, and moving to a newer one is a deliberate, tested change.
# Why this commit and not an older build: from xn-ptts 2026-12 on, the runtime hands over each frame as it is made
# ("one wait per frame when decoding inline") and fades in each chunk to remove the click at its start. Older builds
# (e851445, 2026-10-27) give the first two frames one by one and then batches of several, which no start hold in
# phonon_host can hide at a fast rate without a long wait.
#
# The flags follow Gradium's own x86_64-pc-windows-msvc release: x86-64-v3 (AVX2, FMA, F16C) and a static C runtime, so
# the DLL needs no Visual C++ redistributable. A processor without AVX2 cannot run it: offer it only where the CPU has
# AVX2, or build a second DLL without -C target-cpu.
#
# The ptts_ffi.dll Fasih publishes was cross-built from Linux the same way, with cargo-zigbuild for the
# x86_64-pc-windows-gnu target and ptts_ffi.def as its export list (-C link-arg=ptts_ffi.def); either build works.
#
# usage: addon_src/phonon_host/build_runtime.sh [WORK_DIR]   (default: ./build/phonon-runtime)
# output: WORK_DIR/out/ptts_ffi.dll and ptts_ffi.dll.sha256 (as sha256sum prints it, for the catalogue)
set -e
COMMIT=dbfc15b6d405801b1c8347a5483653b8ba78e32e     # 2026-12-14; full hash, as fetching by a short one is not reliable
ORIGIN=${PTTS_ORIGIN:-https://github.com/gradium-ai/xn-ptts}
TARGET=x86_64-pc-windows-msvc
WORK=${1:-build/phonon-runtime}
SRC=$WORK/xn-ptts
OUT=$WORK/out
mkdir -p "$WORK" "$OUT"

if [ ! -d "$SRC/.git" ]; then
  git init -q "$SRC"
  git -C "$SRC" remote add origin "$ORIGIN"
fi
if [ "$(git -C "$SRC" rev-parse -q --verify HEAD 2>/dev/null || true)" != "$COMMIT" ]; then
  git -C "$SRC" fetch -q --depth 1 origin "$COMMIT"
  git -C "$SRC" checkout -q --force "$COMMIT"
fi
[ "$(git -C "$SRC" rev-parse HEAD)" = "$COMMIT" ] || { echo "xn-ptts is not at $COMMIT" >&2; exit 1; }
# 3.0: Fasih's one change to the runtime: ptts_set_condition, so phonon_host can set the model's own speed
# (duration_delta). Applied on a clean checkout; nothing else in xn-ptts is changed.
HERE=$(cd "$(dirname "$0")" && pwd)
git -C "$SRC" checkout -q -- .
git -C "$SRC" apply "$HERE/ptts-set-condition.patch"

rustup target add "$TARGET" >/dev/null
( cd "$SRC" && RUSTFLAGS="-C target-cpu=x86-64-v3 -C target-feature=+crt-static" \
    cargo build -q -p ptts-ffi --release --target "$TARGET" )

cp "$SRC/target/$TARGET/release/ptts_ffi.dll" "$OUT/ptts_ffi.dll"
( cd "$OUT" && sha256sum ptts_ffi.dll > ptts_ffi.dll.sha256 && cat ptts_ffi.dll.sha256 )
