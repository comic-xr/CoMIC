# hooks

React hooks shared by routes and components. Most wrap a pure module from
[`../lib/`](../lib/README.md) or a query from
[`../services/`](../services/README.md) with React state and effects; the
rules themselves are kept testable outside React where possible.

| File | What it is |
| --- | --- |
| `use-session-shots.ts` | One session's shots, derived from each of its videos' stored telemetry (`videoTelemetryQuery` + `lib/telemetry-shots.ts`) |
| `use-all-shots.ts` | Every shot across all processed videos, the same way; the analytics page's data source |
| `use-live-score.ts` | The live page's running score (makes, attempts, percentage, streaks) counted from the DataChannel messages the overlay also reads |
| `use-live-health.ts` | Detects a frozen live session: stale telemetry, stalled camera, hidden tab; also reports fps, round-trip time and encoder state |
| `use-shot-corrections.ts` | Optimistic shot corrections with rollback when the write fails (store in `services/shot-corrections.ts`) |
| `use-overlay-panels.ts` | Where the overlay's panels sit: position chosen per recording and not persisted, size kept as a preference |
| `use-fullscreen.ts` | Fullscreen for a video surface: the Fullscreen API where available, otherwise pins the surface over the page (Safari on iPhone); Escape exits |
| `use-screen-wake-lock.ts` | Keeps the screen awake while a live session runs; best effort |
| `use-themed-brand.ts` | The logo artwork re-hued to the current accent, with a small cache of recent versions |
| `use-brand-mark-upload.ts` | A hidden file input that turns a picked image into a storable data URL for the name-plate logo (`lib/brand-mark.ts`) |
| `use-draft.ts` | Keeps a form's typed values across navigation or reload, with explicit read, write (debounced) and clear |
| `use-event-callback.ts` | A stable callback that always calls the latest function, so effect dependency lists stay honest and stable |
| `use-live-score.test.ts` | The scoring rules, restated as a pure fold over the same messages |
| `use-shot-corrections.test.ts` | The optimistic-correction rules and the correction store |
| `use-shot-corrections.dom.test.tsx` | The hook's return value is stable across renders; it applies optimistically and rolls back on failure |
| `use-fullscreen.dom.test.tsx` | Both fullscreen routes: the API, the pinned fallback, Escape handling |

## Tests

```bash
npx vitest run src/hooks
```
