using System;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Which Charts are in view and which one Chart is faced, from the head's pose against each Chart's bounds.
    /// The User stands at the origin with their eyes 1.5 m up; Charts stand on the 2.2 m arc, turned to face them,
    /// each 1 m wide, from 1 m to 2 m up, and 0.2 m deep.
    /// </summary>
    public class HeadViewTests
    {
        private const double EyeHeight = 1.5;

        /// <summary>A turn about the vertical axis, degrees clockwise seen from above, as Unity's Euler y.</summary>
        private static (double X, double Y, double Z, double W) Yaw(double degrees)
        {
            var half = degrees * Math.PI / 360;
            return (0, Math.Sin(half), 0, Math.Cos(half));
        }

        /// <summary>
        /// The head at <paramref name="x"/>, eye height, <paramref name="z"/>, turned <paramref name="yaw"/> degrees
        /// right of straight ahead and tipped <paramref name="pitch"/> degrees down (negative is up), as Unity's
        /// Euler angles (pitch, yaw, 0).
        /// </summary>
        private static SpacePose Head(double yaw, double pitch = 0, double x = 0, double z = 0)
        {
            // Unity applies z, then x, then y: q = yaw * pitch.
            var y = Yaw(yaw);
            var halfPitch = pitch * Math.PI / 360;
            var p = (X: Math.Sin(halfPitch), W: Math.Cos(halfPitch));
            return new SpacePose(x, EyeHeight, z,
                y.W * p.X, y.Y * p.W, -y.Y * p.X, y.W * p.W);
        }

        /// <summary>
        /// A Chart <paramref name="width"/> metres wide whose front's middle stands on the arc at
        /// <paramref name="bearing"/> degrees right of straight ahead, turned to face the User.
        /// </summary>
        private static ChartBounds Chart(string spec, double bearing, double width = 1, double radius = 2.2)
        {
            var angle = bearing * Math.PI / 180;
            var q = Yaw(bearing);
            var pose = new SpacePose(radius * Math.Sin(angle), 1, radius * Math.Cos(angle), q.X, q.Y, q.Z, q.W);
            // In the Chart's own frame: its origin is the middle of its front's bottom edge, and it runs away from
            // the User along +z.
            return new ChartBounds(spec, pose, new SpaceVector(-width / 2, 0, 0), new SpaceVector(width / 2, 1, 0.2));
        }

        [Test]
        public void ChartStraightAhead_IsInView_AndFaced()
        {
            var view = HeadView.Of(Head(0), new[] { Chart("01.json", 0) });

            Assert.That(view.ChartsInView, Is.EqualTo(new[] { "01.json" }));
            Assert.That(view.FacedChart, Is.EqualTo("01.json"));
        }

        [Test]
        public void ChartBehindTheHead_IsNotInView_AndNoChartIsFaced()
        {
            var view = HeadView.Of(Head(180), new[] { Chart("01.json", 0) });

            Assert.That(view.ChartsInView, Is.Empty);
            Assert.That(view.FacedChart, Is.Null);
        }

        [Test]
        public void ChartsInView_AreThoseWithin45DegreesOfTheHeadDirection_InArcOrder()
        {
            // Each Chart is 1 m wide at 2.2 m, so it spans 12.8 degrees either side of its middle. At 50 degrees its
            // nearer edge is 37 degrees off, in view; at 70 degrees, 57 degrees off, out of view.
            var charts = new[]
            {
                Chart("01.json", -70), Chart("02.json", -50), Chart("03.json", 0), Chart("04.json", 50),
                Chart("05.json", 70),
            };

            var view = HeadView.Of(Head(0), charts);

            Assert.That(view.ChartsInView, Is.EqualTo(new[] { "02.json", "03.json", "04.json" }));
            Assert.That(view.FacedChart, Is.EqualTo("03.json"));
        }

        [Test]
        public void TurningToAChart_FacesIt_AndBringsItsNeighboursIntoView()
        {
            // Turned 60 degrees left, the nearer edges of 01 and 03 are each 27 degrees off the head direction.
            var charts = new[] { Chart("01.json", -100), Chart("02.json", -60), Chart("03.json", -20) };

            var view = HeadView.Of(Head(-60), charts);

            Assert.That(view.ChartsInView, Is.EqualTo(new[] { "01.json", "02.json", "03.json" }));
            Assert.That(view.FacedChart, Is.EqualTo("02.json"));
        }

        /// <summary>
        /// Two 1 m Charts on the arc as the Space stands them, with the 0.3 m gap centred straight ahead: each one's
        /// middle is 0.65 m of arc from straight ahead.
        /// </summary>
        private static ChartBounds[] TwoChartsAroundTheMiddle()
        {
            var bearing = 0.65 / 2.2 * 180 / Math.PI;
            return new[] { Chart("01.json", -bearing), Chart("02.json", bearing) };
        }

        [Test]
        public void HeadDirectionJustLeftOfTheGapBetweenTwoCharts_FacesTheLeftOne()
        {
            var view = HeadView.Of(Head(-1), TwoChartsAroundTheMiddle());

            Assert.That(view.FacedChart, Is.EqualTo("01.json"));
        }

        [Test]
        public void HeadDirectionJustRightOfTheGapBetweenTwoCharts_FacesTheRightOne()
        {
            var view = HeadView.Of(Head(1), TwoChartsAroundTheMiddle());

            Assert.That(view.FacedChart, Is.EqualTo("02.json"));
        }

        [Test]
        public void HeadDirectionExactlyOnTheGapsMiddle_FacesTheFirstInArcOrder_NotNone()
        {
            // The gap is 0.3 m at 2.2 m, under 4 degrees either side: within the facing margin of both Charts.
            var view = HeadView.Of(Head(0), TwoChartsAroundTheMiddle());

            Assert.That(view.ChartsInView, Is.EqualTo(new[] { "01.json", "02.json" }));
            Assert.That(view.FacedChart, Is.EqualTo("01.json"));
        }

        [Test]
        public void HeadDirectionIntoAWideGapBetweenTwoCharts_FacesNone_ButBothAreInView()
        {
            // Each Chart's nearer edge is 40 - 12.8 = 27 degrees off the head direction: in view, too far off to face.
            var view = HeadView.Of(Head(0), new[] { Chart("01.json", -40), Chart("02.json", 40) });

            Assert.That(view.ChartsInView, Is.EqualTo(new[] { "01.json", "02.json" }));
            Assert.That(view.FacedChart, Is.Null);
        }

        [Test]
        public void HeadDirectionAboveTheCharts_FacesNone_ButTheChartIsStillInView()
        {
            // The Chart's top edge, 2 m up, is 12.8 degrees above the eyes at 2.2 m; looking 30 degrees up misses it
            // by 17 degrees.
            var view = HeadView.Of(Head(0, pitch: -30), new[] { Chart("01.json", 0) });

            Assert.That(view.ChartsInView, Is.EqualTo(new[] { "01.json" }));
            Assert.That(view.FacedChart, Is.Null);
        }

        [Test]
        public void HeadDirectionJustBelowAChartsBottomEdge_StillFacesIt()
        {
            // The bottom edge, 1 m up, is 12.8 degrees below the eyes; looking 20 degrees down misses it by 7, as when
            // the User reads the Chart's x axis with their eyes.
            var view = HeadView.Of(Head(0, pitch: 20), new[] { Chart("01.json", 0) });

            Assert.That(view.FacedChart, Is.EqualTo("01.json"));
        }

        [Test]
        public void HeadDirectionFarBelowAChart_FacesNone()
        {
            var view = HeadView.Of(Head(0, pitch: 30), new[] { Chart("01.json", 0) });

            Assert.That(view.FacedChart, Is.Null);
        }

        [Test]
        public void ChartsBoundsTurnWithIt()
        {
            // A 3 m Chart straight ahead spans 34 degrees either side, so a head direction 20 degrees right faces it. Turned
            // edge-on to the User, the same Chart is 0.2 m across, and the head direction misses it by about 17 degrees.
            var head = Head(20);
            var facing = Chart("01.json", 0, width: 3);
            var q = Yaw(90);
            var edgeOn = new ChartBounds("01.json", new SpacePose(0, 1, 2.2, q.X, q.Y, q.Z, q.W), facing.Min,
                facing.Max);

            Assert.That(HeadView.Of(head, new[] { facing }).FacedChart, Is.EqualTo("01.json"));
            Assert.That(HeadView.Of(head, new[] { edgeOn }).FacedChart, Is.Null);
            Assert.That(HeadView.Of(head, new[] { edgeOn }).ChartsInView, Is.EqualTo(new[] { "01.json" }));
        }

        [Test]
        public void ChartInFrontOfAnother_IsFaced_ThoughBothAreOnTheHeadDirection()
        {
            // 02 was carried in front of 01, later in arc order but nearer.
            var view = HeadView.Of(Head(0), new[] { Chart("01.json", 0), Chart("02.json", 0, radius: 1.2) });

            Assert.That(view.ChartsInView, Is.EqualTo(new[] { "01.json", "02.json" }));
            Assert.That(view.FacedChart, Is.EqualTo("02.json"));
        }

        [Test]
        public void WalkingUpBesideAChart_ChangesWhatIsFaced()
        {
            // Standing 1.5 m right of a Chart straight ahead and looking straight ahead misses it; stepping in front
            // of it faces it again.
            var charts = new[] { Chart("01.json", 0) };

            Assert.That(HeadView.Of(Head(0, x: 1.5), charts).FacedChart, Is.Null);
            Assert.That(HeadView.Of(Head(0, x: 0.2, z: 1), charts).FacedChart, Is.EqualTo("01.json"));
        }

        [Test]
        public void TheHead_InAChartsOwnFrame_IsMeasuredAlongTheChartsAxes()
        {
            // A Chart 2.2 m ahead, turned a quarter right, so its own +x points back at the User and its front faces
            // their left. The eyes are 2.2 m along the Chart's +x and 0.5 m above its base.
            var q = Yaw(90);
            var chart = new SpacePose(0, 1, 2.2, q.X, q.Y, q.Z, q.W);
            var eyes = Head(0).Position;

            var local = chart.ToLocal(eyes);
            var back = chart.ToSpace(local);

            Assert.That(new[] { local.X, local.Y, local.Z }, Is.EqualTo(new[] { 2.2, 0.5, 0 }).Within(1e-12));
            Assert.That(new[] { back.X, back.Y, back.Z }, Is.EqualTo(new[] { eyes.X, eyes.Y, eyes.Z }).Within(1e-12));
            var forward = chart.Forward;
            Assert.That(new[] { forward.X, forward.Y, forward.Z }, Is.EqualTo(new[] { 1.0, 0, 0 }).Within(1e-12));
        }

        [Test]
        public void NoCharts_NoneInView_NoneFaced()
        {
            var view = HeadView.Of(Head(0), new ChartBounds[0]);

            Assert.That(view.ChartsInView, Is.Empty);
            Assert.That(view.FacedChart, Is.Null);
        }
    }
}
