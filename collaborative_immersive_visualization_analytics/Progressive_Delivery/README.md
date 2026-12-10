# VPCA Viewer (version 3)

A desktop application that opens **any VTP file**, divides its points into **equal-size zones**
(multi-threaded WebAssembly), and renders them **adaptively**: only what the user sees is loaded
in full (plus a band around the edges of the view), and the rest of the dataset gets a sparse
preview so its shape is visible when the user turns. When the view changes, newly visible parts are
checked and loaded. An **AI model running on WebGPU** decides the order. Users can **select and flag
zones and points**, and those choices steer what loads first. Rendering uses **vtk.js on WebGPU**
(WebGL fallback; VR draws with WebGL).

```
VPCA-V3/
  app/       the application (vtk.js + WebAssembly + ONNX Runtime Web), runs in Chrome/Edge or the desktop shell
    src/vtp/       VTP reader (all encodings), runs in a Web Worker
    src/compute/   WebAssembly engine + worker pool (equal zones, ordering, statistics)
    wasm/          kernel.c (C source of the WebAssembly kernel) + build.sh
    src/ai/        zone features + the WebGPU AI ranker
    src/loader/    adaptive loader (what is seen + preview) and the 2 loading orders (random, AI)
    src/select/    point / zone / box / lasso / value-range selection
    public/wasm    built kernels (kernel_mt.wasm threaded, kernel_st.wasm fallback)
    public/models  ranker.onnx (the trained AI model)
  desktop/   Electron shell: desktop window, WebGPU switches, native Open/Save, installer
  server/    zone streaming: stream_core.cjs (used by the dev server, the desktop app and
             stream_server.mjs, a standalone server for other computers on the network)
  tools/     Python: sample data, training data, AI training, parity tests;
             Node: prepare_stream.mjs (divide a file once for streaming), calibrate_density.mjs,
             benchmarks (bench_vs_random.cjs, bench_seeds.cjs, bench_stream.cjs)
  samples/   created by tools/make_samples.py (6 evaluation datasets); <name>.vpcs folders
             next to the .vtp files are made by tools/prepare_stream.mjs (zone streaming)
  train/     created by tools/make_samples.py (16 training datasets)
```

---

## 1. One-time setup (Windows, PowerShell)

You need **Node.js 22.12 or newer** (the current LTS is fine; Electron requires it), **Python 3.11+**, and **Chrome or Edge 113+** (for the browser mode). Check with `node --version`.

```powershell
cd C:\DOCS\Project\VPCA-V3\tools
python -m pip install -r requirements.txt
python make_samples.py            # creates ..\samples and ..\train (about 200 MB, ~10 s)

cd ..\app
npm install
```

If PowerShell says *running scripts is disabled*, either run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or type `npm.cmd` instead of `npm`.

## 2. Run it in the browser (quickest while developing)

```powershell
cd C:\DOCS\Project\VPCA-V3\app
npm run dev
```
Open **http://localhost:5173** in Chrome or Edge. (Open it through this address, not as a file:
the dev server sends the headers that enable multi-threaded WebAssembly.)

## 3. Run it as the desktop application

```powershell
cd C:\DOCS\Project\VPCA-V3\app
npm run build                     # builds app\dist (repeat after changing app code)

cd ..\desktop
npm install                       # first time only (downloads Electron, ~120 MB)
npm start
```
Feature flags go after `--`, for example:
```powershell
npm start -- --renderer=webgl --threads=4 --ai=wasm
```
Make an installer (`desktop\dist\VPCA Viewer Setup *.exe`):
```powershell
npm run dist:win
```
`npm run dev` in `desktop` opens the desktop window on the Vite dev server (run `npm run dev` in `app` first).

## 4. Make sure WebGPU is on

The status chips at the top right of the view tell you what is running:

| Chip | Good | Meaning if not |
|---|---|---|
| **Renderer** | `WebGPU` (green) | `WebGL` (orange): WebGPU is off or unavailable, vtk.js fell back to WebGL |
| **WASM** | `N threads` (green) | `single thread`: the page is not cross-origin isolated (see step 2) |
| **AI** | `WebGPU` (green) | `WASM (CPU)`: the model runs on the CPU instead |

If the Renderer or AI chip is not WebGPU:

1. **Check the browser.** Open `chrome://gpu` (or `edge://gpu`; in the desktop app: menu **GPU → GPU report**).
   Look for **"WebGPU: Hardware accelerated"**.
