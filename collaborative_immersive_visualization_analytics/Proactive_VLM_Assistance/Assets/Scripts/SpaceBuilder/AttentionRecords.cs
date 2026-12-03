using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// One record of the Attention History, as one line of <c>attention.jsonl</c>: a JSON object with its
    /// <c>type</c> and its <c>id</c>, then its own fields.
    /// </summary>
    /// <remarks>To add a record type, such as the Chart Visit: subclass this and write its fields in
    /// <see cref="Fields"/>.</remarks>
    public abstract class AttentionRecord
    {
        /// <summary>Its ID, such as <c>D1</c>, which Cards cite it by.</summary>
        public string Id { get; }

        /// <summary>Its <c>type</c> in the JSON line, such as <c>dwell</c>.</summary>
        public abstract string Type { get; }

        protected AttentionRecord(string id)
        {
            Id = id;
        }

        /// <summary>Its fields after the type and ID, in the order they're written.</summary>
        internal abstract IEnumerable<(string Key, Json Value)> Fields();

        /// <summary>This record as one line of JSON, without the line break.</summary>
        public string ToJsonLine() => ToJson().Write();

        /// <summary>This record as a JSON object: its type, its ID, then its own fields.</summary>
        internal Json ToJson() =>
            Json.Object(new[] { ("type", Json.Of(Type)), ("id", Json.Of(Id)) }.Concat(Fields()).ToArray());
    }

    /// <summary>
    /// A Dwell: one continuous stretch in which a Chart's tooltip showed one row long enough to read, holding only
    /// what the User saw. A flicker away and back within the flicker gap is part of it.
    /// </summary>
    public sealed class Dwell : AttentionRecord
    {
        internal const string TypeName = "dwell";

        public override string Type => TypeName;

        /// <summary>The session time the tooltip came up on the row.</summary>
        public double Start { get; }

        /// <summary>The session time the tooltip last went away from the row.</summary>
        public double End { get; }

        /// <summary>From start to end, in seconds, to the microsecond, flickers included.</summary>
        public double Duration => Math.Round(End - Start, 6);

        /// <summary>The hand whose hover brought the tooltip up on the row at the start.</summary>
        public Hand Hand { get; }

        /// <summary>The Spec file of the Chart whose tooltip showed the row.</summary>
        public string Chart { get; }

        public int RowIndex { get; }

        /// <summary>Every field of the row and its value, as the tooltip showed them, in the tooltip's order.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> Row { get; }

        /// <summary>
        /// The ID of the Chart Visit the Dwell happened in: the one going on when it started; null when the User faced
        /// no Chart then, or faced it too briefly for a Visit.
        /// </summary>
        public string ChartVisit { get; }

        /// <summary>The Charts in view at the Dwell's end, in arc order, by Spec file.</summary>
        public IReadOnlyList<string> ChartsInView { get; }

        /// <summary>Every Chart moved by a grab before the Dwell's end, in arc order, by Spec file.</summary>
        public IReadOnlyList<string> ChartsMoved { get; }

        internal Dwell(string id, double start, double end, Hand hand, string chart, int rowIndex,
            IEnumerable<KeyValuePair<string, string>> row, string chartVisit, IEnumerable<string> chartsInView,
            IEnumerable<string> chartsMoved) : base(id)
        {
            ChartVisit = chartVisit;
            Start = start;
            End = end;
            Hand = hand;
            Chart = chart;
            RowIndex = rowIndex;
            Row = row.ToList();
            ChartsInView = chartsInView.ToList();
            ChartsMoved = chartsMoved.ToList();
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("start", Json.Of(Start));
            yield return ("end", Json.Of(End));
            yield return ("duration", Json.Of(Duration));
            yield return ("hand", HandJson.Of(Hand));
            yield return ("chart", Json.Of(Chart));
            yield return ("row_index", Json.Of(RowIndex));
            yield return ("row", HandJson.Of(Row));
            yield return ("chart_visit", Json.Of(ChartVisit));
            yield return ("charts_in_view", Json.List(ChartsInView.Select(Json.Of)));
            yield return ("charts_moved", Json.List(ChartsMoved.Select(Json.Of)));
            // Filters don't work yet (#39), so every row is shown on every Chart: no Filter is set.
            yield return ("filters", Json.Object());
        }
    }

    /// <summary>
    /// A Chart Visit: one continuous stretch in which the User faced one Chart for at least the Chart Visit
    /// threshold, with the Dwells that happened in it, where the User looked at the Chart from, and the rows they only
    /// skimmed.
    /// </summary>
    public sealed class ChartVisit : AttentionRecord
    {
        internal const string TypeName = "chart_visit";

        public override string Type => TypeName;

        /// <summary>The Spec file of the faced Chart.</summary>
        public string Chart { get; }

        /// <summary>The session time the User started facing the Chart.</summary>
        public double Start { get; }

        /// <summary>The session time the User stopped facing it.</summary>
        public double End { get; }

        /// <summary>From start to end, in seconds, to the microsecond.</summary>
        public double Duration => Math.Round(End - Start, 6);

        /// <summary>The IDs of the Dwells that happened in it, in order.</summary>
        public IReadOnlyList<string> Dwells { get; }

        /// <summary>The rows shown during it too briefly for a Dwell, in the order first shown so.</summary>
        public IReadOnlyList<Skim> Skims { get; }

        /// <summary>Where the User looked at the Chart from; null when the head wasn't sampled during it.</summary>
        public Viewpoint Viewpoint { get; }

        /// <summary>
        /// The JPEG of its latest capture of the User's view, relative to the session folder: at its longest Dwell, or
        /// at its start when no Dwell called for one.
        /// </summary>
        public string Capture { get; }

        internal ChartVisit(string id, string chart, double start, double end, IEnumerable<string> dwells,
            Viewpoint viewpoint, IEnumerable<Skim> skims, string capture) : base(id)
        {
            Capture = capture;
            Viewpoint = viewpoint;
            Chart = chart;
            Start = start;
            End = end;
            Dwells = dwells.ToList();
            Skims = skims.ToList();
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("chart", Json.Of(Chart));
            yield return ("start", Json.Of(Start));
            yield return ("end", Json.Of(End));
            yield return ("duration", Json.Of(Duration));
            yield return ("dwells", Json.List(Dwells.Select(Json.Of)));
            yield return ("capture", Json.Of(Capture));
            yield return ("viewpoint", ViewpointJson(Viewpoint));
            yield return ("skims", SkimsJson(Skims));
        }

        internal static Json ViewpointJson(Viewpoint viewpoint) => viewpoint == null ? Json.Null() : viewpoint.ToJson();

        internal static Json SkimsJson(IEnumerable<Skim> skims) => Json.List(skims.Select(s => Json.Object(
            ("chart", Json.Of(s.Chart)),
            ("row_index", Json.Of(s.RowIndex)),
            ("row", HandJson.Of(s.Row)),
            ("hovers", Json.Of(s.Hovers)),
            ("seconds", Json.Of(s.Seconds)))));
    }

    /// <summary>
    /// A row a Chart's tooltip showed during a Chart Visit, but each time too briefly for a Dwell, with the values it
    /// showed: one the User skimmed rather than read.
    /// </summary>
    public sealed class Skim
    {
        /// <summary>The Spec file of the Chart whose tooltip showed it.</summary>
        public string Chart { get; }

        public int RowIndex { get; }

        /// <summary>Every field of the row and its value, as the tooltip showed them, in the tooltip's order.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> Row { get; }

        /// <summary>How many times the tooltip showed it, a flicker back within the flicker gap counting once.</summary>
        public int Hovers { get; private set; }

        /// <summary>How long the tooltip showed it in all, in seconds, to the microsecond.</summary>
        public double Seconds { get; private set; }

        internal Skim(string chart, int rowIndex, IEnumerable<KeyValuePair<string, string>> row)
        {
            Chart = chart;
            RowIndex = rowIndex;
            Row = row.ToList();
        }

        internal void Add(double seconds)
        {
            Hovers++;
            Seconds = Math.Round(Seconds + seconds, 6);
        }

        /// <summary>The skim as it stands now, which later hovers don't change.</summary>
        internal Skim Copy() => new Skim(Chart, RowIndex, Row) { Hovers = Hovers, Seconds = Seconds };
    }

    /// <summary>
    /// A Chart Visit that has started but isn't written yet, as it stands: while it goes on, or waits for a Dwell that
    /// started in it, the rows skimmed in it and where the User looked at its Chart from, so far.
    /// </summary>
    public sealed class ChartVisitSoFar
    {
        /// <summary>The Visit's ID, such as <c>V1</c>.</summary>
        public string Id { get; }

        /// <summary>The rows shown during it so far too briefly for a Dwell, in the order first shown so.</summary>
        public IReadOnlyList<Skim> Skims { get; }

        /// <summary>Where the User has looked at the Chart from so far; null while the head hasn't been sampled.</summary>
        public Viewpoint Viewpoint { get; }

        internal ChartVisitSoFar(string id, IEnumerable<Skim> skims, Viewpoint viewpoint)
        {
            Id = id;
            Skims = skims.Select(s => s.Copy()).ToList();
            Viewpoint = viewpoint;
        }
    }

    /// <summary>
    /// The moment a Chart Visit started: when the User had faced its Chart for the Chart Visit threshold, so it
    /// became a Visit, from when they started facing it.
    /// </summary>
    public sealed class ChartVisitStart
    {
        /// <summary>The Visit's ID, such as <c>V1</c>.</summary>
        public string Id { get; }

        /// <summary>The Spec file of the faced Chart.</summary>
        public string Chart { get; }

        /// <summary>The session time the User started facing the Chart: the Visit's start.</summary>
        public double Start { get; }

        /// <summary>The session time it became a Visit: its start plus the Chart Visit threshold.</summary>
        public double At { get; }

        internal ChartVisitStart(string id, string chart, double start, double at)
        {
            Id = id;
            Chart = chart;
            Start = start;
            At = at;
        }
    }

    /// <summary>
    /// A capture of the User's view that a moment of the Attention History calls for: what the User saw as a Chart
    /// Visit started, captured then; or what they saw while a Dwell's tooltip showed its row, captured ahead
    /// (<see cref="AttentionHistory.CaptureAhead"/>) as the row reached the Dwell threshold, and saved for the Dwell
    /// once it is finished.
    /// </summary>
    public sealed class Capture
    {
        /// <summary>
        /// The JPEG to save it as, relative to the session folder, such as <c>captures/V1-start.jpg</c> or
        /// <c>captures/V1-D3.jpg</c>; <c>captures/D3.jpg</c> for a Dwell in no Chart Visit.
        /// </summary>
        public string File { get; }

        /// <summary>The ID of the Chart Visit it's for; null for a Dwell in none.</summary>
        public string ChartVisit { get; }

        /// <summary>The ID of the Dwell it's for; null for the Visit's start.</summary>
        public string Dwell { get; }

        /// <summary>
        /// The number of the capture taken ahead (<see cref="AttentionHistory.CaptureAhead"/>) to save as this one;
        /// null to capture the view now, as at a Chart Visit's start.
        /// </summary>
        public int? Ahead { get; }

        /// <summary>
        /// Whether it is now its Chart Visit's capture, the one the Visit's record names: its start's, or its longest
        /// Dwell's so far, the first of any as long.
        /// </summary>
        public bool OfChartVisit { get; }

        internal Capture(string chartVisit, string dwell, int? ahead = null, bool ofChartVisit = true)
        {
            ChartVisit = chartVisit;
            Dwell = dwell;
            Ahead = ahead;
            OfChartVisit = ofChartVisit;
            File = "captures/" + (chartVisit == null ? "" : chartVisit + "-") + (dwell ?? "start") + ".jpg";
        }
    }

    /// <summary>
    /// A Seen Row: a row the User read in a tooltip during a Dwell, on any Chart, with how much they read it.
    /// </summary>
    public sealed class SeenRow
    {
        public int RowIndex { get; }

        /// <summary>The row as its first Dwell's tooltip showed it.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> Row { get; }

        /// <summary>How many Dwells were on it, on any Chart.</summary>
        public int Dwells { get; private set; }

        /// <summary>The summed duration of those Dwells, in seconds.</summary>
        public double Seconds { get; private set; }

        /// <summary>The Charts it was read on, by Spec file, in the order of their first Dwell on it.</summary>
        public IReadOnlyList<string> Charts => _charts;

        private readonly List<string> _charts = new List<string>();

        internal SeenRow(Dwell first)
        {
            RowIndex = first.RowIndex;
            Row = first.Row;
        }

        internal void Add(Dwell dwell)
        {
            Dwells++;
            Seconds = Math.Round(Seconds + dwell.Duration, 6);
            if (!_charts.Contains(dwell.Chart)) _charts.Add(dwell.Chart);
        }
    }
}
