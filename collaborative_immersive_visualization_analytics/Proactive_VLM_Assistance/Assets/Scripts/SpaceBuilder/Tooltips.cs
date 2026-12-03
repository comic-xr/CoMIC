using System.Collections.Generic;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>A Chart's tooltip came up on a row, or went away, at a moment in the session.</summary>
    internal sealed class TooltipChange
    {
        /// <summary>True when the tooltip came up on the row; false when it went away from it.</summary>
        public bool Shown { get; }

        /// <summary>The Spec file of the Chart whose tooltip it is.</summary>
        public string Chart { get; }

        public int RowIndex { get; }

        /// <summary>The row as the tooltip shows it; null when it went away.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> Row { get; }

        /// <summary>The hand whose hover brought the tooltip up; meaningless when it went away.</summary>
        public Hand Hand { get; }

        public double SessionTime { get; }

        private TooltipChange(bool shown, string chart, int rowIndex, IReadOnlyList<KeyValuePair<string, string>> row,
            Hand hand, double sessionTime)
        {
            Shown = shown;
            Chart = chart;
            RowIndex = rowIndex;
            Row = row;
            Hand = hand;
            SessionTime = sessionTime;
        }

        public static TooltipChange Show(MarkHoverStarted hover) =>
            new TooltipChange(true, hover.Chart, hover.RowIndex, hover.Row, hover.Hand, hover.SessionTime);

        public static TooltipChange Hide(string chart, int rowIndex, double sessionTime) =>
            new TooltipChange(false, chart, rowIndex, null, default, sessionTime);
    }

    /// <summary>
    /// Which row each Chart's tooltip shows, worked out from the logged hovers the way DXR shows it, so a Dwell holds
    /// only what the User saw (ADR 0005), not every Mark a ray happened to pass through.
    /// </summary>
    /// <remarks>
    /// <para>
    /// In XRI 2.5.4 a ray hovers every Mark it passes through (<c>hitClosestOnly</c> is off), so one hand can hover
    /// several Marks at once, and two hands can hover Marks on one Chart. DXR has one tooltip per Chart
    /// (<c>Vis.InitTooltip</c>), which every Mark of the Chart moves and fills in (<c>Mark.cs</c>):
    /// </para>
    /// <list type="bullet">
    /// <item>On <c>firstHoverEntered</c>, when a ray starts hovering a Mark no ray was on, the tooltip comes up on
    /// that Mark's row, taking it from whatever row it showed.</item>
    /// <item>On <c>lastHoverExited</c>, when the last ray on a Mark leaves it, the tooltip goes away, whichever row
    /// it showed. So a ray leaving one of several Marks it hovers hides the tooltip although it still hovers the
    /// others, until it starts hovering another Mark.</item>
    /// <item>A second ray coming onto, or leaving, a Mark another ray is still on changes nothing.</item>
    /// </list>
    /// <para>
    /// XRI fires an interactor's <c>hoverEntered</c>, which logs <c>mark_hover_started</c>, just before the Mark's
    /// <c>firstHoverEntered</c>, and its <c>hoverExited</c> just before <c>lastHoverExited</c>, so the log's order
    /// is the order DXR handled them in (<c>XRInteractionManager.HoverEnter</c>/<c>HoverExit</c>). A ray that enters
    /// several Marks in one frame enters them nearest first, so the tooltip is left on the farthest of them.
    /// </para>
    /// </remarks>
    internal sealed class Tooltips
    {
        private sealed class ChartTooltip
        {
            /// <summary>The hands on each row's Mark.</summary>
            public readonly Dictionary<int, HashSet<Hand>> Hovering = new Dictionary<int, HashSet<Hand>>();

            /// <summary>The row the tooltip shows; null while it's hidden.</summary>
            public int? Shown;
        }

        private readonly Dictionary<string, ChartTooltip> _charts = new Dictionary<string, ChartTooltip>();

        /// <returns>What a hover starting did to its Chart's tooltip, in order: nothing, or it came up, maybe after
        /// going away from another row.</returns>
        public IReadOnlyList<TooltipChange> Hover(MarkHoverStarted hover)
        {
            var changes = new List<TooltipChange>();
            if (!_charts.TryGetValue(hover.Chart, out var tooltip))
                _charts[hover.Chart] = tooltip = new ChartTooltip();
            if (!tooltip.Hovering.TryGetValue(hover.RowIndex, out var hands))
                tooltip.Hovering[hover.RowIndex] = hands = new HashSet<Hand>();
            var first = hands.Count == 0;
            if (!hands.Add(hover.Hand) || !first) return changes;

            if (tooltip.Shown != null)
                changes.Add(TooltipChange.Hide(hover.Chart, tooltip.Shown.Value, hover.SessionTime));
            tooltip.Shown = hover.RowIndex;
            changes.Add(TooltipChange.Show(hover));
            return changes;
        }

        /// <returns>What a hover ending did to its Chart's tooltip: nothing, or it went away.</returns>
        public IReadOnlyList<TooltipChange> Leave(MarkHoverEnded hover)
        {
            var changes = new List<TooltipChange>();
            // A hover that never started, which the log can't hold, changes nothing.
            if (!_charts.TryGetValue(hover.Chart, out var tooltip) ||
                !tooltip.Hovering.TryGetValue(hover.RowIndex, out var hands) || !hands.Remove(hover.Hand))
                return changes;
            if (hands.Count > 0) return changes;

            tooltip.Hovering.Remove(hover.RowIndex);
            if (tooltip.Shown != null)
                changes.Add(TooltipChange.Hide(hover.Chart, tooltip.Shown.Value, hover.SessionTime));
            tooltip.Shown = null;
            return changes;
        }

        /// <returns>Every tooltip still showing going away, as the Space closes and the rays hover nothing.</returns>
        public IReadOnlyList<TooltipChange> HideAll(double sessionTime)
        {
            var changes = new List<TooltipChange>();
            foreach (var chart in _charts)
            {
                if (chart.Value.Shown != null)
                    changes.Add(TooltipChange.Hide(chart.Key, chart.Value.Shown.Value, sessionTime));
                chart.Value.Shown = null;
                chart.Value.Hovering.Clear();
            }

            return changes;
        }
    }
}
