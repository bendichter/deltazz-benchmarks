"""Fetch only the DANDI ranges identified by the published input manifest."""

import hashlib
import json
from pathlib import Path

import h5py
import numpy as np
import remfile

manifest = json.loads(Path("results/inputs.json").read_text())
for key, meta in manifest.items():
    path = Path(key + ".npy")
    if path.exists():
        x = np.load(path)
    else:
        start = meta["start"]
        with h5py.File(remfile.File(meta["url"]), "r") as f:
            x = np.ascontiguousarray(f[meta["path"]][start : start + meta["shape"][0]])
    if (
        list(x.shape) != meta["shape"]
        or x.dtype != np.int16
        or not x.flags.c_contiguous
        or hashlib.sha256(x).hexdigest() != meta["sha256"]
    ):
        raise ValueError(f"Data differ from the benchmark for {key}")
    if not path.exists():
        np.save(path, x)
    path.with_suffix(".json").write_text(json.dumps(meta))
    print(key, "verified", flush=True)
