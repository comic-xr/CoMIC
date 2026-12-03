using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Building the User's Dwells from the session's events, as they happen and again from <c>events.jsonl</c>: which
    /// hovers become Dwells under the Dwell threshold and flicker gap, what each Dwell record holds, and the Seen Rows.
    /// </summary>
    public class BuildDwellsTests
    {
        private const string Petals = "01-petals-sepals-3d.json";
        private const string Bars = "02-sepal-width-bars.json";
        private const string Scatter = "03-sepal-scatter.json";

        private static readonly DateTime Start = new DateTime(2026, 10, 23, 20, 46, 5, DateTimeKind.Utc);
        private static readonly string[] IrisIdentifiers = { "Id" };

        private static KeyValuePair<string, string> Field(string name, string value) =>
            new KeyValuePair<string, string>(name, value);

        /// <summary>Iris's row at <paramref name="rowIndex"/> on a Chart, as its tooltip shows it; the Id is one more.</summary>
        private static MarkRow Mark(string chart, int rowIndex) => new MarkRow(chart, rowIndex, new[]
        {
            Field("Id", (rowIndex + 1).ToString()), Field("SepalLengthCm", "4.5"), Field("SepalWidthCm", "2.3"),
            Field("Species", "Iris-setosa"),
        });

        private static SessionEvent Opened() => new SpaceOpened(0, Start, new[]
        {
            new ChartOpened(Petals, new SpacePose(-1.5, 1, 1.25, 0, -0.38268343236509, 0, 0.923879532511287),
                new SpaceVector(-0.1, -0.05, 0), new SpaceVector(0.6, 0.55, 0.5), 150),
            new ChartOpened(Bars, new SpacePose(0, 1, 2.2, 0, 0, 0, 1),
                new SpaceVector(-0.1, -0.05, -0.01), new SpaceVector(0.7, 0.55, 0.01), 150),
            new ChartOpened(Scatter, new SpacePose(1.5, 1, 1.25, 0, 0.38268343236509, 0, 0.923879532511287),
                new SpaceVector(-0.1, -0.05, -0.01), new SpaceVector(0.6, 0.55, 0.01), 150),
        });

        private static SessionEvent Hover(double t, Hand hand, string chart, int row) =>
            new MarkHoverStarted(t, Start.AddSeconds(t), hand, Mark(chart, row), IrisIdentifiers);

        private static SessionEvent Leave(double t, Hand hand, string chart, int row) =>
            new MarkHoverEnded(t, Start.AddSeconds(t), hand, Mark(chart, row), IrisIdentifiers);

        private static SessionEvent InView(double t, params string[] charts) =>
            new ChartsInView(t, Start.AddSeconds(t), charts);

        private static Thresholds Thresholds(double dwell = 0.8, double flickerGap = 0.3) =>
            new Thresholds { DwellSeconds = dwell, FlickerGapSeconds = flickerGap };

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

        private static List<Dwell> LiveDwells(IEnumerable<SessionEvent> events, Thresholds thresholds = null) =>
            Live(events, thresholds).OfType<Dwell>().ToList();

        [Test]
        public void HoverJustOverTheDwellThreshold_IsOneDwell_WrittenAsOneLineOfAttentionJsonl()
        {
            var records = Live(new[]
            {
                Opened(), InView(0.1, Petals, Bars), Hover(10, Hand.Right, Bars, 41), Leave(10.81, Hand.Right, Bars, 41),
            });

            Assert.That(records.Select(r => r.ToJsonLine()), Is.EqualTo(new[]
            {
                "{\"type\":\"dwell\",\"id\":\"D1\",\"start\":10,\"end\":10.81,\"duration\":0.81," +
                "\"hand\":\"right\",\"chart\":\"02-sepal-width-bars.json\",\"row_index\":41," +
                "\"row\":{\"Id\":\"42\",\"SepalLengthCm\":\"4.5\",\"SepalWidthCm\":\"2.3\",\"Species\":\"Iris-setosa\"}," +
                "\"chart_visit\":null,\"charts_in_view\":[\"01-petals-sepals-3d.json\",\"02-sepal-width-bars.json\"]," +
                "\"charts_moved\":[],\"filters\":{}}",
            }));
        }

        /// <summary>Each Dwell as "id hand chart row start-end", so a failing assertion reads.</summary>
        private static string[] Read(IEnumerable<Dwell> dwells) =>
            dwells.Select(d => d.Id + " " + d.Hand.ToString().ToLowerInvariant() + " " + d.Chart.Substring(0, 2) +
                               " row " + d.RowIndex + " " + d.Start.ToString(CultureInfo.InvariantCulture) + "-" +
                               d.End.ToString(CultureInfo.InvariantCulture)).ToArray();

        [Test]
        public void HoverJustUnderTheDwellThreshold_IsNoDwell()
        {
            var dwells = LiveDwells(new[]
            {
                Opened(), Hover(10, Hand.Right, Bars, 41), Leave(10.79, Hand.Right, Bars, 41),
            });

            Assert.That(dwells, Is.Empty);
        }

        [Test]
        public void LeavingAMark_AndComingBackJustInsideTheFlickerGap_IsOneDwell_FromFirstStartToLastEnd()
        {
            var dwells = LiveDwells(new[]
            {
                Opened(),
                Hover(10, Hand.Right, Bars, 41), Leave(10.5, Hand.Right, Bars, 41),
                Hover(10.79, Hand.Right, Bars, 41), Leave(11.2, Hand.Right, Bars, 41),
            });

            Assert.That(Read(dwells), Is.EqualTo(new[] { "D1 right 02 row 41 10-11.2" }));
            Assert.That(dwells[0].Duration, Is.EqualTo(1.2));
        }

        [Test]
        public void LeavingAMark_AndComingBackJustOutsideTheFlickerGap_IsTwoHovers_EachTooShortForADwell()
        {
            var dwells = LiveDwells(new[]
            {
                Opened(),
                Hover(10, Hand.Right, Bars, 41), Leave(10.5, Hand.Right, Bars, 41),
                Hover(10.81, Hand.Right, Bars, 41), Leave(11.31, Hand.Right, Bars, 41),
            });

            Assert.That(dwells, Is.Empty);
        }

        [Test]
        public void JitteringOntoTheNextMark_AndBack_WithinTheFlickerGap_IsStillOneDwell()
        {
            var dwells = LiveDwells(new[]
            {
                Opened(),
                Hover(10, Hand.Right, Bars, 41), Leave(10.5, Hand.Right, Bars, 41),
                Hover(10.5, Hand.Right, Bars, 42), Leave(10.6, Hand.Right, Bars, 42),
                Hover(10.6, Hand.Right, Bars, 41), Leave(11, Hand.Right, Bars, 41),
            });

            Assert.That(Read(dwells), Is.EqualTo(new[] { "D1 right 02 row 41 10-11" }));
        }

        [Test]
        public void TwoHands_OnTwoCharts_EachDwell_WithItsOwnHand_NumberedInTheOrderTheyEnd()
        {
            var dwells = LiveDwells(new[]
            {
                Opened(),
                Hover(10, Hand.Left, Petals, 7),
                Hover(10.5, Hand.Right, Bars, 41),
                Leave(11.5, Hand.Right, Bars, 41),
                Leave(12, Hand.Left, Petals, 7),
            });

            Assert.That(Read(dwells), Is.EqualTo(new[] { "D1 right 02 row 41 10.5-11.5", "D2 left 01 row 7 10-12" }));
        }

        [Test]
        public void TwoHands_OnOneChart_FollowItsOneTooltip_WhichTheNewerHoverTakes_AndAnyLeavingHides()
        {
            // DXR's one tooltip for the Chart moves to row 2 when the left ray comes onto it, and goes away when the
            // left ray leaves, though the right ray is still on row 1.
            var dwells = LiveDwells(new[]
            {
                Opened(),
                Hover(10, Hand.Right, Bars, 1),
                Hover(10.5, Hand.Left, Bars, 2),
                Leave(11.5, Hand.Left, Bars, 2),
                Leave(13, Hand.Right, Bars, 1),
            });

            Assert.That(Read(dwells), Is.EqualTo(new[] { "D1 left 02 row 2 10.5-11.5" }));
        }

        [Test]
        public void SecondHandOnTheShownMark_ChangesNothing_TheDwellLastsUntilTheLastRayLeaves()
        {
            var dwells = LiveDwells(new[]
            {
                Opened(),
                Hover(10, Hand.Right, Bars, 5),
                Hover(10.2, Hand.Left, Bars, 5),
                Leave(10.5, Hand.Right, Bars, 5),
                Leave(11, Hand.Left, Bars, 5),
            });

            Assert.That(Read(dwells), Is.EqualTo(new[] { "D1 right 02 row 5 10-11" }));
        }

        [Test]
        public void OneRayThroughSeveralMarks_DwellsOnlyOnTheRowTheTooltipShows()
        {
            // The ray enters both Marks in one frame, nearest first, so the tooltip is left on the farther, row 9.
            // Leaving row 8 hides it, though the ray still hovers row 9.
            var dwells = LiveDwells(new[]
            {
                Opened(),
                Hover(10, Hand.Right, Petals, 8),
                Hover(10, Hand.Right, Petals, 9),
                Leave(11, Hand.Right, Petals, 8),
                Leave(12, Hand.Right, Petals, 9),
            });

            Assert.That(Read(dwells), Is.EqualTo(new[] { "D1 right 01 row 9 10-11" }));
        }

        [Test]
        public void ADwell_IsFinishedLive_OnlyOnceTheFlickerGapHasPassed()
        {
            var history = new AttentionHistory(Thresholds());
            history.Add(Opened());
            history.Add(Hover(10, Hand.Right, Bars, 41));
            history.Add(Leave(11, Hand.Right, Bars, 41));

            Assert.That(history.Advance(11.29), Is.Empty);
            Assert.That(history.Advance(11.31).Select(r => r.Id), Is.EqualTo(new[] { "D1" }));
            Assert.That(history.Advance(12), Is.Empty);
            Assert.That(history.Dwells.Select(d => d.Id), Is.EqualTo(new[] { "D1" }));
        }

        [Test]
        public void DwellIds_CountUpInOrder_SkippingHoversTooShortToBeDwells()
        {
            var dwells = LiveDwells(new[]
            {
                Opened(),
                Hover(10, Hand.Right, Bars, 1), Leave(11, Hand.Right, Bars, 1),
                Hover(11, Hand.Right, Bars, 2), Leave(11.2, Hand.Right, Bars, 2),
                Hover(12, Hand.Right, Scatter, 3), Leave(13, Hand.Right, Scatter, 3),
                Hover(14, Hand.Left, Petals, 1), Leave(15, Hand.Left, Petals, 1),
            });

            Assert.That(Read(dwells), Is.EqualTo(new[]
            {
                "D1 right 02 row 1 10-11", "D2 right 03 row 3 12-13", "D3 left 01 row 1 14-15",
            }));
        }

        [Test]
        public void ADwell_HoldsTheChartsInView_AndTheChartsMoved_AsTheyWereWhenItEnded()
        {
            var pose = new SpacePose(0, 1, 2.2, 0, 0, 0, 1);
            var moved = new SpacePose(1, 1, 2.2, 0, 0, 0, 1);
            var dwells = LiveDwells(new[]
            {
                Opened(), InView(0.1, Petals, Bars),
                // DXR ignores the first grab: the Chart doesn't move, so it isn't moved.
                new ChartGrabbed(2, Start, Hand.Right, Scatter, pose), new ChartReleased(3, Start, Hand.Right, Scatter, pose),
                new ChartGrabbed(4, Start, Hand.Right, Scatter, pose), new ChartReleased(5, Start, Hand.Right, Scatter, moved),
                new ChartGrabbed(6, Start, Hand.Right, Petals, pose), new ChartReleased(7, Start, Hand.Right, Petals, moved),
                Hover(10, Hand.Right, Bars, 41),
                InView(10.5, Bars, Scatter),
                Leave(11, Hand.Right, Bars, 41),
                InView(11.1, Petals),
                new ChartGrabbed(11.1, Start, Hand.Left, Bars, pose), new ChartReleased(11.2, Start, Hand.Left, Bars, moved),
            });

            Assert.That(dwells.Single().ChartsInView, Is.EqualTo(new[] { Bars, Scatter }));
            Assert.That(dwells.Single().ChartsMoved, Is.EqualTo(new[] { Petals, Scatter }), "in arc order");
        }

        [Test]
        public void SeenRows_AreOnlyTheRowsOfDwells_EachWithItsDwellsTimeAndCharts()
        {
            var history = new AttentionHistory(Thresholds());
            foreach (var e in new[]
                     {
                         Opened(),
                         Hover(10, Hand.Right, Bars, 41), Leave(11, Hand.Right, Bars, 41),
                         // Swept past: not a Seen Row.
                         Hover(11, Hand.Right, Bars, 40), Leave(11.1, Hand.Right, Bars, 40),
                         Hover(12, Hand.Left, Petals, 3), Leave(14.5, Hand.Left, Petals, 3),
                         Hover(15, Hand.Left, Petals, 41), Leave(17, Hand.Left, Petals, 41),
                         Hover(18, Hand.Right, Bars, 41), Leave(18.5, Hand.Right, Bars, 41),
                         new SessionEnded(20, Start.AddSeconds(20)),
                     })
                history.Add(e);

            Assert.That(history.SeenRows.Select(r => (r.RowIndex, r.Dwells, r.Seconds, string.Join(" ", r.Charts))),
                Is.EqualTo(new[] { (41, 2, 3.0, Bars + " " + Petals), (3, 1, 2.5, Petals) }));
            Assert.That(history.SeenRows[0].Row, Is.EqualTo(Mark(Bars, 41).Row));
        }

        [Test]
        public void SessionEnding_EndsTheRowsTooltipsStillShow_ThenAndThere_AndFinishesEveryDwell()
        {
            var history = new AttentionHistory(Thresholds());
            history.Add(Opened());
            history.Add(Hover(10, Hand.Right, Bars, 41));
            history.Add(Hover(10.5, Hand.Left, Petals, 3));
            history.Add(Leave(11.4, Hand.Left, Petals, 3));

            var finished = history.Add(new SessionEnded(11.5, Start.AddSeconds(11.5)));

            Assert.That(Read(finished.Cast<Dwell>()), Is.EqualTo(new[]
            {
                "D1 left 01 row 3 10.5-11.4", "D2 right 02 row 41 10-11.5",
            }));
        }

        /// <summary>A session's events as its <c>events.jsonl</c>.</summary>
        private static string Jsonl(IEnumerable<SessionEvent> events) =>
            string.Concat(events.Select(e => e.ToJsonLine() + "\n"));

        /// <summary>A session with a bit of everything: two hands, flickers, a ray through two Marks, a moved Chart.</summary>
        private static SessionEvent[] ASession() => new[]
        {
            Opened(), InView(0.02, Petals, Bars), new ChartFaced(0.02, Start, Bars),
            Hover(3, Hand.Right, Bars, 41), Leave(3.5, Hand.Right, Bars, 41),
            Hover(3.7, Hand.Right, Bars, 41), Leave(4.3, Hand.Right, Bars, 41),
            Hover(5, Hand.Left, Petals, 8), Hover(5, Hand.Left, Petals, 9),
            new ButtonPressed(5.5, Start, Hand.Right, ControllerButton.Grip),
            new ChartGrabbed(5.5, Start, Hand.Right, Scatter, new SpacePose(1.5, 1, 1.25, 0, 0, 0, 1)),
            Leave(5.6, Hand.Left, Petals, 8), Leave(7, Hand.Left, Petals, 9),
            new ChartReleased(7.5, Start, Hand.Right, Scatter, new SpacePose(2, 1, 1.25, 0, 0, 0, 1)),
            new ButtonReleased(7.5, Start, Hand.Right, ControllerButton.Grip),
            InView(8, Bars, Scatter),
            Hover(9, Hand.Right, Scatter, 41), Leave(9.4, Hand.Right, Scatter, 41),
            Hover(10, Hand.Right, Scatter, 12), Leave(10.2, Hand.Right, Scatter, 12),
            Hover(10.2, Hand.Right, Scatter, 13),
            new SessionEnded(12, Start.AddSeconds(12)),
        };

        [Test]
        public void RebuildingFromEventsJsonl_GivesTheSameRecordsAsLive()
        {
            var live = Live(ASession());

            var rebuilt = AttentionHistory.Rebuild(Jsonl(ASession()), Thresholds());

            Assert.That(live.OfType<Dwell>().Select(r => r.Id), Is.EqualTo(new[] { "D1", "D2" }),
                "the session has Dwells to compare");
            Assert.That(rebuilt.Records.Select(r => r.ToJsonLine()), Is.EqualTo(live.Select(r => r.ToJsonLine())));
            Assert.That(rebuilt.SeenRows.Select(r => r.RowIndex), Is.EqualTo(new[] { 41, 13 }));
        }

        [Test]
        public void RebuildingWithAnotherDwellThresholdAndFlickerGap_GivesOtherDwells()
        {
            var rebuilt = AttentionHistory.Rebuild(Jsonl(ASession()), Thresholds(dwell: 0.35, flickerGap: 0.1));

            Assert.That(Read(rebuilt.Dwells), Is.EqualTo(new[]
            {
                "D1 right 02 row 41 3-3.5", "D2 right 02 row 41 3.7-4.3", "D3 left 01 row 9 5-5.6",
                "D4 right 03 row 41 9-9.4", "D5 right 03 row 13 10.2-12",
            }));
        }

        [Test]
        public void RebuildingALogThatStopsWithoutTheSessionEnding_DropsOnlyTheRowsTooltipsStillShowed()
        {
            var crashed = ASession().Where(e => !(e is SessionEnded));

            var rebuilt = AttentionHistory.Rebuild(Jsonl(crashed), Thresholds());

            Assert.That(rebuilt.Dwells.Select(d => d.Id + " row " + d.RowIndex), Is.EqualTo(new[] { "D1 row 41" }));
        }

        [Test]
        public void RebuildingALogWithABadLine_IsAFormatError_NamingTheLine()
        {
            var error = Assert.Throws<FormatException>(() => AttentionHistory.Rebuild(
                Opened().ToJsonLine() + "\n{\"type\":\"chart_exploded\",\"session_time\":1," +
                "\"utc\":\"2026-10-23T20:46:05.000000Z\"}\n", Thresholds()));

            Assert.That(error.Message,
                Is.EqualTo("events.jsonl line 2: \"chart_exploded\" is not a session event type."));
        }
    }
}
