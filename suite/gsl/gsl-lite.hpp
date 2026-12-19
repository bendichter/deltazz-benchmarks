// Minimal pointer span for the POD5 scalar decoder in this benchmark.
#pragma once
namespace gsl {
template <class T> struct span {
  using iterator = T *;
  T *p;
  size_t n;
  T *begin() const { return p; }
  T *end() const { return p + n; }
  size_t size() const { return n; }
};
} // namespace gsl
