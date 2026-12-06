using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// Writes the request for each Help-Needed Moment of a session: follows the session beside its
    /// <see cref="AttentionHistory"/>, each event going to the history, then to <see cref="Follow"/>. Ask
    /// <see cref="For"/> for the request of each moment as soon as it's found, before <see cref="Follow"/> takes in the
    /// event that brought it to light, so the view in the request is as it stood then.
    /// </summary>
    public sealed class MomentRequests
    {
        private readonly AttentionHistory _history;
        private readonly string _dataset;
        private readonly IReadOnlyList<string> _identifierFields;
        private readonly string _analysisGoal;

        /// <summary>Each Spec's text, by its file.</summary>
        private readonly Dictionary<string, string> _specs;

        /// <summary>Every Chart, in arc order, once the Space has opened.</summary>
        private List<ChartDescription> _charts = new List<ChartDescription>();

        private IReadOnlyList<string> _inView = new string[0];
        private readonly Tooltips _tooltips = new Tooltips();

        /// <summary>The row each Chart's tooltip shows now, by Spec file: the rows under the rays.</summary>
        private readonly Dictionary<string, MarkRow> _shown = new Dictionary<string, MarkRow>();

        private readonly List<ChartVisitStart> _visitsStarted = new List<ChartVisitStart>();

        /// <summary>Each Card shown so far, in order.</summary>
        private readonly List<CardShown> _cardsShown = new List<CardShown>();

        /// <param name="history">The session's Attention History, fed each event and frame before this.</param>
        /// <param name="dataset">The Dataset's name.</param>
        /// <param name="specs">The Spec files the Space opened, with their text.</param>
        /// <param name="identifierFields">The Dataset's Identifier Fields; empty when it has none.</param>
        /// <param name="analysisGoal">The Dataset's Analysis Goal; null when it states none.</param>
        public MomentRequests(AttentionHistory history, string dataset, IEnumerable<SpecFile> specs,
            IEnumerable<string> identifierFields, string analysisGoal = null)
        {
            _history = history;
            _dataset = dataset;
            _specs = specs.ToDictionary(s => s.Name, s => s.Text);
            _identifierFields = identifierFields.ToList();
            _analysisGoal = analysisGoal;
            history.ChartVisitStarted += _visitsStarted.Add;
        }

        /// <summary>Takes in the next event of the session, just after the history took it in.</summary>
        public void Follow(SessionEvent sessionEvent)
        {
            switch (sessionEvent)
            {
                case SpaceOpened opened:
                    _charts = opened.Charts.Select((chart, i) => ChartDescription.Of("C" + (i + 1), chart,
                        _specs.TryGetValue(chart.Spec, out var text) ? text : null)).ToList();
                    break;
                case ChartsInView inView:
                    _inView = inView.Charts;
                    break;
                case MarkHoverStarted hover:
                    Show(_tooltips.Hover(hover));
                    break;
                case MarkHoverEnded hover:
                    Show(_tooltips.Leave(hover));
                    break;
                case SessionEnded ended:
                    Show(_tooltips.HideAll(ended.SessionTime));
                    break;
                case CardShown shown:
                    _cardsShown.Add(shown);
                    break;
            }
        }

        /// <summary>
        /// The request of a Help-Needed Moment just found, with the session as it stands now. It holds only the latest
        /// of the Attention History (<see cref="MomentRequest.MaxDwells"/>, <see cref="MomentRequest.MaxChartVisits"/>),
        /// with the totals of the whole of it.
        /// </summary>
        public MomentRequest For(HelpNeededMoment moment)
        {
            var space = new SpaceDescription(_dataset, _identifierFields, _analysisGoal, _charts, _inView,
                moment.FacedChart, _shown.Values, MomentRequest.Latest(_history.Dwells, MomentRequest.MaxDwells),
                MomentRequest.Latest(_visitsStarted, MomentRequest.MaxChartVisits),
                _history.Records.OfType<ChartVisit>(), _history.ChartVisitsSoFar());
            return new MomentRequest(moment, space, _history.Dwells, _visitsStarted, _cardsShown);
        }

        /// <summary>Follows each tooltip coming up on a row or going away from it.</summary>
        private void Show(IEnumerable<TooltipChange> changes)
        {
            foreach (var change in changes)
            {
                if (change.Shown) _shown[change.Chart] = new MarkRow(change.Chart, change.RowIndex, change.Row);
                else _shown.Remove(change.Chart);
            }
        }
    }
}
