# components/calendar

The training calendar on the calendar page (`../../routes/calendar.tsx`):
month, week and day views of scheduled sessions, and the form that creates
and edits them. Date arithmetic is in `../../lib/calendar-period.ts` and
`../../lib/time-grid.ts`; the rule that two sessions may not overlap is
checked by `../../lib/session-conflicts.ts`.

| File | What it is |
| --- | --- |
| `TrainingCalendar.tsx` | The month view and the calendar itself (`TrainingCalendar`), plus the period navigation (`CalendarPeriodNav`) and view switch (`CalendarViewSwitch`) the page puts on its band |
| `TimeGrid.tsx` | Week and day views as an hour-by-hour time grid, laying overlapping sessions side by side or stacked, with a now line |
| `SessionForm.tsx` | Create/edit form for a scheduled session, including its status |
| `event-status.ts` | Status bar class, text class and icon per event status, shared by the month cells and the time grid |
| `CalendarArt.tsx` | The calendar page's band drawing: a wall calendar in outline |

## Tests

No component suite in this directory. The logic it depends on is tested in
`lib/`:

```bash
npx vitest run src/lib/calendar-period src/lib/time-grid src/lib/session-conflicts
```
