using System;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Logging the head frame by frame: which view changes go to <c>events.jsonl</c>, and which frames' head poses go
    /// to <c>head.csv</c>, about ten a second.
    /// </summary>
    public class HeadLogTests
    {
        private static readonly DateTime Start = new DateTime(2026, 10, 23, 20, 46, 5, DateTimeKind.Utc);

        private static HeadView View(string faced, params string[] inView) => new HeadView(inView, faced);

        /// <summary>Each event as the line it logs, without its clocks, so a failing assertion reads.</summary>
        private static string[] Logged(IEnumerable<SessionEvent> events) =>
            events.Select(e => e is ChartsInView v
                ? "charts_in_view [" + string.Join(", ", v.Charts) + "]"
                : "chart_faced " + (((ChartFaced)e).Chart ?? "none")).ToArray();

        [Test]
        public void FirstFrame_LogsTheChartsInView_ThenTheFacedChart()
        {
            var log = new HeadViewChanges();

            var events = log.Look(0.01, Start, View("02.json", "01.json", "02.json"));

            Assert.That(Logged(events), Is.EqualTo(new[] { "charts_in_view [01.json, 02.json]", "chart_faced 02.json" }));
            Assert.That(events.Select(e => e.SessionTime), Is.EqualTo(new[] { 0.01, 0.01 }));
            Assert.That(events.Select(e => e.Utc), Is.EqualTo(new[] { Start, Start }));
        }

        [Test]
        public void FirstFrame_FacingNothing_StillLogsBoth_SoTheLogSaysWhereTheUserStarted()
        {
            var events = new HeadViewChanges().Look(0.01, Start, View(null));

            Assert.That(Logged(events), Is.EqualTo(new[] { "charts_in_view []", "chart_faced none" }));
        }

        [Test]
        public void SameViewNextFrame_LogsNothing()
        {
            var log = new HeadViewChanges();
            log.Look(0.01, Start, View("02.json", "01.json", "02.json"));

            Assert.That(log.Look(0.02, Start, View("02.json", "01.json", "02.json")), Is.Empty);
        }

        [Test]
        public void TurningToTheNextChart_LogsOnlyTheFacedChart_WhenTheSameChartsStayInView()
        {
            var log = new HeadViewChanges();
            log.Look(0.01, Start, View("01.json", "01.json", "02.json"));

            var events = log.Look(0.5, Start, View("02.json", "01.json", "02.json"));

            Assert.That(Logged(events), Is.EqualTo(new[] { "chart_faced 02.json" }));
            Assert.That(events.Single().SessionTime, Is.EqualTo(0.5));
        }

        [Test]
        public void AChartComingIntoView_LogsOnlyTheChartsInView_WhenTheFacedChartStays()
        {
            var log = new HeadViewChanges();
            log.Look(0.01, Start, View("01.json", "01.json"));

            var events = log.Look(0.5, Start, View("01.json", "01.json", "02.json"));

            Assert.That(Logged(events), Is.EqualTo(new[] { "charts_in_view [01.json, 02.json]" }));
        }

        [Test]
        public void LookingAwayFromEveryChart_LogsBoth_ToNone()
        {
            var log = new HeadViewChanges();
            log.Look(0.01, Start, View("01.json", "01.json"));

            Assert.That(Logged(log.Look(0.5, Start, View(null))),
                Is.EqualTo(new[] { "charts_in_view []", "chart_faced none" }));
        }

        // ---- head.csv ----

        [Test]
        public void HeadCsv_StartsWithItsHeader()
        {
            Assert.That(HeadSamples.Header, Is.EqualTo("session_time,x,y,z,qx,qy,qz,qw"));
        }

        [Test]
        public void HeadCsvRow_IsTheSessionTime_ThenThePositionAndRotation_InEveryCulture()
        {
            var original = System.Threading.Thread.CurrentThread.CurrentCulture;
            System.Threading.Thread.CurrentThread.CurrentCulture = new System.Globalization.CultureInfo("de-DE");
            try
            {
                var row = HeadSamples.Row(12.3456, new SpacePose(0.1, 1.62, -0.05, 0, 0.38268343236509, 0,
                    0.923879532511287));

                Assert.That(row, Is.EqualTo("12.3456,0.1,1.62,-0.05,0,0.38268343236509,0,0.923879532511287"));
            }
            finally
            {
                System.Threading.Thread.CurrentThread.CurrentCulture = original;
            }
        }

        /// <summary>The frames, by session time, whose head pose goes to <c>head.csv</c>.</summary>
        private static double[] Sampled(IEnumerable<double> frameTimes)
        {
            var samples = new HeadSamples();
            return frameTimes.Where(samples.IsDue).ToArray();
        }

        [Test]
        public void At72FramesASecond_TenFramesASecondAreSampled_TheFirstAtOrAfterEachTenthOfASecond()
        {
            var frames = Enumerable.Range(1, 72).Select(i => i / 72.0).ToArray();

            var sampled = Sampled(frames);

            // 1/72, then the first frame at or after 0.1, 0.2, ... 0.9, and 1.0 itself.
            Assert.That(sampled.Length, Is.EqualTo(11));
            Assert.That(sampled[0], Is.EqualTo(1 / 72.0));
            for (var k = 1; k < sampled.Length; k++)
                Assert.That(sampled[k], Is.EqualTo(Math.Ceiling(k * 7.2 - 1e-9) / 72).Within(1e-12), "sample " + k);
        }

        [Test]
        public void SamplesKeepToTheTenthsOfASecond_SoTheyNeverDrift()
        {
            // Frames at 0.09 s apart: a sampler that waited 0.1 s from each sample would fall behind.
            var frames = Enumerable.Range(0, 112).Select(i => i * 0.09).ToArray();

            var sampled = Sampled(frames);

            // The first frame, then one for each tenth from 0.1 s to 9.9 s; the last frame is at 9.99 s.
            Assert.That(sampled.Length, Is.EqualTo(100));
        }

        [Test]
        public void AFrameOnATenthOfASecond_IsSampled_ThoughItsTimeFallsJustShortOfIt()
        {
            // Frames a tenth apart, as a test clock moved by tenths gives them in Unity, whose TimeSpan.TotalSeconds is
            // its ticks times 1e-7: 0.1 s then reads 0.09999999999999999, and so do 0.2, 0.4 and 0.8 s, just short.
            var frames = Enumerable.Range(0, 17).Select(i => i * (TimeSpan.TicksPerSecond / 10) * 1e-7).ToArray();

            var sampled = Sampled(frames);

            Assert.That(sampled, Is.EqualTo(frames));
        }

        [Test]
        public void AfterALongFrame_OneSampleIsTaken_NotOnePerTenthMissed()
        {
            var sampled = Sampled(new[] { 0.0, 0.05, 0.6, 0.65, 0.75 });

            Assert.That(sampled, Is.EqualTo(new[] { 0.0, 0.6, 0.75 }));
        }
    }
}