2. **Turn on hardware acceleration.** Chrome/Edge: Settings → System → *Use graphics acceleration when available* → on → Relaunch.
3. **Update the GPU driver** (for an NVIDIA RTX laptop: the GeForce driver from nvidia.com).
4. **Laptops with two GPUs** (Intel + NVIDIA): Windows Settings → System → Display → **Graphics** →
   *Add an app* → pick `chrome.exe` / `msedge.exe` / `VPCA Viewer.exe`
   (or `desktop\node_modules\electron\dist\electron.exe` when using `npm start`) → **Options → High performance** → Save. Restart the app.
5. **GPU on the blocklist?** In Chrome/Edge open `chrome://flags`, enable **Unsafe WebGPU Support**
   (`#enable-unsafe-webgpu`) and **Override software rendering list** (`#ignore-gpu-blocklist`), relaunch.
   Desktop app equivalent: `npm start -- --force-webgpu --ignore-gpu-blocklist`.
6. **Compare with WebGL** on purpose: `http://localhost:5173/?renderer=webgl` or `npm start -- --renderer=webgl`.
   AI on the CPU: `?ai=wasm`.

Note: vtk.js 37 draws points 1 pixel wide on WebGPU; the point-size slider applies on WebGL.

## 5. Using the app

| Panel | What to do |
|---|---|
| **1 Open** | *Open VTP…*, pick a sample, or drag a `.vtp` onto the view. An even sample of 500,000 points is drawn as soon as the positions are read (Waldeck: after about 6 s), while the colours are read and the zones built; adaptive loading then starts by itself and replaces it |
| **2 Equal zones** | Done automatically. Shows zone count, size range (max − min ≤ 1 point) and WebAssembly timings per stage. *Show zone boxes* draws them |
| **3 Adaptive loading** | Pick a method (random or AI: the order of loading), bandwidth and chunk size. Point density follows a ViVo-style distance table (nearer zones denser, far and hidden zones sparser; see *How it works*, step 9); it is not shown on the page, and `?density=full` or `?preview=40` in the address change it. Loading starts by itself after a file opens (**Start** after a Pause). It loads what is in view, then idles; turn the view and it loads what came into view. *Pause* stops following the view. **Measure image quality** compares the picture of the loaded points with the picture of all points, as in ViVo: SSIM (1 = identical) and PSNR in dB; it is also measured by itself each time the view is up to date |
| **4 Goal** | e.g. *temperature above the 95th percentile*: those points' zones get priority |
| **5 Select** | **Point**, **Zone**, **Box**, **Lasso** (drag on the view). The selected place lights up at once (also where no point has arrived yet) and loads first and in full; the highlight fades once it has loaded. The **value range** is optional: it narrows the current selection to those values, or with nothing selected picks them from all the data. *Rotate* returns to camera control |
| **6 Flags** | *Flag selected zones* with a name; *Go to* flies there and highlights the region in cyan (click again to remove the highlight). Save/Open project (`.vpca.json`) |
| **7 View** | Color by any array, point size, reset view |
| **8 Settings** | WebAssembly threads (default 8); *Apply and reload*. The other flags keep their defaults and can be set in the address or on the command line |
| **VR · Meta Quest** | *Enter VR* / *Exit VR*, size in VR, up axis, start loading on entering VR (see 5b) |

## 5b. VR (Meta Quest 2 / 3)

The **VR · Meta Quest** panel puts the dataset in the headset. In VR the headset pose is the camera,
so adaptive loading loads (and the AI ranks) the zones you are looking at.
VR runs in a browser, not in the desktop window (standard Electron has no WebXR). The app stays on WebGPU;
pressing *Enter VR* switches the drawing to WebGL by itself (vtk.js draws VR only with WebGL) and *Exit VR*
switches back, without reloading anything. The AI stays on WebGPU throughout.

**A. In the Quest Browser over USB (simplest, no Link needed)**
One-time: turn on Developer Mode for the headset (Meta Horizon phone app → Devices → Developer Mode) and have `adb` (Android platform-tools or Meta Quest Developer Hub).
```powershell
cd C:\DOCS\Project\VPCA-V3\app
npm run dev
# second PowerShell window, headset plugged in by USB (accept "Allow USB debugging" in the headset):
npm run quest:usb          # = adb reverse tcp:5173 tcp:5173
```
In the headset open the **Quest Browser** → **http://localhost:5173** → open a file → **Enter VR**.

