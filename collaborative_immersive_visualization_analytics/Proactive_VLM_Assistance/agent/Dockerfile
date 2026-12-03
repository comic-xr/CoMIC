# The agent's sidecar (ADR 0007), as compose.yaml runs it beside the model server. Built from agent/, so the Unity
# project is never sent to Docker.
FROM python:3.11-slim

WORKDIR /app
# The requirements first, so a change to the sidecar's code rebuilds in seconds.
COPY sidecar/requirements.txt sidecar/requirements.txt
RUN pip install --no-cache-dir -r sidecar/requirements.txt
COPY sidecar sidecar

ENTRYPOINT ["python", "-m", "sidecar"]
