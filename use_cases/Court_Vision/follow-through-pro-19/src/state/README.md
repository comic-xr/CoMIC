# state

App-wide client state, as React context providers plus the hooks that read
them. Server data is not kept here; it lives in the TanStack Query cache
(see [`../services/`](../services/README.md)). The providers are mounted
in `../routes/__root.tsx` in this order, which is load-bearing (settings
needs auth, notifications need settings, and so on):
`QueryClientProvider` > `AuthProvider` > `SettingsProvider` >
`NotificationsProvider` > `UndoProvider` > `CommandsProvider`.

| File | What it is |
| --- | --- |
| `auth.tsx` | `AuthProvider` / `useAuth`: JWT sign-in against the API; the token and identity are kept in `localStorage` (`followthrough.token`, `followthrough.identity`) and attached to requests by `../services/http.ts` |
| `settings.ts` | The usability settings document: typed schema, defaults, versioned migrations (`SETTINGS_VERSION`), storage under `followthrough.usability`, and the functions that apply theme, density, contrast, motion and the rest to the document |
| `settings-provider.tsx` | `SettingsProvider` / `useSettings` / `useT`: holds the document, applies it, and provides the translator for the chosen language |
| `settings-sync.ts` | `useSettingsSync`: reconciles the local document with the signed-in account once per session (adopt the server's on first load, then save local changes) |
| `notifications.tsx` | `NotificationsProvider` / `useNotify`: the one way to raise a notification; applies quiet hours, snooze, duration and sound, and keeps a history including suppressed ones |
| `undo.tsx` | `UndoProvider` / `useDestructiveAction`: destructive actions get an undo window (the call is deferred) or a confirmation dialog, per the user's setting |
| `commands.tsx` | `CommandsProvider` / `useCommands`: binds the command registry (`../lib/shortcuts.ts`) to actions, listens for key bindings, and mounts the command palette |
| `subscription.tsx` | `useEntitlements`, `FeatureGate`, `UpgradePrompt`: which features the user's tier unlocks; the tier comes from the API profile and enforcement is server-side |
| `settings.test.ts` | The pre-paint boot script (`../lib/settings-boot.ts`) and the runtime produce the same document state for every combination; boot-script resilience; migrations; quiet hours; the stored brand mark is re-validated |
| `providers.dom.test.tsx` | Mounts the real provider stack under StrictMode: no throw, settings applied, no render loop when a command is claimed and released, unclaimed commands stay hidden |

## Tests

```bash
npx vitest run src/state
```
