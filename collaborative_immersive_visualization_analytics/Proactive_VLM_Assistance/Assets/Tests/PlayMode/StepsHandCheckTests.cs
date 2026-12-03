using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// A on an offer under <c>--condition proactive</c>, on the simulated rig and the test clock against a
    /// <see cref="FakeSidecar"/>: the agent works in up to three steps, each posted with the run's state once the
    /// Chart Projection the last asked for is saved, its Card showing a line for each, and ends in a Finding that stays
    /// on its Chart, or tells the User it couldn't finish.
    /// </summary>
    /// <remarks>
    /// In the <c>cars</c> Space the User starts facing the middle Chart, <c>C2</c>, so the moment <c>H1</c> falls due at
    /// 4.5 s with nothing done, and its offer shows above that Chart.
    /// </remarks>
    public class StepsHandCheckTests : RigFixture
    {
        private const string Offer =
            "{\"card_text\":\"It seems as if there is a lot to take in. Would you like me to look " +
            "for what stands out?\",\"chart\":\"C2\",\"cited_ids\":[]}";

        private const string Title = "Mostly low horsepower";

        private const string Label = "Most cars seem to sit below about 150 horsepower.";

        private const string AFinding = "{\"title\":\"" + Title + "\",\"label\":\"" + Label + "\",\"cited_ids\":[]}";

        private static string Look(string chart, string side) =>
            "{\"kind\":\"look\",\"chart\":\"" + chart + "\",\"side\":\"" + side + "\"}";

        private FakeSidecar _sidecar;

        /// <summary>What the sidecar answers each step with, by its ID; a model error unless a test says otherwise.</summary>
        private Func<string, (string Action, string Finding, string Reason)> _step;

        [SetUp]
        public void StartTheTestClockAndTheSidecar()
        {
            Clock = new HandClock();
            _step = id => (null, null, "model_error");
            _sidecar = FakeSidecar.AsUnderProactive(moment => (Offer, null), Clock, id => _step(id));
        }

        protected override void AfterTheSpaceCloses()
        {
            _sidecar?.Dispose();
            _sidecar = null;
        }

        private static GameObject Left => ChartsLeftToRight()[0];
        private static GameObject Middle => ChartsLeftToRight()[1];

        /// <summary>An offer showing above the middle Chart, at the first moment.</summary>
        private IEnumerator AnOffer()
        {
            yield return Open("--dataset", "cars", "--condition", "proactive", "--sidecar", _sidecar.Url);
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
            yield return WaitFor(() => Events().OfType<CardShown>().Any());
            Assert.That(ShowingCard(), Is.Not.Null, "no offer shows");
        }

        private IEnumerator PressA()
        {
            yield return PressAndRelease(TouchButton.A);
            yield return null;
        }

        /// <summary>Waits for the run to end, with a Finding or not.</summary>
        private IEnumerator TheRunEnds()
        {
            yield return WaitFor(() => Events().Any(e => e is FindingShown || e is AgentUnfinished));
            yield return null;
        }

        private static GameObject ShowingCard() =>
            Object.FindObjectsOfType<Transform>().Select(t => t.gameObject)
                .SingleOrDefault(g => g.name.StartsWith("Card H", StringComparison.Ordinal));

        /// <summary>What the Card showing reads, its lines joined by spaces.</summary>
        private static string CardText() => ShowingCard().GetComponentInChildren<TextMesh>().text.Replace('\n', ' ');

        private static GameObject[] Annotations() =>
            Object.FindObjectsOfType<Transform>().Select(t => t.gameObject)
                .Where(g => g.name.StartsWith("Finding H", StringComparison.Ordinal)).ToArray();

        // ---- A runs the steps ----

        [UnityTest]
        public IEnumerator A_AcceptsTheOffer_AndTheAgentLooksInVisibleSteps_ThenItsFindingStaysOnTheChart()
        {
            _step = id => id == "H1-S1" ? (Look("C1", "top"), null, null)
                : id == "H1-S2" ? (Look("C2", "side"), null, (string)null)
                : (null, AFinding, null);
            yield return AnOffer();
            var chart = BoundsOf(Middle);

            yield return PressA();
            yield return TheRunEnds();

            var accepted = Events().OfType<OfferAccepted>().Single();
            Assert.That((accepted.Moment, accepted.Chart), Is.EqualTo(("H1", Middle.name)));

            // Each step from one call, posted once the projection the last asked for was saved.
            var steps = _sidecar.Received.Where(r => r.Path == "/step").ToArray();
            Assert.That(steps.Select(s => FakeSidecar.Member(FakeSidecar.Member(s.Body, "step"), "id")),
                Is.EqualTo(new[] { "\"H1-S1\"", "\"H1-S2\"", "\"H1-S3\"" }));
            Assert.That(steps.All(s => s.ProjectionsSavedFirst), Is.True, "a step came before its projections were saved");
            Assert.That(steps[1].Body, Does.Contain(
                "\"projection\":{\"chart\":\"C1\",\"side\":\"top\",\"file\":\"projections/C1-top.jpg\"}"));
            Assert.That(FakeSidecar.Member(steps[0].Body, "trigger"), Is.EqualTo(_sidecar.Moments.Single()),
                "the moment's request, as posted");
            Assert.That(Events().OfType<AgentRequest>().Select(r => (r.Id, r.Url)), Is.EqualTo(new[]
            {
                ("H1", _sidecar.Url + "/moment"), ("H1-S1", _sidecar.Url + "/step"), ("H1-S2", _sidecar.Url + "/step"),
                ("H1-S3", _sidecar.Url + "/step"),
            }));

            var taken = Events().OfType<AgentStepTaken>().ToArray();
            Assert.That(taken.Select(s => s.Line), Is.EqualTo(new[]
            {
                "1. Looked at `01-horsepower-mpg.json` from the top", "2. Looked at this Chart from the side",
                "3. Wrote down what I see",
            }));
            Assert.That(Events().OfType<ProjectionTaken>().Select(p => p.File), Does.Contain("projections/C1-top.jpg"));
            Assert.That(CardText(), Is.EqualTo(string.Join(" ", taken.Select(s => s.Line)) +
                                               " Done: what I see is noted below the Chart."));

            var finding = Events().OfType<FindingShown>().Single();
            Assert.That((finding.Moment, finding.Step, finding.Chart, finding.Title, finding.Label),
                Is.EqualTo(("H1", "H1-S3", Middle.name, Title, Label)));
            Assert.That(finding.Images, Is.EqualTo(new[]
                { "captures/H1.jpg", "projections/C2-front.jpg", "projections/C2-side.jpg", "projections/C1-top.jpg" }));

            // On its Chart, below it, its leader line up to the middle of the Chart's bottom front edge.
            var annotation = Annotations().Single();
            Assert.That(annotation.name, Is.EqualTo("Finding H1-S3"));
            Assert.That(annotation.transform.IsChildOf(Middle.transform), Is.True, "parented to its Chart");
            var texts = annotation.GetComponentsInChildren<TextMesh>().ToDictionary(t => t.name, t => t.text);
            Assert.That(texts["Finding Title"], Is.EqualTo(Title));
            Assert.That(texts["Finding Label"].Replace('\n', ' '), Is.EqualTo(Label));
            var panel = annotation.transform.Find("Finding Note/Finding Panel").GetComponent<Renderer>().bounds;
            Assert.That(panel.max.y, Is.LessThan(chart.min.y), "the Finding never covers its Chart");
            Assert.That(chart.center.x, Is.InRange(panel.min.x, panel.max.x));
            var leader = annotation.GetComponentInChildren<LineRenderer>();
            Assert.That(leader.GetPosition(0).y, Is.EqualTo(panel.max.y).Within(0.002f), "from the note's top");
            Assert.That(leader.GetPosition(1).y, Is.EqualTo(chart.min.y).Within(0.02f), "to the Chart's bottom");
            Assert.That(leader.GetPosition(1).x, Is.EqualTo(chart.center.x).Within(0.02f));
        }

        [UnityTest]
        public IEnumerator TheFindingsTitleAndLabel_AreSeenOnItsNote_FromWhereTheUserStands()
        {
            _step = id => (null, AFinding, null);
            yield return AnOffer();
            yield return PressA();
            yield return TheRunEnds();

            // From the User's eyes, looking down at the note below the Chart, narrowed to the note.
            var annotation = Annotations().Single();
            var texts = annotation.GetComponentsInChildren<TextMesh>().ToDictionary(t => t.name,
                t => t.GetComponent<Renderer>());
            var note = annotation.transform.Find("Finding Note/Finding Panel").GetComponent<Renderer>().bounds;
            var eyes = Camera.main.transform.position;
            int title, label;
            using (var view = new ProbeView(eyes, Quaternion.LookRotation(note.center - eyes), 20, 1200, 800))
            {
                int TextPixels(Renderer text)
                {
                    var corners = CaptureFrame.Corners(text.bounds).Select(view.ToScreen).ToArray();
                    var count = 0;
                    for (var y = (int)corners.Min(c => c.y); y <= (int)corners.Max(c => c.y); y++)
                    for (var x = (int)corners.Min(c => c.x); x <= (int)corners.Max(c => c.x); x++)
                        if (CapturePixels.Matches(view.At(x, y), SpaceColors.Text))
                            count++;
                    return count;
                }

                title = TextPixels(texts["Finding Title"]);
                label = TextPixels(texts["Finding Label"]);
            }

            Assert.That(title, Is.GreaterThan(100), "the title is hidden");
            Assert.That(label, Is.GreaterThan(100), "the label is hidden, where the title shows " + title + " pixels");
        }

        [UnityTest]
        public IEnumerator TheFinding_StaysForTheSession_AfterItsCardFades_AndMovesWithItsChart()
        {
            _step = id => (null, AFinding, null);
            yield return AnOffer();
            yield return PressA();
            yield return TheRunEnds();
            Assert.That(ShowingCard(), Is.Not.Null, "the Card stays to say how the run ended");

            yield return Clock.Pass(15);
            yield return null;

            Assert.That(ShowingCard(), Is.Null);
            Assert.That(Events().OfType<CardFaded>().Single().Moment, Is.EqualTo("H1"));
            var annotation = Annotations().Single();
            var before = annotation.transform.position;
            Middle.transform.position += new Vector3(0.4f, 0, -0.2f);
            yield return null;
            Assert.That(Vector3.Distance(annotation.transform.position, before + new Vector3(0.4f, 0, -0.2f)),
                Is.LessThan(1e-4f));

            yield return Clock.Pass(60);
            Assert.That(Annotations(), Has.Length.EqualTo(1));
        }

        // ---- A turn ----

        private static string Turn(string chart, string side) =>
            "{\"kind\":\"turn\",\"chart\":\"" + chart + "\",\"side\":\"" + side + "\"}";

        /// <summary>The angle across the floor, in degrees, between where a Chart's side faces and the User's head.</summary>
        private static float SideOffTheHead(Transform chart, Vector3 middle)
        {
            var toHead = Camera.main.transform.position - middle;
            return Vector3.Angle(Vector3.ProjectOnPlane(chart.right, Vector3.up),
                Vector3.ProjectOnPlane(toHead, Vector3.up));
        }

        [UnityTest]
        public IEnumerator ATurn_TurnsTheChartSmoothlyAboutItsMiddle_TillItsSideFacesTheUser_AndItsFindingTurnsWithIt()
        {
            _step = id => (Turn("C2", "side"), AFinding, null);
            yield return AnOffer();
            var chart = Middle.transform;
            // The middle of the box around what it draws, in its own frame, which it turns about.
            var (min, max) = HeadTracker.Box(Middle);
            var ownMiddle = (min + max) / 2;
            var middle = chart.position + chart.rotation * ownMiddle;
            var start = chart.rotation;
            Assert.That(SideOffTheHead(chart, middle), Is.GreaterThan(45), "the side already faces the User");

            yield return PressA();
            yield return WaitFor(() => Annotations().Any());
            var annotation = Annotations().Single();
            var leader = annotation.GetComponentInChildren<LineRenderer>();
            var leaderEnd = chart.InverseTransformPoint(leader.GetPosition(1));
            var noteOnTheChart = annotation.transform.localPosition;

            // Smoothly: turned a little further each frame, over many frames, never jumping there.
            var turned = new List<float>();
            var deadline = Time.realtimeSinceStartup + Patience;
            while (!Events().OfType<ChartTurned>().Any() && Time.realtimeSinceStartup < deadline)
            {
                turned.Add(Quaternion.Angle(start, chart.rotation));
                yield return null;
            }

            var done = Events().OfType<ChartTurned>().Single();
            Assert.That((done.Moment, done.Step, done.Chart, done.Side, done.CutShort),
                Is.EqualTo(("H1", "H1-S1", Middle.name, ProjectionSide.Side, false)));
            Assert.That(done.Degrees, Is.EqualTo(90).Within(20), "about a quarter turn, the User facing its front");
            Assert.That(turned.Count(a => a > 2 && a < Mathf.Abs((float)done.Degrees) - 2), Is.GreaterThan(5),
                "frames midway through the turn");
            for (var i = 1; i < turned.Count; i++)
                Assert.That(turned[i], Is.GreaterThanOrEqualTo(turned[i - 1] - 0.01f), "the turn went back on itself");
            Assert.That(turned.Zip(turned.Skip(1), (a, b) => b - a).Max(), Is.LessThan(45), "a jump in the turn");

            // About the vertical through its middle, which stays where it was, until its side faces the User.
            Assert.That(Vector3.Angle(chart.up, Vector3.up), Is.LessThan(0.5f), "the Chart tipped");
            var middleNow = chart.position + chart.rotation * ownMiddle;
            Assert.That(Vector3.Distance(middleNow, middle), Is.LessThan(0.005f), "the Chart's middle moved");
            Assert.That(SideOffTheHead(chart, middleNow), Is.LessThan(0.5f));
            var logged = new Quaternion((float)done.Pose.Qx, (float)done.Pose.Qy, (float)done.Pose.Qz,
                (float)done.Pose.Qw);
            Assert.That(Quaternion.Angle(logged, chart.rotation), Is.LessThan(0.05f), "the pose logged");

            // The Finding stays attached, its leader line still to the same point on the Chart, turned to the User.
            Assert.That(annotation.transform.IsChildOf(chart), Is.True);
            Assert.That(Vector3.Distance(annotation.transform.localPosition, noteOnTheChart), Is.LessThan(1e-4f));
            yield return null;
            Assert.That(Vector3.Distance(chart.InverseTransformPoint(leader.GetPosition(1)), leaderEnd),
                Is.LessThan(1e-3f));
            var note = annotation.transform.Find("Finding Note");
            var away = Vector3.ProjectOnPlane(note.position - Camera.main.transform.position, Vector3.up);
            Assert.That(Vector3.Angle(note.forward, away), Is.LessThan(1), "the note faces the User");

            // And it stays turned.
            var turnedTo = chart.rotation;
            yield return Clock.Pass(20);
            for (var frame = 0; frame < 30; frame++) yield return null;
            Assert.That(Quaternion.Angle(chart.rotation, turnedTo), Is.LessThan(0.01f));
            Assert.That(Events().OfType<ChartTurned>().Count(), Is.EqualTo(1));
        }

        [UnityTest]
        public IEnumerator TheUserMovingAChartMidTurn_StopsTheTurnThere_AndTheChartStaysWhereTheyLeftIt()
        {
            _step = id => id == "H1-S1" ? (Turn("C2", "side"), null, null) : (null, AFinding, (string)null);
            yield return AnOffer();
            var chart = Middle.transform;
            var start = chart.rotation;

            yield return PressA();
            yield return WaitFor(() => Quaternion.Angle(start, chart.rotation) > 5);
            Assert.That(Quaternion.Angle(start, chart.rotation), Is.InRange(5, 60), "not caught mid-turn");
            chart.position += new Vector3(0.3f, 0, -0.1f);
            var left = (chart.position, chart.rotation);
            yield return WaitFor(() => Events().OfType<ChartTurned>().Any());
            for (var frame = 0; frame < 30; frame++) yield return null;

            var cut = Events().OfType<ChartTurned>().Single();
            Assert.That((cut.Step, cut.CutShort), Is.EqualTo(("H1-S1", true)));
            Assert.That(Vector3.Distance(chart.position, left.position), Is.LessThan(1e-5f), "the turn moved it on");
            Assert.That(Quaternion.Angle(chart.rotation, left.rotation), Is.LessThan(0.01f), "the turn turned it on");
            // The run went on to its Finding without waiting for the turn.
            yield return TheRunEnds();
            Assert.That(Events().OfType<AgentStepTaken>().Select(s => s.Line), Is.EqualTo(new[]
                { "1. Turned this Chart to show you its side", "2. Wrote down what I see" }));
        }

        [UnityTest]
        public IEnumerator NoMomentAsksForAnOffer_WhileTheAgentWorks()
        {
            yield return AnOffer();
            // The first step's answer is held back while the User reads a row and pauses.
            _sidecar.Delay = 30;
            yield return PressA();
            yield return WaitFor(() => _sidecar.Steps.Length > 0);

            yield return Dwell(Hand.Right, Middle, 3);
            yield return Clock.Pass(3.5);
            yield return WaitFor(() => Events().OfType<CardSuppressed>().Any());

            Assert.That(Events().OfType<HelpNeededMoment>().Count(), Is.GreaterThan(1));
            Assert.That(_sidecar.Moments, Has.Length.EqualTo(1), "only the first moment asked the model");
            var silent = Events().OfType<CardSuppressed>().Single();
            Assert.That((silent.Moment, silent.Reason), Is.EqualTo(("H2", "agent_running")));
            Assert.That(CardText(), Is.EqualTo("Working on it: step 1 of 3…"));
        }

        [UnityTest]
        public IEnumerator AStepThatFails_TellsTheUserTheAgentCouldntFinish_AndNoFindingShows()
        {
            yield return AnOffer();
            yield return PressA();
            yield return TheRunEnds();

            var unfinished = Events().OfType<AgentUnfinished>().Single();
            Assert.That((unfinished.Moment, unfinished.Step, unfinished.Reason),
                Is.EqualTo(("H1", "H1-S1", "model_error")));
            Assert.That(_sidecar.Steps, Has.Length.EqualTo(1), "no step after one that failed");
            Assert.That(CardText(), Is.EqualTo("Sorry, I couldn't finish."));
            Assert.That(Annotations(), Is.Empty);
            Assert.That(Events().OfType<FindingShown>(), Is.Empty);
        }

        [UnityTest]
        public IEnumerator AThirdStepWithNoFinding_TellsTheUserTheAgentCouldntFinish()
        {
            _step = id => (null, null, null);
            yield return AnOffer();
            yield return PressA();
            yield return TheRunEnds();

            Assert.That(_sidecar.Steps, Has.Length.EqualTo(3));
            Assert.That(Events().OfType<AgentUnfinished>().Single().Reason, Is.EqualTo("no_finding"));
            Assert.That(CardText(), Is.EqualTo(
                "1. Thought it over 2. Thought it over Sorry, I couldn't settle on what this Chart shows."));
            Assert.That(Annotations(), Is.Empty);
        }

        // ---- B stops the agent ----

        private IEnumerator PressB()
        {
            yield return Rig.Press(Hand.Right, TouchButton.B);
            yield return Rig.Release(Hand.Right, TouchButton.B);
            yield return null;
        }

        [UnityTest]
        public IEnumerator B_WhileTheAgentWorks_StopsIt_AndItsLateAnswerIsDiscarded_SoNoFindingShows()
        {
            // The first step would end the run with a Finding, were its answer not held back past B.
            _step = id => (null, AFinding, null);
            yield return AnOffer();
            _sidecar.Delay = 30;
            yield return PressA();
            yield return WaitFor(() => _sidecar.Steps.Length > 0);

            yield return PressB();

            Assert.That(ShowingCard(), Is.Null, "B takes the Card down");
            var gone = Events().SkipWhile(e => !(e is CardDismissed)).ToArray();
            Assert.That(gone.Select(e => e.Type), Is.EqualTo(new[] { "card_dismissed", "agent_stopped" }));
            var stopped = (AgentStopped)gone[1];
            Assert.That((stopped.Moment, stopped.Step), Is.EqualTo(("H1", "H1-S1")));
            Assert.That(stopped.SessionTime, Is.EqualTo(gone[0].SessionTime));

            // The answer comes, and is logged, but nothing comes of it.
            yield return Clock.Pass(30);
            yield return WaitFor(() => Events().OfType<AgentResponse>().Any(r => r.Id == "H1-S1"));
            yield return null;
            yield return null;

            var after = Events().SkipWhile(e => !(e is AgentStopped)).Skip(1).ToArray();
            Assert.That(after.OfType<AgentResponse>().Select(r => r.Id), Does.Contain("H1-S1"));
            Assert.That(after.Where(e => e is AgentStepTaken || e is FindingShown || e is AgentUnfinished), Is.Empty);
            Assert.That(after.OfType<AgentRequest>().Where(r => r.Url.EndsWith("/step")), Is.Empty);
            Assert.That(_sidecar.Steps, Has.Length.EqualTo(1), "no step is posted after B");
            Assert.That(Annotations(), Is.Empty);
            Assert.That(ShowingCard(), Is.Null);
        }

        [UnityTest]
        public IEnumerator B_AfterTheRunEnded_DismissesItsCard_AndStopsNothing()
        {
            _step = id => (null, AFinding, null);
            yield return AnOffer();
            yield return PressA();
            yield return TheRunEnds();

            yield return PressB();

            Assert.That(ShowingCard(), Is.Null);
            Assert.That(Events().OfType<CardDismissed>().Single().Moment, Is.EqualTo("H1"));
            Assert.That(Events().OfType<AgentStopped>(), Is.Empty);
            Assert.That(Annotations(), Has.Length.EqualTo(1), "the Finding stays");
        }

        [UnityTest]
        public IEnumerator A_WithNoOfferShowing_DoesNothing()
        {
            yield return Open("--dataset", "cars", "--condition", "proactive", "--sidecar", _sidecar.Url);
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());

            yield return PressA();

            Assert.That(Events().OfType<OfferAccepted>(), Is.Empty);
            Assert.That(_sidecar.Steps, Is.Empty);
        }
    }
}
