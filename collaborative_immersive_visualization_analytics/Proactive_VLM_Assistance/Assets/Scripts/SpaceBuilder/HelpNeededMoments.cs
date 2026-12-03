using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>The kinds of Help-Needed Moment.</summary>
    public enum HelpNeededKind
    {
        /// <summary>thinkTime reached the pause threshold.</summary>
        Pause,

        /// <summary>A Chart Visit started on a Chart visited before, with no new Seen Rows since.</summary>
        ReturnedToChart,

        /// <summary>A Dwell was finished on a row read before, with no new Seen Rows since.</summary>
        RereadRow,
    }

    /// <summary>
    /// A Help-Needed Moment, as one event of <c>events.jsonl</c>. Every one is logged under every condition, <c>none</c>
    /// included. Its <see cref="SessionEvent.SessionTime"/> is when it fell due, whichever frame or event brought it to
    /// light, so a replay of the session's events gives the same line.
    /// </summary>
    public sealed class HelpNeededMoment : SessionEvent
    {
        internal const string TypeName = "help_needed_moment";

        public override string Type => TypeName;

        /// <summary>Its ID, <c>H1</c>, <c>H2</c>, … in the order they fell due.</summary>
        public string Id { get; }

        public HelpNeededKind Kind { get; }

        /// <summary>
        /// The Spec file of the Chart it's about: the Chart of the sustained interaction, Visit or Dwell; for a pause
        /// between actions, the faced Chart, or null for none.
        /// </summary>
        public string Chart { get; }

        /// <summary>The row of the Mark hovered, or of the Dwell; null when it's about no row.</summary>
        public int? RowIndex { get; }

        /// <summary>
        /// When thinkTime started, for a pause: its last action, or the start of its sustained interaction. When the
        /// last time was, for repetition: the earlier Visit's start or the earlier Dwell's finish.
        /// </summary>
        public double Since { get; }

        /// <summary>
        /// The sustained interaction whose duration thinkTime is, <c>hover</c> or <c>grab</c>; null for a pause between
        /// actions, or for repetition.
        /// </summary>
        public string Sustained { get; }

        /// <summary>The ID of the Chart Visit or Dwell that repeated; null for a pause.</summary>
        public string Record { get; }

        /// <summary>The ID of the Chart Visit or Dwell it repeated; null for a pause.</summary>
        public string EarlierRecord { get; }

        /// <summary>The Chart the User faced then, by Spec file, which its Card shows above; null for none.</summary>
        public string FacedChart { get; }

        internal HelpNeededMoment(double sessionTime, DateTime utc, string id, HelpNeededKind kind, string chart,
            int? rowIndex, double since, string sustained, string record, string earlierRecord, string facedChart)
            : base(sessionTime, utc)
        {
            Id = id;
            Kind = kind;
            Chart = chart;
            RowIndex = rowIndex;
            Since = since;
            Sustained = sustained;
            Record = record;
            EarlierRecord = earlierRecord;
            FacedChart = facedChart;
        }

        private static readonly Dictionary<HelpNeededKind, string> Names = new Dictionary<HelpNeededKind, string>
        {
            [HelpNeededKind.Pause] = "pause",
            [HelpNeededKind.ReturnedToChart] = "returned_to_chart",
            [HelpNeededKind.RereadRow] = "reread_row",
        };

        /// <summary>The name the log gives a kind.</summary>
        public static string NameOf(HelpNeededKind kind) => Names[kind];

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("id", Json.Of(Id));
            yield return ("kind", Json.Of(NameOf(Kind)));
            yield return ("chart", Json.Of(Chart));
            yield return ("row_index", RowIndex == null ? Json.Null() : Json.Of(RowIndex.Value));
            yield return ("since", Json.Of(Since));
            yield return ("sustained", Json.Of(Sustained));
            yield return ("record", Json.Of(Record));
            yield return ("earlier_record", Json.Of(EarlierRecord));
            yield return ("faced_chart", Json.Of(FacedChart));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json)
        {
            var name = EventJson.Text(json, "kind");
            var kinds = Names.Where(n => n.Value == name).ToList();
            if (kinds.Count != 1) throw new FormatException("\"kind\" must be a Help-Needed Moment kind.");
            var row = json.Member("row_index");
            if (row?.Type != Json.Kind.Number && row?.Type != Json.Kind.Null)
                throw new FormatException("\"row_index\" must be a number or null.");
            return new HelpNeededMoment(sessionTime, utc, EventJson.Text(json, "id"), kinds[0].Key,
                EventJson.TextOrNull(json, "chart"), row.Type == Json.Kind.Null ? (int?)null : (int)row.Number,
                EventJson.Number(json, "since"), EventJson.TextOrNull(json, "sustained"),
                EventJson.TextOrNull(json, "record"), EventJson.TextOrNull(json, "earlier_record"),
                EventJson.TextOrNull(json, "faced_chart"));
        }
    }

    /// <summary>
    /// Finds the Help-Needed Moments of a session, with no model involved. It follows the session beside its
    /// <see cref="AttentionHistory"/>: each event goes to the history first, then to <see cref="Follow"/>; each frame,
    /// the history's <see cref="AttentionHistory.Advance"/> first, then <see cref="Advance"/>.
    /// </summary>
    /// <remarks>
    /// <para>
    /// An action is a Mark hover starting or ending, a grab or its letting go, or a new Chart Visit. Head movement and
    /// buttons aren't actions, so a User thinking while they look around is still pausing.
    /// </para>
    /// <para>
    /// thinkTime follows ProactiveVA: the pause between actions, from the last one, or the duration of a sustained
    /// interaction, a hover or grab that has gone on though other hovers came and went. When it reaches the pause
    /// threshold that's a moment. The clock starts as the Space opens.
    /// </para>
    /// <para>
    /// Repetition is returning to a Chart, a Chart Visit starting on a Chart visited before, with no new Seen Rows since
    /// that earlier Visit started, so rows read during it are new; or re-reading a row, a Dwell being finished on a row
    /// read before, on any Chart, with no new Seen Rows since the last Dwell on it was. A row read as the User comes
    /// back to a Chart, finished by the time its Visit starts, counts as new. Turning back and forth between Charts
    /// with no new Seen Row is one run of returns, as ProactiveVA summarizes a sequence as one help-needed event (its
    /// term), so only its first return reports; the next return to report comes after a new Seen Row.
    /// </para>
    /// <para>
    /// Each pause, the stretch between two actions, reports at most one moment of any kind. A new Chart Visit is itself
    /// an action, so returning to a Chart can always report; the pause it starts then reports nothing more.
    /// </para>
    /// <para>
    /// Each moment's time is when it fell due, and everything is taken in time order, so a live session, advanced frame
    /// by frame, and a replay, advanced only from event to event, find the same moments (<see cref="Replay"/>).
    /// </para>
    /// </remarks>
    public sealed class HelpNeededMoments
    {
        /// <summary>A hover or grab going on: an interaction that may be sustained for the pause threshold.</summary>
        private sealed class Interaction
        {
            public readonly string Kind;
            public readonly string Chart;
            public readonly int? RowIndex;
            public readonly double Start;
            private readonly Hand _hand;

            /// <summary>Whether it has lasted the threshold, reporting a moment or not. That happens once.</summary>
            public bool Passed;

            public Interaction(string kind, Hand hand, string chart, int? rowIndex, double start)
            {
                Kind = kind;
                _hand = hand;
                Chart = chart;
                RowIndex = rowIndex;
                Start = start;
            }

            public bool Is(string kind, Hand hand, string chart, int? rowIndex) =>
                Kind == kind && _hand == hand && Chart == chart && RowIndex == rowIndex;
        }

        /// <summary>The last time a Chart was visited or a row read: which record, when, and the Seen Rows by then.</summary>
        private readonly struct LastTime
        {
            public readonly string Record;
            public readonly double At;
            public readonly int SeenRows;

            public LastTime(string record, double at, int seenRows)
            {
                Record = record;
                At = at;
                SeenRows = seenRows;
            }
        }

        private readonly double _pauseSeconds;

        /// <summary>The Space's opening on the clock its moments' UTC times are worked out from; null until then.</summary>
        private DateTime? _clockOrigin;

        /// <summary>When the last action was: the current pause's start.</summary>
        private double _lastAction;

        /// <summary>Whether the current pause has reported its one moment.</summary>
        private bool _pauseReported;

        private readonly List<Interaction> _interactions = new List<Interaction>();

        /// <summary>The Chart Visits started and Dwells finished that haven't been gone through yet, with when.</summary>
        private readonly List<(double At, ChartVisitStart Visit, Dwell Dwell)> _happened =
            new List<(double, ChartVisitStart, Dwell)>();

        /// <summary>The last Visit to each Chart, by Spec file.</summary>
        private readonly Dictionary<string, LastTime> _visits = new Dictionary<string, LastTime>();

        /// <summary>The last Dwell on each Seen Row, by row index.</summary>
        private readonly Dictionary<int, LastTime> _reads = new Dictionary<int, LastTime>();

        /// <summary>When each Seen Row's first Dwell was finished, in order: one for each Seen Row so far.</summary>
        private readonly List<double> _firstReads = new List<double>();

        /// <summary>The Seen Rows when the last return to a Chart reported; null before any has.</summary>
        private int? _seenRowsAtLastReturn;

        private string _faced;
        private bool _ended;
        private int _moments;

        /// <param name="history">The session's Attention History, fed each event and frame before this.</param>
        /// <param name="thresholds">Its pause threshold; the others are the history's.</param>
        public HelpNeededMoments(AttentionHistory history, Thresholds thresholds)
        {
            _pauseSeconds = thresholds.PauseSeconds;
            history.ChartVisitStarted += visit => _happened.Add((visit.At, visit, null));
            history.DwellFinished += (dwell, at) => _happened.Add((at, null, dwell));
        }

        /// <summary>
        /// The Help-Needed Moments of a whole session, replayed from its <c>events.jsonl</c> with any thresholds: the
        /// same lines the live session logged when given its own. Those lines are ignored, as nothing follows them.
        /// </summary>
        /// <exception cref="FormatException">A line isn't a session event; the message gives its line number.</exception>
        public static IReadOnlyList<HelpNeededMoment> Replay(string eventsJsonl, Thresholds thresholds)
        {
            var history = new AttentionHistory(thresholds);
            var moments = new HelpNeededMoments(history, thresholds);
            var replayed = new List<HelpNeededMoment>();
            foreach (var sessionEvent in SessionEvent.ParseLog(eventsJsonl))
            {
                history.Add(sessionEvent);
                replayed.AddRange(moments.Follow(sessionEvent));
            }

            return replayed;
        }

        /// <summary>Takes in the next event of the session, just after the history took it in.</summary>
        /// <returns>The moments due by then, in order; none, mostly.</returns>
        public IReadOnlyList<HelpNeededMoment> Follow(SessionEvent sessionEvent)
        {
            if (_ended) return new HelpNeededMoment[0];
            var time = sessionEvent.SessionTime;
            // What fell due before it comes first, as things stood then.
            var moments = Due(time);
            switch (sessionEvent)
            {
                case SpaceOpened _:
                    _lastAction = time;
                    _clockOrigin = ToMicroseconds(sessionEvent.Utc).AddTicks(-Ticks(time));
                    break;
                case ChartFaced faced:
                    _faced = faced.Chart;
                    break;
                case MarkHoverStarted hover:
                    Action(time);
                    _interactions.Add(new Interaction("hover", hover.Hand, hover.Chart, hover.RowIndex, time));
                    break;
                case MarkHoverEnded hover:
                    Action(time);
                    _interactions.RemoveAll(i => i.Is("hover", hover.Hand, hover.Chart, hover.RowIndex));
                    break;
                case ChartGrabbed grabbed:
                    Action(time);
                    _interactions.Add(new Interaction("grab", grabbed.Hand, grabbed.Chart, null, time));
                    break;
                case ChartReleased released:
                    // Letting go ends the grab, as a hover's ending does, so the pause after it counts from there.
                    Action(time);
                    _interactions.RemoveAll(i => i.Is("grab", released.Hand, released.Chart, null));
                    break;
                case SessionEnded _:
                    _ended = true;
                    return moments;
            }

            moments.AddRange(Due(time));
            return moments;
        }

        /// <summary>Moves the session's clock on, as each frame does, just after the history's.</summary>
        /// <returns>The moments due by then, in order; none, mostly.</returns>
        public IReadOnlyList<HelpNeededMoment> Advance(double sessionTime) =>
            _ended ? new HelpNeededMoment[0] : (IReadOnlyList<HelpNeededMoment>)Due(sessionTime);

        /// <summary>Goes through what happened and what fell due up to <paramref name="sessionTime"/>, in time order.</summary>
        private List<HelpNeededMoment> Due(double sessionTime)
        {
            var moments = new List<HelpNeededMoment>();
            if (_clockOrigin == null) return moments;
            // A Dwell held until its Chart Visit started is finished just after, but was read before: it comes first.
            var happened = _happened.OrderBy(h => h.At).ThenBy(h => h.Visit != null).ToList();
            _happened.Clear();
            var next = 0;
            while (true)
            {
                var limit = next < happened.Count ? Math.Min(sessionTime, happened[next].At) : sessionTime;
                var moment = PauseDueBy(limit);
                if (moment != null)
                {
                    moments.Add(moment);
                }
                else if (next < happened.Count)
                {
                    var (at, visit, dwell) = happened[next++];
                    moment = visit != null ? VisitStarted(visit) : DwellFinished(dwell, at);
                    if (moment != null) moments.Add(moment);
                }
                else
                {
                    return moments;
                }
            }
        }

        /// <summary>The next moment thinkTime reaches by <paramref name="limit"/>; null when there's none.</summary>
        private HelpNeededMoment PauseDueBy(double limit)
        {
            var pauseDue = _lastAction + _pauseSeconds;
            // Passing every interaction due, in order, as one due in a pause that has reported is just passed.
            foreach (var interaction in _interactions.Where(i => !i.Passed).OrderBy(i => i.Start))
            {
                var due = interaction.Start + _pauseSeconds;
                if (due > limit || (!_pauseReported && due > pauseDue)) break;
                interaction.Passed = true;
                if (!_pauseReported)
                    return Moment(due, HelpNeededKind.Pause, interaction.Chart, interaction.RowIndex, interaction.Start,
                        interaction.Kind);
            }

            return !_pauseReported && pauseDue <= limit
                ? Moment(pauseDue, HelpNeededKind.Pause, _faced, null, _lastAction, null)
                : null;
        }

        private HelpNeededMoment VisitStarted(ChartVisitStart visit)
        {
            Action(visit.At);
            var returned = _visits.TryGetValue(visit.Chart, out var last) && last.SeenRows == _firstReads.Count;
            // From the Visit's start, so a row read before it had lasted the threshold is new to the next return.
            _visits[visit.Chart] = new LastTime(visit.Id, visit.Start, _firstReads.Count(at => at <= visit.Start));
            // A run of returns, with no new Seen Row between them, reports once.
            if (!returned || _seenRowsAtLastReturn == _firstReads.Count) return null;
            _seenRowsAtLastReturn = _firstReads.Count;
            return Moment(visit.At, HelpNeededKind.ReturnedToChart, visit.Chart, null, last.At, null, visit.Id,
                last.Record);
        }

        private HelpNeededMoment DwellFinished(Dwell dwell, double at)
        {
            var readBefore = _reads.TryGetValue(dwell.RowIndex, out var last);
            if (!readBefore) _firstReads.Add(at);
            _reads[dwell.RowIndex] = new LastTime(dwell.Id, at, _firstReads.Count);
            return readBefore && last.SeenRows == _reads.Count && !_pauseReported
                ? Moment(at, HelpNeededKind.RereadRow, dwell.Chart, dwell.RowIndex, last.At, null, dwell.Id,
                    last.Record)
                : null;
        }

        private void Action(double time)
        {
            _lastAction = time;
            _pauseReported = false;
        }

        private HelpNeededMoment Moment(double time, HelpNeededKind kind, string chart, int? rowIndex, double since,
            string sustained, string record = null, string earlierRecord = null)
        {
            _pauseReported = true;
            return new HelpNeededMoment(time, _clockOrigin.Value.AddTicks(Ticks(time)), "H" + ++_moments, kind, chart,
                rowIndex, since, sustained, record, earlierRecord, _faced);
        }

        private static long Ticks(double seconds) => (long)Math.Round(seconds * TimeSpan.TicksPerSecond);

        /// <summary>A time as a session's files write it, so a replay of them works from the same one.</summary>
        private static DateTime ToMicroseconds(DateTime utc) => utc.AddTicks(-(utc.Ticks % 10));
    }
}
