using System.Collections.Generic;
using System.Linq;
using ProactiveVLM.SpaceModel;
using UnityEngine;

namespace ProactiveVLM
{
    /// <summary>
    /// Carries out a step's <c>turn</c>: turns a Chart smoothly about the vertical through its middle, the shorter way
    /// round, until the side the agent named faces the User across the floor, and leaves it there until the User moves
    /// it. A Finding's annotation, parented to the Chart, turns with it. Each turn is logged as <c>chart_turned</c> once
    /// done, or once cut short: when anything else moves or turns the Chart mid-turn, as a grab does, the turn stops
    /// where it is, so the User's move always wins.
    /// </summary>
    public sealed class ChartTurns : MonoBehaviour
    {
        /// <summary>How long a turn takes, in seconds.</summary>
        public const float Seconds = 1f;

        /// <summary>A Chart, with the middle of the box around what it draws, in its own frame, measured as the Space opens.</summary>
        private sealed class Chart
        {
            public Transform Transform;
            public Vector3 Middle;
        }

        /// <summary>One turn going on.</summary>
        private sealed class Turning
        {
            public Chart Chart;
            public string Moment;
            public string Step;
            public ProjectionSide Side;
            public float Degrees;

            /// <summary>The vertical it turns about passes through here.</summary>
            public Vector3 Pivot;

            public Vector3 StartPosition;
            public Quaternion StartRotation;
            public float Elapsed;

            /// <summary>Where the turn last left the Chart, so anything else moving it shows.</summary>
            public Vector3 LastPosition;

            public Quaternion LastRotation;
        }

        private SessionLog _log;
        private Transform _head;

        /// <summary>The Space's Charts, by tag, as the agent's requests tag them: <c>C1</c>, <c>C2</c>, â€¦ in arc order.</summary>
        private Dictionary<string, Chart> _charts;

        private readonly List<Turning> _turning = new List<Turning>();

        /// <summary>Turns <paramref name="space"/>'s Charts for the agent, to face <paramref name="head"/>.</summary>
        public static ChartTurns Begin(SessionLog log, OpenedSpace space, Transform head)
        {
            var turns = new GameObject("Chart Turns").AddComponent<ChartTurns>();
            turns._log = log;
            turns._head = head;
            turns._charts = space.Charts.Select((chart, i) =>
            {
                var (min, max) = HeadTracker.Box(chart);
                return (Tag: "C" + (i + 1), Chart: new Chart { Transform = chart.transform, Middle = (min + max) / 2 });
            }).ToDictionary(c => c.Tag, c => c.Chart);
            return turns;
        }

        /// <summary>
        /// Starts turning the Chart tagged <paramref name="action"/>'s Chart to face the User with its side, for the
        /// step <paramref name="step"/> of the run on <paramref name="moment"/>'s offer. A turn of the same Chart
        /// still going stops where it is, logged as cut short.
        /// </summary>
        public void Turn(string moment, string step, StepAction action)
        {
            if (!_charts.TryGetValue(action.Chart, out var chart) || chart.Transform == null) return;
            var going = _turning.FirstOrDefault(t => t.Chart == chart);
            if (going != null) End(going, true);

            var t = chart.Transform;
            var degrees = (float)ChartTurn.Degrees(PoseOf(t), Of(chart.Middle), Of(_head.position), action.Side);
            _turning.Add(new Turning
            {
                Chart = chart, Moment = moment, Step = step, Side = action.Side, Degrees = degrees,
                // As the box is: metres along the Chart's own axes from its position.
                Pivot = t.position + t.rotation * chart.Middle, StartPosition = t.position, StartRotation = t.rotation,
                LastPosition = t.position, LastRotation = t.rotation,
            });
        }

        private void Update()
        {
            foreach (var turning in _turning.ToList())
            {
                var t = turning.Chart.Transform;
                if (t == null)
                {
                    _turning.Remove(turning);
                    continue;
                }

                if (Moved(turning))
                {
                    End(turning, true);
                    continue;
                }

                turning.Elapsed += Time.deltaTime;
                var done = Mathf.Clamp01(turning.Elapsed / Seconds);
                var yaw = Quaternion.AngleAxis(Mathf.SmoothStep(0, 1, done) * turning.Degrees, Vector3.up);
                t.SetPositionAndRotation(turning.Pivot + yaw * (turning.StartPosition - turning.Pivot),
                    yaw * turning.StartRotation);
                turning.LastPosition = t.position;
                turning.LastRotation = t.rotation;
                if (done >= 1) End(turning, false);
            }
        }

        /// <summary>Whether anything but the turn moved or turned the Chart since the turn last did.</summary>
        private static bool Moved(Turning turning)
        {
            var t = turning.Chart.Transform;
            return (t.position - turning.LastPosition).sqrMagnitude > 1e-10f ||
                   Mathf.Abs(Quaternion.Dot(t.rotation, turning.LastRotation)) < 0.9999999f;
        }

        private void End(Turning turning, bool cutShort)
        {
            _turning.Remove(turning);
            var (time, utc) = _log.Now();
            _log.Write(new ChartTurned(time, utc, turning.Moment, turning.Step, turning.Chart.Transform.name,
                turning.Side, System.Math.Round(turning.Degrees, 3), cutShort,
                SessionLog.PoseOf(turning.Chart.Transform)));
        }

        private static SpacePose PoseOf(Transform t)
        {
            var p = t.position;
            var q = t.rotation;
            return new SpacePose(p.x, p.y, p.z, q.x, q.y, q.z, q.w);
        }

        private static SpaceVector Of(Vector3 v) => new SpaceVector(v.x, v.y, v.z);
    }
}
