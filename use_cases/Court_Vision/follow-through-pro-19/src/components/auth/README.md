# components/auth

Pieces of the sign-in and register forms (`../../routes/login.tsx`,
`../../routes/register.tsx`). Authentication state itself lives in
[`../../state/auth.tsx`](../../state/README.md).

| File | What it is |
| --- | --- |
| `PasswordField.tsx` | Password input with a show/hide toggle that is a real, labelled button inside the field |

## Tests

No suite of its own; it is covered by `../../copy.test.ts`, the type check
and lint:

```bash
npx vitest run src/copy.test.ts
npx tsc --noEmit
```
