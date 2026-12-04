# components/layout

The chrome every signed-in page sits in.

| File | What it is |
| --- | --- |
| `AppShell.tsx` | `AppShell`: route protection (redirects to `/login` when not signed in) and the persistent chrome: wordmark, navigation (Dashboard, Live, Analytics, Videos, Calendar, Settings; a sheet on phones), command palette button, notification bell, tier badge and user menu. `PageContainer`: a page's heading row and content width; a page that hides the heading keeps it in the document for `RouteAnnouncer` |
| `page-container.dom.test.tsx` | The heading is shown by default, stays in the document (hidden) when the page draws its own header, and a page with no header cannot pass a description or actions |

## Tests

```bash
npx vitest run src/components/layout
```
