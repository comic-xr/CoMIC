# public/brand

The FollowThrough logo, as shipped. Both files are derived from the
supplied original in [`../../brand-source/`](../../brand-source/README.md)
by [`../../scripts/gen-brand-assets.ts`](../../scripts/README.md), which
keys the black ground out to transparency and brings the artwork's accent
to the app's accent token values.

| File | Size | What it is | Where it is used |
| --- | --- | --- | --- |
| `followthrough-lockup.png` | 850x495, RGBA | the whole logo lockup (badge, wordmark, tagline), trimmed to ink | `src/components/brand/BrandMark.tsx` through `src/lib/brand-asset.ts` (`BRAND_LOCKUP`, which records its path and dimensions); re-hued at runtime to the user's accent by `src/lib/brand-tint.ts` |
| `followthrough-badge.png` | 512x512, RGBA | the badge alone (ball, trail, focus brackets), padded into a square | generated alongside the lockup; not referenced by the app code at present |

## How to reproduce

From `follow-through-pro-19/`:

```bash
npm run brand        # runs: npx vite-node scripts/gen-brand-assets.ts
```

The script also rewrites `src/lib/brand-asset.ts` with the lockup's new
dimensions, and the favicons in [`../`](../README.md). Do not edit these
files by hand; replace the source logo and re-run the script.
