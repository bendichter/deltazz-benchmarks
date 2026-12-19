import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import zarr

from speed import create, methods

if not __debug__:
    raise RuntimeError("Enable Python assertions to verify benchmark output")

with TemporaryDirectory(dir=".") as root:
    root = Path(root).resolve()
    for i, key in enumerate(json.loads(Path("../results/inputs.json").read_text())):
        x = np.load("../" + key + ".npy")
        x.tofile(root / "expected.bin")
        names = methods if i == 0 else ["scale"]
        for name in names:
            path = root / (key + "-" + name)
            a = create(name, x, str(path))
            a[:] = x
            assert np.array_equal(zarr.open_array(str(path), mode="r")[:], x)
        subprocess.run(["node", "test.mjs", str(root), key, *names], check=True)
    x = np.zeros((16, 8), dtype=np.int16)
    x[1] = 32767
    for m in ("fixed", "scale"):
        try:
            a = create(m, x, zarr.storage.MemoryStore())
            a[:] = x
            assert np.array_equal(x, a[:])
            print(m, True)
        except ValueError as e:
            if m != "scale" or "outside the range" not in str(e):
                raise
            print(m, type(e).__name__, str(e)[:250])
