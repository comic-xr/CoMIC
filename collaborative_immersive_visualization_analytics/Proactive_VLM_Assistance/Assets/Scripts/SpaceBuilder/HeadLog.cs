using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// Turns the head's view, frame by frame, into the events that say when it changed: the Charts in view, then the
    /// faced Chart, each logged only when it differs from the last frame's. The first frame logs both, so the log
    /// always says where the User started.
    /// </summary>
    public sealed class HeadViewChanges
    {
        private HeadView _last;

        /// <returns>The events this frame's view logs, in order; none when nothing changed.</returns>
        public IReadOnlyList<SessionEvent> Look(double sessionTime, DateTime utc, HeadView view)
        {
            var events = new List<SessionEvent>();
            if (_last == null || !_last.ChartsInView.SequenceEqual(view.ChartsInView))
                events.Add(new ChartsInView(sessionTime, utc, view.ChartsInView));
            if (_last == null || _last.FacedChart != view.FacedChart)
                events.Add(new ChartFaced(sessionTime, utc, view.FacedChart));
            _last = view;
            return events;
        }
    }

    /// <summary>
    /// The head's pose about ten times a second, for <c>head.csv</c>: one row per sample, on the session clock of
    /// <c>events.jsonl</c>. A frame is sampled when it is the first at or after the next tenth of a second, so samples
    /// keep to the tenths however long frames take, and a frame after a long stall is sampled once, not once per
    /// tenth it missed.
    /// </summary>
    public sealed class HeadSamples
    {
        /// <summary>Samples a second, at most.</summary>
        public const int PerSecond = 10;

        /// <summary>The first line of <c>head.csv</c>: the session time, the position, then the rotation.</summary>
        public const string Header = "session_time,x,y,z,qx,qy,qz,qw";

        /// <summary>The next tenth of a second due, counted from the session's start.</summary>
        private double _next;

        /// <summary>Whether the frame at <paramref name="sessionTime"/> is sampled; if it is, the next one is due a tenth later.</summary>
        public bool IsDue(double sessionTime)
        {
            // A time read as a tenth's ticks times 1e-7, as Unity's TimeSpan.TotalSeconds reads them, can fall a
            // rounding error short of the tenth; 1e-9 of a tenth is far less than a tick.
            var tenths = sessionTime * PerSecond + 1e-9;
            if (tenths < _next) return false;
            _next = Math.Floor(tenths) + 1;
            return true;
        }

        /// <summary>One row of <c>head.csv</c>, without the line break, written the same in every culture.</summary>
        public static string Row(double sessionTime, SpacePose head) =>
            string.Join(",", new[] { sessionTime, head.X, head.Y, head.Z, head.Qx, head.Qy, head.Qz, head.Qw }
                .Select(n => n.ToString("R", CultureInfo.InvariantCulture)));
    }
}
