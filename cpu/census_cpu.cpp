// Single-threaded C++17 implementation. Storage is owned by the caller.
#include <algorithm>
#include <cstdint>
#include <chrono>
using namespace std;
using Clock = chrono::steady_clock;

static void encode(const uint8_t* gray, uint64_t* code, int w, int h) {
    for (int y=3; y<h-3; ++y) {
        for (int x=3; x<w-3; ++x) {
            int i = y*w+x;
            uint64_t bits = 0;
            for (int v=-3; v<=3; ++v)
                for (int u=-3; u<=3; ++u)
                    if (u || v) bits = (bits<<1) | (gray[i+v*w+u] < gray[i]);
            code[i] = bits;
        }
    }
}

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif
extern "C" EXPORT void census_cpu(const uint8_t* l, const uint8_t* r, int w, int h,
    int16_t* out, uint64_t* left, uint64_t* right, uint16_t* best,
    uint8_t* ring, uint16_t* vertical, double* stages) {
    auto start=Clock::now();
    encode(l,left,w,h);
    encode(r,right,w,h);
    auto split=Clock::now();
    fill_n(out,w*h,-1);
    fill_n(best,w*h,65535);
    for (int d=0; d<=min(269,w-15); ++d) {
        fill_n(vertical,w,0);
        fill_n(ring,9*w,0);
        for (int y=3; y<h-3; ++y) {
            uint8_t* row = ring + ((y-3)%9)*w;
            const uint64_t *a=left+y*w, *b=right+y*w-d;
            // Add the incoming row to a nine-row column sum and evict the oldest.
            for (int x=d+3; x<w-3; ++x) {
                unsigned cost = __builtin_popcountll(a[x]^b[x]);
                vertical[x] = vertical[x] - row[x] + cost;
                row[x] = cost;
            }
            if (y<11) continue;
            int sum=0;
            for (int x=d+3; x<d+11; ++x) sum+=vertical[x];
            for (int x=d+7; x<w-7; ++x) {
                sum+=vertical[x+4];
                int i=(y-4)*w+x;
                if (sum<best[i]) { best[i]=sum; out[i]=d; }
                sum-=vertical[x-4];
            }
        }
    }
    auto end=Clock::now();
    stages[0]=chrono::duration<double,milli>(split-start).count();
    stages[1]=chrono::duration<double,milli>(end-split).count();
}
