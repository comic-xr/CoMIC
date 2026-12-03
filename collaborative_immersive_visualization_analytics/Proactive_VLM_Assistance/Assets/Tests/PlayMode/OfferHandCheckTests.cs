using System;
using System.Collections;
using System.IO;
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
    /// The first path through the agent under <c>--condition proactive</c>, on the simulated rig and the test clock
    /// against a <see cref="FakeSidecar"/>: a scripted pause reaches an Offer Card above the faced Chart, or nothing,
    /// and what becomes of the offer is logged.
    /// </summary>
    /// <remarks>
    /// In the <c>cars</c> Space the User starts facing the middle Chart. Its Chart Visit starts at 1.5 s, an action, so
    /// with nothing more done the moment <c>H1</c> falls due at 4.5 s.
    /// </remarks>
    public class OfferHandCheckTests : RigFixture
    {
        private const string Text = "It seems as if there is a lot to take in. Would you like me to look for what stands out?";

        private const string Offer =
            "{\"card_text\":\"" + Text + "\",\"chart\":\"C2\",\"cited_ids\":[]}";

        private FakeSidecar _sidecar;

        /// <summary>What the sidecar answers each moment with: an offer, unless a test says otherwise.</summary>
        private Func<string, (string Card, string Reason)> _answer;

        [SetUp]
        public void StartTheTestClockAndTheSidecar()
        {
            Clock = new HandClock();
            _answer = moment => (Offer, null);
            _sidecar = FakeSidecar.AsUnderProactive(moment => _answer(moment), Clock);
        }

        protected override void AfterTheSpaceCloses()
        {
            _sidecar?.Dispose();
            _sidecar = null;
        }

        private static GameObject Left => ChartsLeftToRight()[0];
        private static GameObject Middle => ChartsLeftToRight()[1];

        private IEnumerator OpenUnderProactive(params string[] args)
        {
            yield return Open(new[] { "--dataset", "cars", "--condition", "proactive", "--sidecar", _sidecar.Url }
                .Concat(args).ToArray());
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
        }

        /// <summary>Holds still until <c>H1</c> has fallen due: past the Chart Visit's start, then past the pause.</summary>
        private IEnumerator PauseUntilTheFirstMoment()
        {
            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
            Assert.That(Moments().Select(m => m.Id), Does.Contain("H1"), "no moment after 5 s of nothing");
        }

        /// <summary>Waits for the sidecar's answer about a moment, and what became of its offer, which follows at once.</summary>
        private IEnumerator Answered(string moment)
        {
            yield return WaitFor(() => Events().OfType<AgentResponse>().Any(r => r.Id == moment));
            Assert.That(Events().OfType<AgentResponse>().Select(r => r.Id), Does.Contain(moment),
                "no answer about " + moment);
            yield return null;
        }

        private IEnumerator AnOfferAtTheFirstMoment()
        {
            yield return OpenUnderProactive();
            yield return PauseUntilTheFirstMoment();
            yield return Answered("H1");
            Assert.That(ShowingCard(), Is.Not.Null, "no offer shows");
        }

        private HelpNeededMoment[] Moments() => Events().OfType<HelpNeededMoment>().ToArray();

        private CardShown[] Shown() => Events().OfType<CardShown>().ToArray();

        private CardSuppressed[] Suppressed() => Events().OfType<CardSuppressed>().ToArray();

        private static GameObject ShowingCard() =>
            Object.FindObjectsOfType<Transform>().Select(t => t.gameObject)
                .SingleOrDefault(g => g.name.StartsWith("Card H", StringComparison.Ordinal));

        // ---- A pause reaches an offer ----

        [UnityTest]
        public IEnumerator AScriptedPause_ReachesAnOffer_AboveTheFacedChart_WithAPulseOnTheHandThatLastPointed_AndIsLogged()
        {
            yield return OpenUnderProactive();
            yield return Clock.Pass(2);
            yield return Dwell(Hand.Left, Middle, 3);
            yield return Clock.Pass(3);
            yield return Answered("H1");
            Assert.That(ShowingCard(), Is.Not.Null, "no offer shows");

            var panel = ShowingCard().transform.Find("Card Panel").GetComponent<Renderer>().bounds;
            var chart = BoundsOf(Middle);
            Assert.That(panel.min.y, Is.GreaterThan(chart.max.y), "the offer never covers its Chart");
            Assert.That(panel.min.y, Is.LessThan(chart.max.y + 0.2f), "but stands just above it");
            Assert.That(chart.center.x, Is.InRange(panel.min.x, panel.max.x));
            Assert.That(ShowingCard().GetComponentInChildren<TextMesh>().text.Replace('\n', ' '), Is.EqualTo(Text));

            var pulse = Rig.HapticImpulses.Single();
            Assert.That(pulse.Hand, Is.EqualTo(Hand.Left));
            Assert.That(pulse.Duration, Is.GreaterThan(0).And.LessThanOrEqualTo(0.25f));

            var events = Events();
            var response = Array.FindIndex(events, e => e is AgentResponse);
            Assert.That(events[response + 1], Is.InstanceOf<CardShown>(), "what follows the answer");
            var shown = (CardShown)events[response + 1];
            Assert.That((shown.Moment, shown.Chart, shown.Card.Text),
                Is.EqualTo(("H1", Middle.name, Text)));
            Assert.That(((AgentResponse)events[response]).ToJsonLine(), Does.Contain("\"why\":\"Scripted.\""));
        }

        [UnityTest]
        public IEnumerator TheMoment_IsPostedWithTheSpace_TheGoal_TheHistory_ThePreviousCards_AndItsCapture_SavedFirst()
        {
            yield return AnOfferAtTheFirstMoment();

            var posted = _sidecar.Received.Single(r => r.Path == "/moment");
            Assert.That(posted.Body, Does.StartWith("{\"moment\":{\"id\":\"H1\",\"kind\":\"pause\","));
            Assert.That(posted.Body, Does.Contain(
                "\"analysis_goal\":\"Look for what sets fast cars apart from slow ones.\""));
            Assert.That(posted.Body, Does.Contain("\"faced_chart\":\"C2\""));
            Assert.That(posted.Body, Does.Contain("\"attention_totals\":{\"dwells\":0,\"chart_visits\":1,\"seen_rows\":0,"));
            Assert.That(posted.Body, Does.Contain("\"previous_cards\":[]"));
            Assert.That(posted.Body, Does.EndWith("\"captures\":{\"view\":\"captures/H1.jpg\",\"projections\":[" +
                                                  "{\"chart\":\"C2\",\"side\":\"front\",\"file\":\"projections/C2-front.jpg\"}," +
                                                  "{\"chart\":\"C2\",\"side\":\"side\",\"file\":\"projections/C2-side.jpg\"}]}}"));
            Assert.That(posted.ViewSavedFirst, Is.True, "the moment came before its capture was saved");
            Assert.That(posted.ProjectionsSavedFirst, Is.True, "the moment came before its projections were saved");

            var capture = Events().OfType<CaptureTaken>().Single(c => c.Moment != null);
            Assert.That((capture.File, capture.Moment), Is.EqualTo(("captures/H1.jpg", "H1")));
            var request = Events().OfType<AgentRequest>().Single();
            Assert.That((request.Id, request.Url), Is.EqualTo(("H1", _sidecar.Url + "/moment")));
        }

        [UnityTest]
        public IEnumerator OnlyMoments_AreLoggedAndPosted_AsBreakpointsAreGone()
        {
            yield return AnOfferAtTheFirstMoment();

            Assert.That(_sidecar.Received.Select(r => r.Path), Is.EqualTo(new[] { "/health", "/moment" }));
            Assert.That(Lines("events.jsonl").Where(l => l.Contains("\"type\":\"breakpoint\"")), Is.Empty);
        }

        [UnityTest]
        public IEnumerator SessionJson_RecordsTheCondition_TheModel_AndThePauseThreshold()
        {
            yield return OpenUnderProactive("--pause-threshold", "4");

            var json = File.ReadAllText(Path.Combine(SessionFolder, "session.json"));
            Assert.That(json, Does.Contain("\"condition\": \"proactive\""));
            Assert.That(json, Does.Contain("\"model\": \"Qwen/Qwen3.5-9B\""));
            Assert.That(json, Does.Contain("\"pause_seconds\": 4\n"));
        }

        [UnityTest]
        public IEnumerator TheAgent_NeverGetsARowTheUserDidntRead_ADR0005()
        {
            yield return OpenUnderProactive();
            yield return Clock.Pass(2);
            yield return Dwell(Hand.Right, Middle, 3);
            yield return Clock.Pass(3);
            yield return Answered("H1");

            var rows = File.ReadAllLines(Path.Combine(DataRoot, "cars.csv")).Skip(1)
                .Select(line => line.Split(',')[0]).ToList();
            var body = _sidecar.Moments.Single();
            var inTheBody = rows.Where(name => body.Contains("\"" + name + "\"")).ToList();
            var read = Events().OfType<MarkHoverStarted>().Single(h => h.RowIndex == 3)
                .Row.Single(f => f.Key == "Name").Value;
            Assert.That(inTheBody.Distinct(), Is.EqualTo(new[] { read }), "the rows of the Dataset the agent was given");
            Assert.That(body, Does.Not.Contain("cars.csv"));
        }

        // ---- Underlined key phrases ----

        private const string Underlined =
            "It seems as if there is <u>a lot to take</u> in. Would you like me to <u>look for what stands out</u>?";

        /// <summary>Each underline of the offer showing, top line first, then left to right.</summary>
        private static Bounds[] Underlines() =>
            ShowingCard().GetComponentsInChildren<Renderer>().Where(r => r.name == "Card Underline")
                .Select(r => r.bounds).OrderByDescending(b => Math.Round(b.center.y, 3)).ThenBy(b => b.center.x)
                .ToArray();

        /// <summary>How wide <paramref name="text"/> is on a Card, measured on a TextMesh of its own.</summary>
        private static float Width(string text)
        {
            var probe = new GameObject("Probe");
            // A Card's line height.
            var mesh = SpaceText.Create("Probe Text", probe.transform, 0.045f);
            mesh.text = text;
            var width = mesh.GetComponent<Renderer>().bounds.size.x;
            Object.Destroy(probe);
            return width;
        }

        [UnityTest]
        public IEnumerator AnOffersKeyPhrases_AreUnderlined_UnderTheirWords_AndTheTagsAreNeverShown()
        {
            _answer = moment => (Offer.Replace(Text, Underlined), null);

            yield return AnOfferAtTheFirstMoment();

            var text = ShowingCard().GetComponentInChildren<TextMesh>();
            Assert.That(text.text, Is.EqualTo("It seems as if there is a lot to take\n" +
                                              "in. Would you like me to look for what\nstands out?"));
            Assert.That(Shown().Single().Card.Text, Is.EqualTo(Underlined), "logged as the sidecar gave it");

            // "a lot to take", then "look for what" and "stands out" on the lines below.
            var underlines = Underlines();
            Assert.That(underlines, Has.Length.EqualTo(3));
            var lines = text.GetComponent<Renderer>().bounds;
            var pitch = lines.size.y / 3;
            for (var line = 0; line < 3; line++)
            {
                var y = underlines[line].center.y;
                var bottom = lines.max.y - (line + 1) * pitch;
                Assert.That(y, Is.InRange(bottom, bottom + pitch / 3), "under the words of line " + (line + 1));
            }

            // The last line is centred; its underline runs from its first letter to just before the "?".
            var left = lines.center.x - Width("stands out?") / 2;
            Assert.That(underlines[2].min.x, Is.EqualTo(left).Within(0.002f));
            Assert.That(underlines[2].max.x, Is.EqualTo(left + Width("stands out")).Within(0.002f));
            Assert.That(underlines[1].max.x,
                Is.EqualTo(lines.center.x + Width("in. Would you like me to look for what") / 2).Within(0.002f));
            Assert.That(underlines[1].size.x, Is.EqualTo(Width("look for what")).Within(0.002f));
            Assert.That(underlines[0].size.x, Is.EqualTo(Width("a lot to take")).Within(0.002f));
        }

        [UnityTest]
        public IEnumerator TheUnderlines_AreSeenInFrontOfThePanel_WhereverTheyAreOnIt()
        {
            _answer = moment => (Offer.Replace(Text, Underlined), null);
            yield return AnOfferAtTheFirstMoment();

            // A camera 60 cm in front of the offer, a little above it, as the User might stand.
            var card = ShowingCard().transform;
            using (var view = new ProbeView(card.position - card.forward * 0.6f + Vector3.up * 0.06f,
                       Quaternion.LookRotation(card.forward), 40, 1200, 600))
            {
                var underlines = Underlines().Select(u => view.ToScreen(u.center)).ToArray();
                Assert.That(underlines, Has.Length.EqualTo(3));
                foreach (var at in underlines)
                {
                    var seen = view.At((int)at.x, (int)at.y);
                    Assert.That(CapturePixels.Matches(seen, SpaceColors.Text), Is.True,
                        "an underline at " + at + " is hidden: " + seen);
                }
            }
        }

        [UnityTest]
        public IEnumerator TheUnderlines_FadeWithTheOffer()
        {
            _answer = moment => (Offer.Replace(Text, Underlined), null);
            yield return AnOfferAtTheFirstMoment();

            yield return Clock.Pass(14.5);
            yield return null;

            var alpha = ShowingCard().GetComponentsInChildren<Renderer>().First(r => r.name == "Card Underline")
                .sharedMaterial.color.a;
            Assert.That(alpha, Is.EqualTo(0.5f).Within(0.05f));
        }

        // ---- When there is no offer ----

        [UnityTest]
        public IEnumerator TheModelStayingSilent_ShowsNothing_AndIsLogged_WithWhy()
        {
            _answer = moment => (null, "model_silent");

            yield return OpenUnderProactive();
            yield return PauseUntilTheFirstMoment();
            yield return Answered("H1");

            Assert.That(ShowingCard(), Is.Null);
            Assert.That(Rig.HapticImpulses, Is.Empty, "no pulse with no offer");
            var silent = Suppressed().Single();
            Assert.That((silent.Moment, silent.Reason, silent.Card), Is.EqualTo(("H1", "model_silent", (Card)null)));
        }

        [UnityTest]
        public IEnumerator AnOffer_IsDiscarded_WhenTheFacedChartChangedBeforeItArrived()
        {
            _sidecar.Delay = 2;

            yield return OpenUnderProactive();
            yield return PauseUntilTheFirstMoment();
            yield return WaitFor(() => _sidecar.Moments.Length > 0);
            yield return Rig.LookAt(MiddleOfChart(Left));
            yield return Clock.Pass(2);
            yield return Answered("H1");

            Assert.That(ShowingCard(), Is.Null);
            var discarded = Suppressed().Single(s => s.Moment == "H1");
            Assert.That(discarded.Reason, Is.EqualTo("stale"));
            Assert.That(discarded.Card.Text, Is.EqualTo(Text));
            Assert.That(Rig.HapticImpulses, Is.Empty);
        }

        [UnityTest]
        public IEnumerator AMomentFacingNoChart_DoesntAskTheModel_AndIsLogged_WithWhy()
        {
            yield return OpenUnderProactive();
            // Straight up: the head faces no Chart, and turning there is no action, so the pause goes on.
            yield return Rig.LookAt(Camera.main.transform.position + Vector3.up * 5);
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any(f => f.Chart == null));
            yield return Clock.Pass(4);
            yield return WaitFor(() => Suppressed().Any());

            Assert.That(_sidecar.Moments, Is.Empty);
            var silent = Suppressed().Single();
            Assert.That((silent.Moment, silent.Reason), Is.EqualTo(("H1", "no_faced_chart")));
        }

        [UnityTest]
        public IEnumerator AMomentWhileAnOfferShows_DoesntAskTheModel_AndTheOfferStays()
        {
            yield return AnOfferAtTheFirstMoment();
            var offer = ShowingCard();

            yield return Dwell(Hand.Right, Middle, 3);
            yield return Clock.Pass(3.5);
            yield return WaitFor(() => Suppressed().Any());

            Assert.That(Moments().Length, Is.GreaterThan(1));
            Assert.That(_sidecar.Moments, Has.Length.EqualTo(1), "only the first moment asked the model");
            Assert.That(Suppressed().Single().Reason, Is.EqualTo("card_showing"));
            Assert.That(ShowingCard(), Is.SameAs(offer));
        }

        // ---- What becomes of an offer ----

        [UnityTest]
        public IEnumerator B_DismissesTheOffer()
        {
            yield return AnOfferAtTheFirstMoment();
            yield return Clock.Pass(2);

            yield return Rig.Press(Hand.Right, TouchButton.B);
            yield return Rig.Release(Hand.Right, TouchButton.B);
            yield return null;

            Assert.That(ShowingCard(), Is.Null);
            var dismissed = Events().OfType<CardDismissed>().Single();
            Assert.That((dismissed.Moment, dismissed.ShownFor), Is.EqualTo(("H1", 2.0)));
        }

        [UnityTest]
        public IEnumerator AnOfferLeftAlone_FadesAfter15Seconds()
        {
            yield return AnOfferAtTheFirstMoment();

            yield return Clock.Pass(14.5);
            Assert.That(ShowingCard(), Is.Not.Null, "it goes too soon");
            yield return Clock.Pass(0.5);
            yield return null;

            Assert.That(ShowingCard(), Is.Null);
            var ignored = Events().OfType<CardIgnored>().Single();
            Assert.That((ignored.Moment, ignored.ShownFor), Is.EqualTo(("H1", 15.0)));
        }

        [UnityTest]
        public IEnumerator ASecondOfferMayShowSoonAfterTheFirst_AndItsMomentListsTheFirst()
        {
            yield return AnOfferAtTheFirstMoment();
            yield return Rig.Press(Hand.Right, TouchButton.B);
            yield return Rig.Release(Hand.Right, TouchButton.B);
            yield return null;

            yield return Dwell(Hand.Right, Middle, 3);
            yield return Clock.Pass(3.5);
            yield return WaitFor(() => _sidecar.Moments.Length > 1);
            yield return WaitFor(() => Shown().Length > 1);

            var shown = Shown();
            Assert.That(shown, Has.Length.EqualTo(2));
            Assert.That(shown[1].SessionTime - shown[0].SessionTime, Is.LessThan(20));
            Assert.That(_sidecar.Moments[1], Does.Contain(
                "\"previous_cards\":[{\"moment\":\"H1\",\"session_time\":" + Num(shown[0].SessionTime) +
                ",\"card_text\":\"" + Text + "\"}]"));
        }

        private static string Num(double value) =>
            value.ToString("R", System.Globalization.CultureInfo.InvariantCulture);

        // ---- As the session ends ----

        [UnityTest]
        public IEnumerator AMomentFallingDueAsTheSessionEnds_IsLogged_ButAsksNothing_AndSessionEndedStaysLast()
        {
            yield return OpenUnderProactive();
            yield return Clock.Pass(2);
            // No frame sees this: the next thing that happens is the session ending.
            Clock.Advance(5);

            var folder = SessionFolder;
            yield return Close();

            var events = File.ReadAllLines(Path.Combine(folder, "events.jsonl")).Select(SessionEvent.Parse).ToArray();
            Assert.That(events.Last(), Is.InstanceOf<SessionEnded>());
            Assert.That(events.OfType<HelpNeededMoment>().Select(m => m.Id), Does.Contain("H1"));
            Assert.That(events.OfType<CaptureTaken>().Where(c => c.Moment != null), Is.Empty);
            Assert.That(_sidecar.Moments, Is.Empty);
        }
    }
}
