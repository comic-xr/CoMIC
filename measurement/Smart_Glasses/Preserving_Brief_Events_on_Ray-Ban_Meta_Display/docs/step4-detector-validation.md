# Step 4: Still-image detector validation

**Status:** implementation validated; original positive acceptance criterion **not met**.

The still-image path (`BottleDetector.detect(Bitmap)`) works. The unchanged detector did **not**
reach the original criterion (bottle confidence >= 0.5) on any ground-truth bottle image tested.
Nothing here shows the model is accurate for bottles.

## Fixed configuration (unchanged throughout)

| Setting | Value |
|---|---|
| Model | `efficientdet_lite0.tflite` (MediaPipe Tasks Vision 0.10.26) |
| Target class | `bottle` (category allowlist) |
| Score threshold | 0.5 |
| Running mode | `IMAGE` |
| Delegate | CPU (XNNPACK) |

## Results

Device: Pixel 10a. "Highest bottle confidence" for the COCO images comes from a temporary
unfiltered diagnostic (threshold 0.01); the production detector reports only detections >= 0.5.

| Image | Ground-truth bottle | Detected >= 0.5 | Highest bottle confidence | Warm median (n=10) |
|---|---|---|---|---|
| Personal photo, red bottle (3000x4000) | yes | no | not returned (labelled `fire hydrant` 0.83) | 368.89 ms |
| Personal photo, black sports bottle (3000x4000) | yes | no | not returned (labelled `fire hydrant` 0.50) | 365.52 ms (upper-middle value) |
| COCO val2017 567825 (427x640) | yes | no | 0.20 | 230.34 ms |
| COCO val2017 141821 (640x480) | yes | no | 0.43 | 232.91 ms |
| COCO val2017 346638 (640x480) | yes | no | 0.17 | 233.41 ms |
| COCO val2017 66841 (336x500) | yes | no | none (no bottle-labelled box) | 235.12 ms |
| `plant.png` negative control (960x1440) | no | no (correct) | n/a | 220-264 ms across runs |

Personal photos are not stored in the repository.

### COCO images (not stored in the repository)

Source: `http://images.cocodataset.org/val2017/<12-digit id>.jpg`. Ground truth: COCO 2017
annotations, category 44 (`bottle`), as served by the Hugging Face `rafaelpadilla/coco2017` mirror
(not cross-checked against the official `instances_val2017.json`). Boxes are COCO `[x, y, w, h]`.

| ID | Bottle annotation | Bytes | sha256 |
|---|---|---|---|
| 567825 | ann 86962 `[19.5, 0, 168, 305]` | 139411 | `fa9783bd15f013c10e2f31a4068c9d8c89a44e9a52dd196389eef8aeedad4121` |
| 141821 | ann 81028 `[514.6, 155.1, 125.4, 317.8]` | 226812 | `f17f03224e399c8bcdbbf847ff5ee107bd55e64bfbf185a1443d82816edcd5be` |
| 346638 | ann 85818 `[462.0, 73.4, 100.5, 361.8]` | 104348 | `b4d43721cbdd42e88494453e2133e97d97f6d24dcb5d9293a61ac2f31de88842` |
| 66841 | ann 1870847 `[0, 26.6, 93.7, 187.7]` | 116881 | `fdb9a021ab591319d13ff2c999e7faa3c2ea95cbcd090bb58ea724c7cb263373` |

## What the diagnostic showed

An unfiltered run (threshold 0.01, all classes) on the four COCO images, with the temporary
diagnostic code since removed:

| ID | Bottle-labelled box nearest the ground truth | Other detections |
|---|---|---|
| 567825 | score 0.20, IoU 0.83 | `sandwich` 0.72, `wine glass` 0.66 |
| 141821 | score 0.43, IoU 0.62 | `bowl` 0.70, `pizza` 0.68 |
| 346638 | score 0.17, IoU 0.62 | `mouse` 0.80, `keyboard` 0.77, `tv` 0.57 |
| 66841 | none | `mouse` 0.57, `cell phone` 0.36 |

- Verified: the model initializes, Bitmap -> MPImage inference runs, labels and box coordinates are
  correct, and other classes are detected with high confidence.
- Verified: on three of four COCO images the model placed a bottle-labelled box on the real bottle
  but scored it below 0.5; on the fourth it found no bottle.
- Inferred, not proven: the model is weak at this class on these images. Six images is not a
  benchmark, so no accuracy figure is claimed.
- Not measured: unfiltered scores on negative images, so there is no false-positive evidence for
  any threshold other than 0.5.

## Timing

`inferenceTimeMs` is `ObjectDetector.detect()` only (monotonic clock), on still images, excluding
Bitmap-to-MPImage conversion. Warm medians above are the true median of 10 runs after one cold run.
Run-to-run variation on the device is visible (plant.png medians ranged 220-264 ms). These are
still-image numbers, not live-stream numbers.

## Reproducing

The negative control uses the bundled `app/src/androidTest/assets/plant.png`. The positive test is
skipped (assumption failure, not a pass) unless an image is placed in the app's private storage:

```bash
adb push photo.jpg /data/local/tmp/bottle_positive.jpg
adb shell run-as com.meta.wearable.dat.externalsampleapps.cameraaccess sh -c \
  'mkdir -p files/validation && cp /data/local/tmp/bottle_positive.jpg files/validation/'
adb shell am instrument -w -e class \
  com.meta.wearable.dat.externalsampleapps.cameraaccess.detection.BottleDetectorValidationTest \
  com.meta.wearable.dat.externalsampleapps.cameraaccess.test/androidx.test.runner.AndroidJUnitRunner
```

Note: with no image present the runner still prints `OK (2 tests)` because it counts the skipped
positive test (status -4) as OK; that is not a pass.

Use `adb install -r` plus `am instrument`, not `connectedAndroidTest`, which uninstalls the app and
wipes its registration. With any of the six images above the positive test **fails**, as recorded here.
