using System;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Session events as lines of <c>events.jsonl</c>: each one JSON object on one line, with its type, its monotonic
    /// session time and its UTC time; read back to the same event.
    /// </summary>
    public class SessionEventsTests
    {
        private static readonly DateTime Opened = new DateTime(2026, 10, 23, 20, 46, 5, DateTimeKind.Utc).AddTicks(1234560);

        private static SpaceOpened IrisOpened() => new SpaceOpened(0.25, Opened, new[]
        {
            new ChartOpened("01-petals-sepals-3d.json",
                new SpacePose(-1.5, 1, 1.25, 0, -0.38268343236509, 0, 0.923879532511287),
                new SpaceVector(-0.1, -0.05, 0), new SpaceVector(0.6, 0.55, 0.5), 150),
            new ChartOpened("02-sepal-width-bars.json", new SpacePose(0, 1, 2.2, 0, 0, 0, 1),
                new SpaceVector(-0.1, -0.05, -0.01), new SpaceVector(0.7, 0.55, 0.01), 150),
        });

        [Test]
        public void SpaceOpened_IsOneLine_WithBothClocks_AndEachChartsSpecPoseBoundsAndMarks()
        {
            Assert.That(IrisOpened().ToJsonLine(), Is.EqualTo(
                "{\"type\":\"space_opened\",\"session_time\":0.25,\"utc\":\"2026-10-23T20:46:05.123456Z\"," +
                "\"charts\":[" +
                "{\"spec\":\"01-petals-sepals-3d.json\",\"position\":[-1.5,1,1.25]," +
                "\"rotation\":[0,-0.38268343236509,0,0.923879532511287]," +
                "\"bounds\":{\"min\":[-0.1,-0.05,0],\"max\":[0.6,0.55,0.5]},\"marks\":150}," +
                "{\"spec\":\"02-sepal-width-bars.json\",\"position\":[0,1,2.2],\"rotation\":[0,0,0,1]," +
                "\"bounds\":{\"min\":[-0.1,-0.05,-0.01],\"max\":[0.7,0.55,0.01]},\"marks\":150}" +
                "]}"));
        }

        [Test]
        public void SpaceOpened_ReadsBackAsTheSameEvent()
        {
            var read = (SpaceOpened)SessionEvent.Parse(IrisOpened().ToJsonLine());

            Assert.That(read.SessionTime, Is.EqualTo(0.25));
            Assert.That(read.Utc, Is.EqualTo(Opened));
            Assert.That(read.Utc.Kind, Is.EqualTo(DateTimeKind.Utc));
            Assert.That(read.Charts.Select(c => c.Spec),
                Is.EqualTo(new[] { "01-petals-sepals-3d.json", "02-sepal-width-bars.json" }));
            Assert.That(read.Charts.Select(c => c.Marks), Is.EqualTo(new[] { 150, 150 }));
            var pose = read.Charts[0].Pose;
            Assert.That(new[] { pose.X, pose.Y, pose.Z, pose.Qx, pose.Qy, pose.Qz, pose.Qw },
                Is.EqualTo(new[] { -1.5, 1, 1.25, 0, -0.38268343236509, 0, 0.923879532511287 }));
            var (min, max) = (read.Charts[1].Min, read.Charts[1].Max);
            Assert.That(new[] { min.X, min.Y, min.Z, max.X, max.Y, max.Z },
                Is.EqualTo(new[] { -0.1, -0.05, -0.01, 0.7, 0.55, 0.01 }));
        }

        [Test]
        public void AnyTime_ReadsBackExactly_ToTheMicrosecond()
        {
            // A float pose widened to double, and a session time far into a long session.
            var opened = new SpaceOpened(3599.123456789, Opened, new[]
            {
                new ChartOpened("a \"quoted\" spec.json", new SpacePose(0.1f, 1e-7, -2.2f, 0, 0, 0, 1),
                    new SpaceVector(0, 0, 0), new SpaceVector(0, 0, 0), 0),
            });

            var line = opened.ToJsonLine();
            var read = (SpaceOpened)SessionEvent.Parse(line);

            Assert.That(read.ToJsonLine(), Is.EqualTo(line));
            Assert.That(read.SessionTime, Is.EqualTo(3599.123456789));
            Assert.That(read.Charts[0].Spec, Is.EqualTo("a \"quoted\" spec.json"));
            Assert.That(read.Charts[0].Pose.X, Is.EqualTo((double)0.1f));
        }

        [Test]
        public void SessionEnded_IsOneLine_WithOnlyItsClocks_AndReadsBack()
        {
            var line = new SessionEnded(600.5, Opened).ToJsonLine();
            var read = SessionEvent.Parse(line);

            Assert.That(line, Is.EqualTo(
                "{\"type\":\"session_ended\",\"session_time\":600.5,\"utc\":\"2026-10-23T20:46:05.123456Z\"}"));
            Assert.That(read, Is.TypeOf<SessionEnded>());
            Assert.That((read.SessionTime, read.Utc), Is.EqualTo((600.5, Opened)));
        }

        [Test]
        public void UnknownType_IsAFormatError_NamingIt()
        {
            var error = Assert.Throws<FormatException>(() => SessionEvent.Parse(
                "{\"type\":\"chart_exploded\",\"session_time\":1,\"utc\":\"2026-10-23T20:46:05.000000Z\"}"));

            Assert.That(error.Message, Is.EqualTo("\"chart_exploded\" is not a session event type."));
        }
    }
}
