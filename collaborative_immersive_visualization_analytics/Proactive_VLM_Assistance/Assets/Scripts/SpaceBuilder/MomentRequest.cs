using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// What the agent receives at a Help-Needed Moment under <c>proactive</c>, as one JSON object of a fixed form: the
    /// moment, the Space description with the Analysis Goal and the latest of the Attention History, the totals of the
    /// whole history, the Cards already shown, the capture of the User's view and the faced Chart's Chart Projections.
    /// It's built from the Specs, the history and the view, never from the Dataset's CSV (ADR 0005). Golden examples of
    /// the form are in <c>tests/contract/moments/</c>.
    /// </summary>
    /// <remarks>
    /// Records copied from the logs, the Dwells and Chart Visits, keep the form <c>attention.jsonl</c> gives them,
    /// naming Charts by Spec file. Everything else names Charts by tag.
    /// </remarks>
    public sealed class MomentRequest
    {
        /// <summary>The most Dwells a request holds, the latest, so a long session's prompt stays within budget.</summary>
        public const int MaxDwells = 20;

        /// <summary>The most Chart Visits a request holds, the latest started.</summary>
        public const int MaxChartVisits = 10;

        /// <summary>The most Cards already shown a request holds, the latest.</summary>
        public const int MaxPreviousCards = 10;

        public HelpNeededMoment Moment { get; }

        public SpaceDescription Space { get; }

        /// <summary>
        /// The capture of the User's view at the moment, relative to the session folder, which the runtime takes and
        /// fills in; null until then.
        /// </summary>
        public string ViewCapture { get; set; }

        /// <summary>
        /// The Chart Projections shown with the moment, the faced Chart's front and side, which the runtime renders and
        /// fills in; none until then.
        /// </summary>
        public IReadOnlyList<ChartProjection> Projections { get; set; } = new ChartProjection[0];

        private readonly IReadOnlyList<Dwell> _allDwells;
        private readonly IReadOnlyList<ChartVisitStart> _allVisits;
        private readonly IReadOnlyList<CardShown> _previousCards;

        internal MomentRequest(HelpNeededMoment moment, SpaceDescription space, IEnumerable<Dwell> allDwells,
            IEnumerable<ChartVisitStart> allVisits, IEnumerable<CardShown> previousCards)
        {
            Moment = moment;
            Space = space;
            _allDwells = allDwells.ToList();
            _allVisits = allVisits.ToList();
            _previousCards = Latest(previousCards.ToList(), MaxPreviousCards);
        }

        /// <summary>The last <paramref name="most"/> of <paramref name="items"/>, in order.</summary>
        internal static IReadOnlyList<T> Latest<T>(IReadOnlyList<T> items, int most) =>
            items.Skip(Math.Max(0, items.Count - most)).ToList();

        /// <summary>This request as JSON: on one line, as posted to the sidecar, or indented, as in golden files.</summary>
        public string ToJson(bool indented = false) => ToJsonValue().Write(indented);

        /// <summary>This request as a JSON value, as a step of the agent's carries it.</summary>
        internal Json ToJsonValue() => Json.Object(
            ("moment", Json.Object(
                ("id", Json.Of(Moment.Id)),
                ("kind", Json.Of(HelpNeededMoment.NameOf(Moment.Kind))),
                ("session_time", Json.Of(Moment.SessionTime)),
                ("utc", Json.Of(SessionEvent.UtcText(Moment.Utc))),
                ("chart", Json.Of(Space.TagOf(Moment.Chart))),
                ("row_index", Moment.RowIndex == null ? Json.Null() : Json.Of(Moment.RowIndex.Value)),
                ("since", Json.Of(Moment.Since)),
                ("sustained", Json.Of(Moment.Sustained)),
                ("record", Json.Of(Moment.Record)),
                ("earlier_record", Json.Of(Moment.EarlierRecord)))),
            ("space", Space.ToJson()),
            ("attention_totals", Json.Object(
                ("dwells", Json.Of(_allDwells.Count)),
                ("chart_visits", Json.Of(_allVisits.Count)),
                ("seen_rows", Json.Of(_allDwells.Select(d => d.RowIndex).Distinct().Count())),
                ("charts", Json.List(Space.Charts.Select(ChartTotals))))),
            ("previous_cards", Json.List(_previousCards.Select(shown => Json.Object(
                ("moment", Json.Of(shown.Moment)),
                ("session_time", Json.Of(shown.SessionTime)),
                ("card_text", Json.Of(shown.Card.Text)))))),
            ("captures", Json.Object(
                ("view", Json.Of(ViewCapture)),
                ("projections", Json.List(Projections.Select(projection => projection.ToJson()))))));

        /// <summary>What the User has done on one Chart in the whole session, left out records included.</summary>
        private Json ChartTotals(ChartDescription chart)
        {
            var dwells = _allDwells.Where(d => d.Chart == chart.Spec).ToList();
            return Json.Object(
                ("chart", Json.Of(chart.Tag)),
                ("chart_visits", Json.Of(_allVisits.Count(v => v.Chart == chart.Spec))),
                ("dwells", Json.Of(dwells.Count)),
                ("rows", Json.Of(dwells.Select(d => d.RowIndex).Distinct().Count())),
                ("dwell_seconds", Json.Of(Math.Round(dwells.Sum(d => d.Duration), 6))));
        }
    }
}
