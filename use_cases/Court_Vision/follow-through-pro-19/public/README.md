# public

Static files served as-is from the site root by Vite (in development) and
by the production build. Nothing here is imported by code; the files are
referenced by URL.

| File | What it is | Where it is used |
| --- | --- | --- |
| `favicon-32.png` | 32x32 tab icon | `<link rel="icon">` in `src/routes/__root.tsx` |
| `favicon-192.png` | 192x192 icon | `<link rel="icon">` in `src/routes/__root.tsx` |
| `apple-touch-icon.png` | 180x180 home-screen icon for iOS | `<link rel="apple-touch-icon">` in `src/routes/__root.tsx` |
| `favicon.ico` | single-image `.ico` wrapping the 32px PNG, for the bare `/favicon.ico` request browsers make | `<link rel="icon">` in `src/routes/__root.tsx` |
| `robots.txt` | allows all crawlers | served at `/robots.txt` |
| [`brand/`](brand/README.md) | the logo lockup and badge | see its README |

## How to reproduce

The four icons and everything in `brand/` are generated from
`../brand-source/followthrough-logo.png` by
[`../scripts/gen-brand-assets.ts`](../scripts/README.md):

```bash
npm run brand        # runs: npx vite-node scripts/gen-brand-assets.ts
```

The outputs are committed, so this only needs running when the source logo
changes. `robots.txt` is hand-written.
