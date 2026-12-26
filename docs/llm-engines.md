# LLM engines for Strix Halo

Checked 2026-12-23 from project pages. No benchmarks were run here, and speed
figures on those pages are their authors' own.

## Set up by halo-apu

| Engine | Why | Note |
| --- | --- | --- |
| [Gufo](https://github.com/gufo-org/gufo) | Built only for Strix Halo; MIT | Curated models. Default needs about 40 GiB free |
| [Lemonade](https://github.com/lemonade-sdk/lemonade) | AMD-backed server, GPU and NPU | Can use other engines as backends, including Gufo, Halogen, ROCmFPX and Strix forks of llama.cpp |
| llama.cpp [toolboxes](https://github.com/kyuz0/amd-strix-halo-toolboxes) | Any GGUF model | ROCm and Vulkan |
| [vLLM toolbox](https://github.com/kyuz0/amd-strix-halo-vllm-toolboxes) | Batched serving | Its launcher listens on every interface; the toolbox is created with `HOST=127.0.0.1` |
| [Ollama](https://docs.ollama.com/docker) | Easiest model library | Vulkan by default; reports of ROCm falling back to CPU |

Gufo has no authentication, so it is published on 127.0.0.1 only.

## Not set up

| Engine | Reason |
| --- | --- |
| [Super Roc](https://github.com/kingjones30/superroc) | Build from source |
| [strixite](https://github.com/shawnshekari/strixite) | One model; AGPL; build from source |
| [strix-halo-engine-lab](https://github.com/hyukudan/strix-halo-engine-lab) | Build from source, per-model setups |
| Halogen | Closed source; available as a Lemonade backend |

## To check on hardware

- Gufo and Lemonade start and see the GPU in rootless Podman, including on SELinux.
- Lemonade's NPU backend (needs `/dev/accel/accel0` and a locked-memory limit).
- Whether two engines loaded at once exhaust memory.
