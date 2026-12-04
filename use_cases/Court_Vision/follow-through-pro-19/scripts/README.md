# scripts

Node scripts that sit beside the web app rather than inside it: one runs in
production as part of upload processing, the rest are developer tools
(asset and stylesheet generators, a screenshot harness, a live-session
check and a local reverse proxy). None of them is part of `npm run build`.
Run them from `follow-through-pro-19/`, after `npm install`.

| Script | What it does | How and when it is run |
| --- | --- | --- |
| `prepare-playback.ts` | Post-detection preparation for an uploaded video. Tails the telemetry JSONL while detection is still writing it (until an `{"type":"eos"}` line), seeks the gallery thumbnail out of the source at the first shot's apex (or the first frame if there are none), and, only when the upload cannot be played as it is (a codec no browser decodes, or a rotation flag), writes a separate upright H.264 playback copy with ffmpeg. The upload itself is never modified; when no copy is needed nothing is written to the playback path and the API serves the upload. Uses `ffmpeg-static`/`ffprobe-static` and `src/lib/playback-format.ts`. | By the Spring Boot API, not by hand: `CppVideoProcessor.java` runs it for every upload and `LiveRecordingPreparer.java` for a live session's recording, as `npx tsx scripts/prepare-playback.ts <input video> <telemetry jsonl> <thumbnail output path> <playback output path>` with `follow-through-pro-19/` as the working directory (`followthrough.node.*` in `springboot/src/main/resources/application.properties`). |
| `gen-brand-assets.ts` | Builds every shipped brand asset from `brand-source/followthrough-logo.png`: keys the black ground to transparency, normalises the accent to the app's token lightness and chroma, and writes `public/brand/followthrough-lockup.png`, `public/brand/followthrough-badge.png`, `public/favicon-32.png`, `public/favicon-192.png`, `public/apple-touch-icon.png`, `public/favicon.ico` and `src/lib/brand-asset.ts` (the lockup's dimensions). Uses the `canvas` package. | `npm run brand` (`npx vite-node scripts/gen-brand-assets.ts`), when the source logo changes. Outputs are committed. |
| `gen-theme-properties.ts` | Generates `src/theme-properties.css`: an `@property` registration for every theme token (initial value from the default dark palette) and the 300 ms transition on `:root` that cross-fades the palette. | `npx tsx scripts/gen-theme-properties.ts`, when the theme token list in `src/lib/theme.ts` changes. Output is committed; `src/theme-properties.test.ts` fails if a token is missing from it. |
| `gen-theme-recipe.ts` | Generates `src/lib/theme-recipe.ts` by parsing the four palettes (dark, light, and their high-contrast variants) out of `src/styles.css` and recording each token's role, lightness, hue offset and chroma ratio. | `npx tsx scripts/gen-theme-recipe.ts`, when a palette in `src/styles.css` changes. Output is committed; `src/lib/theme.test.ts` checks that the default theme resolves back to the shipped palette. |
| `shoot.mjs` | Screenshot harness: signs in to the running app once, then captures each given route at laptop width in dark and light and at phone width (390x844), writing `<outDir>/<route-slug>--<viewport>.png`. Uses Playwright's Chromium. | `npm run shots -- <outDir> "<path>[,<path>...]"` with the dev server and API running. `BASE` (default `http://localhost:8081`), `FT_EMAIL` and `FT_PASSWORD` (default the seeded demo account) override the defaults. |
| `live-check.mjs` | Drives the Live page end to end with a fake camera: signs in, starts a session, streams for a while, then prints the WebRTC statistics and page readouts as JSON and optionally saves a screenshot. Exits non-zero when no video frames were sent or no telemetry came back. | `node scripts/live-check.mjs <camera.mjpeg> [screenshot.png]`, to verify a running stack or a deployment without a phone. Needs the web app, API, relay and C++ backend running behind `BASE`. Environment: `BASE`, `FT_EMAIL`, `FT_PASSWORD`, `WAIT_SECONDS` (default 20), `VIEWPORT` (default `1280x800`), `END_SESSION=1`. The backend serves one live viewer, so do not run it while someone is using the Live page. |
| `edge-proxy.mjs` | Local stand-in for the deployment's Caddy proxy and tunnel: one origin that routes `/api/v1/*` to the API on :8082, `/relay` (WebSocket) to the signaling relay on :8080 and everything else to the node-server build on :3000, adding `X-Forwarded-*` headers. Plain HTTP on :8090; HTTPS on :8443 when given a key and certificate. | `node scripts/edge-proxy.mjs [key.pem cert.pem]`, when testing the deployed topology locally (for example from a phone on the LAN, which needs HTTPS for the camera). Serve the app with `npm run build:node && npm start` behind it. See `../../deploy/README.md`. |

## Testing

These scripts have no test files of their own. The logic they share with
the app is tested where it lives: `src/lib/playback-format.test.ts` covers
the decision `prepare-playback.ts` makes about a playback copy and its
size, `src/theme-properties.test.ts` checks the generated stylesheet, and
`src/lib/theme.test.ts` checks the generated recipe. Run them with:

```bash
npx vitest run src/lib/playback-format src/theme-properties src/lib/theme.test
```
