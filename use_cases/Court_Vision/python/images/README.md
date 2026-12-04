# images

A single-image check that an Ultralytics model loads and detects objects.

| File | What it is |
|---|---|
| `image1.jpg` | a 1920x1080 test photo |
| `yolo-images.py` | runs `YOLO("./YoloWeights/yolo26x.pt")` on `image1.jpg` and shows the annotated result in a window until a key is pressed |

The script uses paths relative to this folder and the stock COCO
`yolo26x.pt` weights, which are not in git (`*.pt` is ignored). Ultralytics
downloads `yolo26x.pt` by name, so either place it in `python/images/YoloWeights/`
or change the path to `"yolo26x.pt"`. Then:

```bash
cd python/images
python yolo-images.py
```

It needs the packages in [`../requirements.txt`](../requirements.txt) and a
display for `cv2.imshow` (WSLg works).
