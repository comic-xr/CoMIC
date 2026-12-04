# Week 3 dataset provenance (COCO val2017 subset, annotations only so far)

No dataset file is stored in this repository. This page records where data came from and how the subset is chosen, so the selection can be reproduced.

## Annotation source (Stage 1, approved by the user)
- Official archive: `http://images.cocodataset.org/annotations/annotations_trainval2017.zip` (252,907,541 bytes, Last-Modified 2018-07-10). The full archive was NOT downloaded.
- Member extracted by HTTP byte-range requests (zip central directory + one member, about 6.6 MB over the network): `annotations/instances_val2017.json`, deflated 6,529,031 bytes, inflated 19,987,840 bytes, zip CRC32 `2e9b8b45` (verified after inflate).
- SHA-256 of the extracted JSON: `e8c7f7908f1d7278341fae127d0da654f102f11bd7b21d8aeefa635b8c810b6f`. Parses as JSON: 5000 images, 36781 annotations, 80 categories, bottle = category id 44.
- Stored outside Git (session scratchpad). Re-create with the range-request method above; check the SHA-256.

## Selection rule v1 (detector-blind)
Implemented by `tools/week3/select_coco_subset.py` (read its docstring). Uses COCO annotations only; no detector output is read. Positives: exactly one bottle annotation, iscrowd=0, bbox >= 80 px per side, 8%-50% of image area, >= 4 px from every edge. Controls: no bottle, wine glass, cup or vase annotation and a non-empty scene. Both lists are ordered by sha256('rbsched-week3-v1:<image_id>'), first N taken. Candidate counts: 11 positives (all taken, fewer than the 12 the script would take), 4195 controls (first 6 taken). Run twice: byte-identical output.
Disclosure: image 346638 (positive rank 10) was already run through the detector in Step 4, where it scored low. It is included because the rule selects it; it was not added or removed by score.

## Selected images (Stage 2 request, NOT downloaded until approved)
| label | rank | image id | file | size | bottle bbox x,y,w,h | bbox % image | iscrowd | licence id | bytes |
|---|---|---|---|---|---|---|---|---|---|
| positive | 0 | 453302 | 000000453302.jpg | 500x375 | 60.7, 30.3, 209.0, 208.1 | 23.2 | 0 | 3 | 97363 |
| positive | 1 | 460841 | 000000460841.jpg | 500x375 | 38.7, 223.7, 237.1, 146.3 | 18.5 | 0 | 4 | 87549 |
| positive | 2 | 157418 | 000000157418.jpg | 480x640 | 35.9, 26.1, 139.3, 280.0 | 12.7 | 0 | 1 | 107370 |
| positive | 3 | 293858 | 000000293858.jpg | 500x451 | 374.7, 19.3, 120.3, 252.3 | 13.5 | 0 | 2 | 156849 |
| positive | 4 | 236914 | 000000236914.jpg | 640x449 | 486.7, 102.1, 129.4, 298.5 | 13.5 | 0 | 3 | 143293 |
| positive | 5 | 536073 | 000000536073.jpg | 480x640 | 77.7, 234.4, 121.0, 227.2 | 8.9 | 0 | 3 | 211492 |
| positive | 6 | 156643 | 000000156643.jpg | 640x480 | 9.3, 7.2, 193.0, 467.6 | 29.4 | 0 | 1 | 196748 |
| positive | 7 | 173091 | 000000173091.jpg | 612x612 | 335.6, 48.1, 221.4, 405.7 | 24.0 | 0 | 1 | 122371 |
| positive | 8 | 284991 | 000000284991.jpg | 640x428 | 155.1, 120.8, 245.5, 110.2 | 9.9 | 0 | 5 | 138370 |
| positive | 9 | 102707 | 000000102707.jpg | 612x612 | 323.8, 186.9, 155.3, 405.4 | 16.8 | 0 | 3 | 191703 |
| positive | 10 | 346638 | 000000346638.jpg | 640x480 | 462.0, 73.5, 100.5, 361.8 | 11.8 | 0 | 3 | 104348 |
| control | 0 | 295797 | 000000295797.jpg | 427x640 | none (clock) | - | - | 2 | 154056 |
| control | 1 | 467848 | 000000467848.jpg | 640x480 | none (person,truck) | - | - | 5 | 266176 |
| control | 2 | 37740 | 000000037740.jpg | 640x480 | none (book,chair,couch,keyboard,laptop,mouse,potted plant,tv) | - | - | 6 | 110185 |
| control | 3 | 409268 | 000000409268.jpg | 511x640 | none (teddy bear) | - | - | 1 | 184927 |
| control | 4 | 375278 | 000000375278.jpg | 333x500 | none (book,cat,dog,person,suitcase) | - | - | 1 | 127129 |
| control | 5 | 546659 | 000000546659.jpg | 420x640 | none (person,train) | - | - | 2 | 242970 |

