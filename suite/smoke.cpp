// Only the standalone modes are exercised here. No Python or reference codecs.
#include <iostream>
#include <random>
#include <vector>
extern "C" int codec(int, uint16_t *, int, int, int, uint8_t *, int);
int main() {
  constexpr int rows = 2500, width = 384, block = 1250;
  std::vector<uint16_t> x(rows * width), y(x.size());
  std::vector<uint8_t> bytes(4 * x.size() + 4096);
  std::mt19937 rng(42);
  for (int i = 0; i < rows * width; i++)
    x[i] = (i < width ? 0 : x[i - width]) + int(rng() % 17) - 8;
  for (int mode : {0, 1}) {
    auto input = x;
    int n =
        codec(0, input.data(), rows, block, mode, bytes.data(), bytes.size());
    if (n <= 0 || input != x ||
        codec(1, y.data(), rows, block, mode, bytes.data(), n) != n || y != x) {
      std::cerr << "Round trip failed for mode " << mode << "\n";
      return 1;
    }
    std::cout << (mode ? "Delta + Haar" : "Delta") << " passed, "
              << 2 * x.size() << " bytes to " << n << " bytes\n";
  }
}
