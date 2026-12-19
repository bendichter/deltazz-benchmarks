#include "sprintz_delta.h"
#include "sprintz_xff.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
using namespace std;
int main(int argc, char **argv) {
  int c = atoi(argv[1]), n = atoi(argv[2]) * c;
  vector<uint16_t> x(n + 65536), y(n + 65536);
  vector<int16_t> b(2 * n + 65536);
  if (fread(x.data(), 2, n, stdin) != n)
    return 2;
  for (int fire : {0, 1})
    for (int rep = 0; rep < 6; rep++) {
      fill(y.begin(), y.end(), 0x5555);
      auto now = []() { return chrono::steady_clock::now(); };
      auto t = now();
      auto size = (fire ? compress_rowmajor_xff_rle_16b
                        : compress_rowmajor_delta_rle_16b)(x.data(), n,
                                                           b.data(), c, true);
      auto u = now();
      auto len = fire ? decompress_rowmajor_xff_rle_16b(b.data(), y.data())
                      : decompress_rowmajor_delta_rle_16b(b.data(), y.data());
      auto v = now();
      if (len != n || memcmp(x.data(), y.data(), 2 * n)) {
        fprintf(stderr, "mismatch %d %lld %lld\n", fire, size, len);
        return 3;
      }
      printf("%d %d %lld %.9f %.9f\n", fire, rep, size * 2,
             chrono::duration<double>(u - t).count(),
             chrono::duration<double>(v - u).count());
      fflush(stdout);
    }
}
