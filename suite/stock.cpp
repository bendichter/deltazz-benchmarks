#include <cstdint>
using U = uint16_t;
extern "C" void delta(int inverse, U *__restrict x, U *__restrict z, int rows) {
  for (int r = 0; r < rows; r++, x += 384, z += 384) {
    for (int j = 0; j < 384; j++) {
      U old = r ? x[j - 384] : 0;
      if (inverse)
        x[j] = old + ((z[j] >> 1) ^ -(z[j] & 1));
      else {
        U d = x[j] - old;
        z[j] = (d << 1) ^ -(d >> 15);
      }
    }
  }
}
