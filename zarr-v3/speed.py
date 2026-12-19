import csv
import hashlib
import json
import random
import time
from pathlib import Path

import numcodecs
import numpy as np
import zarr
from zarr.codecs import (
    BloscCodec,
    Delta,
    FixedScaleOffset,
    PCodec,
    ScaleOffset,
    TransposeCodec,
)
from zarr.core.array_spec import ArrayConfig, ArraySpec
from zarr.core.buffer import default_buffer_prototype

from deltazz import Deltazz

zarr.config.set(
    {"async.concurrency": 1, "threading.max_workers": 1, "codec_pipeline.batch_size": 1}
)
numcodecs.blosc.set_nthreads(1)
methods = ["delta", "fixed", "scale", "pcodec", "dz", "haar"]


def options(name):
    t = TransposeCodec(order=(1, 0))
    if name in ("dz", "haar"):
        return dict(
            filters=[], serializer=Deltazz(int(name == "haar")), compressors=None
        )
    if name == "pcodec":
        return dict(filters=[t], serializer=PCodec(level=8), compressors=None)
    f = [t, Delta(dtype="int16")]
    if name == "fixed":
        f.append(FixedScaleOffset(dtype="int16", offset=-128, scale=1))
    if name == "scale":
        f.append(ScaleOffset(offset=-128, scale=1))
    return dict(
        filters=f,
        compressors=[BloscCodec(cname="zstd", clevel=1, shuffle="shuffle", typesize=2)],
    )


def create(name, x, store):
    return zarr.create_array(
        store=store,
        shape=x.shape,
        dtype=x.dtype,
        chunks=(len(x), 8),
        zarr_format=3,
        **options(name),
    )


def setup(name, x):
    store = zarr.storage.MemoryStore()
    a = create(name, x, store)
    proto = default_buffer_prototype()
    spec = ArraySpec(
        a.chunks,
        a.metadata.data_type,
        0,
        ArrayConfig(order="C", write_empty_chunks=False),
        proto,
    )
    chain = []
    for c in a.metadata.codecs:
        chain.append((c, spec))
        spec = c.resolve_metadata(spec)

    def direct():
        payload = []
        start = time.perf_counter_ns()
        for j in range(0, 384, 8):
            b = proto.nd_buffer.from_ndarray_like(x[:, j : j + 8])
            for c, s in chain:
                b = c._encode_sync(b, s)
            payload.append(b)
        mid = time.perf_counter_ns()
        y = np.empty_like(x)
        for j, b in enumerate(payload):
            for c, s in reversed(chain):
                b = c._decode_sync(b, s)
            y[:, j * 8 : j * 8 + 8] = b.as_ndarray_like()
        end = time.perf_counter_ns()
        return y, sum(map(len, payload)), mid - start, end - mid

    def full():
        start = time.perf_counter_ns()
        a[:] = x
        mid = time.perf_counter_ns()
        y = a[:]
        end = time.perf_counter_ns()
        return (
            y,
            sum(len(b) for k, b in store._store_dict.items() if k.startswith("c/")),
            mid - start,
            end - mid,
        )

    return {"sync": direct, "store": full}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions to verify benchmark output")
    rng = random.Random(4252)
    manifest = json.loads(Path("../results/inputs.json").read_text())
    keys = list(manifest)
    rng.shuffle(keys)
    with open("trials.csv", "w") as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow(
            [
                "sample",
                "method",
                "path",
                "rep",
                "raw",
                "bytes",
                "encode_ns",
                "decode_ns",
            ]
        )
        for key in keys:
            x = np.load("../" + key + ".npy")
            assert hashlib.sha256(x).hexdigest() == manifest[key]["sha256"]
            print(key, flush=True)
            tasks = [(m, k, fun) for m in methods for k, fun in setup(m, x).items()]
            sizes = {}
            for rep in range(6):
                rng.shuffle(tasks)
                for m, k, fun in tasks:
                    y, n, t, u = fun()
                    assert y.dtype == x.dtype and np.array_equal(x, y), (m, k)
                    assert sizes.setdefault(m, n) == n, (m, k, n, sizes)
                    if rep:
                        w.writerow([key, m, k, rep, x.nbytes, n, t, u])
                    del y
            assert hashlib.sha256(x).hexdigest() == manifest[key]["sha256"]
            out.flush()
