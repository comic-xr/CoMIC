using System.Collections;
using System.Collections.Generic;
using System.Linq;
using ProactiveVLM.SpaceModel;
using UnityEngine;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The demo's User moving as a person does, on the real clock, through the simulated rig's own calls
    /// (<see cref="SimulatedRig.LookAt"/>, <see cref="SimulatedRig.AimRay"/>, <see cref="SimulatedRig.WalkTo"/>,
    /// <see cref="SimulatedRig.Press"/>, <see cref="SimulatedRig.Release"/>): head turns, ray sweeps, a step and a
    /// grab eased over frames, so a video of the User's view shows no jump cuts, and a head that sways slightly while
    /// they hold still, so the view never freezes.
    /// The rig itself doesn't change: each frame of a move sends the rig's poses once, and the move ends with a whole
    /// rig move, which waits for the Space to follow and for a physics step.
    /// </summary>
    /// <remarks>
    /// Each wait is in real time, as the session's clock is, not game time, which Unity Recorder sets to move on a
    /// thirtieth of a second a frame however long the frame took. A ray not on a Mark rests pointing at the floor just
    /// ahead of its hand, below the User's view, rather than straight up through it, as
    /// <see cref="SimulatedRig.AimAtNothing"/> aims it.
    /// </remarks>
    public sealed class SmoothMotion
    {
        /// <summary>How long a head turn takes, from one point to the next.</summary>
        private const float HeadTurnSeconds = 0.8f;

        /// <summary>How long a ray takes to sweep down to rest, or up from rest onto a Chart's anchor to grab it.</summary>
        private const float ReachSeconds = 0.4f;

        /// <summary>
        /// Where each resting ray points from the User's feet, as they face: the floor half a metre ahead, on its hand's
        /// side, below their view.
        /// </summary>
        private static readonly Dictionary<Hand, Vector3> RestingFromFeet = new Dictionary<Hand, Vector3>
        {
            [Hand.Left] = new Vector3(-0.2f, 0, 0.5f),
            [Hand.Right] = new Vector3(0.2f, 0, 0.5f),
        };

        /// <summary>How long the User holds the grip down, or lets it go, between grabs of a Chart's anchor.</summary>
        private const float GripSeconds = 0.3f;

        private readonly SimulatedRig _rig;

        /// <summary>Where the User stands on the floor: where the rig starts them, until they step.</summary>
        private Vector3 _feet = SimulatedRig.StartingPlace;

        /// <summary>Where the User's eyes are, above where they stand.</summary>
        private Vector3 Head => _feet + Vector3.up * SimulatedRig.EyeHeight;

        /// <summary>The point the head looks at; ahead, as the rig starts.</summary>
        private Vector3 _lookingAt;

        /// <summary>For each hand, the point its ray is on; none while it rests.</summary>
        private readonly Dictionary<Hand, Vector3?> _aimedAt = new Dictionary<Hand, Vector3?>
        {
            [Hand.Left] = null,
            [Hand.Right] = null,
        };

        /// <summary>How far the head sways each way while holding still, in degrees, and how long one sway takes.</summary>
        private readonly float _swayDegrees, _swaySeconds;

        /// <summary>The point the head last turned to, which it sways about while holding still.</summary>
        private Vector3 _holdingAt;

        /// <summary>
        /// How long, in real time, the head has swayed since it last turned, so each hold's sway starts from where it
        /// looks; it runs only in frames the head sways in, so a sway resumes where it left off after a move that holds
        /// the head, such as a button press, rather than jumping.
        /// </summary>
        private float _swayedFor;

        /// <summary>The frame, and the real time, the head last swayed in.</summary>
        private int _swayedInFrame = -1;
        private float _swayedAt;

        /// <param name="rig">The rig moved.</param>
        /// <param name="swayDegrees">
        /// How far the head sways each way while holding still: well under the 10 degrees it may miss a Chart by and
        /// still face it, so a sway never changes the Chart faced.
        /// </param>
        /// <param name="swaySeconds">How long one sway side to side takes.</param>
        public SmoothMotion(SimulatedRig rig, float swayDegrees, float swaySeconds)
        {
            _rig = rig;
            _lookingAt = _holdingAt = Head + Vector3.forward;
            _swayDegrees = swayDegrees;
            _swaySeconds = swaySeconds;
        }

        /// <summary>Rests both rays at once, as the User lowers their hands, before the take starts.</summary>
        public IEnumerator RestBothRays()
        {
            _aimedAt[Hand.Left] = null;
            _aimedAt[Hand.Right] = null;
            AimRestingRays();
            yield return _rig.LookAt(_lookingAt);
        }

        /// <summary>Turns the head, eased, to look at <paramref name="point"/>, resting rays turning with it.</summary>
        public IEnumerator TurnHeadTo(Vector3 point)
        {
            var from = (_lookingAt - Head).normalized;
            var to = (point - Head).normalized;
            yield return Eased(HeadTurnSeconds, t =>
            {
                _lookingAt = Head + Vector3.Slerp(from, to, t);
                AimRestingRays();
                Send(_rig.LookAt(_lookingAt));
            });
            HoldAt(point);
            AimRestingRays();
            yield return _rig.LookAt(_lookingAt);
        }

        /// <summary>
        /// Holds still for <paramref name="seconds"/> of real time but for the head, which sways slightly and slowly
        /// about the point it last turned to, resting rays swaying with it and rays on a Mark staying there.
        /// </summary>
        public IEnumerator Sway(float seconds)
        {
            var end = Time.realtimeSinceStartup + seconds;
            while (Time.realtimeSinceStartup < end)
            {
                _lookingAt = Swayed();
                AimRestingRays();
                Send(_rig.LookAt(_lookingAt));
                yield return null;
            }
        }

        /// <summary>
        /// Sweeps <paramref name="hand"/>'s ray, eased, along a path through each of <paramref name="points"/> in turn,
        /// at an even pace along it, over <paramref name="seconds"/> of real time, and leaves it on the last. Given
        /// <paramref name="headTo"/>, the head turns to look at it over the same time; otherwise it sways as it holds.
        /// </summary>
        public IEnumerator SweepRayAlong(Hand hand, float seconds, Vector3[] points, Vector3? headTo = null)
        {
            var path = new[] { _aimedAt[hand] ?? RestingPoint(hand) }.Concat(points).ToArray();
            var from = (_lookingAt - Head).normalized;
            yield return Eased(seconds, t =>
            {
                _lookingAt = headTo == null ? Swayed() : Head + Vector3.Slerp(from, (headTo.Value - Head).normalized, t);
                AimRestingRays();
                // The rig takes the aim as it's called, and the head's poses sent next carry it.
                _rig.AimRay(hand, Along(path, t));
                Send(_rig.LookAt(_lookingAt));
            });
            _aimedAt[hand] = path[path.Length - 1];
            _rig.AimRay(hand, path[path.Length - 1]);
            if (headTo != null) HoldAt(headTo.Value);
            AimRestingRays();
            yield return _rig.LookAt(_lookingAt);
        }

        /// <summary>
        /// Takes one eased step of <paramref name="metres"/> along the floor toward <paramref name="point"/>, over
        /// <paramref name="seconds"/> of real time, the head still looking where it held and swaying, resting rays
        /// following, and rays on a point staying on it.
        /// </summary>
        public IEnumerator StepToward(Vector3 point, float metres, float seconds)
        {
            var from = _feet;
            var to = _feet + Vector3.ProjectOnPlane(point - Head, Vector3.up).normalized * metres;
            yield return Eased(seconds, t =>
            {
                _feet = Vector3.Lerp(from, to, t);
                // The rig takes the place as it's called, and the head's poses sent next carry it.
                _rig.WalkTo(_feet);
                _lookingAt = Swayed();
                AimRestingRays();
                Send(_rig.LookAt(_lookingAt));
            });
            _feet = to;
            _rig.WalkTo(_feet);
            AimRestingRays();
            yield return _rig.LookAt(_lookingAt);
        }

        /// <summary>
        /// Grabs a Chart by its anchor, at <paramref name="anchor"/>, with <paramref name="hand"/>'s ray and grip, and
        /// turns it <paramref name="degrees"/> about the vertical (positive to the right) over
        /// <paramref name="seconds"/> of real time, eased, the head turning half as far after it, then lets go, the ray
        /// left where the anchor went. DXR ignores the first grab after the Space opens, so the User grabs, lets go and
        /// grabs again, as the Attention History hand checks do.
        /// </summary>
        public IEnumerator GrabAndTurn(Hand hand, Vector3 anchor, float degrees, float seconds)
        {
            yield return SweepRayAlong(hand, ReachSeconds, new[] { anchor });
            yield return _rig.Press(hand, TouchButton.Grip);
            yield return Sway(GripSeconds);
            yield return _rig.Release(hand, TouchButton.Grip);
            yield return Sway(GripSeconds);
            yield return _rig.Press(hand, TouchButton.Grip);
            // The Chart follows the ray's turn and carries its anchor to where the ray points.
            Vector3 Turned(Vector3 point, float by) => Head + Quaternion.AngleAxis(by, Vector3.up) * (point - Head);
            var from = (_lookingAt - Head).normalized;
            var heldAt = Turned(_holdingAt, degrees / 2);
            yield return Eased(seconds, t =>
            {
                _lookingAt = Head + Vector3.Slerp(from, (heldAt - Head).normalized, t);
                AimRestingRays();
                _rig.AimRay(hand, Turned(anchor, degrees * t));
                Send(_rig.LookAt(_lookingAt));
            });
            _aimedAt[hand] = Turned(anchor, degrees);
            _rig.AimRay(hand, _aimedAt[hand].Value);
            HoldAt(heldAt);
            AimRestingRays();
            yield return _rig.LookAt(_lookingAt);
            yield return _rig.Release(hand, TouchButton.Grip);
        }

        /// <summary>Looks at <paramref name="point"/>, the head holding there and swaying about it from now.</summary>
        private void HoldAt(Vector3 point)
        {
            _lookingAt = _holdingAt = point;
            _swayedFor = 0;
            _swayedInFrame = -1;
        }

        /// <summary>
        /// Where the swaying head looks now: side to side about <see cref="_holdingAt"/>, and up and down half as far
        /// at another pace, so the sway doesn't repeat as a loop, starting from it as the head last turned. Called once
        /// a frame while the head sways.
        /// </summary>
        private Vector3 Swayed()
        {
            var now = Time.realtimeSinceStartup;
            if (_swayedInFrame == Time.frameCount - 1) _swayedFor += now - _swayedAt;
            _swayedInFrame = Time.frameCount;
            _swayedAt = now;
            var ahead = _holdingAt - Head;
            var phase = 2 * Mathf.PI * _swayedFor / _swaySeconds;
            var turn = Quaternion.AngleAxis(_swayDegrees * Mathf.Sin(phase), Vector3.up) *
                       Quaternion.AngleAxis(_swayDegrees / 2 * Mathf.Sin(phase * 0.6f),
                           Vector3.Cross(Vector3.up, ahead).normalized);
            return Head + turn * ahead;
        }

        /// <summary>The point <paramref name="t"/> of the way along <paramref name="path"/>, by its length.</summary>
        private static Vector3 Along(Vector3[] path, float t)
        {
            var left = t * Enumerable.Range(1, path.Length - 1).Sum(i => Vector3.Distance(path[i - 1], path[i]));
            for (var i = 1; i < path.Length; i++)
            {
                var length = Vector3.Distance(path[i - 1], path[i]);
                if (left <= length && length > 0) return Vector3.Lerp(path[i - 1], path[i], left / length);
                left -= length;
            }

            return path[path.Length - 1];
        }

        /// <summary>
        /// Sweeps <paramref name="hand"/>'s ray, eased, back to rest, the head swaying as it holds; nothing when it
        /// rests already.
        /// </summary>
        public IEnumerator RestRay(Hand hand)
        {
            if (_aimedAt[hand] == null) yield break;
            var from = _aimedAt[hand].Value;
            _aimedAt[hand] = null;
            yield return Eased(ReachSeconds, t =>
            {
                _lookingAt = Swayed();
                AimRestingRays();
                // Aimed after the resting rays, so this aim, the one the rig takes, is the sweep's.
                _rig.AimRay(hand, Vector3.Lerp(from, RestingPoint(hand), t));
                Send(_rig.LookAt(_lookingAt));
            });
            AimRestingRays();
            yield return _rig.LookAt(_lookingAt);
        }

        /// <summary>
        /// Calls <paramref name="step"/> once a frame with how far along the move is, eased in and out, from just
        /// past 0 to just short of 1, over <paramref name="seconds"/> of real time.
        /// </summary>
        private static IEnumerator Eased(float seconds, System.Action<float> step)
        {
            var start = Time.realtimeSinceStartup;
            for (var elapsed = 0f; elapsed < seconds; elapsed = Time.realtimeSinceStartup - start)
            {
                step(Mathf.SmoothStep(0, 1, elapsed / seconds));
                yield return null;
            }
        }

        /// <summary>
        /// Sends the rig's poses now, without waiting for the Space to follow: the first step of a rig move sends them,
        /// and the rest, which waits, is left undone, as the next frame sends new ones.
        /// </summary>
        private static void Send(IEnumerator move) => move.MoveNext();

        /// <summary>Aims each resting ray at its resting point, for the way the User faces now.</summary>
        /// <remarks>
        /// The rig takes the aim as <see cref="SimulatedRig.AimRay"/> is called; the move it returns is left undone,
        /// as the next poses sent carry the aim.
        /// </remarks>
        private void AimRestingRays()
        {
            foreach (var hand in new[] { Hand.Left, Hand.Right })
                if (_aimedAt[hand] == null)
                    _rig.AimRay(hand, RestingPoint(hand));
        }

        /// <summary>The floor a little ahead of <paramref name="hand"/>, for the way the User faces now.</summary>
        private Vector3 RestingPoint(Hand hand)
        {
            var ahead = Vector3.ProjectOnPlane(_lookingAt - Head, Vector3.up);
            var body = ahead.sqrMagnitude < 1e-6f ? Quaternion.identity : Quaternion.LookRotation(ahead);
            return _feet + body * RestingFromFeet[hand];
        }
    }
}
