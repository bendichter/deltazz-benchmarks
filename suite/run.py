import csv
import ctypes as ct
import hashlib
import json
import random
import subprocess
import time
from pathlib import Path

import blosc2_deltazz as bd
import numpy as np
import pcodec as pc

lib = ct.CDLL("./variants.dylib")
fn = lib.codec
fn.argtypes = [
    ct.c_int,
    ct.c_void_p,
    ct.c_int,
    ct.c_int,
    ct.c_int,
    ct.c_void_p,
    ct.c_int,
]


def native(x, m, block):
    def enc():
        buf = np.empty(x.nbytes * 2 + 4096, np.uint8)
        sz = fn(0, x.ctypes.data, len(x), block, m, buf.ctypes.data, len(buf))
        assert sz > 0
        return buf[:sz].tobytes()

    def dec(b):
        a = np.empty_like(x)
        assert fn(1, a.ctypes.data, len(x), block, m, b, len(b)) == len(b)
        return a

    return enc, dec


def codecs(x):
    from stock import stock

    yield from stock(x)
    block = bd.time_blocks(x.shape)
    cfg = pc.ChunkConfig(compression_level=8)
    yield (
        "pcodec8",
        lambda: pc.standalone.simple_compress(x.T.copy().ravel(), cfg),
        lambda b: pc.standalone.simple_decompress(b).reshape(x.shape[::-1]).T.copy(),
    )
    for mode, name in enumerate(["Blosc", "Blosc-Haar"]):
        yield (
            name,
            lambda mode=mode: bd.encode_chunk(x, block, filters_meta=[mode]),
            lambda b: bd.decode_chunk(b, x.shape, x.dtype),
        )
    for m, name in enumerate(
        ["Planes", "Planes-Haar", "FIRE-planes", "FIRE-Haar", "Split286", "VBZ"]
    ):
        yield name, *native(x, m, block[0])
    yield "Planes-whole", *native(x, 0, len(x))


def verify(x, y):
    assert x.shape == y.shape and y.dtype == x.dtype and np.array_equal(x, y)


rng = random.Random(4242)


def main():
    if not __debug__:
        raise RuntimeError("Run without -O to keep verification active")
    manifest = json.loads(Path("results/inputs.json").read_text())
    files = sorted(Path(k + ".npy") for k in manifest)
    rng.shuffle(files)
    with open("trials.csv", "w") as out:
        w = csv.writer(out)
        w.writerow(
            ["sample", "codec", "rep", "raw", "compressed", "encode_s", "decode_s"]
        )
        for path in files:
            x = np.load(path)
            assert x.shape in [(30000, 384), (2500, 384)] and x.dtype == np.int16
            digest = json.loads(path.with_suffix(".json").read_text())["sha256"]
            assert (
                x.flags.c_contiguous
                and hashlib.sha256(x).hexdigest()
                == digest
                == manifest[path.stem]["sha256"]
            )
            print(path, flush=True)
            data = subprocess.check_output(
                ["./ref", "384", str(len(x))], input=x.tobytes()
            ).decode()
            for line in data.splitlines():
                f, i, n, t, u = line.split()
                if int(i):
                    w.writerow(
                        [
                            path.stem,
                            ["Sprintz-Delta", "Sprintz-FIRE"][int(f)],
                            i,
                            x.nbytes,
                            n,
                            t,
                            u,
                        ]
                    )
            methods = list(codecs(x))
            for rep in range(6):
                rng.shuffle(methods)
                for name, enc, dec in methods:
                    start = time.perf_counter_ns()
                    b = enc()
                    mid = time.perf_counter_ns()
                    y = dec(b)
                    end = time.perf_counter_ns()
                    verify(x, y)
                    if rep:
                        w.writerow(
                            [
                                path.stem,
                                name,
                                rep,
                                x.nbytes,
                                len(b),
                                (mid - start) / 1e9,
                                (end - mid) / 1e9,
                            ]
                        )
                    del b, y
            assert (
                x.flags.c_contiguous
                and hashlib.sha256(x).hexdigest()
                == digest
                == manifest[path.stem]["sha256"]
            )
            out.flush()


if __name__ == "__main__":
    main()
