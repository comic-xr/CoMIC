using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using static ProactiveVLM.Tests.IrisSession;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Finding the Help-Needed Moments in a session's events: which are a long pause, which are repetition, what counts
    /// as an action, and how each is logged to <c>events.jsonl</c>.
    /// </summary>
    public class HelpNeededMomentsTests
    {
        private static readonly SpacePose BarsPose = new SpacePose(0, 1.5, 2.2, 0, 0, 0, 1);

        private static SessionEvent Grab(double t, string chart = Bars, Hand hand = Hand.Right) =>
            new ChartGrabbed(t, Start.AddSeconds(t), hand, chart, BarsPose);

        private static SessionEvent Release(double t, string chart = Bars, Hand hand = Hand.Right) =>
            new ChartReleased(t, Start.AddSeconds(t), hand, chart, BarsPose);

        private static SessionEvent Head(double t) => new HeadSampled(t, Start.AddSeconds(t), BarsPose);

        /// <summary>
        /// A session as the Space runs it: each event goes to the Attention History, then to the moments; between
        /// events the clock moves on a frame at a time, as <c>SessionLog</c> does.
        /// </summary>
        private sealed class Session
        {
            private readonly AttentionHistory _history;
            private readonly HelpNeededMoments _moments;
            private readonly double _frameSeconds;
            private double _frame;

            public readonly List<HelpNeededMoment> Moments = new List<HelpNeededMoment>();

            /// <param name="frames">Frames a second; 0 for none, the clock moving on only at each event.</param>
            public Session(double pauseSeconds = 3, double frames = 72)
            {
                var thresholds = Thresholds();
                thresholds.PauseSeconds = pauseSeconds;
                _history = new AttentionHistory(thresholds);
                _moments = new HelpNeededMoments(_history, thresholds);
                _frameSeconds = frames == 0 ? 0 : 1 / frames;
            }

            public Session Play(params SessionEvent[] events)
            {
                foreach (var e in events)
                {
                    Until(e.SessionTime);
                    _history.Add(e);
                    Moments.AddRange(_moments.Follow(e));
                }

                return this;
            }

            public Session Until(double time)
            {
                if (_frameSeconds == 0) return this;
                for (; _frame < time; _frame += _frameSeconds) Frame(_frame);
                Frame(time);
                return this;
            }

            private void Frame(double t)
            {
                _history.Advance(t);
                Moments.AddRange(_moments.Advance(t));
            }

            /// <summary>Each moment's kind and when it was, to read at a glance.</summary>
            public IEnumerable<string> Summary => Moments.Select(m => m.Id + " " + HelpNeededMoment.NameOf(m.Kind) + " " +
                                                                      m.SessionTime.ToString("0.###",
                                                                          System.Globalization.CultureInfo.InvariantCulture));
        }

        [Test]
        public void ALongPause_IsAMoment_WrittenAsOneLineOfEventsJsonl()
        {
            var session = new Session().Play(Opened()).Until(3.5);

            Assert.That(session.Moments.Select(m => m.ToJsonLine()), Is.EqualTo(new[]
            {
                "{\"type\":\"help_needed_moment\",\"session_time\":3,\"utc\":\"2026-10-23T20:46:08.000000Z\"," +
                "\"id\":\"H1\",\"kind\":\"pause\",\"chart\":null,\"row_index\":null,\"since\":0,\"sustained\":null," +
                "\"record\":null,\"earlier_record\":null,\"faced_chart\":null}",
            }));
        }

        [Test]
        public void AShortPause_IsNoMoment()
        {
            var session = new Session().Play(Opened()).Until(2.9);

            Assert.That(session.Moments, Is.Empty);
        }

        [Test]
        public void APause_ReportsAtMostOneMoment_HoweverLongItLasts()
        {
            var session = new Session().Play(Opened()).Until(30);

            Assert.That(session.Summary, Is.EqualTo(new[] { "H1 pause 3" }));
        }

        [Test]
        public void ThePauseThreshold_SetsHowLongAPauseMustLast()
        {
            var session = new Session(pauseSeconds: 5).Play(Opened()).Until(4.9);
            Assert.That(session.Moments, Is.Empty);

            session.Until(5.1);
            Assert.That(session.Summary, Is.EqualTo(new[] { "H1 pause 5" }));
        }

        [Test]
        public void AHoverStarting_AHoverEnding_AGrabAndLettingGo_EachStartTheNextPause()
        {
            var session = new Session().Play(
                Opened(),
                Hover(1, Bars, 7), Leave(2, Bars, 7),
                Grab(4), Release(6)).Until(30);

            // Each comes less than the threshold after the one before, so only the stretch after the last is a pause.
            Assert.That(session.Moments.Select(m => (m.Since, m.SessionTime)), Is.EqualTo(new[] { (6.0, 9.0) }));
        }

        [Test]
        public void ANewChartVisit_StartsTheNextPause_FromWhenItStarted()
        {
            var session = new Session().Play(Opened(), Faced(1, Bars)).Until(30);

            Assert.That(session.Moments.Select(m => (m.Since, m.SessionTime, m.Chart)),
                Is.EqualTo(new[] { (2.5, 5.5, Bars) }));
        }

        [Test]
        public void TurningTheHead_IsNotAnAction_SoThinkingWhileLookingAroundStillCountsAsAPause()
        {
            var session = new Session().Play(Opened(), Head(0.5), Faced(1, Bars), Head(1.1), Faced(1.2, null), Head(2));

            session.Until(3.1);

            Assert.That(session.Summary, Is.EqualTo(new[] { "H1 pause 3" }));
        }

        [Test]
        public void AButton_IsNotAnAction()
        {
            var session = new Session().Play(Opened(),
                new ButtonPressed(1, Start.AddSeconds(1), Hand.Right, ControllerButton.Trigger),
                new ButtonReleased(2, Start.AddSeconds(2), Hand.Right, ControllerButton.Trigger)).Until(3.1);

            Assert.That(session.Summary, Is.EqualTo(new[] { "H1 pause 3" }));
        }

        [Test]
        public void APause_NamesTheChartFacedThen()
        {
            var session = new Session().Play(Opened(), Faced(2, Heatmap), Faced(2.5, Bars)).Until(3.1);

            Assert.That(session.Moments.Single().Chart, Is.EqualTo(Bars));
            Assert.That(session.Moments.Single().FacedChart, Is.EqualTo(Bars));
        }

        [Test]
        public void AHoverHeldForTheThreshold_IsAMoment_AboutItsChartAndRow()
        {
            var session = new Session().Play(Opened(), Faced(0.5, Heatmap), Hover(1, Bars, 7)).Until(4.5);

            Assert.That(session.Moments.Select(m => m.ToJsonLine()), Is.EqualTo(new[]
            {
                "{\"type\":\"help_needed_moment\",\"session_time\":4,\"utc\":\"2026-10-23T20:46:09.000000Z\"," +
                "\"id\":\"H1\",\"kind\":\"pause\",\"chart\":\"02-sepal-width-bars.json\",\"row_index\":7,\"since\":1," +
                "\"sustained\":\"hover\",\"record\":null,\"earlier_record\":null," +
                "\"faced_chart\":\"03-sepal-density-heatmap.json\"}",
            }));
        }

        [Test]
        public void AGrabHeldForTheThreshold_IsAMoment_AboutItsChart()
        {
            var session = new Session().Play(Opened(), Grab(1)).Until(4.5);

            var moment = session.Moments.Single();
            Assert.That((moment.SessionTime, moment.Sustained, moment.Chart, moment.RowIndex),
                Is.EqualTo((4.0, "grab", Bars, (int?)null)));
        }

        [Test]
        public void AHoverHeld_CountsItsOwnDuration_ThoughOtherHoversComeAndGo()
        {
            var session = new Session().Play(Opened(),
                Hover(1, Bars, 7),
                Hover(1.5, Bars, 8), Leave(2, Bars, 8),
                Hover(2.5, Bars, 9), Leave(3, Bars, 9)).Until(4.5);

            Assert.That(session.Moments.Select(m => (m.SessionTime, m.Sustained, m.RowIndex)),
                Is.EqualTo(new[] { (4.0, "hover", (int?)7) }));
        }

        [Test]
        public void ASustainedInteraction_ReportsOnce_AndThePauseAfterItsEndIsTheNextMoment()
        {
            var session = new Session().Play(Opened(), Hover(1, Bars, 7), Leave(10, Bars, 7)).Until(30);

            Assert.That(session.Moments.Select(m => (m.SessionTime, m.Sustained)),
                Is.EqualTo(new[] { (4.0, "hover"), (13.0, (string)null) }));
        }

        [Test]
        public void ASustainedInteraction_InAPauseThatAlreadyReported_ReportsNothing()
        {
            // The grab's own 3 s and the pause it started are one stretch, and the hover's are the same pause.
            var session = new Session().Play(Opened(), Grab(1), Hover(1, Bars, 7)).Until(30);

            Assert.That(session.Summary, Is.EqualTo(new[] { "H1 pause 4" }));
        }

        // ---- Repetition: returning to a Chart ----

        /// <summary>Faces a Chart for the Chart Visit threshold and on, so it's a Visit, from <paramref name="t"/>.</summary>
        private static SessionEvent Visit(double t, string chart) => Faced(t, chart);

        [Test]
        public void ReturningToAChart_WithNoNewSeenRowsSince_IsAMoment_WrittenAsOneLineOfEventsJsonl()
        {
            var session = new Session().Play(Opened(), Visit(1, Bars), Visit(3, Heatmap), Visit(5, Bars)).Until(7);

            Assert.That(session.Moments.Select(m => m.ToJsonLine()), Is.EqualTo(new[]
            {
                "{\"type\":\"help_needed_moment\",\"session_time\":6.5,\"utc\":\"2026-10-23T20:46:11.500000Z\"," +
                "\"id\":\"H1\",\"kind\":\"returned_to_chart\",\"chart\":\"02-sepal-width-bars.json\",\"row_index\":null," +
                "\"since\":1,\"sustained\":null,\"record\":\"V3\",\"earlier_record\":\"V1\"," +
                "\"faced_chart\":\"02-sepal-width-bars.json\"}",
            }));
        }

        [Test]
        public void AFirstVisitToAChart_IsNotARepetition()
        {
            var session = new Session().Play(Opened(), Visit(1, Bars), Visit(3, Heatmap), Visit(5, Petals)).Until(7);

            Assert.That(session.Moments, Is.Empty);
        }

        [Test]
        public void ReturningToAChart_AfterANewSeenRowElsewhere_IsNotARepetition()
        {
            var session = new Session().Play(new[]
            {
                new[] { Opened(), Visit(1, Bars), Visit(3, Heatmap) },
                Read(3.2, Heatmap, 7),
                new[] { Visit(5, Bars) },
            }.SelectMany(e => e).ToArray()).Until(7);

            Assert.That(session.Moments, Is.Empty);
        }

        [Test]
        public void ARowReadDuringTheLastVisit_IsNewSinceThen_SoOnlyTheReturnAfterThatRepeats()
        {
            var session = new Session().Play(new[]
            {
                new[] { Opened(), Visit(1, Bars) },
                Read(1.2, Bars, 7),
                new[] { Visit(3, Heatmap), Visit(5, Bars), Visit(7, Heatmap), Visit(9, Bars) },
            }.SelectMany(e => e).ToArray()).Until(11);

            // V3 returns to Bars having read row 7 in V1. V4 returns to Heatmap with nothing new since V2; V5, with
            // nothing new since V3 either, is the same run of returns.
            Assert.That(session.Moments.Select(m => (m.Record, m.EarlierRecord)),
                Is.EqualTo(new[] { ("V4", "V2") }));
        }

        [Test]
        public void ARowReadWhileAwayFromAChart_ThenNothing_MakesTheReturnAfterThatRepeat()
        {
            var session = new Session().Play(new[]
            {
                new[] { Opened(), Visit(1, Bars), Visit(3, Heatmap) },
                Read(3.2, Heatmap, 7),
                new[] { Visit(5, Bars), Visit(7, Petals), Visit(9, Bars) },
            }.SelectMany(e => e).ToArray()).Until(11);

            // V3 is back on Bars with row 7 new since V1; V5 is back with nothing new since V3.
            Assert.That(session.Moments.Select(m => (m.Record, m.EarlierRecord)),
                Is.EqualTo(new[] { ("V5", "V3") }));
        }

        [Test]
        public void TurningBackAndForth_WithNoNewSeenRows_IsOneMoment_NotOneAReturn()
        {
            var session = new Session().Play(Opened(), Visit(1, Bars), Visit(3, Heatmap), Visit(5, Bars),
                Visit(7, Heatmap), Visit(9, Bars), Visit(11, Heatmap)).Until(13);

            // V3 is the first return; V4 to V6 are the same run of turning, with still no row read.
            Assert.That(session.Moments.Select(m => (m.Record, m.EarlierRecord)), Is.EqualTo(new[] { ("V3", "V1") }));
        }

        [Test]
        public void ANewSeenRow_EndsARunOfReturns_SoTheNextRunReportsAgain()
        {
            var session = new Session().Play(new[]
            {
                new[] { Opened(), Visit(1, Bars), Visit(3, Heatmap), Visit(5, Bars) },
                Read(5.6, Bars, 7),
                new[] { Visit(7, Heatmap), Visit(9, Bars), Visit(11, Heatmap), Visit(13, Bars) },
            }.SelectMany(e => e).ToArray()).Until(15);

            // V3 is the first run. Row 7, read during V3, is new to V4 and V5; V6 is back on the heatmap with nothing
            // new since V4, the second run, and V7 is the same run.
            Assert.That(session.Moments.Select(m => (m.Record, m.EarlierRecord)),
                Is.EqualTo(new[] { ("V3", "V1"), ("V6", "V4") }));
        }

        [Test]
        public void ARowReadJustAsTheUserReturned_BeforeItsVisitStarted_IsNew()
        {
            var session = new Session().Play(new[]
            {
                new[] { Opened(), Visit(1, Bars), Visit(3, Heatmap), Visit(5, Bars) },
                Read(5.1, Bars, 7),
            }.SelectMany(e => e).ToArray()).Until(7);

            Assert.That(session.Moments, Is.Empty);
        }

        // ---- Repetition: re-reading a row ----

        [Test]
        public void ReReadingARow_WithNoNewSeenRowsSince_IsAMoment_WrittenAsOneLineOfEventsJsonl()
        {
            var session = new Session().Play(Read(1, Bars, 7).Prepend(Opened()).Concat(Read(3, Heatmap, 7)).ToArray())
                .Until(5);

            Assert.That(session.Moments.Select(m => m.ToJsonLine()), Is.EqualTo(new[]
            {
                "{\"type\":\"help_needed_moment\",\"session_time\":4.3,\"utc\":\"2026-10-23T20:46:09.300000Z\"," +
                "\"id\":\"H1\",\"kind\":\"reread_row\",\"chart\":\"03-sepal-density-heatmap.json\",\"row_index\":7," +
                "\"since\":2.3,\"sustained\":null,\"record\":\"D2\",\"earlier_record\":\"D1\",\"faced_chart\":null}",
            }));
        }

        [Test]
        public void ReReadingARow_AfterANewSeenRow_IsNotARepetition()
        {
            var session = new Session().Play(
                Read(1, Bars, 7).Concat(Read(2.5, Bars, 8)).Concat(Read(4, Bars, 7)).Prepend(Opened()).ToArray())
                .Until(6);

            Assert.That(session.Moments, Is.Empty);
        }

        [Test]
        public void ReReadingARowAgain_ComparesWithTheLastTimeItWasRead()
        {
            var session = new Session().Play(Read(1, Bars, 7).Concat(Read(2.5, Bars, 8)).Concat(Read(4, Bars, 7))
                .Concat(Read(5.5, Bars, 7)).Prepend(Opened()).ToArray()).Until(8);

            Assert.That(session.Moments.Select(m => (m.Record, m.EarlierRecord)),
                Is.EqualTo(new[] { ("D4", "D3") }));
        }

        [Test]
        public void HoveringARowAgainTooBrieflyToRead_IsNotARepetition()
        {
            var session = new Session().Play(Read(1, Bars, 7).Prepend(Opened())
                .Concat(new[] { Hover(3, Bars, 7), Leave(3.2, Bars, 7) }).ToArray()).Until(4);

            Assert.That(session.Moments, Is.Empty);
        }

        [Test]
        public void ARowFinishedAsTheSessionEnds_IsNoMoment_SoSessionEndedStaysLast()
        {
            var session = new Session().Play(Read(1, Bars, 7).Prepend(Opened()).Concat(new[]
            {
                Hover(3, Bars, 7),
                new SessionEnded(4, Start.AddSeconds(4)),
            }).ToArray());

            Assert.That(session.Moments, Is.Empty);
        }

        // ---- At most one moment a pause ----

        [Test]
        public void ThePauseAfterAReturn_ReportsNothingMore_UntilTheNextAction()
        {
            var session = new Session().Play(Opened(), Visit(1, Bars), Visit(3, Heatmap), Visit(5, Bars)).Until(20);
            Assert.That(session.Summary, Is.EqualTo(new[] { "H1 returned_to_chart 6.5" }));

            session.Play(Hover(20, Bars, 7), Leave(20.1, Bars, 7)).Until(24);
            Assert.That(session.Summary, Is.EqualTo(new[] { "H1 returned_to_chart 6.5", "H2 pause 23.1" }));
        }

        [Test]
        public void ThePauseAfterAReRead_ReportsNothingMore()
        {
            var session = new Session().Play(Read(1, Bars, 7).Prepend(Opened()).Concat(Read(3, Bars, 7)).ToArray())
                .Until(20);

            Assert.That(session.Summary, Is.EqualTo(new[] { "H1 reread_row 4.3" }));
        }

        [Test]
        public void ASecondReReadInTheSamePause_ReportsNothing()
        {
            // Both hands read a row, and let go of them at once: the second Dwell finishes in the pause the first began.
            var session = new Session().Play(Opened(),
                Hover(1, Bars, 7), Hover(1, Heatmap, 8), Leave(2, Bars, 7), Leave(2, Heatmap, 8),
                Hover(3, Bars, 7), Hover(3, Heatmap, 8), Leave(4, Bars, 7), Leave(4, Heatmap, 8)).Until(20);

            Assert.That(session.Summary, Is.EqualTo(new[] { "H1 reread_row 4.3" }));
        }

        // ---- Replaying a session gives the same moments ----

        /// <summary>A session with some of everything, in order.</summary>
        private static SessionEvent[] Busy() => new[]
        {
            new[] { Opened(), Faced(0.37, Bars), Head(1) },
            Read(2.113, Bars, 7),
            new[] { Faced(5.01, Heatmap), Grab(7.5, Heatmap), Release(11.25, Heatmap), Faced(15.7, Bars) },
            Read(18.3, Bars, 7),
            new[] { Hover(19.6, Bars, 9), Hover(20, Bars, 10), Leave(20.2, Bars, 10) },
            new[] { Leave(24, Bars, 9), Faced(24.1, null), Faced(24.2, Heatmap), new SessionEnded(40, Start.AddSeconds(40)) },
        }.SelectMany(e => e).ToArray();

        private static string[] Lines(Session session) => session.Moments.Select(m => m.ToJsonLine()).ToArray();

        [Test]
        public void TheMoments_AreTheSame_WhateverTheFrameRate_AndWithNoFrames()
        {
            var live = Lines(new Session().Play(Busy()));

            Assert.That(live.Length, Is.GreaterThan(3));
            Assert.That(Lines(new Session(frames: 11).Play(Busy())), Is.EqualTo(live));
            Assert.That(Lines(new Session(frames: 0).Play(Busy())), Is.EqualTo(live));
        }

        /// <summary>The session's <c>events.jsonl</c>, written as <c>SessionLog</c> writes it.</summary>
        private static string Log(IEnumerable<SessionEvent> events, double pauseSeconds = 3)
        {
            var thresholds = Thresholds();
            thresholds.PauseSeconds = pauseSeconds;
            var history = new AttentionHistory(thresholds);
            var moments = new HelpNeededMoments(history, thresholds);
            var lines = new List<string>();
            foreach (var e in events)
            {
                history.Advance(e.SessionTime);
                lines.AddRange(moments.Advance(e.SessionTime).Select(m => m.ToJsonLine()));
                lines.Add(e.ToJsonLine());
                history.Add(e);
                lines.AddRange(moments.Follow(e).Select(m => m.ToJsonLine()));
            }

            return string.Join("\n", lines) + "\n";
        }

        [Test]
        public void ReplayingEventsJsonl_GivesTheMomentsItLogged()
        {
            var log = Log(Busy());
            var logged = log.Split('\n').Where(l => l.Contains("help_needed_moment")).ToArray();

            var replayed = HelpNeededMoments.Replay(log, Thresholds());

            Assert.That(logged, Is.Not.Empty);
            Assert.That(replayed.Select(m => m.ToJsonLine()), Is.EqualTo(logged));
        }

        [Test]
        public void ReplayingEventsJsonl_WithAnotherThreshold_GivesItsMoments()
        {
            var thresholds = Thresholds();
            thresholds.PauseSeconds = 10;

            var replayed = HelpNeededMoments.Replay(Log(Busy()), thresholds);

            Assert.That(replayed.Select(m => m.ToJsonLine()), Is.EqualTo(Lines(new Session(10).Play(Busy()))));
        }

        [Test]
        public void ReplayingEventsJsonl_WithABadLine_SaysWhichLine()
        {
            var bad = Assert.Throws<FormatException>(() => HelpNeededMoments.Replay(
                Opened().ToJsonLine() + "\n{\"type\":\"nonsense\"}\n", Thresholds()));

            Assert.That(bad.Message, Does.StartWith("events.jsonl line 2: "));
        }

        [TestCase(0)]
        [TestCase(1)]
        public void AMoment_ReadsBackAsTheSameLine(int which)
        {
            var moment = new Session().Play(which == 0
                ? new[] { Opened(), Hover(1, Bars, 7) }
                : new[] { Opened(), Visit(1, Bars), Visit(3, Heatmap), Visit(5, Bars) }).Until(7).Moments[0];

            var read = (HelpNeededMoment)SessionEvent.Parse(moment.ToJsonLine());

            Assert.That(read.ToJsonLine(), Is.EqualTo(moment.ToJsonLine()));
            Assert.That(read.Kind, Is.EqualTo(moment.Kind));
        }

        [Test]
        public void AThresholdOfNothing_MakesEveryActionAMoment_AndStillStops()
        {
            var session = new Session(pauseSeconds: 0, frames: 0).Play(Opened(), Hover(1, Bars, 7));

            Assert.That(session.Moments.Select(m => m.SessionTime), Is.EqualTo(new[] { 0.0, 1.0 }));
        }

        [Test]
        public void TheSessionEnding_StopsTheMoments_AndADueOneComesFirst()
        {
            var session = new Session(frames: 0).Play(Opened(), new SessionEnded(4, Start.AddSeconds(4)));
            Assert.That(session.Summary, Is.EqualTo(new[] { "H1 pause 3" }));

            session = new Session().Play(Opened(), new SessionEnded(1, Start.AddSeconds(1))).Until(30);
            Assert.That(session.Moments, Is.Empty);
        }
    }
}
