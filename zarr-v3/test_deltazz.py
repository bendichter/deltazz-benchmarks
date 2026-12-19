import unittest

import numpy as np
import zarr

from deltazz import Deltazz


class TestDeltazz(unittest.TestCase):
    def test_round_trip(self):
        x = np.random.default_rng(1).integers(-32768, 32768, (83, 19), dtype=np.int16)
        x[:2] = np.array([[-32768], [32767]])
        for haar in (0, 1):
            with self.subTest(haar=haar):
                store = zarr.storage.MemoryStore()
                a = zarr.create_array(
                    store=store, shape=x.shape, dtype=x.dtype, chunks=(32, 8),
                    zarr_format=3, filters=[], serializer=Deltazz(haar), compressors=None,
                )
                a[:] = x
                b = zarr.open_array(store=store, mode="r")
                np.testing.assert_array_equal(b[:], x, strict=True)
                np.testing.assert_array_equal(b[22:75, 7:16], x[22:75, 7:16], strict=True)

    def test_invalid_config(self):
        with self.assertRaises(ValueError):
            Deltazz(2)
        for chunks, dtype in [((32, 4), "int16"), ((30001, 8), "int16"), ((32, 8), "int32")]:
            with self.subTest(chunks=chunks, dtype=dtype), self.assertRaises(ValueError):
                zarr.create_array(
                    store=zarr.storage.MemoryStore(), shape=(40, 16), dtype=dtype,
                    chunks=chunks, zarr_format=3, filters=[], serializer=Deltazz(),
                    compressors=None,
                )