**B. In the Quest Browser over Wi-Fi (no cable)**
Laptop and headset on the same Wi-Fi (campus Wi-Fi usually blocks this; home Wi-Fi works).
```powershell
cd C:\DOCS\Project\VPCA-V3\app
npm run dev:https          # note the "Network" address it prints, e.g. https://192.168.0.90:5173
```
Allow Node.js on private networks if Windows Firewall asks. In the headset open the **Quest Browser** → that **https://…** address →
**Advanced → Proceed** past the certificate warning (it is your own laptop) → open a file → **Enter VR**.

**C. Chrome or Edge on the PC with Quest Link / Air Link** (uses the laptop GPU; set the browser to *High performance* in Windows Graphics settings).
Start Link in the headset first, then open **http://localhost:5173** and press **Enter VR**.

**Your own files in VR.** The headset loads files from the laptop through the app server, so nothing has to be copied
to the Quest. Either copy `.vtp` files into `samples\`, or point the server at any folder (sub-folders included):
```powershell
$env:VPCA_DATA="C:\DOCS\Project\dataset"; npm run dev      # or npm run dev:https
```
They appear in panel 1's *Samples* list and in the VR menu's *File* row (refresh the page after adding files).

The **VR** chip at the top right says *headset found* when the page can reach a headset.
**Enter VR** switches the drawing to WebGL by itself and back on exit (VR always draws with WebGL).

**Controls inside VR.** A small **Menu** tab floats to your lower left; press it to open the full menu, and **Hide** folds it
back. The menu has one tab per panel of the page (**Open, Zones, Loading, Goal, Select, Flags, View, VR, Settings**) with the same
controls and the same live text as the browser: file info, WebAssembly timings, loading progress, goal match, selection, the flag
list (Go to, delete, save project), colour and point size, VR size and up axis, threads, and the image-quality measure.
- **Right controller:** aim at a button and pull the **trigger** to press it.
- **Right trigger away from the menu**, as set in *Move · pick*: **Still** (default: the data stays fixed in the room, so you
  walk around and through it to inspect it; pick *8 m* under Size for a walk-in view), **Fly** (hold to fly where you point),
  **Point / Zone** (select what the ray hits), **Box / Lasso** (hold the trigger and drag or draw, let go to select).
  The selected part turns yellow at once and pulses, the box or lasso outline stays, and the menu's status line shows
  *loading selected part first… %* until it has loaded; then the highlight goes. It loads first and in full, also outside
  the view (unless it is bigger than the point budget or memory limit).
- **Left trigger (or X):** opens or folds the menu, in front of you.

## 5c. Zone streaming: download only what is seen

Normally the app downloads the whole `.vtp`, reads it and divides it before anything is
loaded adaptively; the "sending" after that is emulated at `bandwidth`. With **zone streaming**
the file is divided **once** on the computer that serves it, and the viewer downloads only a small
index (zone layout, statistics and 128 sample points per zone) and then only the zones it needs,
at the density it needs, over the real network.

```powershell
cd C:\DOCS\Project\VPCA-V3
node tools/prepare_stream.mjs samples            # every .vtp in samples (Waldeck about 25 s, the fossil 5 s)
node tools/prepare_stream.mjs D:\scans\site.vtp  # one file; writes D:\scans\site.vpcs next to it
```
Each prepared file gets a folder `<name>.vpcs` (`meta.json`, `index.bin`, `points.bin`: about the
size of the uncompressed points; above 384 MB the points are split into `points.0.bin`, `points.1.bin`, ...,
change with `--partMB`). In the sample list such files say **streams by zone** and open
that way by themselves (in the browser, the desktop app and the Quest). `?stream=off` reads the
whole file as before.

- **Speed cap**: in stream mode `bandwidth` caps the request rate (`?bandwidth=0` = as fast as the
  network allows); panel 3 shows the data fetched and the measured Mbit/s.
- **Slow link on one machine**: `$env:VPCA_STREAM_MBPS=20; npm run dev` paces the server's answers.
- **Serving other computers** (e.g. the laptop serving a Quest over Wi-Fi without the dev server):
  `cd app; npm run build`, then `node server/stream_server.mjs --port 8090 [--data D:\scans] [--mbps 20]`
  and open `http://<laptop-ip>:8090` (the Quest needs HTTPS for VR over Wi-Fi: use `npm run dev:https` for that).
- **Image quality** in stream mode compares with every point, so the first *Measure image quality*
  downloads the whole dataset once (not counted in the loading figures); it is not measured by itself.
