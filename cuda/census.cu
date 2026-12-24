// CuPy RawModule / NVRTC. Descriptors are padded to allow full halo loads.
using U64 = unsigned long long;
extern "C" __global__ void census7(const unsigned char* images, U64* codes,
                                    int w, int h, int pitch, int plane) {
    int x=blockIdx.x*blockDim.x+threadIdx.x, y=blockIdx.y*blockDim.y+threadIdx.y;
    if (x<3 || x>=w-3 || y<3 || y>=h-3) return;
    const unsigned char* p=images+blockIdx.z*w*h+y*w+x;
    U64 bits=0;
    #pragma unroll
    for (int v=-3; v<=3; ++v) {
        #pragma unroll
        for (int u=-3; u<=3; ++u)
            if (u || v) bits=(bits<<1) | (p[v*w+u]<p[0]);
    }
    codes[blockIdx.z*plane+y*pitch+272+x]=bits;
}

// 32x8 threads load 32x40 costs for a 24x32 output tile. A halo of 4
// surrounds the tile. All threads participate until the last barrier.
extern "C" __global__ void match9(const U64* __restrict__ codes, short* output,
                                  int w, int h, int pitch, int plane) {
    __shared__ unsigned cost[40][32];
    __shared__ unsigned col[32][32];
    const int tx=threadIdx.x, ty=threadIdx.y;
    const int x0=7+24*blockIdx.x, y0=7+32*blockIdx.y;
    const int addr=(y0-4+ty)*pitch+272+x0-4+tx;
    U64 left[5];
    #pragma unroll
    for (int j=0;j<5;++j) left[j]=codes[addr+8*j*pitch];
    unsigned best[4]={~0u,~0u,~0u,~0u};
    const int last=min(269,min(w-8,x0+23)-7);
    // Low and high halves carry consecutive disparities. 81*48 < 2^16.
    for (int d=0;d<=last;d+=2) {
        #pragma unroll
        for (int j=0;j<5;++j) {
            const U64* r=codes+plane+addr+8*j*pitch-d;
            cost[ty+8*j][tx]=__popcll(left[j]^r[0]) |
                             (__popcll(left[j]^r[-1])<<16);
        }
        __syncthreads();
        unsigned s=0;
        int row=ty*4;
        #pragma unroll
        for (int k=0;k<9;++k) s+=cost[row+k][tx];
        col[row][tx]=s;
        #pragma unroll
        for (int j=1;j<4;++j) {
            s+=cost[row+j+8][tx]-cost[row+j-1][tx];
            col[row+j][tx]=s;
        }
        __syncthreads();
        // Read the horizontal window in the same warp that wrote its row.
        // The next iteration's first barrier protects col from early reuse.
        if (tx<24 && d<=x0+tx-7) {
            #pragma unroll
            for (int j=0;j<4;++j) {
                unsigned total=0;
                #pragma unroll
                for (int k=0;k<9;++k) total+=col[row+j][tx+k];
                // Ordered key implements a minimum in (cost, disparity) order.
                best[j]=min(best[j], (total<<16) | unsigned(d));
                if (d+1<=x0+tx-7 && d+1<=last)
                    best[j]=min(best[j], (total&0xffff0000u) | unsigned(d+1));
            }
        }
    }
    if (tx<24 && x0+tx<w-7) {
        #pragma unroll
        for (int j=0;j<4;++j) {
            int y=y0+ty*4+j;
            if (y<h-7) output[y*w+x0+tx]=short(best[j]&65535);
        }
    }
}
