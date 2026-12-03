# The agent is a localhost sidecar calling a local open-weight model

The agent runs as a Python process on the Link PC, outside Unity. Unity posts each Help-Needed Moment and each of the agent's steps to it on `127.0.0.1`, and it calls an open-weight VLM (Qwen3.5-9B to start, quantized to FP8 at load) served by vLLM from its own Docker image, pinned by digest, through an OpenAI-compatible endpoint published on `127.0.0.1` only, on the same GPU that renders the Space. Only open-weight models are in scope, so the work can be reproduced and no view captures leave the PC. A sidecar keeps network and model code out of Unity's main thread, and lets the offline ablation reuse the same prompt and checking code.

## Considered Options

- **Hosted Claude API from the sidecar**: the implementation plan's first design. Rejected by the open-weight-only decision.
- **Model called from inside Unity**: would need Unity 2021.3's Mono to load an SDK and its dependencies, and blocks reuse by the ablation.
- **vLLM installed directly in WSL2**: the first design, kept for a while as `agent/serve-model.sh` and then dropped. vLLM builds kernels at startup, so the distribution also needs NVIDIA's CUDA toolkit, which the Docker image already carries.
- **llama.cpp on Windows with Gemma 4**: the fallback if vLLM causes trouble. The sidecar only needs an OpenAI-compatible endpoint, so this is a configuration change.

## Consequences

- The model competes with DXR rendering and Quest Link encoding for the GPU. Frame time is measured with calls and projections on. Steps down: Qwen3.5-4B, fewer samples, then a second GPU.
- The sidecar runs in a container beside the model server, both started by `compose.yaml`, and sees session folders only in the one recordings folder mounted into it, so a session recorded in any other folder is refused at its health check.
- Moving the model to a second PC on the LAN would contradict ADR 0001's "no network server" and needs a new ADR.
