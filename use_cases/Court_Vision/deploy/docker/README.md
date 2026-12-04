# deploy/docker

The whole FollowThrough stack in one container image for one GPU instance:
the C++ live backend, the signaling relay, the web app (node-server build),
the REST API, Caddy in front of them and a Cloudflare quick tunnel for a
public HTTPS address. [deploy/README.md](../README.md) explains where this
fits; [terraform/](../terraform/README.md) is the usual way to run it.

| File | What it does |
| --- | --- |
| `Dockerfile` | Builds the image from the repository root. Pins CUDA 13.3 and TensorRT 11.2.1, the versions the binaries were built and measured with ([cpp/README.md](../../cpp/README.md)) |
| `compose.yaml` | Runs the single `followthrough` container on the host network (so WebRTC's UDP reaches the backend), with every GPU, and named volumes for the database, recordings and engines |
| `entrypoint.sh` | Container entrypoint: checks a GPU is visible, builds the engines if needed, then starts supervisord |
| `build-engines.sh` | Builds the three TensorRT engines with `trtexec` from the ONNX exports, on the GPU that will run them, in the length-prefixed layout the C++ loaders read |
| `supervisord.conf` | The six processes it keeps running (Caddy, relay, backend, web app, API, tunnel); logs in `/var/log/followthrough/` |
| `start-api.sh` | Waits up to 90 s for the tunnel's public address, then starts the API with that origin for CORS and upload URLs, using the real C++ processing engine |
| `install-docker-wsl.sh` | Installs Docker Engine and the NVIDIA container toolkit in WSL2 Ubuntu, to build and test the image locally first |

## Run it

On a machine with an NVIDIA GPU, Docker and the NVIDIA container toolkit
(on WSL2: `sudo bash deploy/docker/install-docker-wsl.sh` first):

```bash
# once: the API's signing secret
sudo mkdir -p /etc/followthrough
echo "FOLLOWTHROUGH_JWT_SECRET=$(openssl rand -base64 48)" | sudo tee /etc/followthrough/api.env

cd deploy/docker
docker compose up -d --build        # first build takes 30-45 min
docker compose logs -f
docker exec followthrough supervisorctl status
docker compose exec followthrough cat /var/log/followthrough/public-origin
```

The image build downloads the release assets (models, sample clip) itself
with [`scripts/fetch-demo-assets.sh`](../../scripts/README.md), so it needs
network access to GitHub. The engines are built on first start
and kept in a volume, so later restarts skip that step.
