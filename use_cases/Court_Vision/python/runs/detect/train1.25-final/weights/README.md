# runs/detect/train1.25-final/weights

Model files for the [train1.25-final](../README.md) run.

| File | In git | What it is |
|---|---|---|
| `model_artifacts.json` | yes | Class names, the YOLO26x architecture (`yolo26x.yaml`, scale `x`), training `batch`/`imgsz` and the Ultralytics version (8.4.121); written by the Roboflow model-upload step together with `state_dict.pt` and `roboflow_deploy.zip` |
| `best.pt` | no (`*.pt` ignored) | weights from the epoch with the best validation fitness, about 118 MB |
| `last.pt` | no | weights after the final epoch |
| `state_dict.pt` | no | PyTorch state dict only |
| `roboflow_deploy.zip` | no (`*.zip` ignored) | the bundle for uploading the model to Roboflow |

The weights are not distributed: the `v1-local` release carries only the
two models the app uses ([../../train/](../../train/README.md) and
[../../../pose/train-MuSGD-1/](../../../pose/train-MuSGD-1/README.md)).
To get `best.pt` back, retrain as described in [../README.md](../README.md#reproducing).
