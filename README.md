# Standalone deltazz benchmarks

Can a small C++ implementation match [Ryan Ly’s Blosc2 deltazz filter](https://github.com/rly/blosc2-deltazz/tree/74691e7edf1bed172497fbf7f687ec1f5084c630) on Neuropixels recordings? In this pilot, compressed sizes differed by less than 0.01% in both modes. The standalone implementation encoded 26% faster with temporal differences alone and 15% faster with Haar. Decoding was 8% faster and 2% slower, respectively.

For the Python comparison, jump to [Zarr v3 with eight-channel chunks](#zarr-v3-with-eight-channel-chunks).

## Full-width chunks (384 channels)

| Method | Ratio | Encode (MB/s) | Decode (MB/s) |
|---|---:|---:|---:|
| pcodec 8, channel-major | 2.986× | 144 | 843 |
| Separate transform + stock Blosc, large blocks | 2.959× | 1,071 | 1,244 |
| Blosc2 deltazz | 2.957× | 1,397 | 2,177 |
| Standalone deltazz | 2.957× | 1,764 | 2,359 |
| Blosc2 deltazz with Haar | 3.348× | 1,266 | 1,892 |
| Standalone deltazz with Haar | 3.348× | 1,456 | 1,848 |

These are single-threaded, in-memory chunk measurements on one Apple M1 Max. The stock Blosc row applies a separate delta and zigzag transform before Blosc, outside Zarr. The Dwiel AP series accounts for most of the aggregate Haar gain. Haar increased file sizes on both Jazayeri series. See the [per-series analysis](findings.md), [summary CSV](results/summary.csv), [raw timings](results/trials.csv) and [input manifest](results/inputs.json).

## Zarr v3 with eight-channel chunks

On the same 15 excerpts, **standalone deltazz with Haar** produced the smallest output and wrote data 3.1× as fast as pcodec 8. Plain deltazz read fastest. Enabling Haar reduced compressed bytes by 10.6% relative to plain deltazz and slowed reads by 3.4% overall. The harness applies Haar to every chunk when enabled. Dwiel AP drove the overall savings, and both Jazayeri series got larger.

| Zarr v3 pipeline | Ratio | Write (MB/s) | Read (MB/s) |
|---|---:|---:|---:|
| Transpose → Delta → Blosc | 2.268× | 168 | 210 |
| Transpose → Delta → FixedScaleOffset → Blosc | 2.907× | 184 | 173 |
| Transpose → Delta → ScaleOffset → Blosc | 2.907× | 145 | 133 |
| Transpose → pcodec 8 | 2.987× | 101 | 436 |
| Standalone deltazz | 2.954× | 319 | 548 |
| Standalone deltazz with Haar | 3.304× | 317 | 529 |

These rates include Zarr-Python 3.4.2 writing and reading whole arrays in a MemoryStore with one worker. Each one-second excerpt spans 48 chunks. The smaller chunks and Zarr overhead make these numbers unsuitable for direct comparison with the full-width table. Blosc uses byte shuffle and Zstd level 1. Both offset filters add 128 to signed deltas to approximate zigzag.

**Compatibility.** Zarrita 0.7.7 read all 109,440,000 samples from the ScaleOffset pipeline exactly. The Python writer rejects shifted values outside int16, so this pipeline can fail on other recordings. Zarrita rejected FixedScaleOffset, pcodec and the [experimental deltazz serializer](zarr-v3/deltazz.py) in this test. The serializer requires the [standalone C++ kernel](zarr-v3/eight.cpp) and Zstd. It runs without Blosc2.

See the [setup and codec-only timings](zarr-v3/README.md), [benchmark harness](zarr-v3/speed.py), [per-series results](zarr-v3/results/summary.csv), [raw trials](zarr-v3/results/trials.csv) and [Zarrita checks](zarr-v3/results/compat.log).

## Try the 384-channel standalone encoder

The [C++ implementation](suite/variants.cpp) differences each channel along time, optionally applies a reversible integer Haar transform across channels, then zigzag-encodes each result. It collects the low and high bytes separately and compresses each plane with Zstd level 1. State resets at each block boundary.

The [smoke test](suite/smoke.cpp) generates a deterministic random walk and checks both modes for exact reconstruction. It only needs a C++20 compiler and the Zstd development library. From the repository root, with Zstd on the compiler search path, run

```sh
c++ -std=c++20 -O3 suite/variants.cpp suite/smoke.cpp -lzstd -o smoke
./smoke
```

For Homebrew on macOS, add `-I"$(brew --prefix zstd)/include" -L"$(brew --prefix zstd)/lib"` to the compile command.

**Prototype limits.** Use only trusted data produced by the paired encoder. The benchmark expects contiguous, little-endian signed 16-bit samples in time × 384 layout. Modes 0 and 1 select temporal delta and delta with Haar. The caller supplies mode, dimensions and block length on decode. Frames lack a block index, self-describing metadata and compatibility guarantees. Keep original recordings.

## Benchmark inputs

The [source manifest](https://github.com/rly/ephys-lossless-compression/blob/ce29a0e6adda2cb18914c0820df905658ca7a085/datasets.toml) and [comparison project](https://rly.github.io/ephys-lossless-compression/) are by Ryan Ly. This independent pilot samples five series from [IBL](https://dandiarchive.org/dandiset/000409), [Dwiel](https://dandiarchive.org/dandiset/001765) and [Jazayeri](https://dandiarchive.org/dandiset/000620). All 1,050 timed encode/decode pairs passed exact equality checks. The published timings precede packaging and formatting of the harness.

The CSV files under `results/` cover 15 one-second chunks, 14 methods, and five measured repetitions per combination. Data come from three public DANDI assets in Ryan Ly's manifest. Each AP chunk is 30,000 × 384 and each LF chunk is 2,500 × 384, all signed 16-bit integers. Each series contributes the second beginning at 20%, 50% and 80% of its length. See results/inputs.json for exact offsets, acquisition paths, URLs and SHA-256 digests. No raw recordings are bundled.

The [downloader](suite/get.py) reads byte ranges from public NWB files and verifies each excerpt against the committed SHA-256 digest. The [independent checks](suite/check.py) compare decoded byte planes to NumPy and exercise integer extremes. The [timing harness](suite/run.py) and [aggregation script](suite/summary.py) produce local CSVs.

## Full-width measurement

Apple M1 Max, 64 GB, macOS 26.7.3, Apple Clang 21.0.0, Python 3.12.4. One thread, in memory. Each method gets one untimed warm-up per chunk, then five timed encode/decode pairs, each checked against the original. Native codec order is shuffled per pass. Sprintz is timed separately in a translated x86-64 process with preallocated buffers. Its sizes are comparable, but its throughput should be measured on native x86 before ranking it. Native timings include Python calls and in-memory output materialization. No file I/O, network, HDF5, Zarr store or partial reads are timed.

For each sample and method, take the median encode time and median decode time separately. Sum raw bytes and divide by summed medians (decimal MB/s). Divide total raw bytes by total compressed bytes for ratios. All weights by bytes, so AP dominates the combined totals. No pooling of different modes to pick an oracle winner. No periodic sampler cost is included. The spread between sources matters more than small timing differences.

## Method key

- Blosc and Blosc-Haar use the pinned deltazz B2ND encoder, modes 0 and 1, shuffle, Zstd 1. The time blocks contain 2,000 AP rows or 1,250 LF rows, all channels.
- Planes and Planes-Haar are independent C++ prototypes with matching block boundaries and integer lifting. Delta, optional Haar and zigzag produce separate low and high bytes. Each plane gets its own Zstd 1 frame and four-byte length prefix. Planes-whole uses one block per second. These experiments assume external knowledge of dimensions, dtype and mode. They lack B2ND metadata, indexing and error handling. They are not interoperable with B2ND.
- Split286 stores two raw low bits, an eight-bit middle plane and a packed six-bit high plane. The latter two use Zstd 1. This is a PDZ-inspired variant using zigzag, not the published PDZ executable.
- FIRE-planes and FIRE-Haar use a standalone adaptation of Sprintz's 16-bit predictor with eight-row updates and the same byte-plane backend as Planes. The hybrid resets at block boundaries.
- Sprintz-Delta and Sprintz-FIRE use upstream 16-bit row-major RLE + bit packing, with metadata, without optional Huffman. They use Rosetta on this machine.
- VBZ uses upstream POD5 scalar SVB16 encode/decode with delta and zigzag plus Zstd 1 on a single flattened channel-major sequence. The wrapper times both transposes and uses a 4-byte frame length. It tests the core algorithm without POD5 container overhead or validation.
- pcodec8 uses pcodec standalone level 8, auto settings and channel-major order. Both transposes counted.
- Stock-default and Stock-large apply a separate native per-channel delta and zigzag over the full second, followed by numcodecs.Blosc shuffle + Zstd 1, using default blocks or a requested 1,536,000-byte block. The decoder includes the inverse transform. This tests the proposed codec chain, without a Zarr store. numcodecs 0.16.6 embeds Blosc 1.21.7.dev. Standalone planes and patched Blosc2 use Zstd 1.5.5.

## Full-width reproduction on Apple silicon

Run from the repository root with Python 3.12. Use a clean environment. Requires Rosetta, Xcode command line tools and a prefix containing HDF5, zlib and Zstd development files (including libzstd.a). A compatible conda-forge environment is convenient. The recorded run used a local HDF5 header/library prefix to build the chunk library. Only libb2chunk is used at runtime. The code is a benchmark for trusted inputs of these shapes only. Leave Python assertions enabled.

```sh
export PREFIX="$CONDA_PREFIX"
python -m pip install numpy==2.5.5 h5py==3.16.0 remfile==0.1.17 numcodecs==0.16.6 pcodec==1.1.0
fetch_source() {
  git init -q "$1"
  git -C "$1" fetch --depth 1 "https://github.com/$2.git" "$3"
  GIT_LFS_SKIP_SMUDGE=1 git -C "$1" checkout -q FETCH_HEAD
}
fetch_source dz rly/blosc2-deltazz 74691e7edf1bed172497fbf7f687ec1f5084c630
fetch_source sprintz dblalock/sprintz a056cdb67d049669875ab5487359aca99ae873ea
fetch_source pod5 nanoporetech/pod5-file-format 3f3f240a91c02ce9499e291991c02402ef925529
bash dz/build.sh "$PREFIX"
bash suite/build.sh
bash suite/ref.sh
python suite/get.py
PYTHONPATH=dz/python python suite/check.py
PYTHONPATH=dz/python python suite/run.py
python suite/summary.py
```

The last two commands write new CSV and JSON files in the working directory. Original measurements are preserved under results/. Compare inputs.json to results/inputs.json before comparing runs.


## Related work

- [Sprintz](https://arxiv.org/abs/1808.02515) and its [reference implementation](https://github.com/dblalock/sprintz) supply the delta and FIRE baselines.
- [Oxford Nanopore POD5](https://github.com/nanoporetech/pod5-file-format) supplies the scalar SVB16 routines for the VBZ baseline. The local span adapter is only for those kernels.
- The [PDZ paper](https://doi.org/10.1093/bioadv/vbag157) and [POD5 experiments](https://github.com/nanoporetech/pod5-file-format/issues/194) motivated the 2/8/6 variant.
- [pcodec](https://github.com/pcodec/pcodec) uses the standalone Python API in the full-width comparison and the Numcodecs serializer in Zarr.

Reference sources are fetched separately at the pinned commits above. Their respective licenses apply.
