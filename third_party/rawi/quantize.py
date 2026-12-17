#!/usr/bin/env python3
"""Quantize a RAWN fp32 Rawi container into smaller containers.

2.23: Fasih ships the int8 container made by
    python3 quantize.py rawi_fasih_fp32.rawn rawi_fasih.rawn --scheme i8row
from the fp32 rawi_fasih.rawn of Fasih 2.22 (git show v2.22:third_party/rawi/rawi_fasih.rawn); this reproduces the
shipped file byte for byte. Its answers are the same on every processor path (AVX-512, AVX2, portable) and on Windows.

Writes either
  ver 2  fp16 (already understood by Fasih 2.2's rawi_native.c)
  ver 3  mixed precision, one kind byte per tensor (needs the patched loader)

kinds: 0 fp32, 1 fp16, 2 int8 with one scale per 32-wide block, 3 int8 with one
scale per row, 4 int4 (packed, 2 per byte) with one scale per 32-wide block.
Biases stay fp32 in every scheme; they are 20 KB in total.
"""
import argparse, json, struct, sys
import numpy as np
from rawn import read_rawn

ORDER = ['emb'] + [f'{m}{l}{s}' for l in range(2) for s in ('', '_reverse') for m in ('wih', 'whh', 'b')] \
        + ['pw', 'pb', 'vw', 'vb']
BIASES = {f'b{l}{s}' for l in range(2) for s in ('', '_reverse')} | {'pb', 'vb'}


def q_int8(a, block):
    """symmetric int8, one fp32 scale per `block` contiguous weights of a row."""
    a = a.reshape(1, -1) if a.ndim == 1 else a
    rows, cols = a.shape
    if block == 0:                        # one scale per row
        amax = np.abs(a).max(axis=1, keepdims=True)
        s = np.where(amax > 0, amax / 127.0, 1.0).astype(np.float32)
        q = np.clip(np.rint(a / s), -127, 127).astype(np.int8)
        return q, s.reshape(-1)
    assert cols % block == 0
    b = a.reshape(rows, cols // block, block)
    amax = np.abs(b).max(axis=2, keepdims=True)
    s = np.where(amax > 0, amax / 127.0, 1.0).astype(np.float32)
    q = np.clip(np.rint(b / s), -127, 127).astype(np.int8).reshape(rows, cols)
    return q, s.reshape(-1)


def q_int4(a, block=32):
    a = a.reshape(1, -1) if a.ndim == 1 else a
    rows, cols = a.shape
    assert cols % block == 0
    b = a.reshape(rows, cols // block, block)
    amax = np.abs(b).max(axis=2, keepdims=True)
    s = np.where(amax > 0, amax / 7.0, 1.0).astype(np.float32)
    q = np.clip(np.rint(b / s), -7, 7).astype(np.int8).reshape(rows, cols)
    return q, s.reshape(-1)


def write_v3(path, d, W, scheme):
    with open(path, 'wb') as f:
        f.write(b'RAWN'); f.write(struct.pack('<6I', 3, d['V'], d['E'], d['H'], 2, d['D']))
        for k in ORDER:
            a = W[k]
            a = a.reshape(1, -1) if a.ndim == 1 else a
            kind = 0 if k in BIASES else scheme.get(k, 0)
            rows, cols = a.shape
            f.write(struct.pack('<BII', kind, rows, cols))
            if kind == 0:
                f.write(a.astype('<f4').tobytes())
            elif kind == 1:
                f.write(a.astype('<f2').tobytes())
            elif kind == 2:
                q, s = q_int8(a, 32); f.write(q.tobytes()); f.write(s.astype('<f4').tobytes())
            elif kind == 3:
                q, s = q_int8(a, 0); f.write(q.tobytes()); f.write(s.astype('<f4').tobytes())
            elif kind == 4:
                q, s = q_int4(a, 32)
                # nibble order: even index = low nibble, odd index = high nibble
                lo = (q[:, 0::2].astype(np.uint8) & 0x0F); hi = (q[:, 1::2].astype(np.uint8) & 0x0F)
                packed = (lo | (hi << 4)).astype(np.uint8)
                f.write(packed.tobytes()); f.write(s.astype('<f4').tobytes())
            else:
                raise SystemExit('bad kind')


def write_v2(path, d, W):
    with open(path, 'wb') as f:
        f.write(b'RAWN'); f.write(struct.pack('<6I', 2, d['V'], d['E'], d['H'], 2, d['D']))
        for k in ORDER:
            f.write(W[k].astype('<f2').tobytes())


def simulate(W, scheme):
    """quantize->dequantize in float64/32 so the fp32 model's WER cost can be seen before any C work"""
    out = {}
    for k, a in W.items():
        kind = 0 if k in BIASES else scheme.get(k, 0)
        if kind == 0: out[k] = a
        elif kind == 1: out[k] = a.astype(np.float16).astype(np.float32)
        elif kind in (2, 3):
            q, s = q_int8(a, 32 if kind == 2 else 0)
            if kind == 2:
                dq = (q.reshape(a.shape[0], -1, 32) * s.reshape(a.shape[0], -1, 1)).reshape(a.shape)
            else:
                dq = q * s.reshape(-1, 1)
            out[k] = dq.astype(np.float32)
        elif kind == 4:
            q, s = q_int4(a, 32)
            out[k] = (q.reshape(a.shape[0], -1, 32) * s.reshape(a.shape[0], -1, 1)).reshape(a.shape).astype(np.float32)
    return out


SCHEMES = {
    'fp16':        {k: 1 for k in ORDER if k not in BIASES},
    'i8row':       {k: 3 for k in ORDER if k not in BIASES},
    'i8blk32':     {k: 2 for k in ORDER if k not in BIASES},
    'i8row_whh':   {k: (3 if k.startswith('whh') else 0) for k in ORDER if k not in BIASES},
    'i8row_big':   {k: (3 if k.startswith(('wih', 'whh', 'emb', 'vw')) else 0) for k in ORDER if k not in BIASES},
    'i4blk32':     {k: 4 for k in ORDER if k not in BIASES},
    'i4wih_i8whh': {k: (4 if k.startswith('wih') else 3) for k in ORDER if k not in BIASES},
    'i8_i4wih':    {k: (4 if k.startswith('wih') else 3) for k in ORDER if k not in BIASES},
    'i4wih1_i8':   {k: (4 if k.startswith('wih1') else 3) for k in ORDER if k not in BIASES},
    'i4whh_i8':    {k: (4 if k.startswith('whh') else 3) for k in ORDER if k not in BIASES},
    'i4emb_i8':    {k: (4 if k == 'emb' else 3) for k in ORDER if k not in BIASES},
    'i8emb_fp32':  {k: (0 if k == 'emb' else 3) for k in ORDER if k not in BIASES},
}

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--scheme', required=True)
    ap.add_argument('--ver', type=int, default=3)
    a = ap.parse_args()
    d, W = read_rawn(a.src)
    if a.ver == 2:
        write_v2(a.dst, d, W)
    else:
        write_v3(a.dst, d, W, SCHEMES[a.scheme])
    import os
    print('%-14s %10d bytes  (%.2f MB)  %s' % (a.scheme, os.path.getsize(a.dst), os.path.getsize(a.dst) / 1e6, a.dst))