- **Goals** in stream mode use the per-zone histograms in the index (marked *estimated*); points are
  checked exactly as they arrive. A selection (point, zone, box, lasso, value range) covers the
  points that arrive later too: the zone samples in the index show where it is at once, and arriving points are checked.

## 6. Feature flags

Set in **8 Settings** (threads), in the address (`?threads=4&zoneSize=2048`) or on the desktop command line (`--threads=4`).

| Flag | Default | Values |
|---|---|---|
| `renderer` | webgpu | webgpu, webgl |
| `threads` | 8 | 0 = all cores (max 8), 1 = single-threaded WebAssembly |
| `ai` | webgpu | webgpu, wasm, off |
| `partition` | kdtree | kdtree (equal zones), grid (8×8×8 boxes, for comparison) |
| `zoneSize` | 4096 | points per zone |
| `chunk` | 512 | points per chunk the loader sends |
| `bandwidth` | 20 | emulated Mbit/s when the whole file was read; in stream mode a cap on the request rate (0 = no cap) |
| `step` | 100 | loader step in ms |
| `method` | ai | random, ai |
| `density` | distance | `distance` = ViVo-style table (below), `full` = every zone in view at 100 % |
| `preview` | 25 | zones outside the view (or hidden behind nearer data) get this % of their table density |
| `viewMargin` | 1.25 | the view is widened by this factor, so a band around its edges loads in full |
| `pointBudget` | -1 (auto) | most points drawn at once. Auto = 3,000,000 in the Quest Browser (headset GPU), no limit elsewhere; 0 = no limit. In view gets an even share so view + preview fit; with `unload=on` zones out of view are cut back to stay within it (with `unload=off` loading stops at 1.5 × the budget) |
| `memoryLimit` | 0 | most points kept loaded (0 = no limit); like `pointBudget`, zones out of view are cut back, least recently seen first |
| `unload` | on | on: cut back zones the user turned away from to stay within `pointBudget` / `memoryLimit` · off: never unload |
| `stream` | auto | auto: samples prepared with `tools/prepare_stream.mjs` stream zone by zone · off: always read the whole file |
| `occlusion` | sparse | sparse: only zones dense enough to cover the screen hide what is behind them (sparse clouds are see-through) · all: every zone hides what is behind it (the earlier behaviour) |
| `visWorker` | on | the visibility test runs on a background thread (off: on the main thread) |
| `seed` | 0 | seed of the random orders (benchmarks repeat runs with several seeds) |
| `maxPoints` | 15000000 | larger files are evenly subsampled |
| `pointSize` | 2 | pixels (WebGL) |

State flags (per point): loaded, selected, user-flagged, outlier, matches goal.
Per zone: fully loaded, in view, selected, user-flagged, has outliers, matches goal.

## 7. Retrain the AI

```powershell
cd C:\DOCS\Project\VPCA-V3\tools
python simulate.py        # training data from train\*.vtp, held-out data from samples\*.vtp  (~45 s)
python train_ranker.py    # trains, checks gradients, exports app\public\models\ranker.onnx  (~20 s)
```
Then rebuild the app (`npm run build` in `app`) for the desktop version. NumPy only, no PyTorch needed.

## 8. Tests

```powershell
cd C:\DOCS\Project\VPCA-V3\app
npm test                         # equal zones, identical on 1/2/4/8 threads, matches reference, statistics
cd ..\tools
python test_parity.py            # Python and the app compute identical zones and AI features
python test_reader.py            # the VTP reader on 12 encodings written by VTK itself
```
`npm run build:wasm` rebuilds the WebAssembly kernel from `wasm/kernel.c` (needs clang + wasm-ld; the built files are included).

## 9. Results so far

Measured in this build (software GPU, 2 CPU cores; your laptop will be faster).

**Equal zones, 5 million points, WebAssembly:** 2.7 s on 1 thread, 1.5 s on 2 threads; zone sizes 2,441–2,442.

