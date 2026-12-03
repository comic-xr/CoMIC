using System;
using System.IO;
using System.Linq;
using System.Runtime.CompilerServices;
using System.Text;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using static ProactiveVLM.Tests.IrisSession;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The request each Help-Needed Moment gives the agent under <c>proactive</c>, in its fixed JSON form: the moment,
    /// the Space description with the Analysis Goal and a capped Attention History, the totals of the whole history,
    /// the Cards already shown and the capture to show the model.
    /// </summary>
    public class WriteMomentRequestsTests
    {
        [Test]
        public void AMomentRequest_HasItsFixedJsonForm_WithTheCaptureOfTheViewLeftForTheRuntime()
        {
            var session = new OfferSession(specs: new[] { IrisSpecs[1] }, identifierFields: new string[0],
                    analysisGoal: "Look for what sets the species apart.")
                .Play(Opened(), InView(0.5, Bars), Faced(1, Bars)).Until(2.5)
                .Play(Hover(3, Bars, 41), Leave(4, Bars, 41)).Until(7.1);
            var request = session.RequestAt("H1");

            Assert.That(request.ToJson(), Is.EqualTo(
                "{\"moment\":{\"id\":\"H1\",\"kind\":\"pause\",\"session_time\":7," +
                "\"utc\":\"2026-10-23T20:46:12.000000Z\",\"chart\":\"C2\",\"row_index\":null,\"since\":4," +
                "\"sustained\":null,\"record\":null,\"earlier_record\":null}," +
                "\"space\":{\"dataset\":\"Iris\",\"fields\":[{\"field\":\"Id\",\"types\":[\"ordinal\"]}," +
                "{\"field\":\"SepalWidthCm\",\"types\":[\"quantitative\"]}," +
                "{\"field\":\"Species\",\"types\":[\"nominal\"]}],\"identifier_fields\":[]," +
                "\"analysis_goal\":\"Look for what sets the species apart.\"," +
                "\"charts\":[" +
                "{\"tag\":\"C1\",\"spec\":\"01-petals-sepals-3d.json\",\"mark\":null,\"marks\":150,\"encoding\":[]}," +
                "{\"tag\":\"C2\",\"spec\":\"02-sepal-width-bars.json\",\"mark\":\"bar\",\"marks\":150,\"encoding\":[" +
                "{\"channel\":\"x\",\"field\":\"Id\",\"type\":\"ordinal\"}," +
                "{\"channel\":\"y\",\"field\":\"SepalWidthCm\",\"type\":\"quantitative\"}," +
                "{\"channel\":\"height\",\"field\":\"SepalWidthCm\",\"type\":\"quantitative\"}," +
                "{\"channel\":\"color\",\"field\":\"Species\",\"type\":\"nominal\"}]}," +
                "{\"tag\":\"C3\",\"spec\":\"03-sepal-density-heatmap.json\",\"mark\":null,\"marks\":150," +
                "\"encoding\":[]}]," +
                "\"view\":{\"charts_in_view\":[\"C2\"],\"faced_chart\":\"C2\",\"rows_under_ray\":[]}," +
                "\"attention_history\":{\"dwells\":[" +
                "{\"type\":\"dwell\",\"id\":\"D1\",\"start\":3,\"end\":4,\"duration\":1,\"hand\":\"right\"," +
                "\"chart\":\"02-sepal-width-bars.json\",\"row_index\":41," +
                "\"row\":{\"Id\":\"42\",\"SepalWidthCm\":\"3.1\",\"Species\":\"Iris-setosa\"}," +
                "\"chart_visit\":\"V1\",\"charts_in_view\":[\"02-sepal-width-bars.json\"],\"charts_moved\":[]," +
                "\"filters\":{}}]," +
                "\"chart_visits\":[" +
                "{\"type\":\"chart_visit\",\"id\":\"V1\",\"chart\":\"02-sepal-width-bars.json\",\"start\":1," +
                "\"end\":null,\"viewpoint\":null,\"skims\":[]}]}}," +
                "\"attention_totals\":{\"dwells\":1,\"chart_visits\":1,\"seen_rows\":1,\"charts\":[" +
                "{\"chart\":\"C1\",\"chart_visits\":0,\"dwells\":0,\"rows\":0,\"dwell_seconds\":0}," +
                "{\"chart\":\"C2\",\"chart_visits\":1,\"dwells\":1,\"rows\":1,\"dwell_seconds\":1}," +
                "{\"chart\":\"C3\",\"chart_visits\":0,\"dwells\":0,\"rows\":0,\"dwell_seconds\":0}]}," +
                "\"previous_cards\":[]," +
                "\"captures\":{\"view\":null,\"projections\":[]}}"));

            request.ViewCapture = "captures/H1.jpg";
            request.Projections = new[]
            {
                new ChartProjection("C2", ProjectionSide.Front),
                new ChartProjection("C2", ProjectionSide.Side),
            };
            Assert.That(request.ToJson(), Does.EndWith(
                "\"captures\":{\"view\":\"captures/H1.jpg\",\"projections\":[" +
                "{\"chart\":\"C2\",\"side\":\"front\",\"file\":\"projections/C2-front.jpg\"}," +
                "{\"chart\":\"C2\",\"side\":\"side\",\"file\":\"projections/C2-side.jpg\"}]}}"));
        }

        [Test]
        public void AChartProjectionsFile_IsNamedByItsChartAndSide()
        {
            Assert.That(new ChartProjection("C3", ProjectionSide.Top).File, Is.EqualTo("projections/C3-top.jpg"));
        }

        [Test]
        public void AProjectionTaken_IsAnEventOfItsOwn_NamingItsFile_Chart_AndSide_AndReadsBack()
        {
            var line = new ProjectionTaken(9.5, Start.AddSeconds(9.5), "projections/C2-side.jpg",
                "02-sepal-width-bars.json", ProjectionSide.Side).ToJsonLine();

            Assert.That(line, Is.EqualTo(
                "{\"type\":\"projection_taken\",\"session_time\":9.5,\"utc\":\"2026-10-23T20:46:14.500000Z\"," +
                "\"file\":\"projections/C2-side.jpg\",\"chart\":\"02-sepal-width-bars.json\",\"side\":\"side\"}"));
            var read = (ProjectionTaken)SessionEvent.Parse(line);
            Assert.That((read.File, read.Chart, read.Side),
                Is.EqualTo(("projections/C2-side.jpg", "02-sepal-width-bars.json", ProjectionSide.Side)));
        }

        /// <summary>
        /// A session with more Dwells and Chart Visits than a request holds, each row read once, turning between Bars
        /// and Petals.
        /// </summary>
        private static OfferSession LongSession(int dwells, int visits)
        {
            var session = new OfferSession().Play(Opened());
            var t = 1.0;
            for (var v = 0; v < visits; v++, t += 3)
            {
                session.Play(Faced(t, v % 2 == 0 ? Bars : Petals)).Until(t + 2);
            }

            for (var d = 0; d < dwells; d++, t += 1.5)
                session.Play(Hover(t, Bars, d), Leave(t + 1, Bars, d)).Until(t + 1.4);
            return session.Until(t + 4);
        }

        [Test]
        public void TheHistoryARequestHolds_IsCappedToTheLatestRecords_WhileItsTotalsCountTheWholeHistory()
        {
            var session = LongSession(MomentRequest.MaxDwells + 5, MomentRequest.MaxChartVisits + 5);
            var json = Read(session.Reached.Last());

            var history = json.Member("space").Member("attention_history");
            var dwells = history.Member("dwells").Items.Select(d => d.Member("id").Text).ToList();
            Assert.That(dwells, Has.Count.EqualTo(MomentRequest.MaxDwells));
            Assert.That(dwells.First(), Is.EqualTo("D6"), "the earliest five left out");
            Assert.That(dwells.Last(), Is.EqualTo("D" + (MomentRequest.MaxDwells + 5)));
            var visits = history.Member("chart_visits").Items.ToList();
            Assert.That(visits, Has.Count.EqualTo(MomentRequest.MaxChartVisits));
            Assert.That(visits.Last().Member("end").Type, Is.EqualTo(Json.Kind.Null), "the Visit going on stays");

            var totals = json.Member("attention_totals");
            Assert.That(totals.Member("dwells").Number, Is.EqualTo(MomentRequest.MaxDwells + 5));
            Assert.That(totals.Member("seen_rows").Number, Is.EqualTo(MomentRequest.MaxDwells + 5));
            Assert.That(totals.Member("chart_visits").Number, Is.EqualTo(MomentRequest.MaxChartVisits + 5));
            var bars = totals.Member("charts").Items.Single(c => c.Member("chart").Text == "C2");
            Assert.That(bars.Member("dwells").Number, Is.EqualTo(MomentRequest.MaxDwells + 5));
            Assert.That(bars.Member("dwell_seconds").Number, Is.EqualTo(MomentRequest.MaxDwells + 5));
        }

        [Test]
        public void AMomentsRowUnderTheRay_IsInItsView_WhenThePauseIsASustainedHover()
        {
            var session = new OfferSession().Play(Opened(), Faced(1, Bars)).Until(2.5).Play(Hover(3, Bars, 7)).Until(6.1);

            var request = session.RequestAt("H1");

            var moment = Read(request).Member("moment");
            Assert.That(moment.Member("sustained").Text, Is.EqualTo("hover"));
            Assert.That(moment.Member("row_index").Number, Is.EqualTo(7));
            var under = Read(request).Member("space").Member("view").Member("rows_under_ray").Items.Single();
            Assert.That(under.Member("row_index").Number, Is.EqualTo(7));
        }

        [Test]
        public void ARequest_ListsTheCardsAlreadyShown_AndNotThoseSuppressed_TheLatestTen()
        {
            var session = OfferSession.PausedOnBars();
            session.Answer(session.At("H1"), 8);
            session.Cards.Dismiss(9, Start.AddSeconds(9));
            session.Answer(session.At("H1"), 9.5, null, "model_silent");
            session.Play(Hover(10, Bars, 2), Leave(11, Bars, 2)).Until(14.1);

            Assert.That(Read(session.RequestAt("H2")).Member("previous_cards").Write(), Is.EqualTo(
                "[{\"moment\":\"H1\",\"session_time\":8,\"card_text\":" +
                "\"It seems as if this Chart is hard to read. Shall I look at it?\"}]"));

            var t = 15.0;
            for (var n = 0; n < MomentRequest.MaxPreviousCards + 1; n++, t += 6)
            {
                session.Play(Hover(t, Bars, 2), Leave(t + 1, Bars, 2)).Until(t + 4.1);
                session.Answer(session.Reached.Last().Moment, t + 4.2);
                session.Cards.Dismiss(t + 4.3, Start.AddSeconds(t + 4.3));
            }

            session.Play(Hover(t, Bars, 2), Leave(t + 1, Bars, 2)).Until(t + 4.1);
            var cards = Read(session.Reached.Last()).Member("previous_cards").Items;
            Assert.That(cards, Has.Count.EqualTo(MomentRequest.MaxPreviousCards));
            Assert.That(cards.First().Member("moment").Text, Is.Not.EqualTo("H1"));
            Assert.That(cards.Last().Member("session_time").Number, Is.EqualTo(t - 6 + 4.2).Within(1e-9));
        }

        private static Json Read(MomentRequest request)
        {
            if (!Json.TryParse(request.ToJson(), out var json, out var error)) throw new FormatException(error);
            return json;
        }

        [Test]
        public void GoldenMoments_AreWrittenForTheSidecarsTests()
        {
            Golden("pause.json", OfferSession.PausedOnBars().RequestAt("H1"));

            var hovering = new OfferSession().Play(Opened(), Faced(1, Bars)).Until(2.5).Play(Hover(3, Bars, 7)).Until(6.1);
            Golden("pause-sustained-hover.json", hovering.RequestAt("H1"));

            // Bars, then Petals, then back to Bars with no row read since, after a Card shown at the first pause.
            var returned = new OfferSession().Play(Opened(), Faced(1, Bars)).Until(2.5).Until(5.6);
            returned.Answer(returned.At("H1"), 6);
            returned.Cards.Dismiss(7, Start.AddSeconds(7));
            returned.Play(Faced(8, Petals)).Until(9.5).Play(Faced(10, Bars)).Until(11.5);
            Golden("returned-to-chart.json", returned.Reached.Single(t => t.Moment.Kind == HelpNeededKind.ReturnedToChart));

            var rereading = new OfferSession().Play(Opened(), Faced(1, Bars)).Until(2.5)
                .Play(Hover(3, Bars, 7), Leave(4, Bars, 7)).Until(4.5).Play(Hover(5, Bars, 7), Leave(6, Bars, 7)).Until(6.5);
            Golden("reread-row.json", rereading.Reached.Single(t => t.Moment.Kind == HelpNeededKind.RereadRow));

            Golden("pause-history-capped.json", LongSession(MomentRequest.MaxDwells + 2, 3).Reached.Last());

            // Bars seen from its front, and row 5 skimmed, in the Chart Visit still going on.
            var skimmed = new OfferSession().Play(Opened(), Faced(1, Bars)).Until(2.5)
                .Play(new HeadSampled(2.6, Start.AddSeconds(2.6), new SpacePose(0.4, 1.7, 0.3, 0, 0, 0, 1)))
                .Play(Hover(3, Bars, 5), Leave(3.2, Bars, 5), Hover(3.4, Bars, 6), Leave(3.6, Bars, 6))
                .Play(Hover(4, Bars, 5), Leave(4.3, Bars, 5)).Until(7.4);
            Golden("pause-after-skims.json", skimmed.RequestAt("H1"));
        }

        /// <summary>
        /// Writes a request to its golden file in <c>tests/contract/moments/</c>, indented, for the sidecar's tests to
        /// read, with what the runtime fills in: the capture of the view, and the faced Chart's front and side. It fails
        /// if the file held something else, so a change to the form fails here too until the new file is committed.
        /// </summary>
        private static void Golden(string name, MomentRequest request)
        {
            request.ViewCapture = "captures/" + request.Moment.Id + ".jpg";
            var faced = request.Space.TagOf(request.Moment.FacedChart);
            request.Projections = new[]
            {
                new ChartProjection(faced, ProjectionSide.Front), new ChartProjection(faced, ProjectionSide.Side),
            };
            var folder = GoldenFolder();
            Directory.CreateDirectory(folder);
            var path = Path.Combine(folder, name);
            var json = request.ToJson(indented: true) + "\n";
            var before = File.Exists(path) ? File.ReadAllText(path).Replace("\r\n", "\n") : null;
            File.WriteAllText(path, json, new UTF8Encoding(false));
            if (before != null)
                Assert.That(json, Is.EqualTo(before),
                    name + " has changed. If the moment request's form changed on purpose, commit the new file, and " +
                    "change the sidecar to match.");
        }

        /// <summary><c>tests/contract/moments/</c>, from this file, three folders below the repo's root.</summary>
        private static string GoldenFolder([CallerFilePath] string here = "") =>
            Path.GetFullPath(Path.Combine(Path.GetDirectoryName(here), "..", "..", "..", "tests", "contract",
                "moments"));
    }
}
