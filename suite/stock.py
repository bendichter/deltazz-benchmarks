import ctypes as ct

import numpy as np
from numcodecs import Blosc, blosc

blosc.set_nthreads(1)
delta = ct.CDLL("./stock.dylib").delta
delta.argtypes = [ct.c_int, ct.c_void_p, ct.c_void_p, ct.c_int]
delta.restype = None


def stock(x):
    for bs in [0, 2000 * 384 * 2]:
        codec = Blosc(cname="zstd", clevel=1, shuffle=Blosc.SHUFFLE, blocksize=bs)

        def enc(codec=codec):
            z = np.empty_like(x)
            delta(0, x.ctypes.data, z.ctypes.data, len(x))
            return codec.encode(z)

        def dec(b, codec=codec):
            z = np.frombuffer(codec.decode(b), dtype=np.uint16)
            y = np.empty_like(x)
            delta(1, y.ctypes.data, z.ctypes.data, len(x))
            return y

        yield "Stock-default" if bs == 0 else "Stock-large", enc, dec
