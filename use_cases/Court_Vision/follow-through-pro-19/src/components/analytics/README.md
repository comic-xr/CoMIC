# components/analytics

The shot-analysis charts and the controls around them, used on the
analytics page, the session page, the video review page, the live page and
the dashboard. Every chart takes `Shot[]` (derived from telemetry by
`../../lib/telemetry-shots.ts` or `../../lib/live-shot.ts`); the maths behind
each chart is in `../../lib/shot-insights.ts` and `../../lib/shot-cursor.ts`,
so the components only draw. Charts use Recharts unless noted; shared
legend and tooltip pieces are in [`../charts/`](../charts/README.md).

| File | What it is |
| --- | --- |
| `ShootingChart.tsx` | Shooting percentage over time, per session, with an optional comparison series and average line (analytics page, dashboard) |
| `ShotLocationChart.tsx` | Half-court shot chart drawn as SVG to scale, with zone filters and a count of shots that have no location |
| `ShotProfileCharts.tsx` | `DistanceProfileChart` (accuracy and volume by distance) and `ShotDesignationChart` (by the pipeline's shot type) |
| `ShotQualityChart.tsx` | Shot making against shot quality: bars above or below what the session's shot selection would normally return |
| `ReleaseCharts.tsx` | The mechanics charts: `ArcConsistencyChart`, `ReleaseFitChart`, `ReleaseDeviationChart`, `ReleaseTrendChart`, each measuring a timing against the player's own norm |
| `SessionRhythmCharts.tsx` | How a session unfolded: `SessionRhythmChart` (trailing against cumulative rate), `ShotSequence`, `SessionShapeChart` |
| `SessionProgressChart.tsx` | Hand-drawn SVG progress chart with a playhead, split into taken and not-yet-taken shots (video review page) |
| `InsightList.tsx` | What the charts add up to, in sentences; renders nothing when no gap clears its sample threshold |
| `ShotDetailPanel.tsx` | Detail panel for one shot, opened from any chart selection |
| `ChartFilters.tsx` | The analytics page's filter row (`AnalyticsFilters`, `DEFAULT_FILTERS`); applied client-side by `../../lib/shot-filter.ts` |
| `chart-parts.tsx` | Shared chart furniture: `ChartAnswer`, `ChartReadout`, `ChartCaption`, `NoShots`, `MissingField`, `RateToneKey`, `BarRow` |
| `ArcArt.tsx` | The session page's band drawing: a shot's flight with its apex marked |
| `SpreadArt.tsx` | The analytics page's band drawing: several flights from one release point |
| `ShotLocationChart.dom.test.tsx` | Shots without a location are reported, not hidden; zone filters narrow, combine and show per-zone counts |
| `MissingField.dom.test.tsx` | `MissingField` names the missing fields and the counts behind the claim |

## Tests

```bash
npx vitest run src/components/analytics
```

The chart maths is tested in `../../lib/shot-insights.test.ts`,
`../../lib/shot-cursor.test.ts`, `../../lib/shot-filter.test.ts` and
`../../lib/chart-axis.test.ts` (`npx vitest run src/lib/shot src/lib/chart`).
