# components/settings

The pieces of the settings page (`../../routes/settings.tsx`, tabs Profile,
Preferences, Usability, Notifications and Subscription). The Usability tab
edits the local settings document in
[`../../state/settings.ts`](../../state/README.md) and applies every change
immediately; the other tabs save to the API through
[`../../services/`](../../services/README.md).

| File | What it is |
| --- | --- |
| `SettingsHero.tsx` | The settings page's band and its name plate, the one place where clicking your logo changes it |
| `SettingsNav.tsx` | The tab switcher, a horizontally scrolling strip of segments on Radix `Tabs` |
| `SettingsSearch.tsx` | Cross-tab settings search: results switch to the right tab and scroll to the panel (index in `../../lib/settings-index.ts`) |
| `UsabilityTab.tsx` | Display, accessibility and behaviour preferences: appearance, text and spacing, motion and media, captions, feedback, safety nets, navigation, session, language and regional format, shortcuts. No Save button; every control applies at once |
| `ThemePicker.tsx` | The theme as three colours (accent, base, neutral); the palette supplies lightness so no choice can break contrast |
| `BrandMarkPicker.tsx` | Choose the name-plate logo: the FollowThrough mark or an uploaded image, previewed on the real plate |
| `ShortcutEditor.tsx` | Rebind keyboard shortcuts by pressing the combination; conflicting bindings are refused and the owning command named |
| `NotificationDelivery.tsx` | When notifications may interrupt (quiet hours, digest, history limit), separate from which notifications exist |
| `PlanCard.tsx` | One subscription plan, with the current plan shown as the solid card |
| `UsageMeter.tsx` | A usage row with a 20-slot meter that changes colour at 60% and 85% of the limit |
| `controls.tsx` | Form rows used by `UsabilityTab` and `NotificationDelivery`: `ChoiceGroup` (segmented control on native radios), `ToggleRow`, `SelectRow`, `SliderRow`, `ResetButton` |

## Tests

No component suite in this directory. The settings document, its
migrations and the pre-paint boot script are tested in
`../../state/settings.test.ts`; the theme maths in
`../../lib/theme.test.ts`; the uploaded-logo preparation in
`../../lib/brand-mark.test.ts`; shortcut handling in
`../../lib/shortcuts.test.ts`:

```bash
npx vitest run src/state/settings src/lib/theme src/lib/brand-mark src/lib/shortcuts
```
