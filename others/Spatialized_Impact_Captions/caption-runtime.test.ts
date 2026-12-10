import assert from 'node:assert/strict';
import { test } from 'node:test';
import { captionWorldPosition, crossedCues, orderedCues, visibleCues, type SpatialCaptionCue } from './caption-timeline.ts';
import { INITIAL_TRANSPORT, interpolateOrientation, pauseStalledTransport, pauseTransport, startTransport, transportTime, type Pose } from './motion.ts';
import { samplePoses, samplePosesAtAudioTime, type Calibration, type PoseFrame } from './pose-sampling.ts';

const calibration: Calibration = { origin: [0, 0, 0], yaw: 0 };
const pose = (x: number): Pose => ({ position: [x, 1.5, 0], orientation: [0, 0, 0, 1] });
const frames: PoseFrame[] = [
  { tMs: 0, head: pose(0), leftHand: null, rightHand: pose(0), leftSource: null, rightSource: 'first' },
  { tMs: 200, head: pose(2), leftHand: pose(1), rightHand: pose(2), leftSource: 'first', rightSource: 'first' },
  { tMs: 400, head: pose(4), leftHand: pose(2), rightHand: pose(4), leftSource: 'first', rightSource: 'second' },
  { tMs: 800, head: pose(8), leftHand: pose(4), rightHand: pose(8), leftSource: 'first', rightSource: 'second' },
];
const caption: SpatialCaptionCue = { id: 'synthetic-caption', kind: 'expressive', atMs: 100, endMs: 200, anchor: 'rightHand', offset: [.25, .5, -.25] };

test('audio time drives playback and maps to an interpolated hand anchor', () => {
  const transport = startTransport(INITIAL_TRANSPORT, 1, 1000);
  const audioMs = transportTime(transport, 1.125, 1000);
  assert.equal(audioMs, 125);
  assert.deepEqual(visibleCues([caption], audioMs, ['expressive']), [caption]);
  const joints = samplePosesAtAudioTime(frames, calibration, audioMs, 25);
  assert.deepEqual(captionWorldPosition(caption, { rightHand: joints.rightHand?.position }, [0, 0, 0]), [.75, 2, .25]);
  assert.equal(pauseTransport(transport, 1.125, 1000).offsetMs, 125);
  assert.equal(pauseTransport(transport, 2, 1000).phase, 'ended');
  assert.equal(pauseStalledTransport(transport, 125, 425, 1000)?.offsetMs, 125);
});

test('cue selection preserves ties, filters captions, and uses half-open visibility', () => {
  const event = { id: 'synthetic-event', kind: 'marker', atMs: 100, endMs: 100 };
  const later = { ...caption, id: 'later', atMs: 201, endMs: 250 };
  const cues = [later, caption, event];
  assert.deepEqual(orderedCues(cues), [caption, event, later]);
  assert.deepEqual(crossedCues(cues, 99, 100, ['expressive']), [caption, event]);
  assert.deepEqual(crossedCues(cues, 99, 100, []), [event]);
  assert.deepEqual(crossedCues(cues, 100, 100, ['expressive']), []);
  assert.deepEqual(visibleCues(cues, 100, []), []);
  assert.deepEqual(visibleCues(cues, 199, ['expressive']), [caption]);
  assert.deepEqual(visibleCues(cues, 200, ['expressive']), []);
  assert.throws(() => crossedCues(cues, 100, 99, ['expressive']));
});

test('rendering suppresses missing and discontinuous hand samples', () => {
  assert.equal(samplePoses(frames, calibration, 100).leftHand, null);
  assert.equal(samplePoses(frames, calibration, 300).rightHand, null);
  assert.equal(samplePoses(frames, calibration, 600).head, null);
  assert.equal(samplePoses(frames, calibration, -1).head, null);
  assert.equal(samplePoses([], calibration, 100).head, null);
  assert.deepEqual(samplePoses(frames, calibration, 400).rightHand, pose(4));
  assert.equal(captionWorldPosition(caption, {}, [0, 0, 0]), null);
  assert.deepEqual(captionWorldPosition({ anchor: 'stage', offset: [1, 0, 1] }, {}, [2, 0, 3]), [1, 1.8, 2]);
});

test('quaternions use the short arc when signs differ', () => {
  assert.deepEqual(interpolateOrientation([0, 0, 0, 1], [0, 0, 0, -1], .5), [0, 0, 0, 1]);
});
