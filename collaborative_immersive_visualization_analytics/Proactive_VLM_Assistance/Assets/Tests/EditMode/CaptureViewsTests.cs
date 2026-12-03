using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Which moments of a session call for a capture of the User's view: the start of each Chart Visit, and each
    /// Dwell, captured while its tooltip still shows its row, as the row reaches the Dwell threshold; and how each
    /// capture is named, and which one its Visit's record names.
    /// </summary>
    public class CaptureViewsTests
    {
        private const string Petals = "01-petals-sepals-3d.json";
        private const string Bars = "02-sepal-width-bars.json";
        private const string Scatter = "03-sepal-scatter.json";

        private static readonly DateTime Start = new DateTime(2026, 10, 23, 20, 46, 5, DateTimeKind.Utc);

        private static SessionEvent Opened() => new SpaceOpened(0, Start, new[]
        {
            new ChartOpened(Petals, new SpacePose(-1.5, 1, 1.25, 0, 0, 0, 1),
                new SpaceVector(-0.3, -0.3, -0.3), new SpaceVector(0.3, 0.3, 0.3), 150),
            new ChartOpened(Bars, new SpacePose(0, 1.5, 2.2, 0, 0, 0, 1),
                new SpaceVector(-0.3, -0.3, -0.01), new SpaceVector(0.3, 0.3, 0.01), 150),
            new ChartOpened(Scatter, new SpacePose(1.5, 1, 1.25, 0, 0, 0, 1),
                new SpaceVector(-0.3, -0.3, -0.01), new SpaceVector(0.3, 0.3, 0.01), 150),
        });

        private static MarkRow Mark(string chart, int rowIndex) => new MarkRow(chart, rowIndex, new[]
        {
            new KeyValuePair<string, string>("Id", (rowIndex + 1).ToString(CultureInfo.InvariantCulture)),
            new KeyValuePair<string, string>("Species", "Iris-setosa"),
        });

        private static SessionEvent Hover(double t, string chart, int row) =>
            new MarkHoverStarted(t, Start.AddSeconds(t), Hand.Right, Mark(chart, row), new[] { "Id" });

        private static SessionEvent Leave(double t, string chart, int row) =>
            new MarkHoverEnded(t, Start.AddSeconds(t), Hand.Right, Mark(chart, row), new[] { "Id" });

        private static SessionEvent Faced(double t, string chart) => new ChartFaced(t, Start.AddSeconds(t), chart);

        private static Thresholds Thresholds() =>
            new Thresholds { DwellSeconds = 0.8, FlickerGapSeconds = 0.3, ChartVisitSeconds = 1.5 };

        /// <summary>
        /// What a live session does with the events, fed one by one as the Space would, with a frame every 1/72 s
        /// between them and for 2 s after the last: each capture called for, as "file at time", or "file from ahead
        /// n at time" when it is a capture taken ahead, and each capture taken ahead, as "ahead n at time", or dropped,
        /// as "dropped n at time", the time being the frame or event that called for it, rounded to the tenth; and the
        /// records finished.
        /// </summary>
        private static (List<string> Captures, List<AttentionRecord> Records) Live(IEnumerable<SessionEvent> events)
        {
            var history = new AttentionHistory(Thresholds());
            var captures = new List<string>();
            var now = 0.0;
            string At() => " at " + Math.Round(now, 1).ToString(CultureInfo.InvariantCulture);
            history.CaptureDue += c => captures.Add(c.File + (c.Ahead == null ? "" : " from ahead " + c.Ahead) + At());
            history.CaptureAhead += n => captures.Add("ahead " + n + At());
            history.CaptureAheadDropped += n => captures.Add("dropped " + n + At());
            var records = new List<AttentionRecord>();
            var frame = 0.0;
            foreach (var e in events)
            {
                for (; frame < e.SessionTime; frame += 1.0 / 72) records.AddRange(history.Advance(now = frame));
                now = e.SessionTime;
                records.AddRange(history.Add(e));
            }

            for (var end = frame + 2; frame < end; frame += 1.0 / 72) records.AddRange(history.Advance(now = frame));
            return (captures, records);
        }

        [Test]
        public void AChartVisitStarting_CallsForACapture_ThenAndThere_NamedForTheVisit()
        {
            var (captures, _) = Live(new[] { Opened(), Faced(1, Bars), Faced(4, Scatter), Faced(7, null) });

            Assert.That(captures, Is.EqualTo(new[] { "captures/V1-start.jpg at 2.5", "captures/V2-start.jpg at 5.5" }));
        }

        [Test]
        public void EachDwell_IsCapturedAsItsRowReachesTheDwellThreshold_WhileItsTooltipShows_AndSavedOnceFinished()
        {
            var (captures, records) = Live(new[]
            {
                Opened(), Faced(1, Bars),
                // D1, 1 s. D2, 0.9 s: shorter. D3, 2 s: the longest. D4, 2 s: only as long.
                Hover(3, Bars, 1), Leave(4, Bars, 1),
                Hover(5, Bars, 2), Leave(5.9, Bars, 2),
                Hover(7, Bars, 3), Leave(9, Bars, 3),
                Hover(10, Bars, 4), Leave(12, Bars, 4),
                Faced(14, null),
            });

            Assert.That(captures, Is.EqualTo(new[]
            {
                "captures/V1-start.jpg at 2.5",
                "ahead 1 at 3.8", "captures/V1-D1.jpg from ahead 1 at 4.3",
                "ahead 2 at 5.8", "captures/V1-D2.jpg from ahead 2 at 6.2",
                "ahead 3 at 7.8", "captures/V1-D3.jpg from ahead 3 at 9.3",
                "ahead 4 at 10.8", "captures/V1-D4.jpg from ahead 4 at 12.3",
            }));
            Assert.That(records.OfType<ChartVisit>().Single().Capture, Is.EqualTo("captures/V1-D3.jpg"),
                "the Visit names its longest Dwell's, the first of two as long");
        }

        [Test]
        public void ARowShownTooBrieflyForADwell_IsNotCaptured_AndOneAwayAtTheThreshold_IsCapturedWhenItShowsAgain()
        {
            var (captures, _) = Live(new[]
            {
                Opened(), Faced(1, Bars),
                // A skim of 0.5 s. Then row 2 from 4, away from 4.7 to 4.9, within the flicker gap, until 5.5.
                Hover(3, Bars, 1), Leave(3.5, Bars, 1),
                Hover(4, Bars, 2), Leave(4.7, Bars, 2), Hover(4.9, Bars, 2), Leave(5.5, Bars, 2),
                Faced(7, null),
            });

            Assert.That(captures, Is.EqualTo(new[]
            {
                "captures/V1-start.jpg at 2.5", "ahead 1 at 4.9", "captures/V1-D1.jpg from ahead 1 at 5.8",
            }));
        }

        [Test]
        public void ADwellInNoChartVisit_FacingNoChart_OrInAGlance_IsCapturedToo_NamedForTheDwellAlone()
        {
            var (captures, records) = Live(new[]
            {
                Opened(), Hover(0.5, Petals, 3), Leave(1.5, Petals, 3),
                Faced(2, Bars), Hover(2.1, Bars, 41), Leave(3, Bars, 41), Faced(3.4, null),
            });

            Assert.That(captures, Is.EqualTo(new[]
            {
                "ahead 1 at 1.3", "captures/D1.jpg from ahead 1 at 1.8",
                "ahead 2 at 2.9", "captures/D2.jpg from ahead 2 at 3.4",
            }));
            Assert.That(records.OfType<ChartVisit>(), Is.Empty);
        }

        [Test]
        public void ADwellFinishedAfterTheUserTurnedAway_IsStillCaptured_AsItsTooltipShowedBefore_AndItsVisitNamesIt()
        {
            var (captures, records) = Live(new[]
            {
                Opened(), Faced(1, Bars), Hover(2, Bars, 41), Faced(3, Scatter), Faced(6, null), Leave(6.5, Bars, 41),
            });

            Assert.That(captures, Is.EqualTo(new[]
            {
                "captures/V1-start.jpg at 2.5", "ahead 1 at 2.8", "captures/V2-start.jpg at 4.5",
                "captures/V1-D1.jpg from ahead 1 at 6.8",
            }));
            Assert.That(records.OfType<ChartVisit>().Select(v => v.Id + " " + v.Capture),
                Is.EqualTo(new[] { "V2 captures/V2-start.jpg", "V1 captures/V1-D1.jpg" }));
        }

        [Test]
        public void ADwellHeldUntilItsVisitStarts_IsCapturedAsItShowed_AndSavedAsTheVisitStarts()
        {
            var (captures, records) = Live(new[]
            {
                // D1, 0.9 s, is over at 2 but waits for the Visit to start at 2.5. D2, 0.85 s, is shorter. D3, 1 s.
                Opened(), Faced(1, Bars), Hover(1.1, Bars, 41), Leave(2, Bars, 41),
                Hover(3, Bars, 5), Leave(3.85, Bars, 5), Hover(4, Bars, 6), Leave(5, Bars, 6), Faced(7, null),
            });

            Assert.That(captures, Is.EqualTo(new[]
            {
                "ahead 1 at 1.9", "captures/V1-start.jpg at 2.5", "captures/V1-D1.jpg from ahead 1 at 2.5",
                "ahead 2 at 3.8", "captures/V1-D2.jpg from ahead 2 at 4.2",
                "ahead 3 at 4.8", "captures/V1-D3.jpg from ahead 3 at 5.3",
            }));
            Assert.That(records.OfType<ChartVisit>().Single().Capture, Is.EqualTo("captures/V1-D3.jpg"));
        }

        [Test]
        public void DwellsFinishedAsTheSessionEnds_AreNotSaved_TheirCapturesTakenAheadDropped_AsTheSpaceIsClosing()
        {
            var (captures, records) = Live(new[]
            {
                // D1 is still within the flicker gap as the session ends; D2's tooltip still shows its row.
                Opened(), Faced(1, Bars), Hover(3, Bars, 1), Hover(4, Scatter, 2), Leave(5.8, Bars, 1),
                new SessionEnded(6, Start.AddSeconds(6)),
            });

            Assert.That(records.OfType<Dwell>().Select(d => d.Id), Is.EqualTo(new[] { "D1", "D2" }));
            Assert.That(captures, Is.EqualTo(new[]
            {
                "captures/V1-start.jpg at 2.5", "ahead 1 at 3.8", "ahead 2 at 4.8", "dropped 1 at 6", "dropped 2 at 6",
            }));
            Assert.That(records.OfType<ChartVisit>().Single().Capture, Is.EqualTo("captures/V1-start.jpg"));
        }

        [Test]
        public void ACaptureTaken_IsOneLineOfEventsJsonl_NamingItsFileVisitAndDwell_AndReadsBack()
        {
            var atStart = new CaptureTaken(2.5, Start.AddSeconds(2.5), "captures/V1-start.jpg", "V1", null);
            var atDwell = new CaptureTaken(4.3, Start.AddSeconds(4.3), "captures/V1-D1.jpg", "V1", "D1");

            Assert.That(atStart.ToJsonLine(), Is.EqualTo(
                "{\"type\":\"capture_taken\",\"session_time\":2.5,\"utc\":\"2026-10-23T20:46:07.500000Z\"," +
                "\"file\":\"captures/V1-start.jpg\",\"chart_visit\":\"V1\",\"dwell\":null,\"moment\":null}"));
            var read = (CaptureTaken)SessionEvent.Parse(atDwell.ToJsonLine());
            Assert.That(new[] { read.File, read.ChartVisit, read.Dwell, read.Moment },
                Is.EqualTo(new[] { "captures/V1-D1.jpg", "V1", "D1", null }));
            Assert.That(((CaptureTaken)SessionEvent.Parse(atStart.ToJsonLine())).Dwell, Is.Null);
        }

        [Test]
        public void ACaptureForTheAgentAtAMoment_NamesItsMoment_AndNoVisitOrDwell_AndReadsBack()
        {
            var atMoment = new CaptureTaken(26.3, Start.AddSeconds(26.3), "captures/H5.jpg", null, null, "H5");

            Assert.That(atMoment.ToJsonLine(), Is.EqualTo(
                "{\"type\":\"capture_taken\",\"session_time\":26.3,\"utc\":\"2026-10-23T20:46:31.300000Z\"," +
                "\"file\":\"captures/H5.jpg\",\"chart_visit\":null,\"dwell\":null,\"moment\":\"H5\"}"));
            var read = (CaptureTaken)SessionEvent.Parse(atMoment.ToJsonLine());
            Assert.That(new[] { read.File, read.ChartVisit, read.Dwell, read.Moment },
                Is.EqualTo(new[] { "captures/H5.jpg", null, null, "H5" }));
        }

        [Test]
        public void RebuildingFromEventsJsonl_WithItsCapturesTaken_NamesTheSameCapturesInTheVisitsAsLive()
        {
            // As the Space logs them: each capture taken right after the event that called for it.
            var history = new AttentionHistory(Thresholds());
            var log = new List<SessionEvent>();
            var live = new List<AttentionRecord>();
            var now = 0.0;
            history.CaptureDue += c => log.Add(new CaptureTaken(now, Start.AddSeconds(now), c.File, c.ChartVisit,
                c.Dwell));
            foreach (var e in new[]
                     {
                         Opened(), Faced(1, Bars), Hover(3, Bars, 1), Leave(4, Bars, 1), Hover(5, Bars, 2),
                         Leave(7, Bars, 2), Faced(8, Scatter), new SessionEnded(11, Start.AddSeconds(11)),
                     })
            {
                // A frame a tenth of a second, so the Visit starts and the Dwells finish between events.
                for (; now + 0.1 < e.SessionTime; now += 0.1) live.AddRange(history.Advance(now));
                now = e.SessionTime;
                log.Add(e);
                live.AddRange(history.Add(e));
            }

            var rebuilt = AttentionHistory.Rebuild(string.Concat(log.Select(e => e.ToJsonLine() + "\n")), Thresholds());

            Assert.That(log.OfType<CaptureTaken>().Select(c => c.File), Is.EqualTo(new[]
            {
                "captures/V1-start.jpg", "captures/V1-D1.jpg", "captures/V1-D2.jpg", "captures/V2-start.jpg",
            }));
            Assert.That(rebuilt.Records.Select(r => r.ToJsonLine()), Is.EqualTo(live.Select(r => r.ToJsonLine())));
        }

        [Test]
        public void RebuildingFromEventsJsonl_NamesTheSameDwellCapturesInTheVisitsAsLive_HoweverTheFramesFell()
        {
            var events = new[]
            {
                // D1 waits for V1 to start; D2 is finished after the User turned to Scatter; D3 is in no Visit.
                Opened(), Faced(1, Bars), Hover(1.1, Bars, 41), Leave(2, Bars, 41), Hover(3, Bars, 5),
                Faced(4, Scatter), Leave(6.5, Bars, 5), Faced(7, null), Hover(8, Petals, 2), Leave(9.5, Petals, 2),
                new SessionEnded(12, Start.AddSeconds(12)),
            };
            var (_, live) = Live(events);

            var rebuilt = AttentionHistory.Rebuild(string.Concat(events.Select(e => e.ToJsonLine() + "\n")),
                Thresholds());

            Assert.That(live.OfType<ChartVisit>().Select(v => v.Id + " " + v.Capture),
                Is.EqualTo(new[] { "V1 captures/V1-D2.jpg", "V2 captures/V2-start.jpg" }));
            Assert.That(rebuilt.Records.Select(r => r.ToJsonLine()), Is.EqualTo(live.Select(r => r.ToJsonLine())));
        }

        [Test]
        public void AVisitsRecord_NamesItsLongestDwellsCapture_OrItsStartsWhenItHasNoDwell()
        {
            var (_, records) = Live(new[]
            {
                Opened(), Faced(1, Bars), Hover(3, Bars, 1), Leave(5, Bars, 1), Hover(6, Bars, 2), Leave(7, Bars, 2),
                Faced(8, Scatter), Faced(10, null),
            });

            Assert.That(records.OfType<ChartVisit>().Select(v => v.ToJsonLine()), Is.EqualTo(new[]
            {
                "{\"type\":\"chart_visit\",\"id\":\"V1\",\"chart\":\"02-sepal-width-bars.json\",\"start\":1," +
                "\"end\":8,\"duration\":7,\"dwells\":[\"D1\",\"D2\"],\"capture\":\"captures/V1-D1.jpg\"," +
                "\"viewpoint\":null,\"skims\":[]}",
                "{\"type\":\"chart_visit\",\"id\":\"V2\",\"chart\":\"03-sepal-scatter.json\",\"start\":8," +
                "\"end\":10,\"duration\":2,\"dwells\":[],\"capture\":\"captures/V2-start.jpg\"," +
                "\"viewpoint\":null,\"skims\":[]}",
            }));
        }
    }
}
