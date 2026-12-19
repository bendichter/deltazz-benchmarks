// Benchmark-only kernels. Fixed 384-channel, little-endian int16 chunks.
// Only consume the paired encoder's output, with dimensions known externally.
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <memory>
#include <zstd.h>
#ifdef WITH_VBZ
#include "encode_scalar.hpp"
#include "decode_scalar.hpp"
#endif
using U = uint16_t;
using S = int16_t;
using B = uint8_t;
constexpr int C = 384;
inline U zz(U x) { return (x << 1) ^ -(x >> 15); }
inline U unzz(U x) { return (x >> 1) ^ -(x & 1); }
// Integer lifting with the same unpaired-value convention as deltazz.
template <bool inv> void haar(U *a) {
  U tmp[C];
  constexpr int widths[] = {384, 192, 96, 48, 24, 12, 6, 3, 2};
  for (int k = 0; k < 9; k++) {
    int n = widths[inv ? 8 - k : k], m = n / 2;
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
// FIRE variant following the upstream 16-bit XFF coefficient update.
// Coefficient fixed over 8 rows, gradients sampled on alternate rows.
template <bool inv, bool H, bool F>
void transform(U *__restrict x, B *__restrict lo, B *__restrict hi, int rows) {
  S prev[C] = {}, grad[C] = {}, coef[C] = {};
  int32_t count[C] = {};
  U a[C];
  for (int r = 0; r < rows; r++, x += C, lo += C, hi += C) {
    if constexpr (inv) {
      for (int j = 0; j < C; j++)
        a[j] = unzz(lo[j] | (hi[j] << 8));
      if constexpr (H)
        haar<true>(a);
    }
    if constexpr (F)
      if (r % 8 == 0)
        for (int j = 0; j < C; j++) {
          coef[j] = (count[j] >> 13) * 4096;
          grad[j] = 0;
        }
    for (int j = 0; j < C; j++) {
      U old = r ? x[j - C] : 0;
      S pred = F ? (prev[j] * coef[j] >> 16) : 0;
      S err = inv ? a[j] : S(x[j] - old - pred);
      S delta = err + pred;
      if constexpr (inv)
        x[j] = old + delta;
      else
        a[j] = err;
      if constexpr (F) {
        if (r % 2)
          grad[j] += err < 0 ? -prev[j] : (err > 0 ? prev[j] : 0);
        prev[j] = delta;
      }
    }
    if constexpr (F)
      if (r % 8 == 7)
        for (int j = 0; j < C; j++)
          count[j] += grad[j] >> 2;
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
// 2/8/6 stores two low bits verbatim and packs the upper six bits.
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
#ifdef WITH_VBZ
  if (mode == 5) {
    // POD5 VBZ payload on one channel-major flattened signal. Include both
    // transposes.
    int n = C * rows, k = n / 8;
    std::unique_ptr<S[]> a(new S[n]);
    std::unique_ptr<B[]> b(new B[k + 2 * n]);
    auto tr = [&]() {
      for (int r = 0; r < rows; r += 32)
        for (int j = 0; j < C; j++)
          for (int i = r; i < std::min(rows, r + 32); i++) {
            if constexpr (inv)
              x[i * C + j] = a[j * rows + i];
            else
              a[j * rows + i] = x[i * C + j];
          }
    };
    if constexpr (inv) {
      int m = stream(b.get(), k + 2 * n);
      if (m < k + n)
        return -1;
      auto end = svb16::decode_scalar<S, true, true>(
          {a.get(), size_t(n)}, {b.get(), size_t(k)},
          {b.get() + k, size_t(m - k)});
      if (end != b.get() + m)
        return -1;
      tr();
    } else {
      tr();
      auto end =
          svb16::encode_scalar<S, true, true>(a.get(), b.get(), b.get() + k, n);
      if (stream(b.get(), end - b.get()) < 0)
        return -1;
    }
    return pos;
  }
#else
  if (mode == 5)
    return -1;
#endif
  std::unique_ptr<B[]> scratch(new B[3 * block * C]);
  for (int t = 0; t < rows; t += block) {
    int nr = std::min(rows - t, block), n = nr * C;
    B *l = scratch.get(), *h = l + n, *tmp = h + n;
    auto xf = [&]() {
      if (mode == 1)
        transform<inv, true, false>(x + t * C, l, h, nr);
      else if (mode == 2)
        transform<inv, false, true>(x + t * C, l, h, nr);
      else if (mode == 3)
        transform<inv, true, true>(x + t * C, l, h, nr);
      else
        transform<inv, false, false>(x + t * C, l, h, nr);
    };
    if constexpr (!inv)
      xf();
    if (mode == 4) {
      if (pos + n / 4 > cap)
        return -1;
      B *raw = buf + pos;
      pos += n / 4;
      if constexpr (inv)
        if (stream(l, n) != n || stream(tmp, 3 * n / 4) != 3 * n / 4)
          return -1;
      for (int i = 0; i < n / 4; i++) {
        unsigned low = 0, high = 0;
        if constexpr (inv) {
          low = raw[i];
          high = tmp[i * 3] | tmp[i * 3 + 1] << 8 | tmp[i * 3 + 2] << 16;
        }
        for (int j = 0; j < 4; j++) {
          int k = i * 4 + j;
          if constexpr (inv) {
            U z = ((low >> (j * 2)) & 3) | (l[k] << 2) |
                  (((high >> (6 * j)) & 63) << 10);
            l[k] = z;
            h[k] = z >> 8;
          } else {
            U z = l[k] | (h[k] << 8);
            low |= (z & 3) << (2 * j);
            high |= (z >> 10) << (6 * j);
            l[k] = z >> 2;
          }
        }
        if constexpr (!inv) {
          raw[i] = low;
          tmp[3 * i] = high;
          tmp[3 * i + 1] = high >> 8;
          tmp[3 * i + 2] = high >> 16;
        }
      }
      if constexpr (!inv)
        if (stream(l, n) != n || stream(tmp, 3 * n / 4) != 3 * n / 4)
          return -1;
    } else if (stream(l, n) != n || stream(h, n) != n)
      return -1;
    if constexpr (inv)
      xf();
  }
  return pos;
}
extern "C" int codec(int inv, U *x, int rows, int block, int mode, B *buf,
                     int cap) {
  if (!x || !buf || cap <= 0 || rows < 1 || rows > 30000 || block < 1 ||
      block > rows || mode < 0 || mode > 5)
    return -1;
  return inv ? run<true>(x, rows, block, mode, buf, cap)
             : run<false>(x, rows, block, mode, buf, cap);
}
