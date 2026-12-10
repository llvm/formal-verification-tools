FROM ghcr.io/llvm/ci-ubuntu-26.04:latest AS builder

RUN sudo apt-get update && \
    DEBIAN_FRONTEND=noninteractive sudo apt-get install -y --no-install-recommends \
    libz3-dev \
    re2c && \
    sudo apt-get clean && \
    sudo rm -rf /var/lib/apt/lists/*

WORKDIR /src

# Fetch and build LLVM (llubi + libraries required by alive-exec).
ARG LLVM_COMMIT=c1cb85e5cda9744b82993fffec5aa520395e6105
RUN mkdir -p /src/llvm-project && \
    curl -fsSL "https://github.com/llvm/llvm-project/archive/${LLVM_COMMIT}.tar.gz" | \
    tar -xz --strip-components=1 -C /src/llvm-project

RUN cmake -B /src/llvm-project/build -S /src/llvm-project/llvm -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DLLVM_ENABLE_ASSERTIONS=ON \
    -DLLVM_TARGETS_TO_BUILD=host \
    -DLLVM_ENABLE_RTTI=ON \
    -DLLVM_ENABLE_EH=ON \
    -DLLVM_INCLUDE_TESTS=OFF \
    -DLLVM_INCLUDE_BENCHMARKS=OFF \
    -DLLVM_INCLUDE_EXAMPLES=OFF \
    -DLLVM_ENABLE_ZSTD=OFF \
    -DLLVM_ENABLE_LIBXML2=OFF \
    -DLLVM_ENABLE_TERMINFO=OFF \
    -DLLVM_ENABLE_LIBEDIT=OFF && \
    ninja -C /src/llvm-project/build llubi llvm-libraries FileCheck

# Fetch and build Alive2 (alive-exec) against the LLVM build above.
ARG ALIVE2_COMMIT=57561126987d3627f83cc569173bf8386848bb48
RUN git init /src/alive2 && \
    git -C /src/alive2 remote add origin https://github.com/AliveToolkit/alive2.git && \
    git -C /src/alive2 fetch --depth 1 origin "${ALIVE2_COMMIT}" && \
    git -C /src/alive2 checkout FETCH_HEAD

RUN cmake -B /src/alive2/build -S /src/alive2 -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DBUILD_LLVM_UTILS=ON \
    -DCMAKE_PREFIX_PATH=/src/llvm-project/build && \
    ninja -C /src/alive2/build alive-exec

FROM docker.io/library/ubuntu:26.04

RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    libz3-4 python3 python3-pip && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

COPY --from=builder /src/llvm-project/build/bin/llubi /usr/local/bin/llubi
COPY --from=builder /src/llvm-project/build/bin/FileCheck /usr/local/bin/FileCheck
COPY --from=builder /src/alive2/build/alive-exec /usr/local/bin/alive-exec

RUN pip3 install --break-system-packages lit==23.1.7

