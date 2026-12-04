# components/common

Building blocks used across pages: the page band, cards, result badges,
the loading/error/empty states and the shortcut sheet.

| File | What it is |
| --- | --- |
| `PageHero.tsx` | The band at the top of each page (`PageHero`), the frame its drawing sits in (`HeroArt`), the half-court drawing (`CourtArt`) and two small text helpers (`HeroDivider`, `HeroStrong`) |
| `SectionCard.tsx` | The app's card: an accent edge along the top, the section icon and title |
| `Panel.tsx` | A plainer card with an optional header row, title, description and actions |
| `ResultBadge.tsx` | `ResultBadge` (MAKE/MISS, always with an icon as well as colour) and `StatusBadge` (session status) |
| `states.tsx` | `LoadingState`, `ErrorState` (with an optional retry) and `EmptyState` |
| `ShortcutSheet.tsx` | The "?" sheet listing every keyboard shortcut from the live bindings |

## Tests

No suite in this directory. The wording of every state's title and message
is checked by `../../copy.test.ts`:

```bash
npx vitest run src/copy.test.ts
```
