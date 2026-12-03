using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Arranging the Charts in an arc around the user, who stands at the origin looking along +z. Each Chart
    /// takes its width of arc, with a 0.3 m gap between neighbours. Angles are in degrees, negative to the user's left.
    /// </summary>
    public class ArrangeChartsTests
    {
        private const float Tolerance = 0.001f;

        private static void AssertPlace(ChartPlace place, float angle, float x, float z)
        {
            Assert.That(place.Angle, Is.EqualTo(angle).Within(Tolerance), "angle");
            Assert.That(place.X, Is.EqualTo(x).Within(Tolerance), "x");
            Assert.That(place.Z, Is.EqualTo(z).Within(Tolerance), "z");
        }

        [Test]
        public void NarrowCharts_Stand2Point2MetresOut_CentredStraightAhead()
        {
            // Each takes 0.8 m of arc, 0.8 / 2.2 rad = 20.835 degrees.
            var arc = ChartArranger.Arrange(new[] { 0.5f, 0.5f, 0.5f });

            Assert.That(arc.Radius, Is.EqualTo(2.2f).Within(Tolerance));
            Assert.That(arc.Charts.Count, Is.EqualTo(3));
            AssertPlace(arc.Charts[0], -20.835f, -0.782f, 2.056f);
            AssertPlace(arc.Charts[1], 0f, 0f, 2.2f);
            AssertPlace(arc.Charts[2], 20.835f, 0.782f, 2.056f);
        }

        [Test]
        public void FirstSpec_StandsLeftmost_AndEachChartTakesArcInProportionToItsWidth()
        {
            // 1.3 m and 0.8 m of arc, 2.1 m in all, centred straight ahead: the first runs from -1.05 m to 0.25 m
            // of arc, so its middle is at -0.4 / 2.2 rad; the second's is at 0.65 / 2.2 rad.
            var arc = ChartArranger.Arrange(new[] { 1.0f, 0.5f });

            Assert.That(arc.Radius, Is.EqualTo(2.2f).Within(Tolerance));
            AssertPlace(arc.Charts[0], -10.417f, -0.398f, 2.164f);
            AssertPlace(arc.Charts[1], 16.928f, 0.641f, 2.105f);
        }

        [Test]
        public void VeryWideChartAmongNarrowOnes_JustUnder180Degrees_KeepsThe2Point2MetreRadius()
        {
            // 0.5 + 0.3 + 5.3 + 0.3 + 0.5 = 6.9 m of arc, just under half of a 2.2 m circle (6.912 m): the gaps stand
            // only between neighbours, none beyond the outer Charts. The first Chart's middle is 3.2 m of arc left of
            // straight ahead, -3.2 / 2.2 rad.
            var arc = ChartArranger.Arrange(new[] { 0.5f, 5.3f, 0.5f });

            Assert.That(arc.Radius, Is.EqualTo(2.2f).Within(Tolerance));
            AssertPlace(arc.Charts[0], -83.339f, -2.185f, 0.255f);
            AssertPlace(arc.Charts[1], 0f, 0f, 2.2f);
            AssertPlace(arc.Charts[2], 83.339f, 2.185f, 0.255f);
        }

        [Test]
        public void VeryWideChartAmongNarrowOnes_Over180Degrees_GrowsTheRadius_AndNothingStandsBehind()
        {
            // 5 + 4 * 0.4 + 4 * 0.3 = 7.8 m of arc, so the radius is 7.8 / pi = 2.483 m and the arc runs from -90 to
            // 90 degrees. The wide first Chart takes 5 / 7.8 of it, from -90 to 25.385 degrees; each gap takes 6.923
            // degrees and each narrow Chart 9.231, the last ending at 90.
            var arc = ChartArranger.Arrange(new[] { 5.0f, 0.4f, 0.4f, 0.4f, 0.4f });

            Assert.That(arc.Radius, Is.EqualTo(2.483f).Within(Tolerance));
            AssertPlace(arc.Charts[0], -32.308f, -1.327f, 2.098f);
            AssertPlace(arc.Charts[1], 36.923f, 1.492f, 1.985f);
            AssertPlace(arc.Charts[2], 53.077f, 1.985f, 1.492f);
            AssertPlace(arc.Charts[3], 69.231f, 2.321f, 0.880f);
            AssertPlace(arc.Charts[4], 85.385f, 2.475f, 0.200f);
        }

        [Test]
        public void ChartsSpanningMoreThan180Degrees_GrowTheRadius_ToFitExactly180()
        {
            // 3.4 + 0.3 + 3.4 = 7.1 m of arc is more than half of a 2.2 m circle (6.912 m), so the radius grows to
            // 7.1 / pi m. Each Chart's middle is 1.85 m of arc from straight ahead, 1.85 / 7.1 of a half turn.
            var arc = ChartArranger.Arrange(new[] { 3.4f, 3.4f });

            Assert.That(arc.Radius, Is.EqualTo(2.260f).Within(Tolerance));
            AssertPlace(arc.Charts[0], -46.901f, -1.650f, 1.544f);
            AssertPlace(arc.Charts[1], 46.901f, 1.650f, 1.544f);
        }

        [Test]
        public void OneChartWiderThanHalfTheCircle_HasNoGap_AndGrowsTheRadiusByItsWidthAlone()
        {
            // 7 m of arc and no neighbour, so no gap: the radius is 7 / pi m.
            var arc = ChartArranger.Arrange(new[] { 7.0f });

            Assert.That(arc.Radius, Is.EqualTo(2.228f).Within(Tolerance));
            AssertPlace(arc.Charts[0], 0f, 0f, 2.228f);
        }

        [Test]
        public void NoCharts_LeaveTheArc2Point2MetresOut_WithItsMiddleStraightAhead()
        {
            // Where an error stands in place of the Charts.
            var arc = ChartArranger.Arrange(new float[0]);

            Assert.That(arc.Radius, Is.EqualTo(2.2f).Within(Tolerance));
            Assert.That(arc.Charts, Is.Empty);
            AssertPlace(arc.Middle, 0f, 0f, 2.2f);
        }
    }
}
