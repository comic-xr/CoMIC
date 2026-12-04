# components/ui

Vendored shadcn/ui primitives (style `new-york`, configured in
`../../../components.json`), mostly thin styled wrappers around Radix UI,
cmdk and sonner. They came with the Lovable scaffold and are kept only
where something uses them; the app's own components build on them.
`../../copy.test.ts` deliberately skips this directory, since its copy is
vendored.

| File | What it is | Built on |
| --- | --- | --- |
| `alert-dialog.tsx` | Confirmation dialog | `@radix-ui/react-alert-dialog` |
| `button.tsx` | Button with variants and sizes | `@radix-ui/react-slot`, class-variance-authority |
| `command.tsx` | Command menu used by the command palette | `cmdk`, `@radix-ui/react-dialog` |
| `dialog.tsx` | Modal dialog | `@radix-ui/react-dialog` |
| `dropdown-menu.tsx` | Dropdown menu (the app shell's user menu) | `@radix-ui/react-dropdown-menu` |
| `input.tsx` | Text input | plain `<input>` |
| `label.tsx` | Form label | `@radix-ui/react-label` |
| `popover.tsx` | Popover | `@radix-ui/react-popover` |
| `scroll-area.tsx` | Scroll area | `@radix-ui/react-scroll-area` |
| `select.tsx` | Select | `@radix-ui/react-select` |
| `sheet.tsx` | Side sheet (the phone navigation, the shot detail panel) | `@radix-ui/react-dialog` |
| `skeleton.tsx` | Loading placeholder block | plain `<div>` |
| `slider.tsx` | Slider | `@radix-ui/react-slider` |
| `sonner.tsx` | Toast container | `sonner` |
| `switch.tsx` | Switch | `@radix-ui/react-switch` |
| `tabs.tsx` | Tabs | `@radix-ui/react-tabs` |
| `textarea.tsx` | Multi-line text input | plain `<textarea>` |
| `toggle.tsx` | Toggle button | `@radix-ui/react-toggle` |
| `toggle-group.tsx` | Group of toggles | `@radix-ui/react-toggle-group` |

## Tests

No suite of their own; they are exercised through the component suites
that render them (`npx vitest run src/components`) and checked by
`npx tsc --noEmit` and `npm run lint`.
