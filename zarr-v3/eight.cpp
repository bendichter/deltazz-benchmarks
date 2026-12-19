// Benchmark-only kernels. Fixed 8-channel, little-endian int16 chunks.
// Only consume the paired encoder's output, with dimensions known externally.
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <memory>
#include <zstd.h>
using U = uint16_t;
using S = int16_t;
using B = uint8_t;
constexpr int C = 8;
inline U zz(U x) { return (x << 1) ^ -(x >> 15); }
inline U unzz(U x) { return (x >> 1) ^ -(x & 1); }
// Integer lifting with the same unpaired-value convention as deltazz.
template <bool inv> void haar(U *a) {
  U tmp[C];
  constexpr int widths[] = {8, 4, 2};
  for (int k = 0; k < 3; k++) {
    int n = widths[inv ? 2 - k : k], m = n / 2;
    for (int j = 0; j < m; j++) {
      if constexpr (inv) {
        S h = a[n - m + j];
        tmp[2 * j] = a[j] - (h >> 1);
        tmp[2 * j + 1] = tmp[2 * j] + h;
      } else {
        S h = a[2 * j + 1] - a[2 * j];
        tmp[j] = a[2 * j] + (h >> 1);
        tmp[n - m + j] = h;
      }
    }
    if (n % 2)
      tmp[inv ? n - 1 : m] = a[inv ? m : n - 1];
    memcpy(a, tmp, n * 2);
  }
}
template <bool inv, bool H>
void transform(U *__restrict x, B *__restrict lo, B *__restrict hi, int rows) {
  U a[C];
  for (int r = 0; r < rows; r++, x += C, lo += C, hi += C) {
    if constexpr (inv) {
      for (int j = 0; j < C; j++)
        a[j] = unzz(lo[j] | (hi[j] << 8));
      if constexpr (H)
        haar<true>(a);
    }
    for (int j = 0; j < C; j++) {
      U old = r ? x[j - C] : 0;
      if constexpr (inv)
        x[j] = U(old + a[j]);
      else
        a[j] = U(x[j] - old);
    }
    if constexpr (!inv) {
      if constexpr (H)
        haar<false>(a);
      for (int j = 0; j < C; j++) {
        U z = zz(a[j]);
        lo[j] = z;
        hi[j] = z >> 8;
      }
    }
  }
}
// Prototype frames are concatenated Zstd streams with 4-byte length prefixes.
template <bool inv>
int run(U *x, int rows, int block, int mode, B *buf, int cap) {
  int pos = 0;
  std::unique_ptr<ZSTD_CCtx, decltype(&ZSTD_freeCCtx)> cc(
      inv ? nullptr : ZSTD_createCCtx(), ZSTD_freeCCtx);
  std::unique_ptr<ZSTD_DCtx, decltype(&ZSTD_freeDCtx)> dc(
      inv ? ZSTD_createDCtx() : nullptr, ZSTD_freeDCtx);
  auto stream = [&](B *data, int n) -> int {
    if (cap - pos < 4)
      return -1;
    uint32_t len;
    if constexpr (inv) {
      memcpy(&len, buf + pos, 4);
      if (len > cap - pos - 4)
        return -1;
      size_t s = ZSTD_decompressDCtx(dc.get(), data, n, buf + pos + 4, len);
      if (ZSTD_isError(s))
        return -1;
      pos += len + 4;
      return int(s);
    } else {
      size_t s =
          ZSTD_compressCCtx(cc.get(), buf + pos + 4, cap - pos - 4, data, n, 1);
      if (ZSTD_isError(s))
        return -1;
      len = s;
      memcpy(buf + pos, &len, 4);
      pos += 4 + len;
      return n;
    }
  };
  std::unique_ptr<B[]> scratch(new B[2 * block * C]);
  for (int t = 0; t < rows; t += block) {
    int nr = std::min(rows - t, block), n = nr * C;
    B *l = scratch.get(), *h = l + n;
    auto xf = [&]() {
      if (mode == 1)
        transform<inv, true>(x + t * C, l, h, nr);
      else
        transform<inv, false>(x + t * C, l, h, nr);
    };
    if constexpr (!inv)
      xf();
    if (stream(l, n) != n || stream(h, n) != n)
      return -1;
    if constexpr (inv)
      xf();
  }
  return pos;
}
extern "C" int codec(int inv, U *x, int rows, int block, int mode, B *buf,
                     int cap) {
  if (!x || !buf || cap <= 0 || rows < 1 || rows > 30000 || block < 1 ||
      block > rows || mode < 0 || mode > 1)
    return -1;
  return inv ? run<true>(x, rows, block, mode, buf, cap)
             : run<false>(x, rows, block, mode, buf, cap);
}
