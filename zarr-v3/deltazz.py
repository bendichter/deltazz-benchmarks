"""Experimental Zarr v3 serializer for trusted eight-channel benchmark chunks."""

import asyncio
import ctypes as ct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from zarr.abc.codec import ArrayBytesCodec
from zarr.registry import register_codec

lib = ct.CDLL(str(Path(__file__).with_name("eight.dylib")))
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


@dataclass(frozen=True)
class Deltazz(ArrayBytesCodec):
    haar: int = 0
    is_fixed_size = False

    def __post_init__(self):
        if self.haar not in (0, 1):
            raise ValueError("haar must be 0 or 1")

    @staticmethod
    def _validate(shape, dtype):
        if len(shape) != 2 or shape[1] != 8 or not 1 <= shape[0] <= 30000:
            raise ValueError("Expected chunks of shape (1 to 30000 rows, 8 channels)")
        if dtype.to_native_dtype() != np.dtype("<i2"):
            raise ValueError("Expected little-endian int16")

    def validate(self, *, shape, dtype, chunk_grid):
        self._validate(chunk_grid.chunk_shape, dtype)

    def to_dict(self):
        return dict(name="benchmark.dz", configuration=dict(haar=self.haar))

    @classmethod
    def from_dict(cls, d):
        return cls(**d["configuration"])

    def compute_encoded_size(self, *args):
        raise NotImplementedError

    def _encode_sync(self, b, s):
        x = np.ascontiguousarray(b.as_ndarray_like())
        self._validate(s.shape, s.dtype)
        if x.shape != s.shape or x.dtype != np.int16:
            raise ValueError("Input does not match the int16 chunk specification")
        buf = np.empty(x.nbytes * 2 + 4096, np.uint8)
        n = fn(0, x.ctypes.data, len(x), len(x), self.haar, buf.ctypes.data, len(buf))
        if n <= 0:
            raise ValueError("Deltazz encoding failed")
        return s.prototype.buffer.from_bytes(buf[:n].tobytes())

    def _decode_sync(self, b, s):
        self._validate(s.shape, s.dtype)
        z = b.to_bytes()
        y = np.empty(s.shape, np.int16)
        if fn(1, y.ctypes.data, len(y), len(y), self.haar, z, len(z)) != len(z):
            raise ValueError("Invalid deltazz frame")
        return s.prototype.nd_buffer.from_ndarray_like(y)

    async def _encode_single(self, b, s):
        return await asyncio.to_thread(self._encode_sync, b, s)

    async def _decode_single(self, b, s):
        return await asyncio.to_thread(self._decode_sync, b, s)


register_codec("benchmark.dz", Deltazz)
