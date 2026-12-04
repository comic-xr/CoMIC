# components/a11y

Accessibility behaviour that a single-page app does not get for free. Both
components render nothing visible most of the time and are mounted once in
the root route (`../../routes/__root.tsx`).

| File | What it is |
| --- | --- |
| `RouteAnnouncer.tsx` | After each client-side navigation, moves keyboard focus to the new page's heading (`data-page-title`) and announces it through a live region; also exports `MAIN_CONTENT_ID`, the skip link's target |
| `SessionTimeout.tsx` | Opt-in inactivity sign-out (off by default) with a warning dialog, a live countdown and a button to stay signed in |

## Tests

No suite in this directory. The contract `RouteAnnouncer` relies on (the
page heading stays in the document even when a page hides it) is tested in
`../layout/page-container.dom.test.tsx`:

```bash
npx vitest run src/components/layout
```
