using System;
using System.Collections;
using System.Globalization;
using System.IO;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using UnityEngine.XR.Management;
using static ProactiveVLM.Tests.FakeSidecar;
using static ProactiveVLM.Tests.LiveServices;
using static ProactiveVLM.Tests.TestSpace;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The demo video: a take of a scripted User in the Iris Space under <c>--condition proactive</c>, recorded from
    /// the User's own view, with every Card written by the real model (README, "Demo video"). It needs the sidecar and
    /// the model server running, graphics and the editor's window, and is kept out of the default PlayMode run: run it
    /// by its category, <c>Demo</c>. It skips when either service doesn't answer at its URL, and in batch mode.
    /// </summary>
    /// <remarks>
    /// It runs on the real clock, so the model's latency plays out as it is and the video plays in real time. Each
    /// take goes in a new folder, <c>demo/&lt;take&gt;/</c> in the recordings root (<see cref="RecordingsRoot"/>),
    /// holding the session folder and the video, and is kept, passed or failed, for the presenter to review.
    /// </remarks>
    [NeedsTheEditorWindow]
    public class DemoVideoTests : RigFixture
    {
        // ---- The story's timings, between the real User's and an eased script's ----

        /// <summary>
        /// How long the head takes, at the start, to sweep from Chart 02 to Chart 03, the ray running over Marks on both,
        /// and how long it then takes to sweep back across the arc to Chart 01: quick enough that the User faces no
        /// Chart the 1.5 s a Chart Visit takes to start until Chart 01.
        /// </summary>
        private const float GlanceSeconds = 1, ArcSweepSeconds = 2;

        /// <summary>
        /// How far the User steps in toward Chart 01 before reading it, in metres, and how long the step takes: one
        /// eased step, the ray resting, short of the 3 s pause threshold with the moves either side.
        /// </summary>
        private const float StepMetres = 0.6f, StepSeconds = 1;

        /// <summary>
        /// How far the User turns Chart 01 by its anchor, in degrees about the vertical, negative to the left, away
        /// from Chart 02, and how long the turn takes.
        /// </summary>
        private const float TurnDegrees = -30, TurnSeconds = 1;

        /// <summary>
        /// How long the ray takes to sweep over Marks from one read to the next, too fast to rest on any the 0.8 s a
        /// Dwell takes.
        /// </summary>
        private const float SweepSeconds = 0.5f;

        /// <summary>
        /// How long the ray takes to sweep to each read as the User slows down after turning Chart 01: long enough
        /// that the last two gaps between Dwells are more than twice those before, the Pace Facts' Slowing, and still
        /// too fast to rest on any Mark it passes for a Dwell.
        /// </summary>
        private const float SlowSweepSeconds = 1.5f;

        /// <summary>
        /// How long the ray takes to sweep over a bar's neighbours on Chart 02 and back onto it, to read it again: too
        /// fast to rest on any bar for a Dwell, and slow enough that this gap, like the slow sweep's before it, is more
        /// than twice the first gap on Chart 02, the Pace Facts' Slowing.
        /// </summary>
        private const float CompareSweepSeconds = 2;

        /// <summary>
        /// How long the ray takes, in beat 3, to sweep over Marks as the head turns from one Chart to another with it,
        /// and to sweep over a Chart's Marks while the head holds: never resting on any Mark for a Dwell, and keeping
        /// each gap between actions short of the 3 s pause threshold while the User reads nothing. The head stays on
        /// each Chart past the 1.5 s a Chart Visit takes to start.
        /// </summary>
        private const float TurnSweepSeconds = 1.2f, SkimSeconds = 1.5f;

        /// <summary>
        /// How long the ray rests on a Mark it reads: past the Dwell threshold and long enough to read the tooltip on
        /// video, and short of the 3 s pause threshold, past which a hover still going is a pause.
        /// </summary>
        private const float DwellSeconds = 2;

        /// <summary>
        /// How far the head sways each way while the User holds still, in degrees, and how long one sway side to side
        /// takes: slight and slow, and never far enough to face another Chart.
        /// </summary>
        private const float SwayDegrees = 1.5f, SwaySeconds = 5;

        /// <summary>How long the User takes to read an Offer Card once it shows, before pressing A or B.</summary>
        private const float ReadingTheCardSeconds = 5;

        /// <summary>
        /// How long the User looks at a Finding once it shows, before acting on it: holding still makes no moment, as
        /// the pause before the Card has reported.
        /// </summary>
        private const float ReadingTheFindingSeconds = 2.5f;

        /// <summary>How long the User holds still after the story, short of the 3 s pause threshold.</summary>
        private const float AfterTheStorySeconds = 1;

        // ---- The test ----

        /// <summary>The demo's test category, which <see cref="KeptSessions"/> leaves alone too.</summary>
        public const string DemoCategory = "Demo";

        private const string OnlyWhenAskedFor = "The demo runs only when asked for, by -testCategory " + DemoCategory +
            ", with the sidecar and model server running";

        /// <summary>The environment variable naming the recordings root: compose's own, in <c>.env</c>.</summary>
        public const string RecordingsVariable = "RECORDINGS";

        /// <summary>
        /// The most a take may run, in milliseconds: the script with the model's latency, well past Unity's default
        /// of 3 minutes.
        /// </summary>
        private const int MostATakeRuns = 15 * 60 * 1000;

        /// <summary>
        /// How far the video's length may be from the session's before the video is taken as having failed: a second,
        /// or a tenth of the session, whichever is more.
        /// </summary>
        private static double LengthTolerance(double seconds) => Math.Max(1, seconds / 10);

        /// <summary>
        /// The folder whose <c>demo</c> folder holds the takes: <c>RECORDINGS</c>, the folder the sidecar's container
        /// is given (README, "The model server"), or the Space's own default, <c>Recordings/</c>.
        /// </summary>
        public static string RecordingsRoot
        {
            get
            {
                var value = Environment.GetEnvironmentVariable(RecordingsVariable);
                return Path.GetFullPath(string.IsNullOrWhiteSpace(value) ? SpaceLaunch.DefaultRecordings : value.Trim());
            }
        }

        /// <summary>The take's folder, which stays: a new one in <c>demo</c>, named for when it began, in UTC.</summary>
        protected override string NewKeptRecordings()
        {
            var name = DateTime.UtcNow.ToString("yyyy-MM-dd'T'HH-mm-ss'Z'", CultureInfo.InvariantCulture);
            var folder = Path.Combine(RecordingsRoot, "demo", name);
            Directory.CreateDirectory(folder);
            return folder;
        }

        /// <summary>The take's video's name in its folder.</summary>
        public const string VideoFile = "view.mp4";

        private DemoRecorder _recorder;

        /// <summary>Whether <see cref="StopXR"/> stopped the XR the editor's play mode started.</summary>
        private bool _stoppedXR;

        private static XRManagerSettings XRManager =>
            XRGeneralSettings.Instance != null ? XRGeneralSettings.Instance.Manager : null;

        /// <summary>
        /// Stops any XR the editor's play mode started, so the Game view, which the take records, shows the head
        /// camera's own view: with no headset OpenXR doesn't start, but with one on Quest Link the Game view would show
        /// the eyes' mirror.
        /// </summary>
        [OneTimeSetUp]
        public void StopXR()
        {
            var manager = XRManager;
            if (manager == null || manager.activeLoader == null) return;
            manager.StopSubsystems();
            manager.DeinitializeLoader();
            _stoppedXR = true;
        }

        /// <summary>
        /// Starts the XR <see cref="StopXR"/> stopped again, so a test run after the demo in the same play mode finds
        /// the headset as the editor left it.
        /// </summary>
        [OneTimeTearDown]
        public void StartXRAgain()
        {
            if (!_stoppedXR) return;
            _stoppedXR = false;
            var manager = XRManager;
            manager.InitializeLoaderSync();
            if (manager.activeLoader != null) manager.StartSubsystems();
        }

        /// <summary>
        /// Stops recording a take the test left before its script ended, so its video is written out, and removes the
        /// take's folder if the test was ignored before the Space opened, leaving it empty.
        /// </summary>
        protected override void AfterTheSpaceCloses()
        {
            _recorder?.Stop();
            _recorder = null;
            if (!Directory.EnumerateFileSystemEntries(Recordings).Any()) Directory.Delete(Recordings);
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category(DemoCategory), Timeout(MostATakeRuns)]
        public IEnumerator ATake_OfTheScriptedUser_InTheIrisSpace_IsRecordedFromTheirView()
        {
            var served = ModelsServed_OrIgnore();
            var data = Path.Combine(Application.streamingAssetsPath, "DxRData");
            if (!File.Exists(Path.Combine(data, "Iris.csv")))
                Assert.Ignore("Iris.csv isn't in " + data + " (README, \"Datasets and Specs\").");
            // On the real clock: no HandClock.
            yield return TestSpace.Open(data, Path.Combine(Application.streamingAssetsPath, "DxRSpecs"), Recordings,
                clock: null, "--dataset", "Iris", "--condition", "proactive", "--sidecar", SidecarUrl);
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
            Assert.That(Events().OfType<ChartFaced>(), Is.Not.Empty,
                "the Iris Space didn't open in " + Recordings + ": the sidecar takes only sessions in the folder " +
                "its container is given, so set " + RecordingsVariable + " to it, as in .env");
            var charts = ChartsLeftToRight();
            Assert.That(charts, Has.Length.EqualTo(3), "the Iris Space's Charts");
            _motion = new SmoothMotion(Rig, SwayDegrees, SwaySeconds);
            yield return _motion.RestBothRays();

            _recorder = DemoRecorder.Start(Path.Combine(Recordings, VideoFile));

            // Only the right ray points at Marks. Every hover starting or ending is an action, so the ray sweeping over
            // Marks keeps each gap between actions short of the 3 s pause threshold, and so is each Dwell, but for the
            // pause beat 1 means to make. Once a moment has fired, holding still makes no other until the next action.

            // Beat 1. The User gets their bearings with a quick sweep along the arc, the ray running over the Marks:
            // from Chart 02, which they face as the Space opens, to Chart 03 and back across to Chart 01, too briefly on
            // each Chart to make a Chart Visit, ending on Chart 01.
            yield return _motion.SweepRayAlong(Hand.Right, GlanceSeconds,
                Marks(charts[1], 120, 75).Concat(Marks(charts[2], 110, 60)).ToArray(), MiddleOfChart(charts[2]));
            yield return _motion.SweepRayAlong(Hand.Right, ArcSweepSeconds,
                Marks(charts[2], 15).Concat(Marks(charts[1], 140, 80, 20)).Concat(Marks(charts[0], 130, 70, 30))
                    .ToArray(), MiddleOfChart(charts[0]));
            // They lower the ray and step in toward Chart 01, the 3D scatter of petals and sepals, and read a Mark from
            // each colour cluster, the ray sweeping over Marks between reads.
            yield return _motion.RestRay(Hand.Right);
            yield return _motion.StepToward(MiddleOfChart(charts[0]), StepMetres, StepSeconds);
            foreach (var read in ColourClusterReads) yield return SweepAndRead(charts[0], read);
            // They grab Chart 01 by its anchor and turn it to see its depth (ADR 0002); each read after finds the
            // Chart's Marks where they are then.
            yield return _motion.GrabAndTurn(Hand.Right, MiddleOfAnchor(charts[0]), TurnDegrees, TurnSeconds);
            // Then they slow down: two more reads where versicolor and virginica meet, the ray sweeping slower between
            // them, so the Pace Facts call the pace Slowing (ADR 0010), and then hold still: a pause moment in the Chart
            // Visit they read in, and an Offer Card above Chart 01, which they read and accept with A.
            foreach (var read in SlowerReads) yield return SweepAndRead(charts[0], read, SlowSweepSeconds);
            // They watch the Card's lines give the agent's steps, and its Finding show below Chart 01, and act on it,
            // reading a Mark from each Species on the petal axes.
            yield return AcceptTheNextCard(CardsSoFar(), charts[0], PetalAxesReads);

            // Beat 2. Wondering whether sepals separate the Species too, the User turns from Chart 01, from where they
            // stand, to Chart 02, the sepal width bars, and reads a setosa bar and a versicolor bar, then, slower, a tall
            // virginica bar; they sweep the ray over its neighbours to compare, too fast for a Dwell on any, and read it
            // again: a reread_row moment, its last two gaps between Dwells more than twice the first, so the Pace Facts
            // call the pace Slowing. Its Offer Card shows above Chart 02, and they accept it with A and act on its
            // Finding, reading a bar of each Species in turn.
            // Chart 02's middle before its Finding hangs below it, which the box around what it draws then takes in.
            var middleOf02 = MiddleOfChart(charts[1]);
            yield return _motion.TurnHeadTo(middleOf02);
            foreach (var read in SepalWidthReads) yield return SweepAndRead(charts[1], read);
            yield return SweepAndRead(charts[1], (BarsOnTheWay, RereadBar), SlowSweepSeconds);
            var cards = CardsSoFar();
            yield return SweepAndRead(charts[1], (NeighbouringBars, RereadBar), CompareSweepSeconds);
            yield return AcceptTheNextCard(cards, charts[1], SepalWidthFollowUpReads);

            // Beat 3. With a Finding on each, the User looks back at Chart 01's Finding to compare, the ray sweeping
            // over its Marks, and back to Chart 02, sweeping over its bars, reading none. Then they glance at Chart 03,
            // the heatmap, a longer turn, sweeping the ray over its cells without resting on any for a Dwell, as it has
            // no Species colour, and turn back to Chart 02: a returned_to_chart moment, as no row was read since their
            // last Chart Visit to Chart 02 began. (A return is checked against the Visit's start, so the look back at
            // Chart 01 ends the Visit they read Chart 02 in, and the one after it reads nothing.) Its Offer Card shows
            // above Chart 02; they read it and decline it with B, and it goes at once. They read a bar or two on their
            // own: a row read before is a reread only with no new row read since, so neither read sets off a moment.
            cards = CardsSoFar();
            yield return _motion.SweepRayAlong(Hand.Right, TurnSweepSeconds, Marks(charts[0], 75, 25, 120),
                FindingOn(charts[0]));
            yield return _motion.SweepRayAlong(Hand.Right, SkimSeconds, Marks(charts[0], 130, 60, 15));
            yield return _motion.SweepRayAlong(Hand.Right, TurnSweepSeconds, Marks(charts[1], 40, 75, 110), middleOf02);
            yield return _motion.SweepRayAlong(Hand.Right, SkimSeconds, Marks(charts[1], 130, 95, 55, 10));
            yield return _motion.SweepRayAlong(Hand.Right, TurnSweepSeconds,
                Marks(charts[1], 60, 140).Concat(Marks(charts[2], 0, 50)).ToArray(), MiddleOfChart(charts[2]));
            yield return _motion.SweepRayAlong(Hand.Right, SkimSeconds, Marks(charts[2], 100, 149, 75));
            yield return _motion.SweepRayAlong(Hand.Right, SkimSeconds, Marks(charts[2], 25, 130, 60));
            yield return _motion.RestRay(Hand.Right);
            yield return _motion.TurnHeadTo(middleOf02);
            yield return ReadTheNextCard(cards);
            yield return PressAndRelease(TouchButton.B);
            foreach (var read in ClosingReads) yield return SweepAndRead(charts[1], read);
            yield return _motion.RestRay(Hand.Right);
            yield return _motion.Sway(AfterTheStorySeconds);

            _recorder.Stop();
            // The session ends with the take, so its own length is logged.
            yield return Close();

            var take = new Take(Events(), SidecarLog(Recordings));
            Debug.Log(Summary(take.Events, take.Lines));
            AssertTheSessionCallsTheModelServed(SessionFolder, "proactive", served);
            // Unplanned Cards first, so a Card the story didn't plan is named, not blamed on the beat it came in.
            take.AssertEveryCardAnswered();
            take.AssertNoOtherOfferShown();
            take.AssertThePlannedCards();
            take.AssertEveryOfferCheckPassed();
            take.AssertTheVideoHoldsTheSession(_recorder.Video);
        }

        // ---- The script ----

        /// <summary>
        /// The User's reads on Chart 01 in beat 1, each the row read and the rows whose Marks the ray sweeps over on its
        /// way there: a setosa, a versicolor and a virginica, one from each colour cluster.
        /// </summary>
        private static readonly (int[] Over, int Row)[] ColourClusterReads =
        {
            (new[] { 70, 30 }, 10),
            (new[] { 25, 75 }, 98),
            (new[] { 85, 120 }, 102),
        };

        /// <summary>
        /// The User's reads on Chart 01 as they slow down after turning it: a versicolor and a virginica where the two
        /// clusters meet, rows no other read reads.
        /// </summary>
        private static readonly (int[] Over, int Row)[] SlowerReads =
        {
            (new[] { 66, 86 }, 77),
            (new[] { 123, 127, 138 }, 133),
        };

        /// <summary>
        /// The User's reads on Chart 01, whose x and y are petal length and width, acting on beat 1's Finding: a Mark
        /// of each Species in turn, each row read once and by no other read, as many as the accepted Card stays up
        /// for.
        /// </summary>
        private static readonly (int[] Over, int Row)[] PetalAxesReads =
        {
            (new[] { 70, 30 }, 0),
            (new[] { 20, 80 }, 60),
            (new[] { 95, 130 }, 110),
            (new[] { 90, 45 }, 40),
            (new[] { 35, 65 }, 90),
            (new[] { 98, 125 }, 140),
            (new[] { 105, 55 }, 5),
            (new[] { 15, 85 }, 55),
            (new[] { 92, 135 }, 118),
        };

        /// <summary>
        /// The User's first reads on Chart 02, whose bars give each row's sepal width in row order: a setosa and a
        /// versicolor, rows no read in beat 1 reads, so neither is a reread.
        /// </summary>
        private static readonly (int[] Over, int Row)[] SepalWidthReads =
        {
            (new[] { 26, 29 }, 32),
            (new[] { 45, 57 }, 68),
        };

        /// <summary>The bar on Chart 02 the User reads twice in beat 2: a virginica as tall as many setosa bars.</summary>
        private const int RereadBar = 117;

        /// <summary>The bars the ray sweeps over on its way to <see cref="RereadBar"/> the first time.</summary>
        private static readonly int[] BarsOnTheWay = { 80, 95, 108 };

        /// <summary>
        /// <see cref="RereadBar"/>'s neighbours, which the ray sweeps over, either side, between its two reads.
        /// </summary>
        private static readonly int[] NeighbouringBars = { 118, 119, 116, 115 };

        /// <summary>
        /// The User's reads on Chart 02 acting on beat 2's Finding: a bar of each Species in turn, each row read once and
        /// by no read before, as many as the accepted Card stays up for.
        /// </summary>
        private static readonly (int[] Over, int Row)[] SepalWidthFollowUpReads =
        {
            (new[] { 90, 50 }, 20),
            (new[] { 35, 55 }, 64),
            (new[] { 95, 115 }, 125),
            (new[] { 100, 60 }, 45),
            (new[] { 50, 75 }, 85),
            (new[] { 120, 135 }, 145),
            (new[] { 100, 50 }, 28),
            (new[] { 40, 65 }, 72),
            (new[] { 95, 100 }, 105),
        };

        /// <summary>
        /// The User's reads on Chart 02 after declining beat 3's Offer Card, on their own: a setosa bar and a virginica
        /// bar, rows no read before reads.
        /// </summary>
        private static readonly (int[] Over, int Row)[] ClosingReads =
        {
            (new[] { 30, 20 }, 12),
            (new[] { 70, 110 }, 137),
        };

        /// <summary>The User's moves; set as the test starts.</summary>
        private SmoothMotion _motion;

        /// <summary>The Marks of <paramref name="rows"/> on <paramref name="chart"/>, where they are now.</summary>
        private static Vector3[] Marks(GameObject chart, params int[] rows) =>
            rows.Select(row => MarkOn(chart, row)).ToArray();

        /// <summary>The middle of the note of the first Finding on <paramref name="chart"/>; its middle with none.</summary>
        private static Vector3 FindingOn(GameObject chart) => chart.GetComponentsInChildren<Renderer>()
            .FirstOrDefault(r => r.name == "Finding Panel")?.bounds.center ?? MiddleOfChart(chart);

        /// <summary>
        /// The right ray sweeping over <paramref name="read"/>'s Marks to its row's on <paramref name="chart"/>, over
        /// <paramref name="sweepSeconds"/>, and resting there, the head swaying, long enough for a Dwell.
        /// </summary>
        private IEnumerator SweepAndRead(GameObject chart, (int[] Over, int Row) read,
            float sweepSeconds = SweepSeconds)
        {
            yield return _motion.SweepRayAlong(Hand.Right, sweepSeconds,
                Marks(chart, read.Over).Concat(Marks(chart, read.Row)).ToArray());
            yield return _motion.Sway(DwellSeconds);
        }

        /// <summary>
        /// The User lowers the ray, holds still until the next Offer Card after the <paramref name="seen"/> before it
        /// shows, and reads it.
        /// </summary>
        private IEnumerator ReadTheNextCard(int seen)
        {
            yield return _motion.RestRay(Hand.Right);
            yield return TheNextCardShown(seen);
            yield return _motion.Sway(ReadingTheCardSeconds);
        }

        /// <summary>
        /// The User reads the next Offer Card after the <paramref name="seen"/> before it and accepts it with A, watches
        /// the Card's lines give the agent's steps and its Finding show, and acts on it, reading
        /// <paramref name="followUp"/>'s rows on <paramref name="chart"/> in turn, each once, until the Card has gone,
        /// so the next moment isn't left unasked for a Card showing; then lowers the ray again.
        /// </summary>
        private IEnumerator AcceptTheNextCard(int seen, GameObject chart, (int[] Over, int Row)[] followUp)
        {
            yield return ReadTheNextCard(seen);
            var id = MomentOfCard(seen);
            yield return PressAndRelease(TouchButton.A);
            yield return TheRunEnded(id);
            yield return _motion.Sway(ReadingTheFindingSeconds);
            for (var i = 0; !TheCardGone(id) && i < followUp.Length; i++)
                yield return SweepAndRead(chart, followUp[i]);
            yield return _motion.RestRay(Hand.Right);
        }

        /// <summary>
        /// How long, in real time, the script waits for a moment it means to make: past the 1.5 s a Chart Visit takes
        /// to start and the 3 s pause after it.
        /// </summary>
        private const float MomentPatience = 10;

        /// <summary>How many Offer Cards have shown so far.</summary>
        private int CardsSoFar() => Events().OfType<CardShown>().Count();

        /// <summary>
        /// Waits, in real time, for the next Offer Card after the <paramref name="seen"/> before it, with a live test's
        /// patience for the model: the Card the story's next answer is to.
        /// </summary>
        private IEnumerator TheNextCardShown(int seen) =>
            Until(() => CardsSoFar() > seen, MomentPatience + ModelPatience);

        /// <summary>The moment of the first Card shown after the <paramref name="seen"/> before it; null when there's none.</summary>
        private string MomentOfCard(int seen) => Events().OfType<CardShown>().Skip(seen).FirstOrDefault()?.Moment;

        /// <summary>
        /// Waits, in real time, for the agent's run on <paramref name="moment"/>'s offer to end, in a Finding or not,
        /// with a live test's patience for each of its steps; or for nothing, when that moment showed no Card, or its
        /// Card has gone.
        /// </summary>
        private IEnumerator TheRunEnded(string moment) => Until(() =>
        {
            var events = Events();
            return !events.OfType<CardShown>().Any(s => s.Moment == moment) || events.Any(e =>
                e is FindingShown f && f.Moment == moment || e is AgentUnfinished u && u.Moment == moment ||
                e is AgentStopped stopped && stopped.Moment == moment || e is CardGone g && g.Moment == moment);
        }, AgentRun.MostSteps * ModelPatience);

        /// <summary>
        /// Whether <paramref name="moment"/>'s Card has gone, as it fades <see cref="CardLifecycle.FadeSeconds"/> after
        /// the agent's run; or never showed.
        /// </summary>
        private bool TheCardGone(string moment)
        {
            var events = Events();
            return !events.OfType<CardShown>().Any(s => s.Moment == moment) ||
                   events.OfType<CardGone>().Any(g => g.Moment == moment);
        }

        /// <summary>
        /// How often, in real time, a wait reads the session's events again: each read parses the whole of
        /// <c>events.jsonl</c>, which, read every frame, would cost the Recorder frames.
        /// </summary>
        private const float PollSeconds = 0.25f;

        /// <summary>
        /// Waits, in real time, the head swaying, until <paramref name="done"/>, asking every
        /// <see cref="PollSeconds"/>, or for <paramref name="seconds"/>.
        /// </summary>
        private IEnumerator Until(Func<bool> done, float seconds)
        {
            var deadline = Time.realtimeSinceStartup + seconds;
            while (!done() && Time.realtimeSinceStartup < deadline) yield return _motion.Sway(PollSeconds);
        }

        // ---- The take checks: the story's shape, from the session's own records ----

        /// <summary>Chart 01's Spec file: the 3D scatter of petals and sepals, on the left.</summary>
        private const string Chart01 = "01-petals-sepals-3d.json";

        /// <summary>Chart 02's Spec file: the sepal width bars, in the middle.</summary>
        private const string Chart02 = "02-sepal-width-bars.json";

        /// <summary>
        /// The Offer Cards the story plans, in order, one a beat: the Chart each shows above and whether the User
        /// accepts it with A or declines it with B.
        /// </summary>
        private static readonly (string Chart, bool Accepted)[] PlannedCards =
        {
            (Chart01, true),
            (Chart02, true),
            (Chart02, false),
        };

        /// <summary>How many beats the story has, each showing one Offer Card.</summary>
        private static int Beats => PlannedCards.Length;

        /// <summary>
        /// The ended session's own records, <c>events.jsonl</c>'s events and the sidecar's <c>triggers.jsonl</c>, and
        /// the checks of the take on them.
        /// </summary>
        private sealed class Take
        {
            public SessionEvent[] Events { get; }
            public string[] Lines { get; }

            /// <summary>Each Offer Card shown, in order.</summary>
            private readonly CardShown[] _cards;

            public Take(SessionEvent[] events, string[] lines)
            {
                Events = events;
                Lines = lines;
                _cards = events.OfType<CardShown>().ToArray();
            }

            /// <summary>A failed check's message, naming the beat it fails in, and every Offer Card shown.</summary>
            private string InBeat(int beat, string what) => "beat " + beat + ": " + what + ". " + CardsShown();

            /// <summary>
            /// Each Offer Card shown, in order, as text, for a failed check's message: its moment, the moment's kind, the
            /// Chart it showed above and how it ended, so a Card the story didn't plan shows where it came in.
            /// </summary>
            private string CardsShown() => "Offer Cards shown: " + (_cards.Length == 0
                ? "none"
                : string.Join("; ", _cards.Select(c =>
                    c.Moment + " " + KindOf(c.Moment) + " above " + c.Chart + ", " + HowItEnded(c.Moment))));

            /// <summary><paramref name="moment"/>'s kind, as <c>events.jsonl</c> names it.</summary>
            private string KindOf(string moment)
            {
                var fired = Events.OfType<HelpNeededMoment>().FirstOrDefault(m => m.Id == moment);
                return fired == null ? "(no moment logged)" : HelpNeededMoment.NameOf(fired.Kind);
            }

            /// <summary>How a Card ended that was answered neither with A nor B.</summary>
            private const string Unanswered = "unanswered";

            /// <summary>
            /// How <paramref name="moment"/>'s Card ended: declined, accepted and how the agent's run ended, or neither.
            /// </summary>
            private string HowItEnded(string moment)
            {
                if (Events.OfType<CardDismissed>().Any(d => d.Moment == moment)) return "declined with B";
                if (!Events.OfType<OfferAccepted>().Any(a => a.Moment == moment)) return Unanswered;
                var finding = Events.OfType<FindingShown>().FirstOrDefault(f => f.Moment == moment);
                if (finding != null) return "accepted, its Finding on " + finding.Chart;
                if (Events.OfType<AgentStopped>().Any(a => a.Moment == moment)) return "accepted, its run stopped";
                return Events.OfType<AgentUnfinished>().Any(u => u.Moment == moment)
                    ? "accepted, its run unfinished"
                    : "accepted, its run not ended";
            }

            /// <summary>
            /// Checks every Offer Card shown was answered, with A or B: the script answers only the next Card after an
            /// action meant to set off a moment, so a Card left unanswered is one the story didn't plan, named here.
            /// </summary>
            public void AssertEveryCardAnswered()
            {
                foreach (var card in _cards)
                    Assert.That(HowItEnded(card.Moment), Is.Not.EqualTo(Unanswered), card.Moment + "'s Offer Card, for " +
                        "a " + KindOf(card.Moment) + " moment above " + card.Chart + ", was answered neither with A " +
                        "nor B: it showed while the script waited for no Card, so the story didn't plan it, or after " +
                        "the script stopped waiting for it. " + CardsShown());
            }

            /// <summary>
            /// Checks each of <see cref="PlannedCards"/> against the Card shown in its place, in the order Cards were
            /// shown: shown as planned (<see cref="AssertTheOfferShown"/>), then accepted or declined as planned.
            /// </summary>
            public void AssertThePlannedCards()
            {
                for (var beat = 1; beat <= Beats; beat++)
                {
                    var (chart, accepted) = PlannedCards[beat - 1];
                    var shown = AssertTheOfferShown(beat, chart);
                    if (accepted) AssertAccepted(beat, shown);
                    else AssertDeclined(beat, shown);
                }
            }

            /// <summary>
            /// Checks beat <paramref name="beat"/>'s Offer Card, the beat's own in the order Cards were shown: it showed
            /// above <paramref name="chart"/>, as the User faced it, and the sidecar logged it as the offer it made for
            /// its moment (<see cref="AssertEveryOfferCheckPassed"/> checks its offer checks). Its moment's kind isn't
            /// checked.
            /// </summary>
            /// <returns>The Card shown.</returns>
            private CardShown AssertTheOfferShown(int beat, string chart)
            {
                Assert.That(_cards, Has.Length.AtLeast(beat), InBeat(beat, "no Offer Card was shown above " + chart +
                    ": only " + _cards.Length + " Card(s) were shown in the take: " + Timeline(Events)));
                var shown = _cards[beat - 1];
                var id = shown.Moment;
                Assert.That(shown.Chart, Is.EqualTo(chart), InBeat(beat, id + "'s Offer Card showed above " +
                    shown.Chart + ", not " + chart));
                var faced = Events.Take(Array.IndexOf(Events, shown)).OfType<ChartFaced>().LastOrDefault()?.Chart;
                Assert.That(faced, Is.EqualTo(chart), InBeat(beat, id + "'s Offer Card showed above " + shown.Chart +
                    " as the User faced " + (faced ?? "no Chart") + ", not " + chart));
                var line = MomentLine(Lines, id);
                Assert.That(line, Is.Not.Null, InBeat(beat, "the sidecar's triggers.jsonl has no line for " + id));
                Assert.That(Unquote(Member(Member(line, "card"), "card_text")), Is.EqualTo(shown.Card.Text),
                    InBeat(beat, "the offer the sidecar logged for " + id + " isn't the Offer Card shown"));
                return shown;
            }

            /// <summary>Checks the User declined <paramref name="shown"/> with B: it was dismissed, not accepted.</summary>
            private void AssertDeclined(int beat, CardShown shown)
            {
                var id = shown.Moment;
                Assert.That(Events.OfType<OfferAccepted>().Where(a => a.Moment == id), Is.Empty,
                    InBeat(beat, id + "'s Offer Card was accepted, but the User was to decline it"));
                Assert.That(Events.OfType<CardDismissed>().Where(d => d.Moment == id), Is.Not.Empty,
                    InBeat(beat, id + "'s Offer Card wasn't dismissed with B: " + Timeline(Events)));
            }

            /// <summary>
            /// Checks the User accepted <paramref name="shown"/> with A and the agent's run on it ended in a Finding
            /// shown on the Chart the Card was above: not dismissed, nor stopped, nor ended unfinished.
            /// </summary>
            private void AssertAccepted(int beat, CardShown shown)
            {
                var id = shown.Moment;
                Assert.That(Events.OfType<OfferAccepted>().Where(a => a.Moment == id), Is.Not.Empty,
                    InBeat(beat, id + "'s Offer Card wasn't accepted with A: " + Timeline(Events)));
                Assert.That(Events.OfType<AgentStopped>().Where(s => s.Moment == id), Is.Empty,
                    InBeat(beat, "the agent's run on " + id + "'s offer was stopped with B, but the User was to let " +
                                 "it end"));
                var unfinished = Events.OfType<AgentUnfinished>().FirstOrDefault(u => u.Moment == id);
                Assert.That(unfinished, Is.Null, InBeat(beat, "the agent's run on " + id + "'s offer ended with no " +
                    "Finding, at " + unfinished?.Step + ": " + unfinished?.Reason));
                var finding = Events.OfType<FindingShown>().FirstOrDefault(f => f.Moment == id);
                Assert.That(finding, Is.Not.Null, InBeat(beat, "no Finding was shown for " + id + "'s offer by the " +
                    "time the script ended: " + Timeline(Events)));
                Assert.That(finding.Chart, Is.EqualTo(shown.Chart), InBeat(beat, id + "'s Finding was shown on " +
                    finding.Chart + ", not " + shown.Chart + ", the Chart its Offer Card was above"));
            }

            /// <summary>
            /// Checks every offer the sidecar logged in <c>triggers.jsonl</c>, for the beats' moments and any other,
            /// had its offer checks run and passed every one, so no offer it flagged is in the take, shown or not.
            /// </summary>
            public void AssertEveryOfferCheckPassed()
            {
                foreach (var line in Lines.Where(l => Member(l, "moment") != null))
                {
                    var id = Unquote(Member(line, "moment"));
                    var beat = Array.FindIndex(_cards, c => c.Moment == id) + 1;
                    string Where(string what) =>
                        beat >= 1 && beat <= Beats ? InBeat(beat, what) : what + ", in no beat. " + CardsShown();
                    var checks = Items(Member(line, "checks")).ToArray();
                    // A moment the model was silent at, or whose answer couldn't be read, has no offer to check.
                    Assert.That(checks.Length > 0 || Member(line, "card") == "null", Is.True,
                        Where("the sidecar ran no offer checks on " + id + "'s offer"));
                    foreach (var check in checks)
                        Assert.That(Member(check, "passed"), Is.EqualTo("true"),
                            Where(id + "'s offer failed the " + Unquote(Member(check, "check")) + " check"));
                }
            }

            /// <summary>
            /// Checks no more Offer Cards were shown than the story plans: a moment that fired while a Card showed or
            /// the agent ran, and so showed none, isn't counted.
            /// </summary>
            public void AssertNoOtherOfferShown()
            {
                Assert.That(_cards, Has.Length.AtMost(Beats), _cards.Length + " Offer Cards were shown, but the story " +
                    "plans " + Beats + ". " + CardsShown() + ". " + Timeline(Events));
            }

            /// <summary>
            /// Checks the take's <paramref name="video"/> was written out, at <see cref="DemoRecorder.Width"/> x
            /// <see cref="DemoRecorder.Height"/>, and is about as long as the session ran, from the Space opening to
            /// the session ending, on its real clock: a video much shorter means frames the editor couldn't render in
            /// time.
            /// </summary>
            public void AssertTheVideoHoldsTheSession(string video)
            {
                var ended = Events.OfType<SessionEnded>().LastOrDefault();
                Assert.That(ended, Is.Not.Null, "the session didn't end with the take");
                var session = ended.SessionTime - Events.OfType<SpaceOpened>().First().SessionTime;
                Assert.That(File.Exists(video), Is.True, "the take has no video: " + video + " is missing");
                var (seconds, width, height) = DemoRecorder.Probe(video);
                Debug.Log("The session ran " + session.ToString("0.0") + " s; its video, " + video + ", is " +
                          seconds.ToString("0.0") + " s at " + width + "x" + height + ".");
                Assert.That((width, height), Is.EqualTo((DemoRecorder.Width, DemoRecorder.Height)), "the video's frame");
                Assert.That(seconds, Is.EqualTo(session).Within(LengthTolerance(session)),
                    "the video is " + seconds.ToString("0.0") + " s long, but the session ran " +
                    session.ToString("0.0") + " s: the editor didn't render " + DemoRecorder.FramesPerSecond +
                    " frames a second, or the recording stopped");
            }
        }
    }
}
