#!/bin/sh
# Builds phonon_host.exe (Windows x64, what the add-on ships) and phonon_host (Linux, for tests) from phonon_host.c
# with zig 0.13.0 (pip install ziglang==0.13.0). The Phonon runtime is not linked: the host loads the copy the user
# downloaded.
set -e
cd "$(dirname "$0")"
python3 -m ziglang cc -target x86_64-windows-gnu -O2 -s -std=c99 -Wall -Wno-unused-result -municode -o phonon_host.exe phonon_host.c ../sonic/sonic.c
python3 -m ziglang cc -target x86_64-linux-gnu -O2 -s -std=c99 -Wall -Wno-unused-result -o phonon_host phonon_host.c ../sonic/sonic.c -lm -ldl
rm -f phonon_host.pdb phonon_host.lib
ls -la phonon_host.exe phonon_host
