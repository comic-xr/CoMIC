// Adapted from PunchCap study/core/recording.ts and study/core/sync.ts
// at 0d548522f3e78b1da1bd418e897d74624a4a5475.
import { interpolateOrientation, type Joint, type Pose, type Quat, type Vec3 } from './motion.ts';

// An engineering interruption guard for the replay renderer.
const MAX_FRAME_GAP_MS = 250;

export type PoseFrame = {
  tMs: number;
  head: Pose | null;
  leftHand: Pose | null;
  rightHand: Pose | null;
  leftSource: string | null;
  rightSource: string | null;
};

export type Calibration = { origin: Vec3; yaw: number };

export function calibratedPose(pose: Pose, calibration: Calibration): Pose {
  const dx = pose.position[0] - calibration.origin[0];
  const dz = pose.position[2] - calibration.origin[2];
  const cosine = Math.cos(calibration.yaw);
  const sine = Math.sin(calibration.yaw);
  const [x, y, z, w] = pose.orientation;
  const a = Math.sin(-calibration.yaw / 2);
  const b = Math.cos(-calibration.yaw / 2);
  const orientation: Quat = [b * x + a * z, b * y + a * w, b * z - a * x, b * w - a * y];
  return {
    position: [cosine * dx - sine * dz, pose.position[1], sine * dx + cosine * dz],
    orientation,
  };
}

/** Pass validated frames in strictly increasing timestamp order. */
export function samplePoses(
  frames: readonly PoseFrame[],
  calibration: Calibration,
  timeMs: number,
): Record<Joint, Pose | null> {
  if (!Number.isFinite(timeMs)) throw new Error('Invalid playback time.');
  if (frames.length === 0 || timeMs < frames[0].tMs || timeMs > frames[frames.length - 1].tMs) {
    return { head: null, leftHand: null, rightHand: null };
  }

  let lo = 0;
  let hi = frames.length - 1;
  while (lo + 1 < hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (frames[mid].tMs <= timeMs) lo = mid;
    else hi = mid;
  }
  const a = frames[lo];
  const b = frames[hi];

  function sample(joint: Joint): Pose | null {
    const start = a[joint];
    const end = b[joint];
    if (timeMs === a.tMs) return start ? calibratedPose(start, calibration) : null;
    if (timeMs === b.tMs) return end ? calibratedPose(end, calibration) : null;
    if (!start || !end || b.tMs - a.tMs > MAX_FRAME_GAP_MS) return null;
    if (joint !== 'head') {
      const source = joint === 'leftHand' ? 'leftSource' : 'rightSource';
      if (a[source] !== b[source]) return null;
    }

    const ratio = (timeMs - a.tMs) / (b.tMs - a.tMs);
    const from = start.position;
    const to = end.position;
    return calibratedPose({
      position: [
        from[0] + (to[0] - from[0]) * ratio,
        from[1] + (to[1] - from[1]) * ratio,
        from[2] + (to[2] - from[2]) * ratio,
      ],
      orientation: interpolateOrientation(start.orientation, end.orientation, ratio),
    }, calibration);
  }

  return { head: sample('head'), leftHand: sample('leftHand'), rightHand: sample('rightHand') };
}

/** A positive motion offset delays the motion event on the audio timeline. */
export function samplePosesAtAudioTime(
  frames: readonly PoseFrame[],
  calibration: Calibration,
  audioMs: number,
  offsetMs: number,
): Record<Joint, Pose | null> {
  return samplePoses(frames, calibration, audioMs - offsetMs);
}
