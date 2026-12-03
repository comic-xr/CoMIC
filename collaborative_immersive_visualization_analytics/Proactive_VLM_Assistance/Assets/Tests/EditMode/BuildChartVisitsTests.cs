using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Building the User's Chart Visits from the session's events, as they happen and again from <c>events.jsonl</c>:
    /// which stretches facing a Chart become Chart Visits under the Chart Visit threshold, which Visit each Dwell
    /// belongs to, and each Visit's viewpoint and skims.
    /// </summary>
    public class BuildChartVisitsTests
    {
        private const string Petals = "01-petals-sepals-3d.json";
        private const string Bars = "02-sepal-width-bars.json";
        private const string Scatter = "03-sepal-scatter.json";

        private static readonly DateTime Start = new DateTime(2026, 10, 23, 20, 46, 5, DateTimeKind.Utc);

        private static SessionEvent Opened() => new SpaceOpened(0, Start, new[]
        {
            new ChartOpened(Petals, new SpacePose(-1.5, 1, 1.25, 0, -0.38268343236509, 0, 0.923879532511287),
                new SpaceVector(-0.1, -0.05, 0), new SpaceVector(0.6, 0.55, 0.5), 150),
            // Bars's box is 0.6 m wide and tall about its origin, so its middle is the origin.
            new ChartOpened(Bars, new SpacePose(0, 1.5, 2.2, 0, 0, 0, 1),
                new SpaceVector(-0.3, -0.3, -0.01), new SpaceVector(0.3, 0.3, 0.01), 150),
            new ChartOpened(Scatter, new SpacePose(1.5, 1, 1.25, 0, 0.38268343236509, 0, 0.923879532511287),
                new SpaceVector(-0.1, -0.05, -0.01), new SpaceVector(0.6, 0.55, 0.01), 150),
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

        private static Thresholds Thresholds(double chartVisit = 1.5) =>
            new Thresholds { DwellSeconds = 0.8, FlickerGapSeconds = 0.3, ChartVisitSeconds = chartVisit };

        /// <summary>
        /// The records the live builder finishes, fed the events one by one as the Space would, with a frame every
        /// 1/72 s between them and for 2 s after the last.
        /// </summary>
        private static List<AttentionRecord> Live(IEnumerable<SessionEvent> events, Thresholds thresholds = null)
        {
            var history = new AttentionHistory(thresholds ?? Thresholds());
            var records = new List<AttentionRecord>();
            var frame = 0.0;
            foreach (var e in events)
            {
                for (; frame < e.SessionTime; frame += 1.0 / 72) records.AddRange(history.Advance(frame));
                records.AddRange(history.Add(e));
            }

            for (var end = frame + 2; frame < end; frame += 1.0 / 72) records.AddRange(history.Advance(frame));
            return records;
        }

        [Test]
        public void FacingAChartForExactlyTheChartVisitThreshold_IsOneVisit_WrittenAsOneLineOfAttentionJsonl()
        {
            var records = Live(new[] { Opened(), Faced(1, Bars), Faced(2.5, null) });

            Assert.That(records.Select(r => r.ToJsonLine()), Is.EqualTo(new[]
            {
                "{\"type\":\"chart_visit\",\"id\":\"V1\",\"chart\":\"02-sepal-width-bars.json\",\"start\":1," +
                "\"end\":2.5,\"duration\":1.5,\"dwells\":[],\"capture\":\"captures/V1-start.jpg\"," +
                "\"viewpoint\":null,\"skims\":[]}",
            }));
        }

        /// <summary>Each Visit as "id chart start-end", so a failing assertion reads.</summary>
        private static string[] Read(IEnumerable<ChartVisit> visits) =>
            visits.Select(v => v.Id + " " + v.Chart.Substring(0, 2) + " " + v.Start.ToString(CultureInfo.InvariantCulture) + "-" +
                              v.End.ToString(CultureInfo.InvariantCulture)).ToArray();

        private static string[] LiveVisits(IEnumerable<SessionEvent> events, Thresholds thresholds = null) =>
            Read(Live(events, thresholds).OfType<ChartVisit>());

        [Test]
        public void AGlanceJustShorterThanTheChartVisitThreshold_IsNoVisit_AndTakesNoVisitId()
        {
            var visits = LiveVisits(new[]
            {
                Opened(), Faced(1, Petals), Faced(2.49, Bars), Faced(4.5, Scatter), Faced(5.99, null),
            });

            Assert.That(visits, Is.EqualTo(new[] { "V1 02 2.49-4.5" }));
        }

        [Test]
        public void TurningFromOneChartStraightToAnother_EndsOneVisit_AndStartsTheNext_InOneMoment()
        {
            var visits = LiveVisits(new[] { Opened(), Faced(0.02, Petals), Faced(3, Bars), Faced(6, null) });

            Assert.That(visits, Is.EqualTo(new[] { "V1 01 0.02-3", "V2 02 3-6" }));
        }

        [Test]
        public void AVisitStarting_IsAnnounced_TheMomentTheUserHasFacedTheChartForTheThreshold_LongBeforeItsRecord()
        {
            var history = new AttentionHistory(Thresholds());
            var started = new List<string>();
            history.ChartVisitStarted += v => started.Add(string.Format(CultureInfo.InvariantCulture,
                "{0} {1} from {2} at {3}", v.Id, v.Chart, v.Start, v.At));
            history.Add(Opened());
            history.Add(Faced(1, Bars));

            history.Advance(2.49);
            Assert.That(started, Is.Empty);
            history.Advance(2.5);
            history.Advance(3);
            Assert.That(started, Is.EqualTo(new[] { "V1 " + Bars + " from 1 at 2.5" }));
        }

        [Test]
        public void TheVisitThreshold_IsAParameter()
        {
            var events = new[] { Opened(), Faced(1, Petals), Faced(2, Bars), Faced(4, null) };

            Assert.That(LiveVisits(events, Thresholds(chartVisit: 1)), Is.EqualTo(new[] { "V1 01 1-2", "V2 02 2-4" }));
            Assert.That(LiveVisits(events, Thresholds(chartVisit: 2.5)), Is.Empty);
        }

        [Test]
        public void SessionEnding_EndsTheVisitGoingOn_ThenAndThere()
        {
            var visits = LiveVisits(new[] { Opened(), Faced(1, Bars), new SessionEnded(5, Start.AddSeconds(5)) });

            Assert.That(visits, Is.EqualTo(new[] { "V1 02 1-5" }));
        }

        /// <summary>Each record as its ID, with its Visit for a Dwell and its Dwells for a Visit, in the order finished.</summary>
        private static string[] Ids(IEnumerable<AttentionRecord> records) => records.Select(r =>
            r is Dwell d ? d.Id + " in " + (d.ChartVisit ?? "none") :
            r is ChartVisit v ? v.Id + " [" + string.Join(" ", v.Dwells) + "]" : r.Id).ToArray();

        [Test]
        public void ADwellDuringAVisit_NamesIt_AndTheVisitListsIt_EvenWhenTheDwellFinishesAfterTheVisitEnds()
        {
            // D1 ends at 5.9, but is finished only once the flicker gap has passed, after the User turned away at 6.
            var records = Live(new[]
            {
                Opened(), Faced(1, Bars), Hover(3, Bars, 41), Leave(4, Bars, 41), Hover(4.5, Bars, 7),
                Leave(5.9, Bars, 7), Faced(6, null),
            });

            Assert.That(Ids(records), Is.EqualTo(new[] { "D1 in V1", "D2 in V1", "V1 [D1 D2]" }));
        }

        [Test]
        public void RowsShownTooBrieflyForADwell_AreTheVisitsSkims_EachWithItsRow_AndHowOftenAndHowLongItWasShown_AndDwellsAreNot()
        {
            var records = Live(new[]
            {
                Opened(), Faced(1, Bars),
                Hover(2, Bars, 5), Leave(2.3, Bars, 5),
                // Back after the flicker gap: shown a second time.
                Hover(3, Bars, 5), Leave(3.2, Bars, 5),
                Hover(4, Scatter, 9), Leave(4.5, Scatter, 9),
                Hover(5, Bars, 7), Leave(6, Bars, 7),
                Faced(8, null),
            });

            Assert.That(records.OfType<ChartVisit>().Single().ToJsonLine(), Is.EqualTo(
                "{\"type\":\"chart_visit\",\"id\":\"V1\",\"chart\":\"02-sepal-width-bars.json\",\"start\":1," +
                "\"end\":8,\"duration\":7,\"dwells\":[\"D1\"],\"capture\":\"captures/V1-D1.jpg\"," +
                "\"viewpoint\":null,\"skims\":[" +
                "{\"chart\":\"02-sepal-width-bars.json\",\"row_index\":5," +
                "\"row\":{\"Id\":\"6\",\"Species\":\"Iris-setosa\"},\"hovers\":2,\"seconds\":0.5}," +
                "{\"chart\":\"03-sepal-scatter.json\",\"row_index\":9," +
                "\"row\":{\"Id\":\"10\",\"Species\":\"Iris-setosa\"},\"hovers\":1,\"seconds\":0.5}]}"));
        }

        /// <summary>The head sampled at a point in the Space, looking straight ahead; only where it is matters here.</summary>
        private static SessionEvent Head(double t, double x, double y, double z) =>
            new HeadSampled(t, Start.AddSeconds(t), new SpacePose(x, y, z, 0, 0, 0, 1));

        /// <summary>Bars's middle, in the Space: the origin of its frame.</summary>
        private const double BarsX = 0, BarsY = 1.5, BarsZ = 2.2;

        private static string Read(Viewpoint v) => string.Format(CultureInfo.InvariantCulture,
            "azimuth {0} to {1}, mean {2}; elevation {3}; distance {4}; nearest {5} at {6}", v.AzimuthMin,
            v.AzimuthMax, v.AzimuthMean, v.ElevationMean, v.DistanceMean, v.NearestView, v.NearestViewAngle);

        [Test]
        public void AVisitsViewpoint_IsWhereTheHeadWasSampledDuringIt_SeenFromTheMiddleOfTheChart_InItsOwnFrame()
        {
            var r = Math.Sqrt(2);
            var records = Live(new[]
            {
                Opened(),
                // Before the Visit: not part of it.
                Head(0.5, BarsX + 2, BarsY, BarsZ),
                Faced(1, Bars),
                // 2 m straight out from Bars's front, which faces -z; then 45° round to its left; then 30° up.
                Head(1.1, BarsX, BarsY, BarsZ - 2),
                Head(1.2, BarsX - r, BarsY, BarsZ - r),
                Head(1.3, BarsX, BarsY + 1, BarsZ - Math.Sqrt(3)),
                Faced(3, null),
                Head(3.1, BarsX + 2, BarsY, BarsZ),
            });

            Assert.That(Read(records.OfType<ChartVisit>().Single().Viewpoint), Is.EqualTo(
                "azimuth -45 to 0, mean -15; elevation 10; distance 2; nearest front at 18.601"));
        }

        [Test]
        public void AVisitsViewpoint_IsWrittenInItsRecord()
        {
            var records = Live(new[] { Opened(), Faced(1, Bars), Head(1.1, BarsX, BarsY + 2, BarsZ), Faced(3, null) });

            Assert.That(records.Single().ToJsonLine(), Does.Contain(
                "\"viewpoint\":{\"azimuth_min\":0,\"azimuth_max\":0,\"azimuth_mean\":0,\"elevation_mean\":90," +
                "\"distance_mean\":2,\"nearest_view\":\"top\",\"nearest_view_angle\":0}"));
        }

        [Test]
        public void TheNearestView_IsFrontSideOrTop_WhicheverTheMeanDirectionToTheHeadIsClosestTo()
        {
            string Nearest(double azimuth, double elevation)
            {
                var (a, e) = (azimuth * Math.PI / 180, elevation * Math.PI / 180);
                var records = Live(new[]
                {
                    Opened(), Faced(1, Bars),
                    // The Chart's front faces -z, and its +x is to the right of a User standing in front of it.
                    Head(1.1, BarsX + 2 * Math.Cos(e) * Math.Sin(a), BarsY + 2 * Math.Sin(e),
                        BarsZ - 2 * Math.Cos(e) * Math.Cos(a)),
                    Faced(3, null),
                });
                var v = records.OfType<ChartVisit>().Single().Viewpoint;
                return string.Format(CultureInfo.InvariantCulture, "{0} at {1}", v.NearestView, v.NearestViewAngle);
            }

            Assert.That(Nearest(30, 0), Is.EqualTo("front at 30"));
            Assert.That(Nearest(-44, 0), Is.EqualTo("front at 44"));
            Assert.That(Nearest(-46, 0), Is.EqualTo("side at 44"));
            Assert.That(Nearest(60, 0), Is.EqualTo("side at 30"));
            Assert.That(Nearest(0, 50), Is.EqualTo("top at 40"));
            Assert.That(Nearest(90, 80), Is.EqualTo("top at 10"));
        }

        [Test]
        public void AfterAChartIsTurnedByAGrab_TheViewpointIsInItsNewFrame()
        {
            var unturned = new SpacePose(BarsX, BarsY, BarsZ, 0, 0, 0, 1);
            // A quarter turn about the vertical, so its front, which faced -z, now faces -x.
            var turned = new SpacePose(BarsX, BarsY, BarsZ, 0, Math.Sqrt(0.5), 0, Math.Sqrt(0.5));
            var records = Live(new[]
            {
                Opened(), Faced(1, Bars), Head(1.1, BarsX - 2, BarsY, BarsZ), Faced(3, null),
                new ChartGrabbed(4, Start.AddSeconds(4), Hand.Right, Bars, unturned),
                new ChartReleased(5, Start.AddSeconds(5), Hand.Right, Bars, turned),
                Faced(6, Bars), Head(6.1, BarsX - 2, BarsY, BarsZ), Faced(8, null),
            });

            Assert.That(records.OfType<ChartVisit>().Select(v => Read(v.Viewpoint)), Is.EqualTo(new[]
            {
                "azimuth -90 to -90, mean -90; elevation 0; distance 2; nearest side at 0",
                "azimuth 0 to 0, mean 0; elevation 0; distance 2; nearest front at 0",
            }));
        }

        [Test]
        public void ADwellOverBeforeItsStretchLastsTheVisitThreshold_WaitsToNameTheVisit_AndIsFinishedWhenTheVisitStarts()
        {
            var history = new AttentionHistory(Thresholds());
            history.Add(Opened());
            history.Add(Faced(1, Bars));
            history.Add(Hover(1.1, Bars, 41));
            history.Add(Leave(2, Bars, 41));

            Assert.That(history.Advance(2.4), Is.Empty, "the flicker gap has passed, but no Visit has started yet");
            Assert.That(Ids(history.Advance(2.5)), Is.EqualTo(new[] { "D1 in V1" }));
        }

        [Test]
        public void ADwellStartedInAGlance_OrFacingNoChart_IsInNoVisit_AndIsFinishedOnceTheGlanceEnds()
        {
            var history = new AttentionHistory(Thresholds());
            var finished = new List<AttentionRecord>();
            foreach (var e in new[]
                     {
                         Opened(), Hover(0.5, Petals, 3), Leave(1.5, Petals, 3), Faced(2, Bars), Hover(2.1, Bars, 41),
                         Leave(3, Bars, 41),
                     })
                finished.AddRange(history.Add(e));

            Assert.That(Ids(finished), Is.EqualTo(new[] { "D1 in none" }), "facing no Chart is never a Visit");
            Assert.That(history.Advance(3.31), Is.Empty, "the glance at Bars may yet be a Visit");
            Assert.That(Ids(history.Add(Faced(3.4, Scatter))), Is.EqualTo(new[] { "D2 in none" }));
        }

        [Test]
        public void ADwellStartedInOneVisit_AndStillShownAfterTheUserTurnedToTheNext_IsInTheFirst_WhichWaitsForIt()
        {
            var records = Live(new[]
            {
                Opened(), Faced(1, Bars), Hover(2, Bars, 41), Faced(3, Scatter), Hover(4, Scatter, 7),
                Leave(5, Scatter, 7), Faced(6, null), Leave(6.5, Bars, 41),
            });

            Assert.That(Ids(records), Is.EqualTo(new[] { "D1 in V2", "V2 [D1]", "D2 in V1", "V1 [D2]" }));
        }

        [Test]
        public void RecordsFinishInTheOrderTheyFellDue_SoARebuild_AdvancedOnlyFromEventToEvent_FinishesThemAsLiveDid()
        {
            // At 4.9 the Dwell on Scatter is over, but held: Scatter's Visit hasn't started. At 5 the Dwell on Bars
            // is finished, in Bars's Visit. At 5.2 Scatter's Visit starts, and its held Dwell is finished.
            var events = new[]
            {
                Opened(), Faced(1, Bars), Hover(2, Bars, 1), Faced(3.7, Scatter), Hover(3.75, Scatter, 2),
                Leave(4.6, Scatter, 2), Leave(4.7, Bars, 1), Faced(6, null),
            };

            var live = Live(events);
            var rebuilt = AttentionHistory.Rebuild(Jsonl(events), Thresholds());

            Assert.That(Ids(live), Is.EqualTo(new[] { "D1 in V1", "V1 [D1]", "D2 in V2", "V2 [D2]" }));
            Assert.That(live.OfType<Dwell>().Select(d => d.Chart), Is.EqualTo(new[] { Bars, Scatter }));
            Assert.That(rebuilt.Records.Select(r => r.ToJsonLine()), Is.EqualTo(live.Select(r => r.ToJsonLine())));
        }

        [Test]
        public void RebuildingALogThatStopsWithoutTheSessionEnding_EndsWhatTheUserFacedAtItsLastEvent()
        {
            var visitGoingOn = new[]
            {
                Opened(), Faced(1, Bars), Hover(1.2, Bars, 4), Leave(2.2, Bars, 4), Head(3.9, BarsX, BarsY, BarsZ - 2),
                Hover(4, Bars, 5),
            };
            var glanceGoingOn = new[]
            {
                Opened(), Faced(1, Bars), Faced(4, Scatter), Hover(4.1, Scatter, 6), Leave(5, Scatter, 6),
                Head(5.4, BarsX, BarsY, BarsZ - 2),
            };

            var visit = AttentionHistory.Rebuild(Jsonl(visitGoingOn), Thresholds());
            var glance = AttentionHistory.Rebuild(Jsonl(glanceGoingOn), Thresholds());

            // The row still shown at the end gives no time to end it, so it makes no Dwell, nor a skim.
            Assert.That(Ids(visit.Records), Is.EqualTo(new[] { "D1 in V1", "V1 [D1]" }));
            Assert.That(Read(visit.Records.OfType<ChartVisit>()), Is.EqualTo(new[] { "V1 02 1-4" }));
            Assert.That(visit.Records.OfType<ChartVisit>().Single().Skims, Is.Empty);
            // Scatter was faced for 1.4 s as far as the log knows: too short for a Visit.
            Assert.That(Ids(glance.Records), Is.EqualTo(new[] { "V1 []", "D1 in none" }));
        }

        /// <summary>A session's events as its <c>events.jsonl</c>.</summary>
        private static string Jsonl(IEnumerable<SessionEvent> events) =>
            string.Concat(events.Select(e => e.ToJsonLine() + "\n"));

        /// <summary>
        /// A session with a bit of everything, the head sampled every tenth of a second as it walks to the right: a
        /// Dwell held until its Visit starts, a Dwell outlasting its Visit, skims, a glance, a turned Chart.
        /// </summary>
        private static List<SessionEvent> ASession()
        {
            var events = new List<SessionEvent>
            {
                Opened(), Faced(0.02, Bars),
                Hover(1, Bars, 41), Leave(2, Bars, 41), Hover(2.1, Bars, 5), Leave(2.3, Bars, 5),
                Faced(3, Scatter), Hover(3.1, Scatter, 7), Leave(4, Scatter, 7), Hover(4.2, Scatter, 8),
                Faced(5, null), Faced(5.5, Bars), Faced(6, Petals), Leave(6.5, Scatter, 8),
                new ChartGrabbed(7, Start.AddSeconds(7), Hand.Right, Bars, new SpacePose(BarsX, BarsY, BarsZ, 0, 0, 0, 1)),
                new ChartReleased(8, Start.AddSeconds(8), Hand.Right, Bars,
                    new SpacePose(BarsX, BarsY, BarsZ, 0, Math.Sqrt(0.5), 0, Math.Sqrt(0.5))),
                Faced(9, Bars), Hover(9.5, Bars, 41), Leave(10.5, Bars, 41), Faced(12, null),
                Hover(12.5, Petals, 3), Leave(13.5, Petals, 3), Faced(13.6, Petals), Hover(14.5, Petals, 2),
                new SessionEnded(15.2, Start.AddSeconds(15.2)),
            };
            for (var tenth = 1; tenth < 152; tenth++)
                events.Add(Head(tenth / 10.0, -1 + tenth / 100.0, 1.6, 0));
            // In time order, a head sample before the other events of its moment, as the Space logs them.
            return events.Select((e, i) => (e, i)).OrderBy(x => x.e.SessionTime)
                .ThenBy(x => x.e is HeadSampled ? 0 : 1).ThenBy(x => x.i).Select(x => x.e).ToList();
        }

        [Test]
        public void RebuildingFromEventsJsonl_GivesTheSameRecordsAsLive_SkimsWithTheirRows()
        {
            var live = Live(ASession());

            var rebuilt = AttentionHistory.Rebuild(Jsonl(ASession()), Thresholds());

            Assert.That(Ids(live), Is.EqualTo(new[]
            {
                "D1 in V1", "V1 [D1]", "D2 in V2", "D3 in V2", "V2 [D2 D3]", "V3 []", "D4 in V4", "V4 [D4]",
                "D5 in none", "V5 []",
            }), "the session has Visits to compare");
            Assert.That(rebuilt.Records.Select(r => r.ToJsonLine()), Is.EqualTo(live.Select(r => r.ToJsonLine())));
            // The rows skimmed, as mark_hover_started logged them.
            Assert.That(rebuilt.Records.OfType<ChartVisit>().First().Skims.Single().Row, Is.EqualTo(new[]
            {
                new KeyValuePair<string, string>("Id", "6"), new KeyValuePair<string, string>("Species", "Iris-setosa"),
            }));
        }

        [Test]
        public void RebuildingWithAnotherVisitThreshold_GivesOtherVisits_WithEachDwellInItsOwn()
        {
            var rebuilt = AttentionHistory.Rebuild(Jsonl(ASession()), Thresholds(chartVisit: 0.4));

            Assert.That(Read(rebuilt.Records.OfType<ChartVisit>()), Is.EqualTo(new[]
            {
                "V1 02 0.02-3", "V3 02 5.5-6", "V2 03 3-5", "V4 01 6-9", "V5 02 9-12", "V6 01 13.6-15.2",
            }));
            Assert.That(rebuilt.Dwells.Select(d => d.ChartVisit), Is.EqualTo(new[] { "V1", "V2", "V2", "V5", null }));
        }
    }
}