Total exact size (HTTP HEAD Content-Length): 2642899 bytes (2.64 MB), 17 files. Selection manifest SHA-256 (with sizes): `58ef98a30c6c4ec408adde3f310902163f2dbe5a9a15d507696ccacc88a88b08`.

Licences: COCO images carry Flickr licences (ids 1-8; several are non-commercial). The images are used locally for coursework evaluation and are not redistributed or committed.

## Planned workload (not yet built)
24 fps controlled labelled image-sequence workload. Events of 0.5 s (12 frames) and 1.5 s (36 frames) only. Event durations assigned by positive rank parity: even rank = 0.5 s (6 events), odd rank = 1.5 s (5 events). Controls (6) cycle as background between events. Ground truth per frame comes from the source image label.

## Stage 2 download (approved and done)
All 17 files were downloaded exactly as listed (total 2,642,899 bytes, every size matched, every file decodes, dimensions match the annotations). JPEGs are stored outside Git and are not redistributed. SHA-256:

| image id | file | bytes | sha256 |
|---|---|---|---|
| 453302 | 000000453302.jpg | 97363 | `1ad88a0c945dc492b63cec1cea8cb48630d74029f4f5be854b85e8032a50928b` |
| 460841 | 000000460841.jpg | 87549 | `9bbf60c0ed50dde4a0b84c75b198496f321df872e28a7b999b3d43d777a988d1` |
| 157418 | 000000157418.jpg | 107370 | `55c8a8887a34b79123d07d8719cd0ab673b8ee1cd85433fe06d8243763217ce7` |
| 293858 | 000000293858.jpg | 156849 | `6fd2aa9680a66eda55d5fe51bcd9f92200c9c2c5ba0bb815e3fc29f797fdb3b0` |
| 236914 | 000000236914.jpg | 143293 | `d4e1e11320ed62510aa92c6ebf23e3a45cd3f014e07cb37f27a99545be973112` |
| 536073 | 000000536073.jpg | 211492 | `c54c9df2b0fab423131252c56b29c1e8269cc2f267d48fbc6c286d1a43f87b0c` |
| 156643 | 000000156643.jpg | 196748 | `9d16c4c9af76cdf2d8163e07d0257958cca6f39f42aff0bf3c5713c070b83907` |
| 173091 | 000000173091.jpg | 122371 | `5bdb8ddfed0c5373619499698e9b5a4f1a1b9a151d6df7fcd49797e09533309c` |
| 284991 | 000000284991.jpg | 138370 | `916e3eab5929c2ec0ebc9971f98ce5fa5b5cc44af1036b5104e093f53f48c46a` |
| 102707 | 000000102707.jpg | 191703 | `a4e68e6ae9eef4884fcc8d010ceaf4f72d55c234dc68a03c027f9aef2976436e` |
| 346638 | 000000346638.jpg | 104348 | `b4d43721cbdd42e88494453e2133e97d97f6d24dcb5d9293a61ac2f31de88842` |
| 295797 | 000000295797.jpg | 154056 | `368b90bf1c63c2f6a34b1a6d97d038d667feb73c28fd2894d67479f95bccd54e` |
| 467848 | 000000467848.jpg | 266176 | `8043630d9033bd8c58b57cf4faad1b2459c5341bfa487112479128f3ac80e4cd` |
| 37740 | 000000037740.jpg | 110185 | `a43be814045dd63e0bcd676b10c993113d30183380b04044f2a4eeb05bdf0d27` |
| 409268 | 000000409268.jpg | 184927 | `0c2172fdc1e19e2b2c7f9ab8126f0e850f354ce50b02c58292891b2619bf5528` |
| 375278 | 000000375278.jpg | 127129 | `1c8da1eabfff62cbca8233739b1313b6c0e7755268dbb2cd5cd401466e1c8bbb` |
| 546659 | 000000546659.jpg | 242970 | `ca49e09b807397a5b5185c451e79d257c92734a447d30e4f86645ab431bf2e1b` |

Selection rule v1 is frozen. The control set excludes bottle, wine glass, cup and vase annotations; it is NOT a random sample of COCO negatives. Image 346638 stays in (selected by the rule, previously seen in Step 4). No image will be replaced after seeing detector results.

## Frozen workload layout
`CocoWorkloadPlan`: 3 s control background, then for each positive rank r an event (even r = 0.5 s / 12 frames, odd r = 1.5 s / 36 frames) followed by a 3 s control background using control (r+1) mod 6. 1116 frames = 46.5 s at 24 fps, 11 events (6 x 0.5 s, 5 x 1.5 s). The 3 s gap exceeds the worst-case P1 queue wait (about 4 inference times). Each event shows one still image for its whole duration, so every frame of an event has identical pixels.
