#!/bin/sh
# Builds neural_host.exe (Windows x64, what the add-on ships) and neural_host (Linux, for tests) from neural_host.c
# with zig 0.13.0 (pip install ziglang==0.13.0). onnxruntime is not linked: the host loads the copy the user downloaded.
set -e
cd "$(dirname "$0")"
INC=../../unit/src/ort
python3 -m ziglang cc -target x86_64-windows-gnu -O2 -s -std=c99 -Wno-unused-result -municode -I$INC -o neural_host.exe neural_host.c ../sonic/sonic.c
python3 -m ziglang cc -target x86_64-linux-gnu -O2 -s -std=c99 -Wno-unused-result -I$INC -o neural_host neural_host.c ../sonic/sonic.c -lm -ldl
rm -f neural_host.pdb neural_host.lib
ls -la neural_host.exe neural_host
