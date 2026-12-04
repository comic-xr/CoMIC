# components/charts

Chart chrome shared by every chart in the app, independent of which page or
data the chart shows. The charts themselves are in
[`../analytics/`](../analytics/README.md); the colours they use come from
`../../lib/chart-theme.ts`.

| File | What it is |
| --- | --- |
| `ChartLegend.tsx` | The key to a chart's marks: draws each mark's real shape (circle, cross, line, hatched bar) in its plotted colour, and can toggle series on and off |
| `ChartTooltip.tsx` | `TooltipShell` and `TooltipRow`, the layout used inside Recharts tooltips |
| `HatchPattern.tsx` | A diagonal-hatch SVG pattern rendered beside a chart, so stacked make/miss bars differ by more than colour |
| `ChartLegend.dom.test.tsx` | Legend names every mark, draws it in its plotted colour, and toggles series |

## Tests

```bash
npx vitest run src/components/charts
```

The legend toggle state (`../../lib/use-legend-toggle.ts`) and the fill
reference for the hatch (`../../lib/chart-patterns.ts`) live in `lib/`.
