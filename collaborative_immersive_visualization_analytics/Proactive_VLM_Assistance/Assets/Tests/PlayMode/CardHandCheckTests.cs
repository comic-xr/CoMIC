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
    /// The Quest 2 hand checks of the Offer Cards shown above the faced Chart (#58), run under
    /// <c>--condition proactive</c> on the simulated rig and the test clock against a <see cref="FakeSidecar"/>: where
    /// a Card stands and which way it faces, against the Chart and the head; its text; the haptic pulse, caught as the
    /// impulse sent to each simulated controller; B, the trigger and the grip; its fade; why a Card isn't shown; and
    /// the captures taken while one shows, by probing their pixels.
    /// </summary>
    /// <remarks>
    /// In the <c>cars</c> Space the quickest Card above the left Chart (<see cref="ACardAboveTheLeftChart"/>) comes from
    /// turning to it at once, a Dwell there, then a pause, whose moment the fake sidecar answers with an offer.
    /// </remarks>
    public class CardHandCheckTests : RigFixture
    {
        /// <summary>The row the Dwells are on: the same on every Chart.</summary>
        private const int Row = 3;

        /// <summary>
        /// How far, per channel, a capture's pixel may be from the Card's pale panel and still show it: tighter than
        /// <see cref="CapturePixels.Tolerance"/>, which the near-white background would pass.
        /// </summary>
        private const int PanelTolerance = 20;

        private const string Text =
            "It seems as if `01-horsepower-mpg.json` is hard to take in. Would you like me to look at it for you?";

        private const string Offer =
            "{\"card_text\":\"" + Text + "\",\"chart\":\"C1\",\"cited_ids\":[\"D1\"]}";

        private FakeSidecar _sidecar;
        private BeforeRenderInBatchMode _beforeRender;

        [SetUp]
        public void StartTheTestClockAndTheSidecar_AndDrawTheRaysInBatchMode()
        {
            Clock = new HandClock();
            _sidecar = FakeSidecar.AsUnderProactive(moment => (Offer, null), Clock);
            _beforeRender = BeforeRenderInBatchMode.Begin();
        }

        protected override void AfterTheSpaceCloses()
        {
            if (_beforeRender != null) _beforeRender.End();
            _sidecar?.Dispose();
            _sidecar = null;
        }

        // ---- Opening the Space and reaching a Card ----

        /// <summary>
        /// Opens the fixture <c>cars</c> Space under <c>proactive</c>, calling the fake sidecar, and waits for the
        /// session to start, the User facing the middle Chart from 0.
        /// </summary>
        private IEnumerator OpenUnderProactive()
        {
            yield return Open("--dataset", "cars", "--condition", "proactive", "--sidecar", _sidecar.Url);
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
            Assert.That(Events().OfType<ChartFaced>().Select(f => f.SessionTime), Is.EqualTo(new[] { 0.0 }),
                "the session didn't start facing a Chart");
        }

        /// <summary>
        /// Opens the Space and reaches a Card above the left Chart: a turn to it at once, for its Visit (V1), a Dwell on
        /// <see cref="Row"/> there with <paramref name="hand"/>'s ray (D1), then a pause, whose moment, H1, is answered
        /// with an offer, shown above it.
        /// </summary>
        private IEnumerator ACardAboveTheLeftChart(Hand hand = Hand.Right)
        {
            yield return OpenUnderProactive();
            yield return Rig.LookAt(MiddleOfChart(Left));
            yield return Clock.Pass(2);
            yield return Dwell(hand, Left, Row);
            yield return Clock.Pass(3);
            yield return Answered("H1");
            Assert.That(Shown().Select(s => s.Moment), Is.EqualTo(new[] { "H1" }), "the Cards shown");
        }

        /// <summary>
        /// Waits until <c>events.jsonl</c> has the sidecar's answer about <paramref name="moment"/>, and what became of
        /// its Card, which follows it at once.
        /// </summary>
        private IEnumerator Answered(string moment)
        {
            yield return WaitFor(() => Events().OfType<AgentResponse>().Any(r => r.Id == moment));
            Assert.That(Events().OfType<AgentResponse>().Select(r => r.Id), Does.Contain(moment),
                "no answer about " + moment + ", after " +
                string.Join(", ", Events().Select(e => e.Type + " at " + e.SessionTime)));
        }

        // ---- Reading the session folder ----

        private CardShown[] Shown() => Events().OfType<CardShown>().ToArray();

        /// <summary>Every event about a Card, <c>card_shown</c> to <c>card_faded</c>, in order.</summary>
        private SessionEvent[] CardEvents() => Events().Where(e => e.Type.StartsWith("card_")).ToArray();

        // ---- What the Space shows ----

        private static GameObject Left => ChartsLeftToRight()[0];
        private static GameObject Middle => ChartsLeftToRight()[1];
        private static GameObject Right => ChartsLeftToRight()[2];

        private static Transform Head => Camera.main.transform;

        /// <summary>The Card showing, as the Space built it; null when none shows.</summary>
        private static GameObject ShowingCard() =>
            Object.FindObjectsOfType<Transform>().Select(t => t.gameObject)
                .SingleOrDefault(g => g.name.StartsWith("Card H", StringComparison.Ordinal));

        /// <summary>The Card's pale panel, behind its text; fails the test when no Card shows.</summary>
        private static Renderer Panel()
        {
            var card = ShowingCard();
            Assert.That(card, Is.Not.Null, "no Card shows");
            return card.transform.Find("Card Panel").GetComponent<Renderer>();
        }

        private static TextMesh CardText()
        {
            var card = ShowingCard();
            Assert.That(card, Is.Not.Null, "no Card shows");
            return card.GetComponentInChildren<TextMesh>();
        }

        private static Vector3 Flat(Vector3 v) => new Vector3(v.x, 0, v.z);

        /// <summary>
        /// Checks the Card showing stands over the middle of <paramref name="chart"/>, its panel's bottom edge 8 cm
        /// above the top of everything the Chart draws, upright and turned about the vertical to face the head.
        /// </summary>
        private static void AssertAboveTheMiddleOf_FacingTheHead(GameObject chart)
        {
            var panel = Panel().bounds;
            var drawn = BoundsOf(chart);
            Assert.That(Vector3.Distance(Flat(panel.center), Flat(drawn.center)), Is.LessThan(0.02f),
                "the Card isn't over the middle of " + chart.name);
            Assert.That(panel.min.y - drawn.max.y, Is.EqualTo(0.08f).Within(0.01f),
                "the Card's panel's bottom edge against the top of everything " + chart.name + " draws");

            var card = ShowingCard().transform;
            Assert.That(Vector3.Angle(card.up, Vector3.up), Is.LessThan(0.1f), "the Card isn't upright");
            // Text reads from behind its forward, so a Card facing the head points its forward away from it.
            Assert.That(Vector3.Angle(card.forward, Flat(card.position - Head.position)), Is.LessThan(0.5f),
                "the Card doesn't face the head");
        }

        // ---- Where a Card shows ----

        [UnityTest]
        public IEnumerator ACard_ShowsOverTheFacedChartsMiddle_JustAboveAllItDraws_CoveringNothing_UprightFacingTheHead()
        {
            yield return ACardAboveTheLeftChart();

            AssertAboveTheMiddleOf_FacingTheHead(Left);
            // As the User sees it, the panel covers nothing the Chart draws: no Mark, axis or label.
            var frame = CaptureFrame.Now();
            var panel = frame.Around(Panel());
            foreach (var drawn in Left.GetComponentsInChildren<Renderer>().Where(r => r.enabled))
                Assert.That(frame.Around(drawn).Overlaps(panel), Is.False,
                    "the Card covers " + drawn.name + " of " + Left.name);

            // card_shown comes straight after the answer, with its Card, naming the faced Chart's Spec file.
            var events = Events();
            var answer = Array.FindIndex(events, e => e is AgentResponse r && r.Id == "H1");
            var shown = events[answer + 1] as CardShown;
            Assert.That(shown, Is.Not.Null, "after the answer about H1 comes " + events[answer + 1].Type);
            var card = ((AgentResponse)events[answer]).Card;
            Assert.That(card, Is.Not.Null, "the answer about H1 has no Card");
            Assert.That((shown.Card.Text, shown.Card.Chart), Is.EqualTo((card.Text, card.Chart)));
            Assert.That(shown.Card.CitedIds, Is.EqualTo(card.CitedIds));
            Assert.That((shown.Moment, shown.Chart), Is.EqualTo(("H1", "01-horsepower-mpg.json")));
        }

        // ---- The haptic pulse ----

        /// <summary>
        /// The pulses as a second Card shows, its Dwell done with <paramref name="hand"/>'s ray, after one shown with
        /// the first Dwell done with the other's and dismissed with B.
        /// </summary>
        private IEnumerator TheSecondDwellDoneWith(Hand hand)
        {
            var other = hand == Hand.Left ? Hand.Right : Hand.Left;
            yield return ACardAboveTheLeftChart(other);
            yield return Rig.Press(Hand.Right, TouchButton.B);
            yield return Rig.Release(Hand.Right, TouchButton.B);
            Assert.That(ShowingCard(), Is.Null, "B didn't dismiss the first Card");

            yield return Dwell(hand, Left, Row + 2);
            yield return Clock.Pass(3);
            yield return WaitFor(() => Shown().Length == 2);

            Assert.That(Shown().Select(s => s.Hand), Is.EqualTo(new[] { other, hand }));
            // One pulse a Card, each on the hand that last pointed.
            Assert.That(Rig.HapticImpulses.Select(p => p.Hand), Is.EqualTo(new[] { other, hand }), "the pulses");
            var pulse = Rig.HapticImpulses.Last();
            Assert.That(pulse.Amplitude, Is.GreaterThan(0).And.LessThanOrEqualTo(1));
            Assert.That(pulse.Duration, Is.GreaterThan(0).And.LessThanOrEqualTo(0.25f), "a brief pulse");
        }

        [UnityTest]
        public IEnumerator TheSecondDwellDoneWithTheLeftRay_PulsesTheLeftControllerOnceAsTheCardShows_AndItsHandIsLeft()
        {
            yield return TheSecondDwellDoneWith(Hand.Left);
        }

        [UnityTest]
        public IEnumerator TheSecondDwellDoneWithTheRightRay_PulsesTheRightControllerOnceAsTheCardShows_AndItsHandIsRight()
        {
            yield return TheSecondDwellDoneWith(Hand.Right);
        }

        [UnityTest]
        public IEnumerator WalkingToOneSide_KeepsTheCardTurnedToTheHead_AndAboveTheChart()
        {
            yield return ACardAboveTheLeftChart();
            var facing = ShowingCard().transform.forward;

            foreach (var place in new[] { new Vector3(-1.2f, 0, 0.3f), new Vector3(1.2f, 0, -0.3f) })
            {
                yield return Rig.WalkTo(place);
                yield return Rig.LookAt(MiddleOfChart(Left));

                AssertAboveTheMiddleOf_FacingTheHead(Left);
                Assert.That(Vector3.Angle(ShowingCard().transform.forward, facing), Is.GreaterThan(10),
                    "the Card didn't turn as the User walked to " + place);
            }

            Assert.That(CardEvents().OfType<CardShown>().Count(), Is.EqualTo(1));
            Assert.That(CardEvents().Last(), Is.TypeOf<CardShown>(), "walking took the Card down");
        }

        // ---- What a Card says ----

        [UnityTest]
        public IEnumerator TheCardsText_IsItsCardText_Wrapped_KeepingASpecFileOnOneLine()
        {
            yield return ACardAboveTheLeftChart();

            var card = Shown().Single().Card;
            Assert.That(card.Text, Is.EqualTo(Text));
            var lines = CardText().text.Split('\n');
            Assert.That(lines, Has.Length.GreaterThan(1), "the Card's text isn't wrapped");
            Assert.That(string.Join(" ", lines), Is.EqualTo(card.Text));
            Assert.That(ChartsLeftToRight().Select(c => c.name).Where(n => lines.Any(l => l.Contains(n))),
                Is.EqualTo(new[] { "01-horsepower-mpg.json" }), "the Spec files the text names on one line");
        }

        // ---- B, the trigger and the grip ----

        [UnityTest]
        public IEnumerator BOnTheRightController_RemovesTheCardAtOnce_AndLogsCardDismissed_ThenBWithNoCardLogsNothing()
        {
            yield return ACardAboveTheLeftChart();
            yield return Clock.Pass(3);

            yield return Rig.Press(Hand.Right, TouchButton.B);
            // Gone by the end of the frame B came in.
            yield return null;
            Assert.That(ShowingCard(), Is.Null, "the Card still shows after B");
            yield return Rig.Release(Hand.Right, TouchButton.B);

            var dismissed = CardEvents().Last() as CardDismissed;
            Assert.That(dismissed, Is.Not.Null, "B logged " + CardEvents().Last().Type);
            Assert.That(dismissed.Moment, Is.EqualTo("H1"));
            Assert.That(dismissed.ShownFor, Is.EqualTo(3).Within(1e-6));

            var logged = Events().Length;
            yield return Rig.Press(Hand.Right, TouchButton.B);
            yield return Rig.Release(Hand.Right, TouchButton.B);
            yield return Clock.Pass(0.05);
            Assert.That(Events().Skip(logged).Select(e => e.Type).Where(t => t != "head_sampled"), Is.Empty,
                "B with no Card logged something");
        }

        [UnityTest]
        public IEnumerator TheTrigger_DoesNothingToAShowingCard_AndTheGripStillGrabsAChartsAnchor()
        {
            yield return ACardAboveTheLeftChart();
            var cardEvents = CardEvents().Length;

            yield return Rig.Press(Hand.Right, TouchButton.Trigger);
            yield return Clock.Pass(1);
            yield return Rig.Release(Hand.Right, TouchButton.Trigger);

            Assert.That(Events().OfType<ButtonPressed>().Select(b => (b.Hand, b.Button)),
                Is.EqualTo(new[] { (Hand.Right, ControllerButton.Trigger) }), "the trigger didn't go down");
            Assert.That(ShowingCard(), Is.Not.Null, "the trigger took the Card down");
            Assert.That(CardEvents(), Has.Length.EqualTo(cardEvents), "the trigger did something to the Card");

            yield return Rig.AimRay(Hand.Right, MiddleOfAnchor(Left));
            yield return Rig.Press(Hand.Right, TouchButton.Grip);
            Assert.That(Events().OfType<ChartGrabbed>().Select(g => (g.Hand, g.Chart)),
                Is.EqualTo(new[] { (Hand.Right, Left.name) }), "the grip didn't grab the Chart's anchor");
            yield return Rig.Release(Hand.Right, TouchButton.Grip);
            yield return Rig.AimAtNothing(Hand.Right);
        }

        // ---- A Card left alone ----

        [UnityTest]
        public IEnumerator AnUnansweredCard_FadesOutOverASecondAfterAbout14s_AndCardIgnoredHasShownForAbout15()
        {
            yield return ACardAboveTheLeftChart();

            yield return Clock.Pass(13.9);
            Assert.That((Panel().sharedMaterial.color.a, CardText().color.a), Is.EqualTo((1f, 1f)),
                "the Card has begun to fade before 14 s");
            yield return Clock.Pass(0.6);
            Assert.That(Panel().sharedMaterial.color.a, Is.EqualTo(0.5f).Within(0.05f), "the panel half way out");
            Assert.That(CardText().color.a, Is.EqualTo(0.5f).Within(0.05f), "the text half way out");
            Assert.That(CardEvents().Last(), Is.TypeOf<CardShown>(), "the Card went before 15 s");
            yield return Clock.Pass(0.6);
            yield return null;

            Assert.That(ShowingCard(), Is.Null, "the Card still shows after 15 s");
            var ignored = CardEvents().Last() as CardIgnored;
            Assert.That(ignored, Is.Not.Null, "the fade logged " + CardEvents().Last().Type);
            Assert.That(ignored.Moment, Is.EqualTo("H1"));
            Assert.That(ignored.ShownFor, Is.EqualTo(15).Within(0.15));
        }

        // ---- Cards not shown ----

        [UnityTest]
        public IEnumerator WithTheSidecarHoldingItsAnswer_TurningAwayAndBackBeforeTheCardArrives_ShowsNothing_AndLogsStale()
        {
            _sidecar.Delay = 2;
            yield return OpenUnderProactive();
            yield return Rig.LookAt(MiddleOfChart(Left));
            yield return Clock.Pass(2);
            yield return Dwell(Hand.Right, Left, Row);
            yield return Clock.Pass(3);
            yield return WaitFor(() => _sidecar.Moments.Length == 1);
            Assert.That(_sidecar.Moments, Has.Length.EqualTo(1), "H1's request didn't reach the sidecar");

            yield return Rig.LookAt(MiddleOfChart(Middle));
            yield return Clock.Pass(0.2);
            yield return Rig.LookAt(MiddleOfChart(Left));
            Assert.That(Events().OfType<ChartFaced>().Select(f => f.Chart).Reverse().Take(3).Reverse(),
                Is.EqualTo(new[] { Left.name, Middle.name, Left.name }), "the turn away and back");
            yield return Clock.Pass(2);
            yield return Answered("H1");

            var suppressed = CardEvents().OfType<CardSuppressed>().Single(s => s.Moment == "H1");
            Assert.That(suppressed.Reason, Is.EqualTo("stale"));
            Assert.That(suppressed.Card?.Text, Is.EqualTo(Text), "the Card given");
            Assert.That(Shown(), Is.Empty);
            Assert.That(ShowingCard(), Is.Null);
        }

        // ---- Captures ----

        [UnityTest]
        public IEnumerator CapturesTakenWhileACardShows_IncludeIt()
        {
            yield return ACardAboveTheLeftChart();
            var frame = CaptureFrame.Now();
            var bounds = Panel().bounds;
            frame.InFrame(bounds.min, "the panel's corner");
            frame.InFrame(bounds.max, "the panel's corner");
            var panel = frame.Around(bounds);

            // A Dwell on another row of the left Chart, captured 0.8 s in, as V1-D2.jpg, while the Card shows.
            yield return Dwell(Hand.Right, Left, 5);
            Assert.That(Events().OfType<CaptureTaken>().Select(c => c.File), Does.Contain("captures/V1-D2.jpg"));
            CapturePixels during = null, before = null;
            yield return Captures.Saved("captures/V1-D2.jpg");
            during = CapturePixels.Load(Path.Combine(SessionFolder, "captures", "V1-D2.jpg"));
            // H1's own capture, of the same view, was taken at the moment, before its Card came.
            yield return Captures.Saved("captures/H1.jpg");
            before = CapturePixels.Load(Path.Combine(SessionFolder, "captures", "H1.jpg"));

            var area = panel.width * panel.height;
            Assert.That(during.Count(SpaceColors.CardBackground, panel, PanelTolerance), Is.GreaterThan(0.4f * area),
                during + " doesn't show the Card's panel in " + panel);
            Assert.That(before.Count(SpaceColors.CardBackground, panel, PanelTolerance), Is.LessThan(0.05f * area),
                before + " shows the Card's panel before it came");
        }
    }
}
