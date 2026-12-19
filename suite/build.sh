set -e
p=${PREFIX:-/opt/miniconda3}
clang++ -std=c++20 -O3 -DNDEBUG -DWITH_VBZ -Isuite -Ipod5/c++/pod5_format/svb16 -I"$p/include" -dynamiclib suite/variants.cpp "$p/lib/libzstd.a" -o variants.dylib
clang++ -std=c++20 -O3 -dynamiclib suite/stock.cpp -o stock.dylib
