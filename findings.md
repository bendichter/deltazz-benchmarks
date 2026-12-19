# Neuropixels compression without Blosc2

On 15 one-second chunks, the standalone C++ implementation saved **2,501 bytes** relative to the corresponding Blosc2 frames without Haar and **2,264 bytes** with Haar, across 218,880,000 input bytes. The practical difference is speed and packaging. The standalone frames assume dimensions and mode are known externally and provide no block index. Encoding was 26% faster without Haar and 15% faster with Haar. Decoding was 8% faster without Haar and 2% slower with Haar. Small timing differences may be noise.

## Measured throughput and compression

Ratios above 1 mean compression. AP and LF are separate pools. Combined speed and ratio weight by input bytes, so AP dominates. Enc and Dec are decimal MB/s. All native measurements include in-memory output materialization. See README.md for definitions and reproduction steps.

| Method | AP ratio | LF ratio | All ratio | Enc | Dec |
|---|---:|---:|---:|---:|---:|
| Blosc | 2.912× | 4.106× | 2.957× | 1,397 | 2,177 |
| Planes | 2.912× | 4.108× | 2.957× | 1,764 | 2,359 |
| Planes-whole | 2.914× | 4.114× | 2.960× | 1,626 | 2,321 |
| Blosc-Haar | 3.300× | 4.543× | 3.348× | 1,266 | 1,892 |
| Planes-Haar | 3.300× | 4.546× | 3.348× | 1,456 | 1,848 |
| Stock-default | 2.905× | 4.082× | 2.950× | 910 | 1,022 |
| Stock-large | 2.914× | 4.115× | 2.959× | 1,071 | 1,244 |
| FIRE-planes | 2.914× | 4.113× | 2.960× | 961 | 1,177 |
| FIRE-Haar | 3.314× | 4.577× | 3.363× | 847 | 1,000 |
| Split286 | 2.775× | 3.768× | 2.814× | 658 | 1,139 |
| VBZ | 2.915× | 4.142× | 2.961× | 771 | 897 |
| pcodec8 | 2.938× | 4.262× | 2.986× | 144 | 843 |
| Sprintz-Delta (Rosetta) | 2.576× | 3.594× | 2.615× | 1,152 | 1,385 |
| Sprintz-FIRE (Rosetta) | 2.575× | 3.550× | 2.613× | 796 | 1,064 |

Sprintz ratios are comparable. Its x86-64 code ran under Rosetta with reusable output buffers. Speed comparisons to native ARM code require a follow-up on x86 hardware. Both Sprintz methods use RLE and bit packing without Huffman.

## When Haar helps

Positive savings mean fewer bytes with Haar. Each row covers three seconds. The choice based on the first tested position (20%) also won at 50% and 80% for every series. These sparse samples cannot establish the optimal sampling period.

| Series | Planes | Planes-Haar | pcodec8 | Bytes saved with Haar |
|---|---:|---:|---:|---:|
| ibl-cshl047-ap | 3.507× | 3.541× | 3.529× | +0.9% |
| ibl-cshl047-lf | 3.423× | 4.160× | 3.418× | +17.7% |
| dwiel-np07-ap | 2.054× | 2.788× | 2.067× | +26.3% |
| jazayeri-perle-ap | 3.872× | 3.732× | 3.934× | -3.8% |
| jazayeri-perle-lf | 5.137× | 5.010× | 5.657× | -2.5% |

The Dwiel series accounts for most of the pooled Haar advantage. pcodec8 gave the best ratio of these three methods on both Jazayeri series. FIRE-Haar saved another 0.43% of bytes relative to Planes-Haar but cut decode throughput by 46%. The 2/8/6 split increased aggregate bytes by 5.1% relative to ordinary planes.

## Implications

For a first Zarr experiment, a separate axis-0 transform plus stock Blosc is viable. Stock-large retained nearly identical compression to Planes but cost about 47% of its decode throughput. For high-throughput use, test the standalone two-stream approach with a real format header, indexing, a portable decoder, and end-to-end storage measurements before committing to a file format.

All 1,050 measured encode/decode pairs passed exact integer comparison. An independent NumPy check verified the decompressed low and high bytes of both standalone modes. The sample deliberately includes strong and weak Haar cases. It is not a population estimate or a reproduction of Ryan Ly's full benchmark.
