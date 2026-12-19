set -e
p=sprintz/cpp/Compress
clang++ -arch x86_64 -march=haswell -std=c++14 -O3 -DNDEBUG -I$p suite/ref.cpp $p/sprintz_delta_rle.cpp $p/sprintz_xff_rle.cpp $p/format.cpp -o ref
