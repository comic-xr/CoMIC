#!/usr/bin/env bash
# Builds the WebAssembly kernel (needs clang + wasm-ld, LLVM 15 or newer).
# The built files are committed in public/wasm/, so you only need this if you
# change kernel.c.
#
#   kernel_mt.wasm  multi-threaded: imports a SHARED memory, used by the worker pool
#   kernel_st.wasm  single-threaded fallback when the page is not cross-origin isolated
set -euo pipefail
cd "$(dirname "$0")"
OUT=../public/wasm
mkdir -p "$OUT"
COMMON="--target=wasm32 -O3 -nostdlib -fno-builtin -mbulk-memory -Wl,--no-entry -Wl,--import-memory -Wl,--max-memory=4294967296 -Wl,--export=__heap_base"

clang $COMMON -matomics -Wl,--shared-memory -Wl,--export=__stack_pointer \
  -o "$OUT/kernel_mt.wasm" kernel.c
clang $COMMON -Wl,--export=__stack_pointer \
  -o "$OUT/kernel_st.wasm" kernel.c
ls -l "$OUT"
