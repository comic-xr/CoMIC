# videos

Training and test footage, and (under [yolo/](yolo/README.md)) the Python
scripts that train the models and try them on that footage.

Only `yolo/` is in git. Everything else here is ignored (`.gitignore`:
`python/videos/*` with `!python/videos/yolo/`): the clips are 86 to 458 MB
each, about 3.8 GB in all.

## The footage (not in git)

The scripts expect this layout, with paths relative to `python/`:

```
python/videos/
├── test/      video1.mp4, video2.mp4
├── train1/    manual-frames.mov
├── train2/    burkelake1-4.MOV
├── train3/    burkelake5-8.MOV
├── train4/    burnside1-4.MOV
├── train5/    burnside5-7.MOV
└── train6/    (empty)
```

`trainN` groups the clips by the dataset round they were sampled into
(frames are extracted by [../frames/extract-frames.py](../frames/README.md)).
Only one clip is distributed: `train3/burkelake8.MOV` (165 MB), the 28-second 4K sample
the app's walkthrough and the research study use, attached to the `v1-local`
GitHub release. From the repository root:

```bash
./scripts/fetch-demo-assets.sh
```

downloads it to `python/videos/train3/burkelake8.MOV` (together with the
models). All 18 clips are shared in the Google Drive folder described in
the root README's [Data](../../README.md#data-footage-and-datasets) section;
download them into this layout.

| Folder | Contents |
|---|---|
| [yolo/](yolo/README.md) | training scripts, inference and benchmark scripts |
