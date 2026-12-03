using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using static ProactiveVLM.Tests.OfferSession;
using static ProactiveVLM.Tests.IrisSession;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// A on an Offer Card under <c>proactive</c>: the offer is accepted, and the agent works in up to three steps while
    /// its Card shows one line per step, then ends in a Finding about the whole Chart, or tells the User it couldn't
    /// finish. No new offer comes while it works.
    /// </summary>
    public class RunTheAgentsStepsTests
    {
        private static System.DateTime At(double t) => Start.AddSeconds(t);

        /// <summary>A session whose offer at <c>H1</c> showed at 8 and was accepted at 9.</summary>
        private static OfferSession Accepted()
        {
            var session = PausedOnBars();
            session.Answer(session.At("H1"), 8);
            session.Cards.AcceptOffer(9, At(9));
            return session;
        }

        // ---- A accepts the offer ----

        [Test]
        public void A_AcceptsTheOfferShowing_AndIsLogged_AndReadsBack()
        {
            var session = PausedOnBars();
            session.Answer(session.At("H1"), 8);

            var accepted = session.Cards.AcceptOffer(9.5, At(9.5));

            var line = "{\"type\":\"offer_accepted\",\"session_time\":9.5,\"utc\":\"2026-10-23T20:46:14.500000Z\"," +
                       "\"moment\":\"H1\",\"shown_for\":1.5,\"chart\":\"02-sepal-width-bars.json\"}";
            Assert.That(accepted.ToJsonLine(), Is.EqualTo(line));
            Assert.That(SessionEvent.Parse(line).ToJsonLine(), Is.EqualTo(line));
            Assert.That(session.Cards.Running, Is.True);
        }

        [Test]
        public void A_DoesNothing_WithNoOfferShowing_OrOnAnOfferAlreadyAccepted()
        {
            var session = PausedOnBars();
            Assert.That(session.Cards.AcceptOffer(7.5, At(7.5)), Is.Null);

            session.Answer(session.At("H1"), 8);
            session.Cards.AcceptOffer(9, At(9));

            Assert.That(session.Cards.AcceptOffer(10, At(10)), Is.Null);
        }

        [Test]
        public void WhileTheAgentWorks_ItsCardNeverFades()
        {
            var session = Accepted();

            Assert.That(session.Cards.Advance(60, At(60)), Is.Null);
            Assert.That(session.Cards.Opacity(60), Is.EqualTo(1));
            Assert.That(session.Cards.Showing, Is.Not.Null);
        }

        // ---- B stops the agent ----

        [Test]
        public void B_WhileTheAgentWorks_StopsTheRun_AndDismissesItsCard()
        {
            var session = Accepted();

            var dismissed = session.Cards.Dismiss(11.25, At(11.25));

            Assert.That(dismissed.ToJsonLine(), Is.EqualTo(
                "{\"type\":\"card_dismissed\",\"session_time\":11.25,\"utc\":\"2026-10-23T20:46:16.250000Z\"," +
                "\"moment\":\"H1\",\"shown_for\":3.25}"));
            Assert.That(session.Cards.Running, Is.False);
            Assert.That(session.Cards.Showing, Is.Null);
            Assert.That(session.Cards.AcceptedOffer, Is.Null);
        }

        [Test]
        public void OnceTheAgentIsStopped_TheNextMomentAsksTheModelAgain()
        {
            var session = Accepted();
            session.Cards.Dismiss(10, At(10));
            session.Play(Hover(10.5, Bars, 3), Leave(11, Bars, 3)).Until(14.1);

            Assert.That(session.Cards.Unasked(session.At("H2"), 14.1, At(14.1)), Is.Null);
            Assert.That(session.Answer(session.At("H2"), 15), Is.InstanceOf<CardShown>());
        }

        [Test]
        public void TheStop_IsLoggedWithTheStepItCameAt_AndReadsBack()
        {
            var stopped = new AgentStopped(11.25, At(11.25), "H1", "H1-S2");

            var line = "{\"type\":\"agent_stopped\",\"session_time\":11.25,\"utc\":\"2026-10-23T20:46:16.250000Z\"," +
                       "\"moment\":\"H1\",\"step\":\"H1-S2\"}";
            Assert.That(stopped.ToJsonLine(), Is.EqualTo(line));
            Assert.That(SessionEvent.Parse(line).ToJsonLine(), Is.EqualTo(line));
        }

        [Test]
        public void OnceTheAgentHasFinished_ItsCardFades15SecondsLater_AsAnAcceptedCardDoes()
        {
            var session = Accepted();

            session.Cards.RunEnded(20);

            Assert.That(session.Cards.Running, Is.False);
            Assert.That(session.Cards.Advance(34.9, At(34.9)), Is.Null);
            var gone = session.Cards.Advance(35, At(35));
            Assert.That(gone, Is.InstanceOf<CardFaded>());
            Assert.That(gone.ShownFor, Is.EqualTo(27));
        }

        [Test]
        public void NoMomentAsksTheModel_WhileTheAgentWorks()
        {
            var session = Accepted();
            session.Play(Hover(10, Bars, 3), Leave(11, Bars, 3)).Until(14.1);

            var silent = session.Cards.Unasked(session.At("H2"), 14.1, At(14.1));

            Assert.That((silent.Moment, silent.Reason), Is.EqualTo(("H2", "agent_running")));
        }

        [Test]
        public void AnOfferArrivingWhileTheAgentWorks_IsntShown()
        {
            var session = Accepted();
            session.Play(Hover(10, Bars, 3), Leave(11, Bars, 3)).Until(14.1);

            var answered = (CardSuppressed)session.Answer(session.At("H2"), 15);

            Assert.That(answered.Reason, Is.EqualTo("agent_running"));
        }

        // ---- The steps ----

        /// <summary>The run of the offer accepted at <c>H1</c>, its request filled in as the runtime posted it.</summary>
        internal static AgentRun Run(OfferSession session)
        {
            var request = session.RequestAt("H1");
            request.ViewCapture = "captures/H1.jpg";
            request.Projections = new[]
            {
                new ChartProjection("C2", ProjectionSide.Front), new ChartProjection("C2", ProjectionSide.Side),
            };
            return new AgentRun(session.Cards.Showing, request);
        }

        private const string Why = "The top shows how the bars spread.";

        private static string Look(string chart, string side) =>
            "{\"kind\":\"look\",\"chart\":\"" + chart + "\",\"side\":\"" + side + "\"}";

        private const string AFinding =
            "{\"title\":\"Two heights of bar\",\"label\":\"The bars seem to fall into two heights, about 3 and 3.5 cm.\"," +
            "\"cited_ids\":[]}";

        /// <summary>The sidecar's answer to the step the run would post next, arriving at <paramref name="time"/>.</summary>
        private static StepOutcome Answer(AgentRun run, double time, string action = null, string finding = null,
            string reason = null, string why = Why)
        {
            var body = "{\"step\":\"" + run.StepId + "\",\"condition\":\"proactive\",\"why\":" +
                       (why == null ? "null" : "\"" + why + "\"") + ",\"action\":" + (action ?? "null") +
                       ",\"finding\":" + (finding ?? "null") + ",\"reason\":" +
                       (reason == null ? "null" : "\"" + reason + "\"") + "}";
            return run.Answered(AgentResponse.Received(time, At(time), run.StepId, 4, 200, body, null), time, At(time));
        }

        [Test]
        public void TheFirstStep_IsPostedWithTheOffer_AndTheMomentsRequest_AsPosted()
        {
            var session = Accepted();
            var request = session.RequestAt("H1");
            var run = Run(session);

            Assert.That(run.StepId, Is.EqualTo("H1-S1"));
            Assert.That(run.StepJson(), Is.EqualTo(
                "{\"step\":{\"id\":\"H1-S1\",\"number\":1,\"most\":3}," +
                "\"offer\":{\"card_text\":\"It seems as if this Chart is hard to read. Shall I " +
                "look at it?\",\"chart\":\"C2\",\"cited_ids\":[\"D1\"]}," +
                "\"steps\":[]," +
                "\"trigger\":" + request.ToJson() + "}"));
            Assert.That(run.StepJson(), Does.EndWith(
                "\"captures\":{\"view\":\"captures/H1.jpg\",\"projections\":[" +
                "{\"chart\":\"C2\",\"side\":\"front\",\"file\":\"projections/C2-front.jpg\"}," +
                "{\"chart\":\"C2\",\"side\":\"side\",\"file\":\"projections/C2-side.jpg\"}]}}}"));
        }

        [Test]
        public void ALook_IsLoggedAsAStep_AndTheNextStepIsPostedWithTheProjectionItAskedFor()
        {
            var run = Run(Accepted());

            var outcome = Answer(run, 13, Look("C1", "top"));

            var step = (AgentStepTaken)outcome.Events.Single();
            var line = "{\"type\":\"agent_step\",\"session_time\":13,\"utc\":\"2026-10-23T20:46:18.000000Z\"," +
                       "\"moment\":\"H1\",\"step\":\"H1-S1\",\"number\":1," +
                       "\"action\":{\"kind\":\"look\",\"chart\":\"C1\",\"side\":\"top\"}," +
                       "\"projection\":\"projections/C1-top.jpg\"," +
                       "\"line\":\"1. Looked at `01-petals-sepals-3d.json` from the top\"}";
            Assert.That(step.ToJsonLine(), Is.EqualTo(line));
            Assert.That(SessionEvent.Parse(line).ToJsonLine(), Is.EqualTo(line));
            Assert.That((outcome.Look.Chart, outcome.Look.Side), Is.EqualTo(("C1", ProjectionSide.Top)));
            Assert.That(outcome.GoesOn, Is.True);
            Assert.That(outcome.Finding, Is.Null);

            Assert.That(run.StepId, Is.EqualTo("H1-S2"));
            Assert.That(run.StepJson(), Does.StartWith(
                "{\"step\":{\"id\":\"H1-S2\",\"number\":2,\"most\":3},\"offer\":{"));
            Assert.That(run.StepJson(), Does.Contain(
                "\"steps\":[{\"id\":\"H1-S1\",\"number\":1,\"why\":\"" + Why + "\"," +
                "\"action\":{\"kind\":\"look\",\"chart\":\"C1\",\"side\":\"top\"}," +
                "\"projection\":{\"chart\":\"C1\",\"side\":\"top\",\"file\":\"projections/C1-top.jpg\"}}]," +
                "\"trigger\":{"));
        }

        private static string Turn(string chart, string side) =>
            "{\"kind\":\"turn\",\"chart\":\"" + chart + "\",\"side\":\"" + side + "\"}";

        [Test]
        public void ATurn_IsLoggedAsAStep_AndTurnsTheChart_ButAsksForNoProjection()
        {
            var run = Run(Accepted());

            var outcome = Answer(run, 13, Turn("C2", "side"));

            var line = "{\"type\":\"agent_step\",\"session_time\":13,\"utc\":\"2026-10-23T20:46:18.000000Z\"," +
                       "\"moment\":\"H1\",\"step\":\"H1-S1\",\"number\":1," +
                       "\"action\":{\"kind\":\"turn\",\"chart\":\"C2\",\"side\":\"side\"}," +
                       "\"projection\":null," +
                       "\"line\":\"1. Turned this Chart to show you its side\"}";
            Assert.That(((AgentStepTaken)outcome.Events.Single()).ToJsonLine(), Is.EqualTo(line));
            Assert.That(SessionEvent.Parse(line).ToJsonLine(), Is.EqualTo(line));
            Assert.That((outcome.Turn.Chart, outcome.Turn.Side), Is.EqualTo(("C2", ProjectionSide.Side)));
            Assert.That(outcome.Look, Is.Null);
            Assert.That(outcome.GoesOn, Is.True);

            Assert.That(run.StepJson(), Does.Contain(
                "\"steps\":[{\"id\":\"H1-S1\",\"number\":1,\"why\":\"" + Why + "\"," +
                "\"action\":{\"kind\":\"turn\",\"chart\":\"C2\",\"side\":\"side\"},\"projection\":null}]"));
        }

        [Test]
        public void ATurnWithTheFinding_IsCarriedOut_AsTheRunEnds()
        {
            var run = Run(Accepted());

            var outcome = Answer(run, 13, Turn("C1", "front"), AFinding);

            Assert.That((outcome.Turn.Chart, outcome.Turn.Side), Is.EqualTo(("C1", ProjectionSide.Front)));
            Assert.That(outcome.Finding, Is.Not.Null);
            Assert.That(outcome.GoesOn, Is.False);
            Assert.That(run.Lines, Is.EqualTo(new[]
            {
                "1. Turned `01-petals-sepals-3d.json` to show you its front",
                "Done: what I see is noted below the Chart.",
            }));
        }

        [Test]
        public void ALook_TurnsNothing()
        {
            var run = Run(Accepted());

            Assert.That(Answer(run, 13, Look("C2", "top")).Turn, Is.Null);
        }

        [Test]
        public void AFinding_EndsTheRun_AboutTheOffersChart_LoggedWithEveryImageItWasReadFrom()
        {
            var run = Run(Accepted());
            Answer(run, 13, Look("C1", "top"));
            Answer(run, 17, Look("C2", "front"));

            var outcome = Answer(run, 21, finding: AFinding);

            Assert.That(outcome.Events.Select(e => e.Type), Is.EqualTo(new[] { "agent_step", "finding_shown" }));
            var line = "{\"type\":\"finding_shown\",\"session_time\":21,\"utc\":\"2026-10-23T20:46:26.000000Z\"," +
                       "\"moment\":\"H1\",\"step\":\"H1-S3\",\"chart\":\"02-sepal-width-bars.json\"," +
                       "\"title\":\"Two heights of bar\"," +
                       "\"label\":\"The bars seem to fall into two heights, about 3 and 3.5 cm.\"," +
                       "\"cited_ids\":[]," +
                       "\"images\":[\"captures/H1.jpg\",\"projections/C2-front.jpg\",\"projections/C2-side.jpg\"," +
                       "\"projections/C1-top.jpg\"]}";
            Assert.That(outcome.Finding.ToJsonLine(), Is.EqualTo(line));
            Assert.That(SessionEvent.Parse(line).ToJsonLine(), Is.EqualTo(line));
            Assert.That(outcome.Events[1], Is.SameAs(outcome.Finding));
            Assert.That(outcome.GoesOn, Is.False);
            Assert.That(run.Ended, Is.True);
        }

        [Test]
        public void ALoggedFindingWithNoCitedIds_AsLoggedBeforeTheyWere_ReadsBackAsCitingNone()
        {
            var log = "{\"type\":\"finding_shown\",\"session_time\":21,\"utc\":\"2026-10-23T20:46:26.000000Z\"," +
                      "\"moment\":\"H1\",\"step\":\"H1-S3\",\"chart\":\"02-sepal-width-bars.json\"," +
                      "\"title\":\"Two heights of bar\",\"label\":\"The bars seem to fall into two heights.\"," +
                      "\"images\":[\"captures/H1.jpg\"]}\n";

            var finding = (FindingShown)SessionEvent.ParseLog(log).Single();

            Assert.That(finding.CitedIds, Is.Empty);
            Assert.That(finding.Title, Is.EqualTo("Two heights of bar"));
        }

        [Test]
        public void AFindingAboutRows_IsLoggedWithTheDwellsItCites_AndShowsOnlyItsTitleAndLabel()
        {
            var run = Run(Accepted());

            var outcome = Answer(run, 13, finding:
                "{\"title\":\"Row 5 may be wide\",\"label\":\"Row 5's sepal width seems to be 3.6 cm.\"," +
                "\"cited_ids\":[\"D1\",\"D2\"]}");

            Assert.That(outcome.Finding.CitedIds, Is.EqualTo(new[] { "D1", "D2" }));
            var line = outcome.Finding.ToJsonLine();
            Assert.That(line, Does.Contain(
                "\"title\":\"Row 5 may be wide\",\"label\":\"Row 5's sepal width seems to be 3.6 cm.\"," +
                "\"cited_ids\":[\"D1\",\"D2\"],\"images\":["));
            Assert.That(SessionEvent.Parse(line).ToJsonLine(), Is.EqualTo(line));
            Assert.That((outcome.Finding.Title, outcome.Finding.Label),
                Is.EqualTo(("Row 5 may be wide", "Row 5's sepal width seems to be 3.6 cm.")));
        }

        [Test]
        public void AFinding_MayComeBeforeTheThirdStep_AndEndsTheRunThere()
        {
            var run = Run(Accepted());

            var outcome = Answer(run, 13, finding: AFinding);

            Assert.That(outcome.Finding.Step, Is.EqualTo("H1-S1"));
            Assert.That(outcome.Finding.Images, Is.EqualTo(new[]
                { "captures/H1.jpg", "projections/C2-front.jpg", "projections/C2-side.jpg" }));
            Assert.That(run.Ended, Is.True);
        }

        [Test]
        public void AStepWithNoActionAndNoFinding_GoesOn()
        {
            var run = Run(Accepted());

            var outcome = Answer(run, 13);

            Assert.That(outcome.GoesOn, Is.True);
            Assert.That(outcome.Look, Is.Null);
            Assert.That(((AgentStepTaken)outcome.Events.Single()).ToJsonLine(),
                Does.Contain("\"action\":null,\"projection\":null,\"line\":\"1. Thought it over\""));
        }

        [Test]
        public void AThirdStepWithNoFinding_EndsTheRun_Unfinished()
        {
            var run = Run(Accepted());
            Answer(run, 13, Look("C1", "top"));
            Answer(run, 17, Look("C2", "top"));

            var outcome = Answer(run, 21, Look("C3", "top"));

            Assert.That(outcome.GoesOn, Is.False);
            Assert.That(outcome.Finding, Is.Null);
            Assert.That(outcome.Look, Is.Null, "nothing is looked at for a step that won't be posted");
            var unfinished = (AgentUnfinished)outcome.Events.Single();
            var line = "{\"type\":\"agent_unfinished\",\"session_time\":21,\"utc\":\"2026-10-23T20:46:26.000000Z\"," +
                       "\"moment\":\"H1\",\"step\":\"H1-S3\",\"reason\":\"no_finding\"}";
            Assert.That(unfinished.ToJsonLine(), Is.EqualTo(line));
            Assert.That(SessionEvent.Parse(line).ToJsonLine(), Is.EqualTo(line));
            Assert.That(run.Ended, Is.True);
        }

        [Test]
        public void AStepTheSidecarGaveNoneFor_EndsTheRun_Unfinished_WithItsReason()
        {
            var run = Run(Accepted());

            var outcome = Answer(run, 13, reason: "model_timeout", why: null);

            Assert.That(((AgentUnfinished)outcome.Events.Single()).Reason, Is.EqualTo("model_timeout"));
            Assert.That(outcome.GoesOn, Is.False);
        }

        [Test]
        public void AFailedRequest_EndsTheRun_Unfinished()
        {
            var run = Run(Accepted());

            var outcome = run.Answered(AgentResponse.Received(13, At(13), "H1-S1", 60, 0, null, "Request timeout"), 13,
                At(13));

            Assert.That(((AgentUnfinished)outcome.Events.Single()).Reason, Is.EqualTo("request_failed"));
        }

        [TestCase("{\"kind\":\"look\",\"chart\":\"C9\",\"side\":\"top\"}", "unknown_chart", TestName = "an unknown Chart")]
        [TestCase("{\"kind\":\"look\",\"chart\":\"C1\",\"side\":\"back\"}", "invalid_step", TestName = "an unknown side")]
        [TestCase("{\"kind\":\"wave\",\"chart\":\"C1\",\"side\":\"top\"}", "invalid_step", TestName = "an unknown action")]
        [TestCase("\"look\"", "invalid_step", TestName = "an action that isn't an object")]
        [TestCase("{\"kind\":\"turn\",\"chart\":\"C1\",\"side\":\"top\"}", "invalid_step", TestName = "a turn to the top")]
        [TestCase("{\"kind\":\"turn\",\"chart\":\"C9\",\"side\":\"side\"}", "unknown_chart",
            TestName = "a turn of an unknown Chart")]
        public void AStepThatCantBeCarriedOut_EndsTheRun_Unfinished(string action, string reason)
        {
            var run = Run(Accepted());

            var outcome = Answer(run, 13, action, AFinding);

            Assert.That(((AgentUnfinished)outcome.Events.Single()).Reason, Is.EqualTo(reason));
            Assert.That(outcome.Look, Is.Null);
            Assert.That(outcome.Turn, Is.Null);
        }

        [TestCase("{\"title\":\"Two heights\"}", TestName = "a Finding with no label")]
        [TestCase("{\"title\":3,\"label\":\"x\",\"cited_ids\":[]}", TestName = "a Finding whose title isn't text")]
        [TestCase("{\"title\":\"t\",\"label\":\"x\"}", TestName = "a Finding with no cited_ids")]
        [TestCase("{\"title\":\"t\",\"label\":\"x\",\"cited_ids\":\"D1\"}",
            TestName = "a Finding whose cited_ids isn't a list")]
        [TestCase("{\"title\":\"t\",\"label\":\"x\",\"cited_ids\":[1]}",
            TestName = "a Finding citing an ID that isn't text")]
        public void AFindingNotInTheForm_EndsTheRun_Unfinished(string finding)
        {
            var run = Run(Accepted());

            var outcome = Answer(run, 13, finding: finding);

            Assert.That(((AgentUnfinished)outcome.Events.Single()).Reason, Is.EqualTo("invalid_step"));
        }

        [Test]
        public void TheCard_ShowsALinePerStep_ThenHowTheRunEnded()
        {
            var run = Run(Accepted());
            Assert.That(run.Lines, Is.EqualTo(new[] { "Working on it: step 1 of 3…" }));

            Answer(run, 13, Look("C2", "top"));
            Answer(run, 17, Look("C1", "side"));
            Assert.That(run.Lines, Is.EqualTo(new[]
            {
                "1. Looked at this Chart from the top", "2. Looked at `01-petals-sepals-3d.json` from the side",
                "Working on it: step 3 of 3…",
            }));

            Answer(run, 21, finding: AFinding);
            Assert.That(run.Lines, Is.EqualTo(new[]
            {
                "1. Looked at this Chart from the top", "2. Looked at `01-petals-sepals-3d.json` from the side",
                "3. Wrote down what I see", "Done: what I see is noted below the Chart.",
            }));
        }

        [TestCase("no_finding", "Sorry, I couldn't settle on what this Chart shows.")]
        [TestCase("model_timeout", "Sorry, I couldn't finish.")]
        public void TheCard_TellsTheUser_WhenTheAgentCouldntFinish(string reason, string said)
        {
            var run = Run(Accepted());
            Answer(run, 13, Look("C2", "top"));

            if (reason == "no_finding")
            {
                Answer(run, 17);
                Answer(run, 21);
            }
            else Answer(run, 17, reason: reason, why: null);

            Assert.That(run.Lines.Last(), Is.EqualTo(said));
            Assert.That(run.Lines.First(), Is.EqualTo("1. Looked at this Chart from the top"));
        }

        [Test]
        public void GoldenSteps_AreWrittenForTheSidecarsTests()
        {
            var first = Run(Accepted());
            Golden.Write("steps", "first-step.json", first.StepJson(indented: true));

            var looked = Run(Accepted());
            Answer(looked, 13, Look("C1", "top"));
            Golden.Write("steps", "after-a-look.json", looked.StepJson(indented: true));

            var turned = Run(Accepted());
            Answer(turned, 13, Turn("C2", "side"));
            Golden.Write("steps", "after-a-turn.json", turned.StepJson(indented: true));

            var last = Run(Accepted());
            Answer(last, 13, Look("C1", "top"));
            Answer(last, 17);
            Golden.Write("steps", "last-step.json", last.StepJson(indented: true));
        }
    }
}
