// Adapted from PunchCap study/core/timeline.ts, study/core/theatre.ts, and
// study/xr/theatre.ts at 0d548522f3e78b1da1bd418e897d74624a4a5475.
import type { Joint, Vec3 } from './motion.ts';

export type CaptionKind = 'expressive' | 'distancing';
export type TimelineCue = {
  id: string;
  kind: string;
  atMs: number;
  endMs: number;
};
export type SpatialCaptionCue = TimelineCue & {
  kind: CaptionKind;
  anchor: Joint | 'stage';
  offset: Vec3;
};

function isCaption(kind: string): kind is CaptionKind {
  return kind === 'expressive' || kind === 'distancing';
}

export function orderedCues<T extends TimelineCue>(cues: readonly T[]): T[] {
  return cues.map((cue, index) => ({ cue, index }))
    .sort((a, b) => a.cue.atMs - b.cue.atMs || a.index - b.index)
    .map(item => item.cue);
}

/** Return onsets in (previousMs, nowMs], preserving input order for ties. */
export function crossedCues<T extends TimelineCue>(
  cues: readonly T[],
  previousMs: number,
  nowMs: number,
  enabled: readonly CaptionKind[],
): T[] {
  if (!Number.isFinite(previousMs) || !Number.isFinite(nowMs) || previousMs < -1 || nowMs < previousMs) {
    throw new Error('Cue time must advance. Reset the previous time when seeking.');
  }
  return orderedCues(cues).filter(cue => cue.atMs > previousMs && cue.atMs <= nowMs
    && (!isCaption(cue.kind) || enabled.includes(cue.kind)));
}

/** Captions are visible over [atMs, endMs). Use the playback clock for nowMs. */
export function visibleCues<T extends TimelineCue>(
  cues: readonly T[],
  nowMs: number,
  enabled: readonly CaptionKind[],
): T[] {
  return orderedCues(cues).filter(cue => cue.atMs <= nowMs && nowMs < cue.endMs
    && isCaption(cue.kind) && enabled.includes(cue.kind));
}

/** Joint points are already in world coordinates. A missing joint hides its caption. */
export function captionWorldPosition(
  cue: Pick<SpatialCaptionCue, 'anchor' | 'offset'>,
  jointPoints: Readonly<Partial<Record<Joint, Vec3 | null>>>,
  actorOrigin: Vec3,
): Vec3 | null {
  const [x, y, z] = cue.offset;
  const point = cue.anchor === 'stage' ? actorOrigin : jointPoints[cue.anchor];
  if (!point) return null;
  const stageHeight = cue.anchor === 'stage' ? 1.8 : 0;
  return [point[0] - x, point[1] + stageHeight + y, point[2] - z];
}
