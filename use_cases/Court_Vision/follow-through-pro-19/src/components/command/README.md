# components/command

The command palette. Commands and their key bindings are defined in
`../../lib/shortcuts.ts` and bound to actions in
[`../../state/commands.tsx`](../../state/README.md), which also mounts the
palette.

| File | What it is |
| --- | --- |
| `CommandPalette.tsx` | Cmd/Ctrl+K palette (cmdk): searchable by command name and keywords, each row showing its current key binding |
| `CommandPaletteButton.tsx` | Visible button in the app shell that opens the palette and shows its shortcut; has a compact form |

## Tests

No suite in this directory. The registry and key-combo handling are tested
in `../../lib/shortcuts.test.ts`, and the provider that mounts the palette
in `../../state/providers.dom.test.tsx`:

```bash
npx vitest run src/lib/shortcuts src/state
```
