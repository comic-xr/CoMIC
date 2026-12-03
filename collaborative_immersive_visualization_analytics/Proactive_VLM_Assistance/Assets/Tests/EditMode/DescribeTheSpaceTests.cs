using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using static ProactiveVLM.Tests.IrisSession;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The Space description each Help-Needed Moment's request gives the agent: everything the User could know and
    /// nothing more, from the Specs, the Identifier Fields, the Attention History and the view, never from the CSV
    /// (ADR 0005).
    /// </summary>
    public class DescribeTheSpaceTests
    {
        /// <summary>The request of the last moment found by now.</summary>
        private static MomentRequest Latest(OfferSession session) => session.Reached.Last();

        /// <summary>A session that opened facing Bars, and paused there until a moment fell due.</summary>
        private static MomentRequest PausedOnBars(OfferSession session) =>
            Latest(session.Play(Opened(), Faced(1, Bars)).Until(6));

        [Test]
        public void EachChart_IsTaggedInArcOrder_WithItsSpecsMarkAndFields_AndHowManyMarksItDraws()
        {
            // The Specs come in any order; the arc's order, left to right, is the Space's.
            var request = Latest(new OfferSession(specs: IrisSpecs.Reverse())
                .Play(Opened(petalsMarks: 150, barsMarks: 149, heatmapMarks: 148), Faced(1, Bars)).Until(6));

            Assert.That(Part(request, "space", "charts"), Is.EqualTo(
                "[{\"tag\":\"C1\",\"spec\":\"01-petals-sepals-3d.json\",\"mark\":\"sphere\",\"marks\":150," +
                "\"encoding\":[" +
                "{\"channel\":\"x\",\"field\":\"PetalLengthCm\",\"type\":\"quantitative\"}," +
                "{\"channel\":\"y\",\"field\":\"PetalWidthCm\",\"type\":\"quantitative\"}," +
                "{\"channel\":\"z\",\"field\":\"SepalLengthCm\",\"type\":\"quantitative\"}," +
                "{\"channel\":\"color\",\"field\":\"Species\",\"type\":\"nominal\"}]}," +
                "{\"tag\":\"C2\",\"spec\":\"02-sepal-width-bars.json\",\"mark\":\"bar\",\"marks\":149," +
                "\"encoding\":[" +
                "{\"channel\":\"x\",\"field\":\"Id\",\"type\":\"ordinal\"}," +
                "{\"channel\":\"y\",\"field\":\"SepalWidthCm\",\"type\":\"quantitative\"}," +
                "{\"channel\":\"height\",\"field\":\"SepalWidthCm\",\"type\":\"quantitative\"}," +
                "{\"channel\":\"color\",\"field\":\"Species\",\"type\":\"nominal\"}]}," +
                "{\"tag\":\"C3\",\"spec\":\"03-sepal-density-heatmap.json\",\"mark\":\"rect\",\"marks\":148," +
                "\"encoding\":[" +
                "{\"channel\":\"x\",\"field\":\"SepalLengthCm\",\"type\":\"ordinal\"}," +
                "{\"channel\":\"y\",\"field\":\"SepalWidthCm\",\"type\":\"ordinal\"}]}]"));
        }

        [Test]
        public void ItNamesTheDataset_EveryFieldTheSpecsUseWithTheirTypes_AndTheIdentifierFields()
        {
            var request = PausedOnBars(new OfferSession());

            Assert.That(Part(request, "space", "dataset"), Is.EqualTo("\"Iris\""));
            // In the order the Charts first use them, left to right; SepalLengthCm is quantitative on one Chart and
            // ordinal on another.
            Assert.That(Part(request, "space", "fields"), Is.EqualTo(
                "[{\"field\":\"PetalLengthCm\",\"types\":[\"quantitative\"]}," +
                "{\"field\":\"PetalWidthCm\",\"types\":[\"quantitative\"]}," +
                "{\"field\":\"SepalLengthCm\",\"types\":[\"quantitative\",\"ordinal\"]}," +
                "{\"field\":\"Species\",\"types\":[\"nominal\"]}," +
                "{\"field\":\"Id\",\"types\":[\"ordinal\"]}," +
                "{\"field\":\"SepalWidthCm\",\"types\":[\"quantitative\",\"ordinal\"]}]"));
            Assert.That(Part(request, "space", "identifier_fields"), Is.EqualTo("[\"Id\"]"));
        }

        [Test]
        public void ItNamesNoFieldNoSpecUses_EvenOneATooltipShowed()
        {
            // Only the heatmap's Spec is known; Bars's tooltip shows Id and Species, which it doesn't encode.
            var request = Latest(new OfferSession(specs: new[] { IrisSpecs[2] }).Play(Opened(), Faced(1, Bars))
                .Until(2.5).Play(Read(3, Bars, 41)).Until(7.1));

            Assert.That(Part(request, "space", "fields"), Is.EqualTo(
                "[{\"field\":\"SepalLengthCm\",\"types\":[\"ordinal\"]}," +
                "{\"field\":\"SepalWidthCm\",\"types\":[\"ordinal\"]}]"));
            Assert.That(Read(request).Member("space").Member("charts").Items.SelectMany(c => c.Member("encoding").Items)
                .Select(f => f.Member("field").Text), Is.EquivalentTo(new[] { "SepalLengthCm", "SepalWidthCm" }));
        }

        [Test]
        public void ItSaysWhichChartsAreInViewAndWhichIsFaced_ByTag()
        {
            var session = new OfferSession().Play(Opened(), InView(0.5, Petals, Bars), Faced(1, Bars)).Until(6);
            var first = Latest(session);
            var second = Latest(session.Play(InView(6.5, Bars, Heatmap), Faced(7, Heatmap)).Play(Read(8, Heatmap, 7))
                .Until(12.1));

            Assert.That(Part(first, "space", "view", "charts_in_view"), Is.EqualTo("[\"C1\",\"C2\"]"));
            Assert.That(Part(first, "space", "view", "faced_chart"), Is.EqualTo("\"C2\""));
            Assert.That(Part(second, "space", "view", "charts_in_view"), Is.EqualTo("[\"C2\",\"C3\"]"));
            Assert.That(Part(second, "space", "view", "faced_chart"), Is.EqualTo("\"C3\""));
        }

        [Test]
        public void ItHoldsTheAttentionHistorySoFar_AsAttentionJsonlHasIt_WithEachChartVisitStillGoingOn()
        {
            var request = Latest(new OfferSession().Play(Opened(), Faced(1, Bars)).Until(2.5)
                .Play(Read(3, Bars, 41)).Play(Faced(6, Petals)).Until(7.5).Play(Hover(7.6, Petals, 3)).Until(11));

            Assert.That(Part(request, "space", "attention_history", "dwells"), Is.EqualTo(
                "[{\"type\":\"dwell\",\"id\":\"D1\",\"start\":3,\"end\":4,\"duration\":1,\"hand\":\"right\"," +
                "\"chart\":\"02-sepal-width-bars.json\",\"row_index\":41," +
                "\"row\":{\"Id\":\"42\",\"SepalWidthCm\":\"3.1\",\"Species\":\"Iris-setosa\"}," +
                "\"chart_visit\":\"V1\",\"charts_in_view\":[],\"charts_moved\":[],\"filters\":{}}]"));
            // V2 has started, but isn't written until the User turns away from its Chart: it has its start, and no
            // viewpoint or skims yet, as the head wasn't sampled and row 3's tooltip still shows.
            Assert.That(Part(request, "space", "attention_history", "chart_visits"), Is.EqualTo(
                "[{\"type\":\"chart_visit\",\"id\":\"V1\",\"chart\":\"02-sepal-width-bars.json\",\"start\":1," +
                "\"end\":6,\"duration\":5,\"dwells\":[\"D1\"],\"capture\":\"captures/V1-D1.jpg\",\"viewpoint\":null," +
                "\"skims\":[]}," +
                "{\"type\":\"chart_visit\",\"id\":\"V2\",\"chart\":\"01-petals-sepals-3d.json\",\"start\":6," +
                "\"end\":null,\"viewpoint\":null,\"skims\":[]}]"));
        }

        [Test]
        public void AChartVisitStillGoingOn_HoldsItsSkimsSoFar_WithTheirRows_AndItsViewpoint_AsTheyStoodAtTheMoment()
        {
            // Straight out of Bars's front, 2 m away, then row 5 skimmed.
            var session = new OfferSession().Play(Opened(), Faced(1, Bars)).Until(2.5)
                .Play(new HeadSampled(2.6, Start.AddSeconds(2.6), new SpacePose(0, 1.5, 0.2, 0, 0, 0, 1)))
                .Play(Hover(3, Bars, 5), Leave(3.2, Bars, 5)).Until(6.3);
            var request = Latest(session);
            var going = "{\"type\":\"chart_visit\",\"id\":\"V1\",\"chart\":\"02-sepal-width-bars.json\",\"start\":1," +
                        "\"end\":null," +
                        "\"viewpoint\":{\"azimuth_min\":0,\"azimuth_max\":0,\"azimuth_mean\":0,\"elevation_mean\":0," +
                        "\"distance_mean\":2,\"nearest_view\":\"front\",\"nearest_view_angle\":0}," +
                        "\"skims\":[{\"chart\":\"02-sepal-width-bars.json\",\"row_index\":5," +
                        "\"row\":{\"Id\":\"6\",\"SepalWidthCm\":\"3.5\",\"Species\":\"Iris-setosa\"}," +
                        "\"hovers\":1,\"seconds\":0.2}]}";

            Assert.That(Part(request, "space", "attention_history", "chart_visits"), Is.EqualTo("[" + going + "]"));

            // Skimmed again, and seen from elsewhere, after the moment: its request stays as it was found.
            session.Play(new HeadSampled(6.4, Start.AddSeconds(6.4), new SpacePose(2, 1.5, 2.2, 0, 0, 0, 1)))
                .Play(Hover(6.5, Bars, 5), Leave(6.6, Bars, 5)).Until(7);
            Assert.That(Part(request, "space", "attention_history", "chart_visits"), Is.EqualTo("[" + going + "]"));
        }

        [Test]
        public void ItHoldsNoRowButThoseReadInADwell_UnderTheRay_OrSkimmed_InItsChartVisitsSkims()
        {
            // Row 5 is only skimmed; row 41 is read; the ray rests on row 7 until the pause falls due, its tooltip up.
            var request = Latest(new OfferSession().Play(Opened(), Faced(1, Bars)).Until(2.5)
                .Play(Hover(2.6, Bars, 5), Leave(2.8, Bars, 5)).Play(Read(3, Bars, 41)).Play(Hover(4.1, Heatmap, 7))
                .Until(7.2));

            Assert.That(Part(request, "moment", "sustained"), Is.EqualTo("\"hover\""));
            Assert.That(Part(request, "space", "view", "rows_under_ray"), Is.EqualTo(
                "[{\"chart\":\"C3\",\"row_index\":7," +
                "\"row\":{\"Id\":\"8\",\"SepalWidthCm\":\"3.7\",\"Species\":\"Iris-setosa\"}}]"));
            Assert.That(RowsIn(Read(request)).Distinct(), Is.EquivalentTo(new[] { "Id 42", "Id 8", "Id 6" }));
            // The skimmed row is only in its Chart Visit's skims, and isn't a Seen Row.
            var visits = Read(request).Member("space").Member("attention_history").Member("chart_visits").Items;
            Assert.That(visits.SelectMany(v => RowsIn(v.Member("skims"))), Is.EqualTo(new[] { "Id 6" }));
            Assert.That(RowsIn(Read(request)).Count(row => row == "Id 6"), Is.EqualTo(1));
            Assert.That(Part(request, "attention_totals", "seen_rows"), Is.EqualTo("1"));
        }

        /// <summary>Every row anywhere in the JSON, as the Id it shows.</summary>
        private static IEnumerable<string> RowsIn(Json json)
        {
            if (json.Type == Json.Kind.List) return json.Items.SelectMany(RowsIn);
            if (json.Type != Json.Kind.Object) return Enumerable.Empty<string>();
            return json.Members.SelectMany(m => m.Key == "row" && m.Value.Type == Json.Kind.Object
                ? new[] { "Id " + m.Value.Member("Id").Text }
                : RowsIn(m.Value));
        }
    }
}
