# components/dashboard

Pieces of the dashboard page (`../../routes/index.tsx`). The page itself
fetches the data and passes it in.

| File | What it is |
| --- | --- |
| `MetricCard.tsx` | A KPI tile: label, value and unit, an optional signed change with a trend arrow (`invertDelta` for metrics where lower is better), hint and icon, and a skeleton while loading |
| `RecentSessions.tsx` | The latest training sessions as links to their session pages, with loading, error (with retry) and empty states |
| `ScoreboardArt.tsx` | The dashboard's band drawing: a scoreboard |

## Tests

No suite in this directory; covered by `../../copy.test.ts`, the type
check and lint. Number formatting used by `MetricCard` is tested in
`../../lib/format.test.ts`:

```bash
npx vitest run src/lib/format src/copy.test.ts
```
