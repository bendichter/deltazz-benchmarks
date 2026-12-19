# Eight-channel Zarr v3 compression

This benchmark uses the [same recordings](../results/inputs.json) as the [full-width comparison](../README.md). The [raw timings](results/trials.csv) and [summary](results/summary.csv) are included. The recordings are downloaded separately.

## Results

All 900 timed round trips passed. Each speed pair is encode / decode, decimal MB/s. The store column measures the full in-memory Zarr path. The sync column excludes the store and async scheduling.

| Method | Ratio | Store | Sync |
|---|---:|---:|---:|
| delta | 2.268× | 167.92 / 209.59 | 300.93 / 302.37 |
| fixed | 2.9067× | 183.87 / 173.27 | 439.51 / 270.01 |
| scale | 2.9067× | 145.32 / 132.65 | 287.44 / 186.37 |
| pcodec | 2.9868× | 101.06 / 436.43 | 128.45 / 743.96 |
| dz | 2.954× | 319.17 / 547.91 | 644.26 / 1002.37 |
| haar | 3.3037× | 317.41 / 529.06 | 623.47 / 890.56 |

Zarrita 0.7.7 read all 109,440,000 values of the scale variant without a mismatch. It rejected the fixed, pcodec and benchmark.dz codec names. See [the read log](results/compat.log) and [all rates](results/summary.csv).

## Where Haar helped

| Recording and band | Deltazz ratio | With Haar | Change in compressed bytes |
|---|---:|---:|---:|
| Dwiel NP07 AP | 2.038× | 2.684× | −24.1% |
| IBL CSHL047 AP | 3.520× | 3.542× | −0.6% |
| IBL CSHL047 LF | 3.392× | 4.059× | −16.4% |
| Jazayeri Perle AP | 3.901× | 3.757× | +3.8% |
| Jazayeri Perle LF | 5.131× | 4.941× | +3.9% |

Each row combines three excerpts. The Dwiel AP savings alone exceeded the net savings across the pilot. These runs compare Haar always on with Haar always off. They do not test adaptive sampling.

## Protocol

One Apple M1 Max, Python 3.12, Zarr-Python 3.4.2, Numcodecs 0.17.1, NumPy 2.5.5, pcodec 1.1.0. Each method processes the same 15 one-second, time-major, 384-channel int16 excerpts from the prior pilot. Each excerpt is divided into 48 chunks spanning eight adjacent channels for one second, 30,000 rows on AP or 2,500 on LF. Each complete excerpt is encoded and decoded once for warm-up and five times for timing. Execution order is shuffled. The script checks exact sample equality on every pass and requires identical compressed byte counts between both paths. The ratio excludes array metadata. Rates use decimal MB of original int16 data per second, summing per-excerpt median times for each direction. AP dominates the combined throughput. This measures full-array reads and writes, not single-channel access.

- **store** writes into an existing Zarr v3 MemoryStore array and reads it back through normal Python slicing. The default batched pipeline uses one concurrent operation, one worker and one chunk per batch. Timings include chunk handling, memory storage, array materialization and scheduling. Array creation, metadata opening, verification, network and filesystem I/O are excluded.
- **sync** calls each configured codec's synchronous method on the same 48 strided chunks, bypassing async scheduling and the store. This includes chunk slicing, any required contiguous copies, transposes, per-chunk codec overhead, output allocation and reassembly. These are internal methods pinned to this Zarr-Python version. They are not standalone C throughput figures.

## Method names

- **delta** transposes a chunk to channel-major order, applies numcodecs.delta to the flattened sequence and compresses with Blosc Zstd 1 and byte shuffle. The first value of each channel after the first channel is differenced against the previous channel's final value.
- **fixed** inserts numcodecs.fixedscaleoffset with offset -128, scale 1, dtype int16 after delta. This adds 128 and makes the high byte zero for differences from -128 through 127. It approximates the byte distribution of zigzag without using the same mapping.
- **scale** instead uses the scale_offset codec. This preserves the same sample values for this dataset. Unlike the fixed variant in these versions, it rejects overflow. A signed 16-bit delta above 32639 cannot be shifted by 128. The first sample and differences across flattened channel boundaries also count. Do not assume arbitrary int16 input fits.
- **pcodec** uses the same transpose, then the numcodecs.pcodec serializer at level 8, without a second compressor.
- **dz** and **haar** run the standalone C++ transform with 8-channel groups, one time block per chunk and Zstd 1 on two separate byte planes. Each channel starts independently. The latter additionally applies integer Haar. The source is adapted from the parent suite/variants.cpp. The experimental benchmark.dz serializer only wraps these kernels for a matched in-memory comparison. It requires this code and trusted inputs. Do not use it as a published format.

## Try the standalone serializer

Build the library as shown below. Importing [deltazz.py](deltazz.py) registers `benchmark.dz` in the current Python process. Both writers and readers need this import and the compiled library. Use little-endian int16 chunks with 1 to 30,000 rows and exactly eight channels. Zarr handles partial edge chunks. Set `haar=0` for temporal differences alone or `haar=1` for Haar on every chunk. The serializer includes Zstd compression.

```python
import numpy as np
import zarr
from deltazz import Deltazz

x = np.arange(1024 * 16, dtype=np.int16).reshape(1024, 16)
store = zarr.storage.MemoryStore()
a = zarr.create_array(
    store=store, shape=x.shape, dtype=x.dtype, chunks=(512, 8),
    zarr_format=3, filters=[], serializer=Deltazz(haar=1), compressors=None,
)
a[:] = x
b = zarr.open_array(store=store, mode="r")
np.testing.assert_array_equal(b[:], x)
```

## Reproduction

Use an isolated Python environment, Node 22 and a prefix containing Zstd 1.5.5 headers and lib/libzstd.a on macOS. Start at the repository root with Python assertions enabled. Set `PREFIX` to your Zstd installation directory. The first block runs synthetic tests without downloading recordings.

```sh
python -m pip install zarr==3.4.2 numcodecs==0.17.1 numpy==2.5.5 pcodec==1.1.0
cd zarr-v3
clang++ -O3 -std=c++20 -I"$PREFIX/include" -dynamiclib eight.cpp "$PREFIX/lib/libzstd.a" -o eight.dylib
python -m unittest test_deltazz
```

For the benchmark, continue from `zarr-v3/`. The scripts write local CSVs in this directory and leave the published files in `results/` intact.

```sh
python -m pip install h5py==3.16.0 remfile==0.1.17
(cd .. && python suite/get.py)
python speed.py
python summarize.py
npm ci --ignore-scripts
python compat.py
```

The compatibility script reopens generated Zarr v3 arrays in Python and checks Zarrita 0.7.7 in Node against original int16 values in logical order. It tests all methods on the first excerpt and the scale variant on all 15. Its final synthetic overflow probe is intentionally out of range for scale_offset. Zarrita's support here is read-only for scale_offset. No NWB container or cloud access was tested.
