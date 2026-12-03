using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using ProactiveVLM.SpaceModel;
using UnityEngine;

namespace ProactiveVLM
{
    /// <summary>
    /// Follows the User's head for the session: each frame, works out the Charts in view and the faced Chart from the
    /// head's pose against each Chart's bounds (<see cref="HeadView"/>) and logs any change to <c>events.jsonl</c>;
    /// about ten times a second, adds the head's pose to <c>head.csv</c>, on the same session clock, and logs it to
    /// <c>events.jsonl</c> too, so each Chart Visit's viewpoint can be rebuilt from that log alone.
    /// </summary>
    public sealed class HeadTracker : MonoBehaviour
    {
        /// <summary>One Chart: its object, and the box around what it draws in its own frame, which moves with it.</summary>
        private sealed class Chart
        {
            public Transform Transform;
            public SpaceVector Min;
            public SpaceVector Max;
            public Vector3 Position;
            public Quaternion Rotation;
            public ChartBounds Bounds;
        }

        private readonly HeadViewChanges _changes = new HeadViewChanges();
        private readonly HeadSamples _samples = new HeadSamples();
        private SessionLog _log;
        private Transform _head;
        private List<Chart> _charts;
        private ChartBounds[] _bounds;
        private StreamWriter _csv;

        /// <summary>
        /// Starts following <paramref name="head"/> in a session that just began: opens <c>head.csv</c> in its folder
        /// and measures each Chart of the Space. The first frame logs the Charts in view and the faced Chart.
        /// </summary>
        public static HeadTracker Begin(SessionLog log, OpenedSpace space, Transform head)
        {
            var tracker = log.gameObject.AddComponent<HeadTracker>();
            tracker._log = log;
            tracker._head = head;
            tracker._charts = space.Charts.Select(Measure).ToList();
            tracker._bounds = new ChartBounds[tracker._charts.Count];

            // Others may read it while the session runs, but none may write it.
            var stream = new FileStream(Path.Combine(log.Folder, "head.csv"), FileMode.CreateNew, FileAccess.Write,
                FileShare.Read);
            tracker._csv = new StreamWriter(stream, new UTF8Encoding(false)) { AutoFlush = true, NewLine = "\n" };
            tracker._csv.WriteLine(HeadSamples.Header);
            return tracker;
        }

        /// <summary>Measures a Chart once; a Chart's drawing doesn't change as it moves.</summary>
        private static Chart Measure(GameObject chart)
        {
            var (min, max) = Box(chart);
            return new Chart
            {
                Transform = chart.transform,
                Min = new SpaceVector(min.x, min.y, min.z),
                Max = new SpaceVector(max.x, max.y, max.z),
            };
        }

        /// <summary>
        /// The box around everything a Chart draws, in its own frame: metres along its own axes from its position,
        /// unscaled.
        /// </summary>
        public static (Vector3 Min, Vector3 Max) Box(GameObject chart)
        {
            var t = chart.transform;
            var toLocal = Quaternion.Inverse(t.rotation);
            var corners = chart.GetComponentsInChildren<Renderer>().SelectMany(r =>
            {
                var b = r.localBounds;
                return new[] { -1, 1 }.SelectMany(x => new[] { -1, 1 }.SelectMany(y => new[] { -1, 1 }.Select(z =>
                    toLocal * (r.transform.TransformPoint(b.center + Vector3.Scale(b.extents, new Vector3(x, y, z)))
                               - t.position))));
            }).DefaultIfEmpty(Vector3.zero).ToList();
            return (new Vector3(corners.Min(c => c.x), corners.Min(c => c.y), corners.Min(c => c.z)),
                new Vector3(corners.Max(c => c.x), corners.Max(c => c.y), corners.Max(c => c.z)));
        }

        // After Update, where the tracked pose driver moves the head and a grabbed Chart follows its controller.
        private void LateUpdate()
        {
            var (time, utc) = _log.Now();
            if (_samples.IsDue(time))
            {
                var pose = SessionLog.PoseOf(_head);
                _csv.WriteLine(HeadSamples.Row(time, pose));
                _log.Write(new HeadSampled(time, utc, pose));
            }

            for (var i = 0; i < _charts.Count; i++) _bounds[i] = BoundsNow(_charts[i]);
            foreach (var change in _changes.Look(time, utc, HeadView.Of(Pose(_head), _bounds))) _log.Write(change);
        }

        /// <summary>A Chart's bounds where it stands now, made again only when it has moved or turned.</summary>
        private static ChartBounds BoundsNow(Chart chart)
        {
            var t = chart.Transform;
            if (chart.Bounds != null && t.position == chart.Position && t.rotation == chart.Rotation)
                return chart.Bounds;
            chart.Position = t.position;
            chart.Rotation = t.rotation;
            chart.Bounds = new ChartBounds(t.name, Pose(t), chart.Min, chart.Max);
            return chart.Bounds;
        }

        /// <summary>A transform's pose, widened to doubles as they are, for working out the view each frame.</summary>
        private static SpacePose Pose(Transform t)
        {
            var p = t.position;
            var q = t.rotation;
            return new SpacePose(p.x, p.y, p.z, q.x, q.y, q.z, q.w);
        }

        private void OnDestroy() => _csv?.Dispose();
    }
}
