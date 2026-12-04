# components/brand

The FollowThrough logo as a component. The artwork is the raster lockup in
[`../../../public/brand/`](../../../public/brand/README.md); its path and
dimensions come from the generated `../../lib/brand-asset.ts`, and it is
re-hued to the user's accent at runtime (`../../lib/brand-tint.ts`, through
`../../hooks/use-themed-brand.ts`).

| File | What it is |
| --- | --- |
| `BrandMark.tsx` | Renders the whole lockup at a given width, reserving its box from the artwork's aspect ratio so the page does not reflow; exports `BRAND_ALT` |
| `BrandMark.ssr.test.tsx` | Renders `BrandMark` on the server (node, no `document`) and checks the first paint is the shipped file, so server and client HTML agree |

## Tests

```bash
npx vitest run src/components/brand
```

The re-hueing maths is tested separately in `../../lib/brand-tint.test.ts`.
