using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// Builds the Attention History from a session's events: live, fed each event as it's logged and the time each
    /// frame, or all at once from <c>events.jsonl</c> with <see cref="Rebuild"/>. Both give the same records, so the
    /// thresholds can be set again after the session. Also keeps the Seen Rows.
    /// </summary>
    /// <remarks>
    /// <para>
    /// A Dwell follows what the User saw, the row a Chart's tooltip showed (<see cref="Tooltips"/>), not every Mark a
    /// ray hovered. It starts when the tooltip comes up on a row and ends when it goes away from it, or moves to
    /// another row. If the same Chart's tooltip shows the same row again within the flicker gap, whatever it showed
    /// in between, that is the same Dwell, so ray jitter doesn't split one reading into two. The Dwell is over once
    /// the flicker gap has passed with the row not shown again; it counts if it lasted at least the Dwell threshold,
    /// start to end. A row shown more briefly is a skim of the Chart Visit it started in.
    /// </para>
    /// <para>
    /// A Chart Visit is a stretch facing one Chart (<see cref="ChartFaced"/>) that lasts at least the Chart Visit
    /// threshold, from when the User started facing it until the faced Chart changes. It starts, for
    /// <see cref="ChartVisitStarted"/>, once it has lasted the threshold. Each Dwell belongs to the Visit going on
    /// when it started, if any, so a Dwell over before the User has faced its Chart for the threshold is held until
    /// that's known: until the Visit starts, or the User turns away first. A Visit is finished once it has ended and
    /// every row shown since its start has been finished as a Dwell or skim, so it holds all of them; a row still
    /// shown as the User turns away keeps it open. Its viewpoint is from the head's samples while the User faced it
    /// (<see cref="Viewpoint"/>).
    /// </para>
    /// <para>
    /// Records are finished in the order they fall due, so a live session, advanced frame by frame, and a rebuild,
    /// advanced only from event to event, finish the same records in the same order. Dwells are numbered <c>D1</c>,
    /// <c>D2</c>, … and Visits <c>V1</c>, <c>V2</c>, … in the order they finish and start.
    /// </para>
    /// <para>
    /// A Dwell's Charts in view and Charts moved are as they were when it ended, so a Dwell finished later, once the
    /// flicker gap has passed, holds the same as one finished at once from the log.
    /// </para>
    /// <para>
    /// When the session ends (<see cref="SessionEnded"/>), every tooltip still showing goes away then, what the User
    /// faced ends, and every Dwell and Chart Visit is finished. A rebuilt log that stops without one, as after a
    /// crash, ends what the User faced at its last event, but gives no time to end the rows still shown, so they make
    /// no Dwell.
    /// </para>
    /// </remarks>
    public sealed class AttentionHistory
    {
        /// <summary>A row a Chart's tooltip shows, or showed: a Dwell if it lasts, before it's finished.</summary>
        private sealed class Reading
        {
            public string Chart;
            public int RowIndex;
            public IReadOnlyList<KeyValuePair<string, string>> Row;
            public Hand Hand;
            public double Start;
            public double End;
            public IReadOnlyList<string> ChartsInView;
            public IReadOnlyList<string> ChartsMoved;

            /// <summary>Which ending this was, in the order the tooltips went away, to order Dwells that end together.</summary>
            public int Ending;

            /// <summary>What the User faced when it started, whose Chart Visit, if any, it happened in.</summary>
            public Facing Facing;

            /// <summary>
            /// The number of the capture taken ahead while its tooltip showed it, once it lasted the Dwell threshold;
            /// null until then.
            /// </summary>
            public int? Ahead;
        }

        /// <summary>A stretch facing one Chart, or none: a Chart Visit once it lasts the Chart Visit threshold.</summary>
        private sealed class Facing
        {
            /// <summary>The faced Chart's Spec file; null while no Chart is faced.</summary>
            public string Chart;

            public double Start;

            /// <summary>When the User stopped facing it; null while they still face it.</summary>
            public double? End;

            /// <summary>Its Chart Visit's ID, once it has lasted the Chart Visit threshold; null until then.</summary>
            public string VisitId;

            /// <summary>The Dwells that started in it, by ID, in order.</summary>
            public readonly List<string> Dwells = new List<string>();

            /// <summary>The head's samples while the User faced its Chart.</summary>
            public readonly Viewpoint.Samples Heads = new Viewpoint.Samples();

            /// <summary>The rows shown in it too briefly for a Dwell, in the order first finished.</summary>
            public readonly List<Skim> Skims = new List<Skim>();

            /// <summary>How many readings that started in it aren't finished yet; its Visit waits for them.</summary>
            public int Open;

            /// <summary>How long its longest Dwell so far lasted, in seconds; none yet, less than any.</summary>
            public double Longest = -1;

            /// <summary>
            /// The file of its Chart Visit's capture: its start's, then its longest Dwell's so far; null until its
            /// Chart Visit starts.
            /// </summary>
            public string Capture;

            /// <summary>Whether its Chart Visit is finished and written.</summary>
            public bool Finished;

            /// <summary>
            /// Readings that started in it and are over, waiting to know whether it's a Chart Visit before they're
            /// finished, in the order they ended.
            /// </summary>
            public readonly List<Reading> Held = new List<Reading>();

            /// <summary>Whether it's known to be a Chart Visit or not.</summary>
            public bool Resolved => Chart == null || VisitId != null || End != null;
        }

        private readonly Thresholds _thresholds;
        private readonly Tooltips _tooltips = new Tooltips();

        /// <summary>Readings whose tooltip still shows them, by Chart and row.</summary>
        private readonly Dictionary<(string Chart, int RowIndex), Reading> _shown =
            new Dictionary<(string, int), Reading>();

        /// <summary>Readings whose tooltip went away, waiting out the flicker gap.</summary>
        private readonly List<Reading> _waiting = new List<Reading>();

        private int _endings;

        private List<string> _arc = new List<string>();
        private IReadOnlyList<string> _inView = new string[0];
        private readonly Dictionary<string, SpacePose> _grabbedAt = new Dictionary<string, SpacePose>();

        /// <summary>Each Chart's pose as last logged, by Spec file.</summary>
        private readonly Dictionary<string, SpacePose> _poses = new Dictionary<string, SpacePose>();

        /// <summary>The middle of the box around what each Chart draws, in its own frame, by Spec file.</summary>
        private readonly Dictionary<string, SpaceVector> _middles = new Dictionary<string, SpaceVector>();

        /// <summary>The Charts moved so far, in the order first moved.</summary>
        private readonly List<string> _moved = new List<string>();

        /// <summary>What the User faces now; before the first <c>chart_faced</c>, no Chart.</summary>
        private Facing _facing = new Facing();

        private int _visits;

        /// <summary>The stretches whose Chart Visit has started but isn't written yet, in the order they started.</summary>
        private readonly List<Facing> _unwritten = new List<Facing>();

        /// <summary>Whether the session has ended, so the Space is closing and no view can be captured.</summary>
        private bool _ended;

        /// <summary>How many captures have been taken ahead.</summary>
        private int _aheads;

        /// <summary>When what's being finished now fell due, for <see cref="DwellFinished"/>.</summary>
        private double _due;

        private readonly List<AttentionRecord> _records = new List<AttentionRecord>();
        private readonly List<Dwell> _dwells = new List<Dwell>();
        private readonly List<SeenRow> _seenRows = new List<SeenRow>();
        private readonly Dictionary<int, SeenRow> _seenRowsByIndex = new Dictionary<int, SeenRow>();

        /// <param name="thresholds">Its Dwell threshold, flicker gap and Chart Visit threshold; the others are for the agent.</param>
        public AttentionHistory(Thresholds thresholds)
        {
            _thresholds = thresholds;
        }

        /// <summary>
        /// A Chart Visit started: the User has faced its Chart for the Chart Visit threshold. Raised during
        /// <see cref="Add"/> or <see cref="Advance"/>, before the records it returns, long before the Visit's own
        /// record, which is finished only once the User stops facing the Chart.
        /// </summary>
        public event Action<ChartVisitStart> ChartVisitStarted;

        /// <summary>
        /// A moment calls for a capture of the User's view: a Chart Visit started, just after
        /// <see cref="ChartVisitStarted"/>, to capture now; or a Dwell was finished, the flicker gap after it ended,
        /// whose capture was taken ahead (<see cref="Capture.Ahead"/>), while its tooltip still showed its row, to save
        /// now. A Dwell finished as the session ends is saved none. The Visit's record names its start's capture, or
        /// its longest Dwell's (<see cref="Capture.OfChartVisit"/>). Raised during <see cref="Add"/> or
        /// <see cref="Advance"/>, before the records it returns; a handler mustn't feed the history more events
        /// until the call returns.
        /// </summary>
        public event Action<Capture> CaptureDue;

        /// <summary>
        /// A row a Chart's tooltip shows has been shown for the Dwell threshold, from when it first came up, flickers
        /// included, so it will be a Dwell: capture the User's view now, with the tooltip up, and keep it, by the number
        /// given, until <see cref="CaptureDue"/> saves it for the Dwell or <see cref="CaptureAheadDropped"/> drops it.
        /// A row away at that moment, within the flicker gap, is captured when it shows again. Raised during
        /// <see cref="Add"/> or <see cref="Advance"/>, like <see cref="CaptureDue"/>.
        /// </summary>
        public event Action<int> CaptureAhead;

        /// <summary>
        /// A capture taken ahead won't be saved, as its Dwell was finished as the session ended: forget it.
        /// </summary>
        public event Action<int> CaptureAheadDropped;

        /// <summary>
        /// A Dwell was finished, with the session time that fell due: the flicker gap after it ended, or, when it was
        /// held, the moment its stretch's Chart Visit started or the User stopped facing it. So the same time comes
        /// whichever frame or event brought it to light. Not raised for a Dwell finished as the session ends. Raised
        /// during <see cref="Add"/> or <see cref="Advance"/>, like <see cref="ChartVisitStarted"/>, in the order they
        /// fall due, except that a Chart Visit's held Dwells come just after its start.
        /// </summary>
        public event Action<Dwell, double> DwellFinished;

        /// <summary>Every record finished so far, in the order they finished.</summary>
        public IReadOnlyList<AttentionRecord> Records => _records;

        /// <summary>Every Dwell finished so far, in order.</summary>
        public IReadOnlyList<Dwell> Dwells => _dwells;

        /// <summary>The Seen Rows so far, each with its Dwells, in the order they were first read.</summary>
        public IReadOnlyList<SeenRow> SeenRows => _seenRows;

        /// <summary>
        /// Each Chart Visit that has started but isn't written yet, in the order they started, as it stands now: its
        /// skims and viewpoint so far, which later events don't change.
        /// </summary>
        public IReadOnlyList<ChartVisitSoFar> ChartVisitsSoFar() =>
            _unwritten.Select(f => new ChartVisitSoFar(f.VisitId, f.Skims, f.Heads.ToViewpoint())).ToList();

        /// <summary>
        /// Takes in the next event of the session, in the order logged. First finishes what the time passed since
        /// the last finishes, as <see cref="Advance"/> does.
        /// </summary>
        /// <returns>The records it finished, in order; none, mostly.</returns>
        public IReadOnlyList<AttentionRecord> Add(SessionEvent sessionEvent)
        {
            var finished = Advance(sessionEvent.SessionTime).ToList();
            switch (sessionEvent)
            {
                case SpaceOpened opened:
                    _arc = opened.Charts.Select(c => c.Spec).ToList();
                    foreach (var chart in opened.Charts)
                    {
                        _poses[chart.Spec] = chart.Pose;
                        _middles[chart.Spec] = 0.5 * (chart.Min + chart.Max);
                    }

                    break;
                case HeadSampled head:
                    if (_facing.Chart != null && _poses.TryGetValue(_facing.Chart, out var pose))
                        _facing.Heads.Add(head.Pose.Position, pose, _middles[_facing.Chart]);
                    break;
                case ChartFaced faced:
                    if (faced.Chart != _facing.Chart)
                    {
                        finished.AddRange(EndFacing(faced.SessionTime));
                        _facing = new Facing { Chart = faced.Chart, Start = faced.SessionTime };
                    }

                    break;
                case ChartsInView inView:
                    _inView = inView.Charts;
                    break;
                case ChartGrabbed grabbed:
                    _grabbedAt[grabbed.Chart] = grabbed.Pose;
                    if (_poses.ContainsKey(grabbed.Chart)) _poses[grabbed.Chart] = grabbed.Pose;
                    break;
                case ChartReleased released:
                    if (_poses.ContainsKey(released.Chart)) _poses[released.Chart] = released.Pose;
                    // DXR ignores the first grab, so a Chart is moved only when its pose changed while held.
                    if (_grabbedAt.TryGetValue(released.Chart, out var grabbedAt) &&
                        !Same(grabbedAt, released.Pose) && !_moved.Contains(released.Chart))
                        _moved.Add(released.Chart);
                    _grabbedAt.Remove(released.Chart);
                    break;
                case MarkHoverStarted started:
                    Apply(_tooltips.Hover(started));
                    break;
                case MarkHoverEnded ended:
                    Apply(_tooltips.Leave(ended));
                    break;
                case SessionEnded _:
                    _ended = true;
                    Apply(_tooltips.HideAll(sessionEvent.SessionTime));
                    finished.AddRange(Finish(_waiting.ToList()));
                    finished.AddRange(EndFacing(sessionEvent.SessionTime));
                    break;
            }

            CaptureRowsAhead(sessionEvent.SessionTime);
            return finished;
        }

        /// <summary>
        /// Moves the session's clock on to <paramref name="sessionTime"/> with no new event, as each frame does,
        /// finishing every Dwell whose row hasn't been shown again within the flicker gap.
        /// </summary>
        /// <returns>The records it finished, in order; none, mostly.</returns>
        public IReadOnlyList<AttentionRecord> Advance(double sessionTime)
        {
            CaptureRowsAhead(sessionTime);
            var finished = new List<AttentionRecord>();
            // What's due, in the order it fell due, so a live session, advanced frame by frame, and a rebuild,
            // advanced only from event to event, finish the same records in the same order.
            while (true)
            {
                var visitDue = _facing.Chart != null && _facing.VisitId == null && _facing.End == null &&
                               sessionTime - _facing.Start >= _thresholds.ChartVisitSeconds;
                var reading = _waiting.Where(r => sessionTime - r.End > _thresholds.FlickerGapSeconds)
                    .OrderBy(r => r.End).ThenBy(r => r.Ending).FirstOrDefault();
                if (visitDue && (reading == null || _facing.Start + _thresholds.ChartVisitSeconds <=
                        reading.End + _thresholds.FlickerGapSeconds))
                {
                    _due = _facing.Start + _thresholds.ChartVisitSeconds;
                    finished.AddRange(StartVisit());
                }
                else if (reading != null)
                {
                    _due = reading.End + _thresholds.FlickerGapSeconds;
                    finished.AddRange(Finish(new List<Reading> { reading }));
                }
                else
                    return finished;
            }
        }

        /// <summary>What the User faces has lasted the Chart Visit threshold: it's a Chart Visit, from its start.</summary>
        private IReadOnlyList<AttentionRecord> StartVisit()
        {
            _facing.VisitId = "V" + ++_visits;
            _unwritten.Add(_facing);
            ChartVisitStarted?.Invoke(new ChartVisitStart(_facing.VisitId, _facing.Chart, _facing.Start,
                _facing.Start + _thresholds.ChartVisitSeconds));
            // Its start's capture, now, which its record names until a Dwell's takes its place.
            var capture = new Capture(_facing.VisitId, null);
            _facing.Capture = capture.File;
            CaptureDue?.Invoke(capture);
            return Release(_facing);
        }

        /// <summary>The User stopped facing what they faced, finishing its Chart Visit if it was one.</summary>
        private IReadOnlyList<AttentionRecord> EndFacing(double sessionTime)
        {
            _due = sessionTime;
            _facing.End = sessionTime;
            return Release(_facing).Concat(FinishVisit(_facing)).ToList();
        }

        /// <summary>Finishes the readings held until it was known whether their stretch is a Chart Visit.</summary>
        private IReadOnlyList<AttentionRecord> Release(Facing facing)
        {
            var held = facing.Held.ToList();
            facing.Held.Clear();
            return held.SelectMany(Finish).ToList();
        }

        /// <summary>
        /// Finishes a stretch's Chart Visit, if it was one, once the User has stopped facing its Chart and every
        /// reading that started in it is finished, so it holds all its Dwells.
        /// </summary>
        private IReadOnlyList<AttentionRecord> FinishVisit(Facing facing)
        {
            if (facing.VisitId == null || facing.End == null || facing.Open > 0 || facing.Finished)
                return new AttentionRecord[0];
            facing.Finished = true;
            _unwritten.Remove(facing);
            var visit = new ChartVisit(facing.VisitId, facing.Chart, facing.Start, facing.End.Value, facing.Dwells,
                facing.Heads.ToViewpoint(), facing.Skims, facing.Capture);
            _records.Add(visit);
            return new[] { visit };
        }

        /// <summary>
        /// The Attention History of a whole session, rebuilt from its <c>events.jsonl</c> with any thresholds: the
        /// same records the live session wrote to <c>attention.jsonl</c> when given its own.
        /// </summary>
        /// <exception cref="FormatException">A line isn't a session event; the message gives its line number.</exception>
        public static AttentionHistory Rebuild(string eventsJsonl, Thresholds thresholds)
        {
            var history = new AttentionHistory(thresholds);
            SessionEvent last = null;
            foreach (var sessionEvent in SessionEvent.ParseLog(eventsJsonl))
            {
                history.Add(sessionEvent);
                last = sessionEvent;
            }

            if (last != null && !(last is SessionEnded)) history.StopAt(last.SessionTime);
            return history;
        }

        /// <summary>
        /// Ends a log that stopped without the session ending, as after a crash, at its last event: what the User
        /// faced ends then, and the Dwells waiting out the flicker gap are finished. The rows tooltips still showed
        /// make no Dwell, nor skim: nothing says how long they were shown.
        /// </summary>
        private void StopAt(double sessionTime)
        {
            var shown = _shown.Values.ToList();
            _shown.Clear();
            foreach (var reading in shown) reading.Facing.Open--;
            EndFacing(sessionTime);
            foreach (var facing in shown.Select(r => r.Facing).Distinct()) FinishVisit(facing);
            Advance(double.PositiveInfinity);
        }

        /// <summary>Follows each tooltip coming up or going away.</summary>
        private void Apply(IEnumerable<TooltipChange> changes)
        {
            foreach (var change in changes)
            {
                var key = (change.Chart, change.RowIndex);
                if (change.Shown)
                {
                    // Back within the flicker gap: Advance has already finished any reading the gap had passed.
                    var back = _waiting.FirstOrDefault(r => r.Chart == change.Chart && r.RowIndex == change.RowIndex);
                    if (back != null) _waiting.Remove(back);
                    if (back == null) _facing.Open++;
                    _shown[key] = back ?? new Reading
                    {
                        Chart = change.Chart,
                        RowIndex = change.RowIndex,
                        Row = change.Row,
                        Hand = change.Hand,
                        Start = change.SessionTime,
                        Facing = _facing,
                    };
                }
                else if (_shown.TryGetValue(key, out var reading))
                {
                    _shown.Remove(key);
                    reading.End = change.SessionTime;
                    reading.ChartsInView = _inView;
                    reading.ChartsMoved = _moved.OrderBy(ArcPlace).ToList();
                    reading.Ending = _endings++;
                    _waiting.Add(reading);
                }
            }
        }

        /// <summary>Finishes readings that won't be shown again, keeping those long enough as Dwells.</summary>
        private IReadOnlyList<AttentionRecord> Finish(List<Reading> readings) =>
            readings.OrderBy(r => r.End).ThenBy(r => r.Ending).SelectMany(r =>
            {
                _waiting.Remove(r);
                return Finish(r);
            }).ToList();

        /// <summary>
        /// Finishes a reading that won't be shown again, keeping it as a Dwell if it lasted, once it's known whether
        /// it happened in a Chart Visit; until then, holds it.
        /// </summary>
        private IReadOnlyList<AttentionRecord> Finish(Reading reading)
        {
            var finished = new List<AttentionRecord>();
            var facing = reading.Facing;
            if (!facing.Resolved)
            {
                facing.Held.Add(reading);
                return finished;
            }

            facing.Open--;
            if (reading.End - reading.Start >= _thresholds.DwellSeconds)
            {
                var dwell = new Dwell("D" + (_dwells.Count + 1), reading.Start, reading.End, reading.Hand,
                    reading.Chart, reading.RowIndex, reading.Row, facing.VisitId, reading.ChartsInView,
                    reading.ChartsMoved);
                _dwells.Add(dwell);
                _records.Add(dwell);
                facing.Dwells.Add(dwell.Id);
                SaveCaptureAhead(reading, dwell, facing);

                if (!_seenRowsByIndex.TryGetValue(dwell.RowIndex, out var seen))
                {
                    _seenRowsByIndex[dwell.RowIndex] = seen = new SeenRow(dwell);
                    _seenRows.Add(seen);
                }

                seen.Add(dwell);
                finished.Add(dwell);
                if (!_ended) DwellFinished?.Invoke(dwell, _due);
            }
            else
            {
                var skim = facing.Skims.FirstOrDefault(s => s.Chart == reading.Chart && s.RowIndex == reading.RowIndex);
                if (skim == null) facing.Skims.Add(skim = new Skim(reading.Chart, reading.RowIndex, reading.Row));
                skim.Add(reading.End - reading.Start);
            }

            finished.AddRange(FinishVisit(facing));
            return finished;
        }

        /// <summary>Captures, ahead, each row shown now that has been shown for the Dwell threshold.</summary>
        private void CaptureRowsAhead(double sessionTime)
        {
            if (_ended) return;
            foreach (var reading in _shown.Values.Where(r =>
                         r.Ahead == null && sessionTime - r.Start >= _thresholds.DwellSeconds).OrderBy(r => r.Start))
            {
                reading.Ahead = ++_aheads;
                CaptureAhead?.Invoke(reading.Ahead.Value);
            }
        }

        /// <summary>
        /// Saves a Dwell's capture, taken ahead while its tooltip showed it, so it shows the row whether or not the
        /// User still faces its Chart: as its Chart Visit's, if it's the Visit's longest Dwell so far. A Dwell
        /// finished as the session ends is saved none.
        /// </summary>
        private void SaveCaptureAhead(Reading reading, Dwell dwell, Facing facing)
        {
            var longest = facing.VisitId != null && dwell.Duration > facing.Longest;
            if (longest) facing.Longest = dwell.Duration;
            if (reading.Ahead == null) return;
            if (_ended)
            {
                CaptureAheadDropped?.Invoke(reading.Ahead.Value);
                return;
            }

            var capture = new Capture(facing.VisitId, dwell.Id, reading.Ahead, longest);
            if (longest) facing.Capture = capture.File;
            CaptureDue?.Invoke(capture);
        }

        /// <summary>A Chart's place in the arc, left to right; after them all for a Chart the Space didn't open.</summary>
        private int ArcPlace(string chart)
        {
            var place = _arc.IndexOf(chart);
            return place < 0 ? int.MaxValue : place;
        }

        private static bool Same(SpacePose a, SpacePose b) =>
            a.X == b.X && a.Y == b.Y && a.Z == b.Z && a.Qx == b.Qx && a.Qy == b.Qy && a.Qz == b.Qz && a.Qw == b.Qw;
    }
}
