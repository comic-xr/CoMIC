using System;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// A step's <c>turn</c>: how far a Chart turns about the vertical so that its front or side faces the User, and the
    /// <c>chart_turned</c> line logged once it has.
    /// </summary>
    public class TurnAChartTests
    {
        private static readonly DateTime Start = new DateTime(2026, 10, 23, 20, 46, 5, DateTimeKind.Utc);

        /// <summary>A Chart standing at <paramref name="x"/>, 0, 0, turned <paramref name="yaw"/> degrees about the vertical.</summary>
        private static SpacePose Standing(double yaw, double x = 0)
        {
            var half = yaw * Math.PI / 360;
            return new SpacePose(x, 0, 0, 0, Math.Sin(half), 0, Math.Cos(half));
        }

        private static readonly SpaceVector Middle = new SpaceVector(0.2, 0.3, 0.1);

        private static double Degrees(SpacePose chart, double headX, double headZ, ProjectionSide side) =>
            ChartTurn.Degrees(chart, Middle, new SpaceVector(headX, 1.6, headZ), side);

        [Test]
        public void AChartFacingTheUser_TurnsNotAtAll_ToItsFront()
        {
            Assert.That(Degrees(Standing(0), 0.2, -2, ProjectionSide.Front), Is.EqualTo(0).Within(1e-9));
        }

        [Test]
        public void AChartFacingTheUser_TurnsAQuarter_ToItsSide()
        {
            // Its right, +x, comes round to face the User at -z: +90° about the vertical, as Unity turns.
            Assert.That(Degrees(Standing(0), 0.2, -2, ProjectionSide.Side), Is.EqualTo(90).Within(1e-9));
        }

        [Test]
        public void AChartTurnedToItsSide_TurnsBack_ToItsFront()
        {
            var turned = Standing(90);
            // Its middle, at (0.2, 0.3, 0.1) in its own frame, is at (0.1, 0.3, -0.2) once turned.
            Assert.That(Degrees(turned, 0.1, -2, ProjectionSide.Side), Is.EqualTo(0).Within(1e-9));
            Assert.That(Degrees(turned, 0.1, -2, ProjectionSide.Front), Is.EqualTo(-90).Within(1e-9));
        }

        [Test]
        public void TheTurn_IsTowardsWhereTheUserStands_FromTheChartsMiddle()
        {
            // The User off to the Chart's right, level with its middle.
            Assert.That(Degrees(Standing(0, x: 1), 3, 0.1, ProjectionSide.Front), Is.EqualTo(-90).Within(1e-9));
            Assert.That(Degrees(Standing(0, x: 1), 3, 0.1, ProjectionSide.Side), Is.EqualTo(0).Within(1e-9));
        }

        [Test]
        public void TheTurn_IsTheShorterWayRound()
        {
            var chart = Standing(170);
            var middle = chart.ToSpace(Middle);
            // Its front faces almost away from the User, 2 m back along -z from its middle.
            Assert.That(Degrees(chart, middle.X, middle.Z - 2, ProjectionSide.Front), Is.EqualTo(-170).Within(1e-9));
            Assert.That(Degrees(chart, middle.X, middle.Z - 2, ProjectionSide.Side), Is.EqualTo(-80).Within(1e-9));
        }

        [Test]
        public void AUserStraightAboveTheChart_TurnsItNotAtAll()
        {
            var middle = Standing(0).ToSpace(Middle);
            Assert.That(ChartTurn.Degrees(Standing(0), Middle, new SpaceVector(middle.X, 3, middle.Z),
                ProjectionSide.Side), Is.EqualTo(0));
        }

        [Test]
        public void AChartIsNeverTurnedToItsTop()
        {
            Assert.Throws<ArgumentException>(() => Degrees(Standing(0), 0.2, -2, ProjectionSide.Top));
        }

        [Test]
        public void ATurn_IsLoggedOnceDone_WithWhereTheChartStands_AndReadsBack()
        {
            var turned = new ChartTurned(14.25, Start.AddSeconds(14.25), "H1", "H1-S1", "02-sepal-width-bars.json",
                ProjectionSide.Side, 90, false, new SpacePose(0.5, 0, 1, 0, 0.707107, 0, 0.707107));

            var line = "{\"type\":\"chart_turned\",\"session_time\":14.25,\"utc\":\"2026-10-23T20:46:19.250000Z\"," +
                       "\"moment\":\"H1\",\"step\":\"H1-S1\",\"chart\":\"02-sepal-width-bars.json\"," +
                       "\"side\":\"side\",\"degrees\":90,\"cut_short\":false," +
                       "\"position\":[0.5,0,1],\"rotation\":[0,0.707107,0,0.707107]}";
            Assert.That(turned.ToJsonLine(), Is.EqualTo(line));
            Assert.That(SessionEvent.Parse(line).ToJsonLine(), Is.EqualTo(line));
        }
    }
}