**AI ranker on held-out datasets** (never seen in training; value captured vs. the oracle's best picks):
heuristic 67.8 %, learned ranker **82.0 %**.

**Benchmark** (from the earlier, non-adaptive build that loaded everything progressively; goal = top 5 % of an attribute; share of the ground-truth rare points delivered after 10 % of all points):

| Dataset | Random | Spatial | ViVo-style | Theia-style | Heuristic | **AI (ours)** |
|---|---|---|---|---|---|---|
| galaxy | 5 % | 8 % | 5 % | 3 % | 20 % | **90 %** |
| vortex | 8 % | 9 % | 4 % | 16 % | 72 % | **93 %** |
| hurricane | 9 % | 10 % | 13 % | 18 % | 71 % | **98 %** |
| synthetic | 11 % | 11 % | 11 % | 10 % | 11 % | 11 % |

Synthetic is the known limit of equal-size zones: its rare points are scattered through every zone,
so no zone order can deliver them early. The AI's priority on unusual zones costs some
distribution fidelity early on (higher "gap") - a trade-off to report.

**Stage 1 (December 2026): zone streaming, memory limit, sparse data, repeated runs.** Full tables and JSON in
`results/stage1/`. Highlights:
- Real 20 Mbit/s link (Chrome throttling, 40 ms round trip), zone streaming: the fossil close-up reaches SSIM 0.95
  after **11.5 s with 22 MB** (random streaming of the file: 42.2 s, 86 MB); the old mode needs 19.9 s just to download,
  read and divide the file before it can start. Boundary layer: 5.0 s vs 27.3 s (old mode ready after 48.3 s).
- 5 seeds per test (mean ± sd): fossil close-up 9.8 ± 0.8 s (random order 18.4 ± 0.7, random streaming 34.3 ± 0.6);
  random streaming looks worse than ours at the moment ours is complete in 80 of 80 runs (8 datasets × 2 views × 5 seeds).
- Sparse clouds: vortex overview SSIM 0.852 → 0.999, hurricane close-up 0.903 → 1.000.
- Memory limit: Waldeck streamed with 1 M points kept stays at 1.00–1.06 M over a full turn; Nippenburg (10 M), too big
  for this machine as a whole file, streams and turns with 3 M kept. The visibility update costs the main thread 0.3 ms
  instead of 61–111 ms.

## 10. How it works (short)

1. **Read** (`src/vtp/parse.js`, Web Worker): any VTP; cell data averaged onto points; vectors split into x/y/z/magnitude. Base64 is decoded 4 characters at a time (or by the browser's own decoder) and zlib blocks are inflated 64 at a time (Waldeck: 13.8 s → 8.8 s); positions are read first so a preview can be drawn early.
2. **Divide** (`wasm/kernel.c`, worker pool): balanced k-d tree, split at the median of the widest axis until zones reach `zoneSize`. Ties broken by point index, so the result is identical on any number of threads.
3. **Order** inside each zone: Morton curve + bit-reversed order, so the first chunk of any zone is an even preview.
4. **Statistics** per zone: box, centre, per-array min/mean/max/std, histogram, outlier share (robust z-score > 3.5).
5. **Features** (`src/ai/features.js`): 13 numbers per zone (in view, centrality, closeness, size on screen, loaded share, goal match, outliers, selected, flagged, variability, extremeness, waiting).
6. **AI** (`src/ai/ranker.js`): a small set model (DeepSets) in ONNX, run with ONNX Runtime Web on WebGPU; trained in `tools/` to imitate an oracle that values view coverage, goal, selection, anomalies and distribution fidelity.
7. **What is seen** (`src/loader/visibility.js`, run on a Web Worker by `visibility.worker.js`): up to 128 evenly spread sample points per zone are projected into a coarse depth grid over the view (widened by `viewMargin`); a zone counts as seen when one of its samples is at the front. So zones hidden behind nearer data, or outside the view, are not loaded in full. Only zones **dense enough to cover the screen** may hide others: a zone's points per pixel of its footprint (at its density level, in a 640-pixel-wide image) must be at least 1; a sparse cloud is see-through, so what is behind it still loads (`occlusion=all` restores the old rule). Recomputed only when the camera moves noticeably (over 1 % of the diagonal or 1.5°; in VR 2 % / 3° with 48 samples), so a head that is never quite still does not trigger it every step. On the worker it costs the main thread about 0.3 ms per change instead of 60–110 ms (Waldeck, Nippenburg); the loader keeps the previous answer until the new one is back.
8. **Smooth drawing**: points go into GPU batches of 262,144; only the batch still filling is re-uploaded, at most every 150 ms (400 ms in VR). In VR the headset loop draws every frame, so the app adds no extra draws. Selection highlights are updated incrementally (only newly arrived points are checked).
9. **Density by distance** (`DENSITY_TABLE` in `src/flags.js`), as in ViVo's distance visibility: the distance from the viewer to each zone's centre, in units of the dataset diagonal D (scaled down when the desktop camera is zoomed in), picks one of 5 levels. The table was built like ViVo's, offline with `tools/calibrate_density.mjs`: Waldeck drawn from 14 distances × 4 directions at 100/80/60/40/20 % of the points; for each distance the lowest level whose picture keeps SSIM ≥ 0.95 against all points (ViVo uses 0.98):

   | Distance (× D) | < 0.875 | 0.875–1.25 | 1.25–1.5 | 1.5–1.75 | ≥ 1.75 |
   |---|---|---|---|---|---|
   | In view | 100 % | 80 % | 60 % | 40 % | 20 % |
   | Outside the view (`preview` 25 %) | 25 % | 20 % | 15 % | 10 % | 5 % |

   This is the default (Waldeck) table. Each sample can have its own: `node tools/calibrate_density.mjs samples/<file>.vtp out.json 0.95`
   writes `samples/<file>.density.json`, and the app loads it whenever that sample is opened (all samples in `samples` have one).
   Compare with random: `node tools/bench_vs_random.cjs <file>.vtp out.json 20 6` (dev server running) times ours, random order and
   random streaming of the whole file (overview, close-up 6× nearer, 180° turn) until SSIM 0.95.
10. **Load**: zones get their table density (in view) or `preview` % of it (outside); selected zones load in full and first, all other zones up to `preview` % (an even sample, thanks to step 3). Each step spends a byte budget on the needed chunks, highest score first (random or AI); 10 % goes to the longest-waiting needed zone. When nothing is missing the loader idles; after a rotation it loads what came into view. Late AI answers fall back to the heuristic.
    **Memory limit** (`pointBudget` / `memoryLimit`, `unload=on`): when the points kept exceed 1.1 × the limit, zones out of view are cut back to their preview share (or, if the outside no longer fits, to nothing, farthest first), least recently seen first, and the view drops their points. Because every zone is stored coarse to fine, cutting a zone back keeps an even sample of it. In stream mode a zone that was cut back and comes into view again is taken from memory, not downloaded again.
11. **Image quality** (`src/render/quality.js`): the current view is drawn on the CPU twice, with the loaded points and with all points (1-pixel points, nearest point per pixel, in the colours the view shows: the colour map, or the scan's real colours, 640 pixels wide), and compared: SSIM on brightness (8 × 8 windows) and PSNR on colour, as ViVo scores frames against the full point cloud.
12. **Zone streaming** (`tools/prepare_stream.mjs`, `server/stream_core.cjs`, `src/stream/source.js`): the same k-d tree, order and statistics as step 2–4, computed once and written zone after zone; the app downloads the index (Waldeck 8.8 MB of 456 MB) and asks for point ranges (`/stream/<file>/points?r=start:count,...`). About 0.5 s of data (at least 1 MB) is kept in flight, sized from the measured throughput, so the link never waits; chunks that arrive out of order wait for their turn so every zone stays a coarse-to-fine prefix.

## Troubleshooting

| Problem | Fix |
|---|---|
| `npm` not recognized | Install Node.js LTS, reopen PowerShell |
| `ERR_REQUIRE_ESM` / *Electron failed to install correctly* | Node.js is older than 22.12: install the current LTS, then in `desktop` delete `node_modules` and run `npm install` again |
| *running scripts is disabled* | `npm.cmd` instead of `npm`, or `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| WASM chip says *single thread* | Open `http://localhost:5173` (not the file), or use the desktop app |
| Desktop: *App not built* | `cd app` then `npm run build` |
| *Compressor vtkLZ4DataCompressor is not supported* | Re-save the file in ParaView with ZLib or no compression |
| VR lags in the Quest Browser | The headset GPU is phone-class: the auto `pointBudget` keeps it near 3 M points. Lower it (e.g. `?pointBudget=2000000`), or use Quest Link / Air Link with Chrome on the laptop (laptop GPU, `pointBudget=0`) |
| File too large | `maxPoints` flag subsamples on reading; 4 GB WebAssembly limit applies |
| Samples list is empty | Run `python make_samples.py` in `tools` |
| A sample does not say *streams by zone* | Run `node tools/prepare_stream.mjs samples/<file>.vtp` (and restart `npm run dev` only if the list does not refresh) |
| Stream mode: *has not been prepared for streaming* | The `.vpcs` folder is missing or was made for another file name: prepare the file again |
