# components/notifications

The in-app notification history. Notifications are raised through
`useNotify` in [`../../state/notifications.tsx`](../../state/README.md),
which applies the delivery settings (quiet hours, snooze) and records every
notification, including suppressed ones.

| File | What it is |
| --- | --- |
| `NotificationBell.tsx` | The bell in the app shell: unread count, the notification history (marked read on opening, clearable), and a one-hour snooze or resume button that also shows when interruptions are being withheld |

## Tests

No suite in this directory. The provider it reads from is mounted and
exercised in `../../state/providers.dom.test.tsx`:

```bash
npx vitest run src/state
```
