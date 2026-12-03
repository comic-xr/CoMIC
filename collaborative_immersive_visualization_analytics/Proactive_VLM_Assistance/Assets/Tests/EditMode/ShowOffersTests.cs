using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using static ProactiveVLM.Tests.OfferSession;
using static ProactiveVLM.Tests.IrisSession;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// What becomes of each answer about a Help-Needed Moment under <c>proactive</c>: an Offer Card shown above the
    /// faced Chart, on the hand that last pointed, or why not; dismissed with B, or ignored once it fades after 15 s;
    /// one at a time, whatever the User is doing; each step logged to <c>events.jsonl</c>; and when the model isn't
    /// asked at all.
    /// </summary>
    public class ShowOffersTests
    {
        private static System.DateTime At(double t) => Start.AddSeconds(t);

        private static readonly SpacePose BarsPose = new SpacePose(0, 1.5, 2.2, 0, 0, 0, 1);

        private static SessionEvent Grab(double t, Hand hand) =>
            new ChartGrabbed(t, Start.AddSeconds(t), hand, Bars, BarsPose);

        private static SessionEvent Release(double t, Hand hand) =>
            new ChartReleased(t, Start.AddSeconds(t), hand, Bars, BarsPose);

        private static SessionEvent Press(double t, Hand hand) =>
            new ButtonPressed(t, Start.AddSeconds(t), hand, ControllerButton.Trigger);

        private static SessionEvent Let(double t, Hand hand) =>
            new ButtonReleased(t, Start.AddSeconds(t), hand, ControllerButton.Trigger);

        /// <summary>The hand an offer answered at 10, for the last moment by then, facing Bars, pulses after these events.</summary>
        private static Hand PulsedAfter(params SessionEvent[] events)
        {
            var session = new OfferSession().Play(Opened(), Faced(1, Bars)).Play(events).Until(10);
            return ((CardShown)session.Answer(session.Reached.Last().Moment, 10)).Hand;
        }

        [Test]
        public void TheHandThatLastPointed_IsTheLastToHoverAMarkOrGrabAChart_OrTheRightBeforeEither()
        {
            Assert.That(PulsedAfter(), Is.EqualTo(Hand.Right), "before either hand pointed");
            Assert.That(PulsedAfter(Hover(2, Bars, 4, Hand.Left), Leave(2.1, Bars, 4, Hand.Left)),
                Is.EqualTo(Hand.Left));
            Assert.That(PulsedAfter(Hover(2, Bars, 4, Hand.Left), Leave(2.1, Bars, 4, Hand.Left),
                Grab(2.2, Hand.Right), Release(2.3, Hand.Right)), Is.EqualTo(Hand.Right));
            Assert.That(PulsedAfter(Grab(2.2, Hand.Left), Release(2.3, Hand.Left)), Is.EqualTo(Hand.Left));
            Assert.That(PulsedAfter(Hover(2, Bars, 4, Hand.Left), Leave(2.1, Bars, 4, Hand.Left),
                    Press(2.2, Hand.Right), Let(2.3, Hand.Right)), Is.EqualTo(Hand.Left),
                "a trigger pressed points at nothing");
        }

        [TestCase(200, "{\"moment\":\"H1\",\"card\":null,\"reason\":\"model_timeout\"}", null,
            "model_timeout", TestName = "The sidecar's reason, when it gives one")]
        [TestCase(422, "{\"moment\":\"H1\",\"error\":\"The moment isn't JSON.\",\"card\":null," +
                       "\"reason\":\"invalid_moment\"}", "HTTP/1.1 422 Unprocessable Entity",
            "invalid_moment", TestName = "The sidecar's reason, though the request failed")]
        [TestCase(0, null, "Cannot connect to destination host", "request_failed",
            TestName = "request_failed, when nothing answered")]
        [TestCase(500, "Internal Server Error", "HTTP/1.1 500 Internal Server Error", "request_failed",
            TestName = "request_failed, when the answer can't be read")]
        [TestCase(200, "{\"moment\":\"H1\",\"card\":null,\"reason\":null}", null, "no_card",
            TestName = "no_card, when the sidecar gives no Card and no reason")]
        [TestCase(200, "{\"moment\":\"H1\",\"card\":{\"rung\":\"link\"},\"reason\":null}", null, "no_card",
            TestName = "no_card, when its Card isn't in the response form")]
        public void AnAnswerWithNoCard_ShowsNothing_AndIsLoggedAsSuppressed_WithWhy(long status, string body,
            string networkError, string reason)
        {
            var session = PausedOnBars();

            var suppressed = session.Respond(session.At("H1"), 8, status, body, networkError);

            Assert.That(suppressed.ToJsonLine(), Does.EndWith(
                "\"moment\":\"H1\",\"reason\":\"" + reason + "\",\"card\":null}"));
            Assert.That(session.Cards.Showing, Is.Null);
        }

        [Test]
        public void B_WithNoCardShowing_DoesNothing()
        {
            var session = PausedOnBars();
            Assert.That(session.Cards.Dismiss(7.5, At(7.5)), Is.Null);

            session.Answer(session.At("H1"), 8);
            session.Cards.Dismiss(9, At(9));
            Assert.That(session.Cards.Dismiss(9.5, At(9.5)), Is.Null);
        }

        [Test]
        public void AnUnansweredOffer_ShowsWhole_ThenFadesOutOverItsLastSecond_AndIsIgnoredOnce()
        {
            var session = PausedOnBars();
            session.Answer(session.At("H1"), 8);

            Assert.That(new[] { 8, 15, 22, 22.5, 23 }.Select(t => session.Cards.Opacity(t)),
                Is.EqualTo(new[] { 1, 1, 1, 0.5, 0 }).Within(1e-9));
            Assert.That(session.Cards.Advance(23, At(23)), Is.InstanceOf<CardIgnored>());
            Assert.That(session.Cards.Advance(24, At(24)), Is.Null);
            Assert.That(session.Cards.Dismiss(24, At(24)), Is.Null, "B after it faded does nothing");
            Assert.That(new OfferSession().Cards.Opacity(5), Is.EqualTo(0), "no Card showing");
        }

        [Test]
        public void ADismissedOffer_IsNotIgnoredToo()
        {
            var session = PausedOnBars();
            session.Answer(session.At("H1"), 8);
            session.Cards.Dismiss(10, At(10));

            Assert.That(session.Cards.Advance(23, At(23)), Is.Null);
        }

        [Test]
        public void EveryCardEvent_ReadsBackFromItsLine()
        {
            var session = PausedOnBars();
            var lines = new[]
            {
                session.Answer(session.At("H1"), 8),
                session.Answer(session.At("H1"), 8.5, null, "model_silent"),
                session.Cards.Dismiss(9, At(9)),
                new CardIgnored(23, At(23), "H2", 15.000001),
                new CardFaded(40, At(40), "H3", 25.5),
            }.Select(e => e.ToJsonLine()).ToList();

            var read = lines.Select(SessionEvent.Parse).ToList();

            Assert.That(read.Select(e => e.ToJsonLine()), Is.EqualTo(lines));
            Assert.That(read.Select(e => e.Type), Is.EqualTo(new[]
                { "card_shown", "card_suppressed", "card_dismissed", "card_ignored", "card_faded" }));
            var shown = (CardShown)read[0];
            Assert.That(new object[] { shown.Moment, shown.Chart, shown.Hand, shown.Card.CitedIds.Single() },
                Is.EqualTo(new object[] { "H1", Bars, Hand.Right, "D1" }));
            Assert.That(((CardSuppressed)read[1]).Card, Is.Null);
            Assert.That(((CardGone)read[3]).ShownFor, Is.EqualTo(15.000001));
        }

        [Test]
        public void AnOffer_IsShownAboveTheChartFacedAtItsMoment_OnTheHandThatLastPointed_AndReadsBack()
        {
            var session = new OfferSession().Play(Opened(), Faced(1, Bars)).Until(2.5)
                .Play(Hover(3, Bars, 41, Hand.Left), Leave(4, Bars, 41, Hand.Left)).Until(7.1);

            var shown = session.Answer(session.At("H1"), 8);

            var line = "{\"type\":\"card_shown\",\"session_time\":8,\"utc\":\"2026-10-23T20:46:13.000000Z\"," +
                       "\"moment\":\"H1\",\"chart\":\"02-sepal-width-bars.json\",\"hand\":\"left\",\"card\":" + Offer +
                       "}";
            Assert.That(shown.ToJsonLine(), Is.EqualTo(line));
            Assert.That(session.Cards.Showing, Is.SameAs(shown));
            Assert.That(SessionEvent.Parse(line).ToJsonLine(), Is.EqualTo(line));
        }

        [Test]
        public void AnOffer_IsDiscarded_WhenTheFacedChartChangedBeforeItArrived()
        {
            var session = OfferSession.PausedOnBars().Play(Faced(7.5, Petals));

            var answered = (CardSuppressed)session.Answer(session.At("H1"), 8);

            Assert.That(answered.Reason, Is.EqualTo("stale"));
            Assert.That(answered.Card.Text, Does.StartWith("It seems as if"));
            Assert.That(session.Cards.Showing, Is.Null);
        }

        [Test]
        public void AnOffer_IsDiscarded_EvenWhenTheUserTurnedBackToTheChart()
        {
            var session = OfferSession.PausedOnBars().Play(Faced(7.5, Petals), Faced(7.8, Bars));

            var answered = (CardSuppressed)session.Answer(session.At("H1"), 8);

            Assert.That(answered.Reason, Is.EqualTo("stale"));
        }

        [Test]
        public void AMomentFallingDueJustAsTheUserTurns_IsAboutTheChartTheyLeft_SoItsOfferIsDiscarded()
        {
            var session = new OfferSession().Play(Opened(), Faced(1, Bars)).Until(2.5).Play(Faced(5.5, Petals));

            var answered = (CardSuppressed)session.Answer(session.At("H1"), 6);

            Assert.That(session.At("H1").FacedChart, Is.EqualTo(Bars));
            Assert.That(answered.Reason, Is.EqualTo("stale"));
        }

        [Test]
        public void AnOffer_ShowsWhateverTheUserIsDoing()
        {
            // Five seconds after the last Card, with a grip and a trigger held and a ray resting on a Mark.
            var session = OfferSession.PausedOnBars();
            session.Answer(session.At("H1"), 8);
            session.Cards.Dismiss(8.5, At(8.5));
            session.Play(new ButtonPressed(9, At(9), Hand.Right, ControllerButton.Grip),
                new ButtonPressed(9, At(9), Hand.Left, ControllerButton.Trigger),
                Hover(9, Bars, 3)).Until(12.1);

            var shown = session.Answer(session.At("H2"), 13);

            Assert.That(shown, Is.InstanceOf<CardShown>());
        }

        [Test]
        public void OnlyOneCardShows_AtATime()
        {
            var session = OfferSession.PausedOnBars();
            session.Answer(session.At("H1"), 8);
            session.Play(Hover(9, Bars, 3), Leave(10, Bars, 3)).Until(13.1);

            var answered = (CardSuppressed)session.Answer(session.At("H2"), 14);

            Assert.That(answered.Reason, Is.EqualTo("card_showing"));
        }

        [Test]
        public void AnAnswerWithNoOffer_IsLogged_WithTheSidecarsReason()
        {
            var session = OfferSession.PausedOnBars();

            var answered = (CardSuppressed)session.Answer(session.At("H1"), 8, null, "model_silent");

            Assert.That(answered.ToJsonLine(), Is.EqualTo(
                "{\"type\":\"card_suppressed\",\"session_time\":8,\"utc\":\"2026-10-23T20:46:13.000000Z\"," +
                "\"moment\":\"H1\",\"reason\":\"model_silent\",\"card\":null}"));
        }

        [Test]
        public void BDismissesTheOffer_AndUnansweredItFadesAfter15Seconds()
        {
            var session = OfferSession.PausedOnBars();
            session.Answer(session.At("H1"), 8);

            var dismissed = session.Cards.Dismiss(10, At(10));

            Assert.That(dismissed.ToJsonLine(), Does.Contain("\"type\":\"card_dismissed\""));
            Assert.That(dismissed.ToJsonLine(), Does.Contain("\"moment\":\"H1\",\"shown_for\":2"));

            var other = OfferSession.PausedOnBars();
            other.Answer(other.At("H1"), 8);
            Assert.That(other.Cards.Advance(22.9, At(22.9)), Is.Null);
            var gone = other.Cards.Advance(23, At(23));
            Assert.That(gone, Is.InstanceOf<CardIgnored>());
            Assert.That(gone.ShownFor, Is.EqualTo(15));
        }

        [Test]
        public void TheModelIsAsked_AboutAMomentWithAFacedChartAndNoCardShowing()
        {
            var session = OfferSession.PausedOnBars();

            Assert.That(session.Cards.Unasked(session.At("H1"), 7.1, At(7.1)), Is.Null);
        }

        [Test]
        public void TheModelIsntAsked_AboutAMomentWithNoFacedChart_AsNoOfferCouldShow()
        {
            var session = new OfferSession().Play(Opened()).Until(3.1);

            var silent = session.Cards.Unasked(session.At("H1"), 3.1, At(3.1));

            Assert.That((silent.Moment, silent.Reason, silent.Card), Is.EqualTo(("H1", "no_faced_chart", (Card)null)));
        }

        [Test]
        public void TheModelIsntAsked_WhileACardShows_SoReadingACard_DoesntBringAnotherAfterIt()
        {
            var session = OfferSession.PausedOnBars();
            session.Answer(session.At("H1"), 8);
            session.Play(Hover(9, Bars, 3), Leave(10, Bars, 3)).Until(13.1);

            var silent = session.Cards.Unasked(session.At("H2"), 13.1, At(13.1));

            Assert.That((silent.Moment, silent.Reason), Is.EqualTo(("H2", "card_showing")));
        }
    }
}
