# runs/pose

Court-keypoint training runs. Both fine-tune the YOLO26 medium pose model
(`yolo26m-pose.pt`) to find the court landmarks the pipeline uses for its
homography: FT-Right, FT-Middle, FT-Left, TopKey, Base-Right, Base-Left and
Base-Middle (names from the scripts in
[../../videos/yolo/testing/pose-model/](../../videos/yolo/testing/README.md)).
The dataset is a single class, `FreeThrowKeyPoints`; its `data.yaml` declares
`kpt_shape: [8, 3]`.

The two runs share the dataset, image size, batch, loss weights and
augmentation; they differ in the optimizer.

| Run | Optimizer | lr0 | cos_lr | rect | Final mAP50 (P) | Final mAP50-95 (P) | Used by |
|---|---|---|---|---|---|---|---|
| [train](train/README.md) | AdamW | 0.002 | true | true | 0.731 | 0.585 | none |
| [train-MuSGD-1](train-MuSGD-1/README.md) | MuSGD | 0.01 | false | false | 0.951 | 0.915 | the app (court keypoints) |

`(P)` columns are keypoint metrics on the validation split, from the last row
of `results.csv`. See [../README.md](../README.md) for the files in each run
folder, the datasets and where weights come from.
