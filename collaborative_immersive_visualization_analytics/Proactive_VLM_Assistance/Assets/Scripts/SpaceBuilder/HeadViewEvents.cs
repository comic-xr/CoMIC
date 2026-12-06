using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// The Charts in view changed: every Chart now in view, in arc order, left to right, by Spec file; none when the
    /// User looks away from them all. See <see cref="HeadView"/> for what in view means.
    /// </summary>
    public sealed class ChartsInView : SessionEvent
    {
        internal const string TypeName = "charts_in_view";

        public IReadOnlyList<string> Charts { get; }

        public override string Type => TypeName;

        public ChartsInView(double sessionTime, DateTime utc, IEnumerable<string> charts) : base(sessionTime, utc)
        {
            Charts = charts.ToList();
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("charts", Json.List(Charts.Select(Json.Of)));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json)
        {
            var charts = EventJson.List(json, "charts");
            if (charts.Any(c => c.Type != Json.Kind.String))
                throw new FormatException("\"charts\" must be a list of strings.");
            return new ChartsInView(sessionTime, utc, charts.Select(c => c.Text));
        }
    }

    /// <summary>
    /// The faced Chart changed: the Chart now faced, by Spec file, or null when the User faces none. See
    /// <see cref="HeadView"/> for what faced means.
    /// </summary>
    public sealed class ChartFaced : SessionEvent
    {
        internal const string TypeName = "chart_faced";

        /// <summary>The faced Chart's Spec file, or null for none.</summary>
        public string Chart { get; }

        public override string Type => TypeName;

        public ChartFaced(double sessionTime, DateTime utc, string chart) : base(sessionTime, utc)
        {
            Chart = chart;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("chart", Json.Of(Chart));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json)
        {
            var chart = json.Member("chart");
            if (chart?.Type != Json.Kind.String && chart?.Type != Json.Kind.Null)
                throw new FormatException("\"chart\" must be a string or null.");
            return new ChartFaced(sessionTime, utc, chart.Type == Json.Kind.String ? chart.Text : null);
        }
    }

    /// <summary>
    /// The head's pose, sampled: the same samples as <c>head.csv</c>, about ten a second, logged too so each Chart
    /// Visit's viewpoint can be rebuilt from <c>events.jsonl</c> alone.
    /// </summary>
    public sealed class HeadSampled : SessionEvent
    {
        internal const string TypeName = "head_sampled";

        /// <summary>The head's pose in the Space.</summary>
        public SpacePose Pose { get; }

        public override string Type => TypeName;

        public HeadSampled(double sessionTime, DateTime utc, SpacePose pose) : base(sessionTime, utc)
        {
            Pose = pose;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields() => Pose.Fields();

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new HeadSampled(sessionTime, utc, SpacePose.Read(json));
    }
}
