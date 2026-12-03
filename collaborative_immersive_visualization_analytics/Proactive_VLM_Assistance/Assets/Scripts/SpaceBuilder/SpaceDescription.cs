using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>A field a Chart's Spec puts on one of its encoding channels, with the type the Spec gives it.</summary>
    public sealed class EncodedField
    {
        /// <summary>The channel, as the Spec names it, such as <c>x</c> or <c>color</c>.</summary>
        public string Channel { get; }

        public string Field { get; }

        /// <summary>Its type on this channel, as the Spec gives it, such as <c>quantitative</c>; null for none.</summary>
        public string Type { get; }

        internal EncodedField(string channel, string field, string type)
        {
            Channel = channel;
            Field = field;
            Type = type;
        }
    }

    /// <summary>A Chart as the agent knows it: its tag, Spec file, Mark, fields and number of Marks.</summary>
    public sealed class ChartDescription
    {
        /// <summary><c>C1</c>, <c>C2</c>, … in arc order, left to right, which Cards cite the Chart by.</summary>
        public string Tag { get; }

        /// <summary>Its Spec file, which Cards name it by in their text.</summary>
        public string Spec { get; }

        /// <summary>Its Spec's <c>mark</c>, such as <c>bar</c>; null when the Spec gives none.</summary>
        public string Mark { get; }

        /// <summary>How many Marks it draws, as the Space opened.</summary>
        public int Marks { get; }

        /// <summary>
        /// The fields on its encoding channels, in the Spec's order, Identifier Fields included: a channel set to a
        /// value rather than a field has none.
        /// </summary>
        public IReadOnlyList<EncodedField> Encoding { get; }

        internal ChartDescription(string tag, string spec, string mark, int marks, IEnumerable<EncodedField> encoding)
        {
            Tag = tag;
            Spec = spec;
            Mark = mark;
            Marks = marks;
            Encoding = encoding.ToList();
        }

        /// <summary>A Chart as the Space opened it, described from its Spec's text, or null when unknown.</summary>
        internal static ChartDescription Of(string tag, ChartOpened chart, string specText)
        {
            Json spec = null;
            if (specText != null && Json.TryParse(specText, out var parsed, out _)) spec = parsed;
            var encoding = spec?.Member("encoding");
            var fields = encoding?.Type == Json.Kind.Object
                ? encoding.Members
                    .Where(c => Text(c.Value.Member("field")) != null)
                    .Select(c => new EncodedField(c.Key, Text(c.Value.Member("field")), Text(c.Value.Member("type"))))
                : Enumerable.Empty<EncodedField>();
            return new ChartDescription(tag, chart.Spec, Text(spec?.Member("mark")), chart.Marks, fields);
        }

        internal Json ToJson() => Json.Object(
            ("tag", Json.Of(Tag)),
            ("spec", Json.Of(Spec)),
            ("mark", Json.Of(Mark)),
            ("marks", Json.Of(Marks)),
            ("encoding", Json.List(Encoding.Select(f => Json.Object(
                ("channel", Json.Of(f.Channel)),
                ("field", Json.Of(f.Field)),
                ("type", Json.Of(f.Type)))))));

        /// <summary>The text of a JSON string, or null when <paramref name="json"/> isn't one.</summary>
        private static string Text(Json json) => json?.Type == Json.Kind.String ? json.Text : null;
    }

    /// <summary>
    /// The Space as the agent is told of it at a Help-Needed Moment: everything the User could know and nothing more, built
    /// from the Specs, the Identifier Fields, the Attention History and the view, and never from the Dataset's CSV,
    /// header included (ADR 0005).
    /// </summary>
    public sealed class SpaceDescription
    {
        public string Dataset { get; }

        /// <summary>The Dataset's Identifier Fields, in the order its settings file names them.</summary>
        public IReadOnlyList<string> IdentifierFields { get; }

        /// <summary>
        /// The Dataset's Analysis Goal, the words the User was told before the Space opened (ADR 0008); null when its
        /// settings file states none.
        /// </summary>
        public string AnalysisGoal { get; }

        /// <summary>Every Chart, in arc order, left to right, tagged <c>C1</c>…<c>Cn</c>.</summary>
        public IReadOnlyList<ChartDescription> Charts { get; }

        /// <summary>The Charts in view, in arc order, by tag.</summary>
        public IReadOnlyList<string> ChartsInView { get; }

        /// <summary>The Chart faced, by tag; null for none.</summary>
        public string FacedChart { get; }

        /// <summary>
        /// The row each Chart's tooltip shows now, under a ray, in arc order, as during a pause that is a sustained
        /// hover.
        /// </summary>
        public IReadOnlyList<MarkRow> RowsUnderRay { get; }

        /// <summary>Every Dwell so far, in order.</summary>
        public IReadOnlyList<Dwell> Dwells { get; }

        /// <summary>Every Chart Visit started so far, in order, each written or still going on.</summary>
        public IReadOnlyList<ChartVisitStart> ChartVisitsStarted { get; }

        /// <summary>The Chart Visits written so far, by ID: those that have ended, with all their Dwells.</summary>
        private readonly Dictionary<string, ChartVisit> _chartVisits;

        /// <summary>The Chart Visits started but not written yet, by ID, as they stood.</summary>
        private readonly Dictionary<string, ChartVisitSoFar> _chartVisitsSoFar;

        internal SpaceDescription(string dataset, IEnumerable<string> identifierFields, string analysisGoal,
            IEnumerable<ChartDescription> charts, IEnumerable<string> chartsInView, string facedChart,
            IEnumerable<MarkRow> rowsUnderRay,
            IEnumerable<Dwell> dwells, IEnumerable<ChartVisitStart> chartVisitsStarted,
            IEnumerable<ChartVisit> chartVisits, IEnumerable<ChartVisitSoFar> chartVisitsSoFar)
        {
            Dataset = dataset;
            IdentifierFields = identifierFields.ToList();
            AnalysisGoal = analysisGoal;
            Charts = charts.ToList();
            ChartsInView = chartsInView.Select(TagOf).ToList();
            FacedChart = TagOf(facedChart);
            RowsUnderRay = rowsUnderRay.OrderBy(r => Charts.TakeWhile(c => c.Spec != r.Chart).Count()).ToList();
            Dwells = dwells.ToList();
            ChartVisitsStarted = chartVisitsStarted.ToList();
            _chartVisits = chartVisits.ToDictionary(v => v.Id);
            _chartVisitsSoFar = chartVisitsSoFar.ToDictionary(v => v.Id);
        }

        /// <summary>A Chart's tag, from its Spec file; null for null.</summary>
        public string TagOf(string spec) =>
            spec == null ? null : Charts.FirstOrDefault(c => c.Spec == spec)?.Tag ?? spec;

        /// <summary>
        /// Every field the Specs put on a channel, in the order the Charts first use them, left to right, each with
        /// the types the Specs give it, in the order first given.
        /// </summary>
        private IEnumerable<(string Field, IReadOnlyList<string> Types)> Fields() =>
            Charts.SelectMany(c => c.Encoding)
                .GroupBy(f => f.Field)
                .Select(g => (g.Key, (IReadOnlyList<string>)g.Select(f => f.Type).Where(t => t != null).Distinct()
                    .ToList()));

        internal Json ToJson() => Json.Object(
            ("dataset", Json.Of(Dataset)),
            ("fields", Json.List(Fields().Select(f => Json.Object(
                ("field", Json.Of(f.Field)),
                ("types", Json.List(f.Types.Select(Json.Of))))))),
            ("identifier_fields", Json.List(IdentifierFields.Select(Json.Of))),
            ("analysis_goal", Json.Of(AnalysisGoal)),
            ("charts", Json.List(Charts.Select(c => c.ToJson()))),
            ("view", Json.Object(
                ("charts_in_view", Json.List(ChartsInView.Select(Json.Of))),
                ("faced_chart", Json.Of(FacedChart)),
                ("rows_under_ray", Json.List(RowsUnderRay.Select(r => Json.Object(
                    ("chart", Json.Of(TagOf(r.Chart))),
                    ("row_index", Json.Of(r.RowIndex)),
                    ("row", HandJson.Of(r.Row)))))))),
            ("attention_history", Json.Object(
                ("dwells", Json.List(Dwells.Select(d => d.ToJson()))),
                ("chart_visits", Json.List(ChartVisitsStarted.Select(ChartVisitJson))))));

        /// <summary>
        /// A Chart Visit as <c>attention.jsonl</c> has it once written; until then, while it goes on or waits for a
        /// Dwell that started in it, its ID, Chart and start, a null end, and its viewpoint and skims so far.
        /// </summary>
        private Json ChartVisitJson(ChartVisitStart started)
        {
            if (_chartVisits.TryGetValue(started.Id, out var visit)) return visit.ToJson();
            _chartVisitsSoFar.TryGetValue(started.Id, out var soFar);
            return Json.Object(
                ("type", Json.Of(ChartVisit.TypeName)),
                ("id", Json.Of(started.Id)),
                ("chart", Json.Of(started.Chart)),
                ("start", Json.Of(started.Start)),
                ("end", Json.Null()),
                ("viewpoint", ChartVisit.ViewpointJson(soFar?.Viewpoint)),
                ("skims", ChartVisit.SkimsJson(soFar?.Skims ?? new Skim[0])));
        }
    }
}
