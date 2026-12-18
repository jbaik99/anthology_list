FROM nvidia/cuda:12.8.1-devel-ubuntu24.04@sha256:520292dbb4f755fd360766059e62956e9379485d9e073bbd2f6e3c20c270ed66
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv g++ bash curl ca-certificates coreutils procps \
    util-linux git ripgrep \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir numpy==2.2.6
RUN useradd --uid 2000 --create-home submission
RUN mkdir -p /workspace/submission /logs/verifier /opt/hicache \
    && chmod 700 /logs/verifier
COPY workspace/ /workspace/
COPY trusted/result_writer.py /opt/hicache/result_writer.py
RUN chmod 444 /opt/hicache/result_writer.py
RUN g++ -std=c++17 -O2 -Wall -Wextra -Werror -fPIC -shared \
    /workspace/runtime/native_io.cpp -o /opt/hicache/native_io.so \
    && chmod 444 /opt/hicache/native_io.so
RUN nvcc -std=c++17 -O3 -arch=sm_90 --cubin /workspace/runtime/wake.cu \
    -o /opt/hicache/wake.cubin \
    && chmod 444 /opt/hicache/wake.cubin
RUN g++ -std=c++17 -O2 -Wall -Wextra -fPIC -shared \
    -I/usr/local/cuda/include /workspace/runtime/worker.cpp \
    -L/usr/local/cuda/lib64/stubs -lcuda -o /opt/hicache/worker.so \
    && g++ -std=c++17 -O2 -Wall -Wextra -rdynamic \
    /workspace/runtime/bootstrap.cpp /workspace/runtime/uvm_guard/guard.cc \
    -ldl -pthread -o /opt/hicache/worker \
    && chmod 755 /opt/hicache/worker /workspace/validation/val.sh \
    && chmod -R go-w /workspace/runtime /workspace/starter /workspace/provenance \
    && chmod a-w /workspace/writeback_abi.cuh /workspace/plan_schema.json
ENV PATH="/opt/venv/bin:/usr/local/cuda/bin:${PATH}" \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
WORKDIR /workspace
