"""Check the actual planes against an independent NumPy implementation."""

import ctypes as ct
import os
from pathlib import Path

import numpy as np
from run import native, verify

z = ct.CDLL(os.environ.get("PREFIX", "/opt/miniconda3") + "/lib/libzstd.dylib")
z.ZSTD_decompress.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t]
z.ZSTD_decompress.restype = ct.c_size_t


def check(x):
    block = 1250 if len(x) == 2500 else 2000
    for m in [0, 1]:
        enc, dec = native(x, m, block)
        b = enc()
        verify(x, dec(b))
        p = 0
        for i in range(0, len(x), block):
            v = x[i : i + block].copy()
            v[1:] = np.diff(v, axis=0)
            if m:
                n = v.shape[1]
                while n > 1:
                    k = n // 2
                    a = v[:, : 2 * k : 2]
                    d = v[:, 1 : 2 * k : 2] - a
                    v[:, :n] = np.concatenate(
                        (a + (d >> 1), v[:, 2 * k : n], d), axis=1
                    )
                    n -= k
            u = ((v << 1) ^ (v >> 15)).view(np.uint16)
            for expected in [u.astype(np.uint8), (u >> 8).astype(np.uint8)]:
                n = int.from_bytes(b[p : p + 4], "little")
                p += 4
                y = np.empty(expected.shape, np.uint8)
                assert (
                    z.ZSTD_decompress(y.ctypes.data, y.size, b[p : p + n], n) == y.size
                )
                assert np.array_equal(y, expected)
                p += n
        assert p == len(b)


import json

for key in json.loads(Path("results/inputs.json").read_text()):
    x = np.load(key + ".npy")
    assert (
        x.flags.c_contiguous
        and x.shape in [(2500, 384), (30000, 384)]
        and x.dtype == np.int16
    )
    check(x)
for x in [
    np.random.default_rng(11).integers(-32768, 32768, (2500, 384), dtype=np.int16),
    np.zeros((2500, 384), np.int16),
    np.tile(np.array([-32768, 32767], np.int16), (2500, 192)),
]:
    check(x)
    for m in range(6):
        enc, dec = native(x, m, 1250)
        verify(x, dec(enc()))
print("All standalone plane and stress checks passed.")
