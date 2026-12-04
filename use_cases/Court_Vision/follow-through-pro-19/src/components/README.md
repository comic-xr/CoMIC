# components

React components, grouped by the area of the app they serve. Routes in
[`../routes/`](../routes/README.md) compose them; they read server data
through the query options in [`../services/`](../services/README.md) and app
state through the providers in [`../state/`](../state/README.md), and never
call `fetch` themselves. Each subdirectory has its own README.

| Directory | What it holds |
| --- | --- |
| [`a11y/`](a11y/README.md) | Route-change focus and announcement; inactivity sign-out |
| [`analytics/`](analytics/README.md) | The shot-analysis charts, their filters, the insight list and the shot detail panel |
| [`auth/`](auth/README.md) | The password field used by the sign-in and register forms |
| [`brand/`](brand/README.md) | The FollowThrough logo component |
| [`calendar/`](calendar/README.md) | Training calendar (month, week, day), session form, status markers |
| [`charts/`](charts/README.md) | Chart chrome shared by every chart: legend, tooltip, hatch pattern |
| [`command/`](command/README.md) | The Cmd/Ctrl+K command palette and its button |
| [`common/`](common/README.md) | Page band, cards, badges, loading/error/empty states, shortcut sheet |
| [`dashboard/`](dashboard/README.md) | Dashboard KPI tile, recent-sessions list, band drawing |
| [`layout/`](layout/README.md) | The app shell (navigation, route protection) and the page container |
| [`notifications/`](notifications/README.md) | The notification bell and history |
| [`settings/`](settings/README.md) | The settings page's pieces: name plate, theme picker, usability tab, shortcuts, plans |
| [`ui/`](ui/README.md) | Vendored shadcn/Radix primitives (button, dialog, select, ...) |
| [`video/`](video/README.md) | Live camera surface, playback player, analysis overlay canvases, gallery, upload, shot feed |

## Tests

Component suites are `*.dom.test.tsx` files (jsdom) beside the component,
plus one server-render suite (`brand/BrandMark.ssr.test.tsx`, node). Run
every component suite with:

```bash
npx vitest run src/components
```

Directories without a suite of their own are still covered by
`../copy.test.ts`, which scans every `.tsx` outside `ui/` for the app's copy
rules, and by `npx tsc --noEmit` and `npm run lint`.
