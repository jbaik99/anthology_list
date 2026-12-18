# SGLang attribution

Source project: https://github.com/sgl-project/sglang
Pinned revision: `efc9849520216b31b8a4a4322399e47e8dbde067`.
Licence: Apache-2.0, reproduced in `SGLANG-LICENSE` in this directory.
Copyright 2023-2024 SGLang Team.

The starter is adapted from
`python/sglang/kernels/aot/csrc/kvcacheio/transfer.cu`, specifically
`transfer_item_warp`, `transfer_kernel_impl`, `get_global_offset_lf_tbl`,
`get_global_offset_pf`, and `transfer_kv_all_layer_lf_pf`.
The original CUDA launcher defaults, documented in
`python/sglang/kernels/aot/python/sgl_kernel/kvcacheio.py`, are a block quota
of 2 and 32 warps per block.

Adaptations: remove framework and host wrappers; specialize for two BF16
storage tensors, separate source layers, and a token-first host destination;
use the fixed `WritebackArgs` parameter; receive explicit layer pointers and
expanded token mappings from the fixed runtime. The warp/item/layer traversal
and `ld.global.nc.b64` / `st.global.cg.b64` copy sequence are retained.
No artificial delay or extra data transfer is added to the starter.

This is an extraction and evaluation task, not a claim to invent the original
copy method or to improve full model-serving throughput. Only the necessary
starting device algorithm is supplied; the complete upstream serving stack and
repository history are not dependencies of this task.
