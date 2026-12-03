using System;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// What the head sees, as lines of <c>events.jsonl</c>: the Charts in view and the faced Chart, each logged when
    /// it changes, so Chart Visits can be rebuilt.
    /// </summary>
    public class HeadViewEventsTests
    {
        private static readonly DateTime At = new DateTime(2026, 10, 23, 20, 46, 7, DateTimeKind.Utc).AddTicks(5000000);

        [Test]
        public void ChartsInView_IsOneLine_ListingTheChartsInArcOrder()
        {
            var line = new ChartsInView(2.5, At, new[] { "01-petals-sepals-3d.json", "02-sepal-width-bars.json" })
                .ToJsonLine();

            Assert.That(line, Is.EqualTo(
                "{\"type\":\"charts_in_view\",\"session_time\":2.5,\"utc\":\"2026-10-23T20:46:07.500000Z\"," +
                "\"charts\":[\"01-petals-sepals-3d.json\",\"02-sepal-width-bars.json\"]}"));
        }

        [Test]
        public void ChartsInView_ReadsBackAsTheSameEvent_EvenWithNone()
        {
            foreach (var charts in new[] { new[] { "01.json", "02.json" }, new string[0] })
            {
                var read = (ChartsInView)SessionEvent.Parse(new ChartsInView(2.5, At, charts).ToJsonLine());

                Assert.That(read.SessionTime, Is.EqualTo(2.5));
                Assert.That(read.Utc, Is.EqualTo(At));
                Assert.That(read.Charts, Is.EqualTo(charts));
            }
        }

        [Test]
        public void ChartFaced_IsOneLine_NamingTheChart()
        {
            Assert.That(new ChartFaced(2.5, At, "02-sepal-width-bars.json").ToJsonLine(), Is.EqualTo(
                "{\"type\":\"chart_faced\",\"session_time\":2.5,\"utc\":\"2026-10-23T20:46:07.500000Z\"," +
                "\"chart\":\"02-sepal-width-bars.json\"}"));
        }

        [Test]
        public void NoChartFaced_IsANullChart()
        {
            Assert.That(new ChartFaced(2.5, At, null).ToJsonLine(), Is.EqualTo(
                "{\"type\":\"chart_faced\",\"session_time\":2.5,\"utc\":\"2026-10-23T20:46:07.500000Z\"," +
                "\"chart\":null}"));
        }

        [Test]
        public void ChartFaced_ReadsBackAsTheSameEvent_EvenWithNone()
        {
            foreach (var chart in new[] { "02.json", null })
            {
                var read = (ChartFaced)SessionEvent.Parse(new ChartFaced(2.5, At, chart).ToJsonLine());

                Assert.That(read.SessionTime, Is.EqualTo(2.5));
                Assert.That(read.Utc, Is.EqualTo(At));
                Assert.That(read.Chart, Is.EqualTo(chart));
            }
        }

        [Test]
        public void ChartFaced_WithAChartThatIsNeitherTextNorNull_IsAFormatError()
        {
            var error = Assert.Throws<FormatException>(() => SessionEvent.Parse(
                "{\"type\":\"chart_faced\",\"session_time\":1,\"utc\":\"2026-10-23T20:46:05.000000Z\",\"chart\":2}"));

            Assert.That(error.Message, Is.EqualTo("\"chart\" must be a string or null."));
        }

        [Test]
        public void HeadSampled_IsOneLine_WithTheHeadsPose_AsHeadCsvHasIt_AndReadsBack()
        {
            var sample = new HeadSampled(2.5, At, new SpacePose(0.1, 1.6, -0.2, 0, 0.0871557427476582, 0,
                0.996194698091746));

            var line = sample.ToJsonLine();
            var read = (HeadSampled)SessionEvent.Parse(line);

            Assert.That(line, Is.EqualTo(
                "{\"type\":\"head_sampled\",\"session_time\":2.5,\"utc\":\"2026-10-23T20:46:07.500000Z\"," +
                "\"position\":[0.1,1.6,-0.2],\"rotation\":[0,0.0871557427476582,0,0.996194698091746]}"));
            Assert.That((read.SessionTime, read.Utc), Is.EqualTo((2.5, At)));
            Assert.That(new[] { read.Pose.X, read.Pose.Y, read.Pose.Z, read.Pose.Qx, read.Pose.Qy, read.Pose.Qz,
                read.Pose.Qw }, Is.EqualTo(new[] { 0.1, 1.6, -0.2, 0, 0.0871557427476582, 0, 0.996194698091746 }));
        }
    }
}
