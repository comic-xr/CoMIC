# scripts

Repository-level helper scripts.

| File | What it does |
| --- | --- |
| `fetch-demo-assets.sh` | Downloads what is too large for git into the git-ignored paths the binaries expect: the 28 s 4K sample clip (`python/videos/train3/burkelake8.MOV`), the three ONNX model exports (and their fp16 variants where published), and ONNX Runtime 1.30.0 into `cpp/third_party/onnxruntime/` |

The clip and models come from this repository's GitHub release (tag
`v1-local`); ONNX Runtime comes from Microsoft's releases. Files already
present are skipped, so re-running is safe.

## Run it

From the repository root, with `curl` and `tar`:

```bash
./scripts/fetch-demo-assets.sh                 # clip, ONNX models, ONNX Runtime
FETCH_ORT=0 ./scripts/fetch-demo-assets.sh     # skip ONNX Runtime
FETCH_PT=1 ./scripts/fetch-demo-assets.sh      # also the PyTorch weights, to export TensorRT engines
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `FOLLOWTHROUGH_REPO` | `Patrick-Doyne/followthrough` | `owner/repo` to download the release from |
| `FOLLOWTHROUGH_RELEASE_TAG` | `v1-local` | Release tag |
| `FETCH_ORT` | `1` | `0` skips ONNX Runtime (the container does) |
| `FETCH_PT` | `0` | `1` also fetches the `.pt` weights |

[WALKTHROUGH.md](../WALKTHROUGH.md) uses it as its first step; the
[Docker image](../deploy/docker/README.md) runs it during the build.
