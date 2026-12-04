# components/video

Every surface that shows footage: the live camera page, the playback page,
the video library and the upload dialog. Both live and playback draw the
analysis with the one shared renderer, `../../lib/overlay-renderer.ts`, from
the C++ pipeline's per-frame telemetry; the upload on the server is never
modified, and the overlay is drawn in the browser in the current theme.

| File | What it is |
| --- | --- |
| `LiveVideo.tsx` | The live camera surface (`/live`): captures the camera (`../../services/camera.ts`), publishes it to the C++ backend through `WebRTCLiveSession` (`../../services/webrtc-live.ts`), shows `FollowThroughOverlay` once connected, and records an upright copy of the camera picture with MediaRecorder that is uploaded when the session ends (`onRecordingUploaded`, progress and error callbacks) |
| `FollowThroughOverlay.tsx` | The live overlay canvas: draws the camera frame and the latest DataChannel telemetry (boxes, skeletons, trail, stat panels) on every display frame |
| `VideoPlayer.tsx` | The playback player (`/videos/:videoId`): custom controls that fade after 3 s, fullscreen through `../../hooks/use-fullscreen.ts`, and an imperative `seek` handle (`VideoPlayerHandle`) |
| `TelemetryOverlayCanvas.tsx` | The playback overlay: draws the video frame and the analysis from the stored telemetry into one canvas at the authored 4K size, scaled by CSS, rebuilding overlay state at any point with `../../lib/overlay-replay.ts` |
| `OverlayPanelControls.tsx` | Transparent, focusable drag handles placed over the overlay's canvas-painted panels, used by both overlay surfaces (positions from `../../hooks/use-overlay-panels.ts`) |
| `DownloadOverlayButton.tsx` | Records the video with the overlay drawn on it to a file the viewer keeps (`../../lib/overlay-export.ts`); real time, so it turns into a stop button while recording |
| `ShotFeed.tsx` | The live shot list with correction: the newest shot is selected by default and M, X and Delete correct the selected shot (`../../hooks/use-shot-corrections.ts`) |
| `VideoGallery.tsx` | The video library (`/videos`) as a grid or list, with search, status filter, sort and delete; `GalleryViewSwitch` is the grid/list toggle |
| `UploadVideoDialog.tsx` | The upload form: title, location, training type and the file; duration and date are read from the file itself |
| `FilmArt.tsx` | The library page's band drawing: a camera on a tripod |
| `ReplayArt.tsx` | The playback page's band drawing: a scrubber with shot markers |
| `ShotFeed.dom.test.tsx` | The feed claims the correction commands only while a session is active, targets the newest or the selected shot, shows corrections and in-flight writes, and gives direction when empty |

## Tests

```bash
npx vitest run src/components/video
```

Most of the logic behind these components is in `lib/` and `services/` and
tested there: the renderer and its replay, stage, panel, palette, theming
and export (`npx vitest run src/lib/overlay`), the live recording format
(`src/lib/live-recording.test.ts`) and the WebRTC session
(`npx vitest run src/services/webrtc`).
