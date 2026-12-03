using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Text.RegularExpressions;
using NUnit.Framework;
using NUnit.Framework.Constraints;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using UnityEngine.TestTools.Utils;
using static ProactiveVLM.Tests.TestSpace;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The offer eval's cases (#88): Help-Needed Moments the User's scripted behaviour leads to in the Iris Space under
    /// <c>proactive</c>, each labelled with the answer that behaviour calls for, and written with the capture and Chart
    /// Projections its request names, and, when it visited other Charts, their recent images for image sets E and F
    /// (#102); every case also holds the faced Chart's Marks and its front Chart Projection as a PNG, which its
    /// request never names (#104, #106, #131), every Chart's front, side and top Chart Projections (#210), a cluster case its Reference Region, an <c>offer</c> case the fields
    /// its intent should name (#104), and a minimal pair's member its pair, expected structure, swept rows and the
    /// rows moved in its Dataset (#132). The default run checks the writing on the fixture
    /// <c>cars</c> Space; the <c>OfferEvalCases</c> category writes Iris's to
    /// <c>agent/sidecar/tests/offer_eval_cases</c>, for the eval against the model (README, "Sidecar tests").
    /// </summary>
    /// <remarks>
    /// The sidecar is a <see cref="FakeSidecar"/> that always stays silent, so no Card ever shows and every moment is
    /// posted. A case's label is <c>offer</c> when its behaviour is one of ProactiveVA's exploration patterns (Zhao et
    /// al., Fig. 2, rows 4 to 6), or repeats itself, and <c>silent</c> when staying silent is right: a User reading new
    /// rows, or just reaching a Chart. The User stands where Users stood in the recorded Iris sessions, at the middle of
    /// the arc, facing the middle Chart, the bars. The Space opens from a copy of the Dataset with its rows shuffled by
    /// <see cref="ShuffleSeed"/> (#101); the bars stand in the order of the rows, so the shuffle reorders them.
    /// </remarks>
    public class OfferEvalCaseTests : RigFixture
    {
        private const string OnlyWhenAskedFor =
            "The offer eval's cases are written only when asked for, by -testCategory OfferEvalCases";

        /// <summary>Where the eval reads its cases, a folder each.</summary>
        private static readonly string CasesFolder = Path.GetFullPath("agent/sidecar/tests/offer_eval_cases");

        /// <summary>
        /// The seed the case writer shuffles the Dataset's rows by, so the row numbers in Skims say nothing about
        /// species, as Iris lists its rows by species (#101). Each case records it.
        /// </summary>
        private const int ShuffleSeed = 101;

        private FakeSidecar _sidecar;

        /// <summary>The shuffled copy of the Dataset the Space opened from, deleted once it closes.</summary>
        private string _shuffledData;

        /// <summary>The Dataset the Space opened, whose CSV is in <see cref="_shuffledData"/>.</summary>
        private string _dataset;

        /// <summary>
        /// The rows moved in <see cref="_shuffledData"/> after the shuffle, for a minimal pair's member, and the field
        /// they moved in; null when the Space opened from the shuffled copy as it is.
        /// </summary>
        private (string Field, (int Row, string Id, string From, string To)[] Moved)? _modification;

        [SetUp]
        public void StartTheTestClockAndASilentSidecar()
        {
            Clock = new HandClock();
            _sidecar = FakeSidecar.AsUnderProactive(moment => (null, "model_silent"), Clock);
        }

        protected override void AfterTheSpaceCloses()
        {
            _sidecar?.Dispose();
            _sidecar = null;
            if (_shuffledData != null) Directory.Delete(_shuffledData, true);
            _shuffledData = null;
            _modification = null;
        }

        private HelpNeededMoment[] Moments() => Events().OfType<HelpNeededMoment>().ToArray();

        /// <summary>The front, side and top Chart Projections of each of the <c>cars</c> Space's three Charts.</summary>
        private static readonly string[] CarsViews =
        {
            "projections/C1-front.jpg", "projections/C1-side.jpg", "projections/C1-top.jpg",
            "projections/C2-front.jpg", "projections/C2-side.jpg", "projections/C2-top.jpg",
            "projections/C3-front.jpg", "projections/C3-side.jpg", "projections/C3-top.jpg",
        };

        // ---- The writing, checked on the fixture Space ----

        [UnityTest]
        public IEnumerator ACase_IsTheMomentAsPosted_WithItsLabel_TheSeedItsRowsWereShuffledBy_AndWhatItsRequestNames()
        {
            yield return OpenShuffled(DataRoot, SpecsRoot, "cars");
            yield return JustStarted();
            // Outside the test's recordings folder, which must hold only the session's.
            var folder = NewRecordingsFolder();
            try
            {
                yield return WriteCase(folder, "just-started", "silent", "Did nothing.", Moments().Single());

                var written = Path.Combine(folder, "just-started");
                Assert.That(File.ReadAllText(Path.Combine(written, "moment.json")),
                    Is.EqualTo(_sidecar.Moments.Single()));
                Assert.That(File.ReadAllText(Path.Combine(written, "case.json")),
                    Is.EqualTo("{\"label\":\"silent\",\"mark_structure\":null,\"behaviour\":\"Did nothing.\"," +
                               "\"rows_shuffled_by_seed\":101}"),
                    "no Mark structure, as the request names no Skims or Dwells");
                var images = new[] { "captures/H1.jpg", "projections/C2-front.jpg", "projections/C2-side.jpg" };
                foreach (var file in images.Union(CarsViews))
                    Assert.That(File.ReadAllBytes(Path.Combine(written, file)),
                        Is.EqualTo(File.ReadAllBytes(Path.Combine(SessionFolder, file))), file);
                Assert.That(Directory.GetFiles(written, "*", SearchOption.AllDirectories)
                        .Select(f => f.Substring(written.Length + 1).Replace('\\', '/')),
                    Is.EquivalentTo(images.Union(CarsViews).Concat(new[]
                        { "moment.json", "case.json", "marks.json", "front-projection.png" })),
                    "the images the request names, every Chart's views, and its Marks and the PNG of its front " +
                    "beside them, as every case has, with no Reference Region; nothing else from the session");
                Assert.That(File.ReadAllText(Path.Combine(written, "moment.json")), Does.Not.Contain("\"recent\""),
                    "no recent images, having visited only the faced Chart");
                var posted = _sidecar.Moments.Single();
                foreach (var file in new[] { "marks.json", "front-projection.png" })
                    Assert.That(posted, Does.Not.Contain(file), "the request names " + file);
                AssertTheMarksAreInTheFrontChartProjectionsPng(written, ChartsLeftToRight()[1], "C2");
            }
            finally
            {
                Directory.Delete(folder, true);
            }
        }

        [UnityTest]
        public IEnumerator ACaseAlreadyWritten_KeepsItsRequestAndItsImages_AndGainsItsMarksFrontChartProjectionPngAndTheViewsItLacks()
        {
            yield return OpenShuffled(DataRoot, SpecsRoot, "cars");
            yield return JustStarted();
            var folder = NewRecordingsFolder();
            try
            {
                yield return WriteCase(folder, "just-started", "silent", "Did nothing.", Moments().Single());
                // As a case written before every case had its Marks: its request posted at another time, at another
                // wall-clock time, its View Capture saved then, and neither its Marks nor the PNG of its front.
                var written = Path.Combine(folder, "just-started");
                var committed = File.ReadAllText(Path.Combine(written, "moment.json"));
                var utc = committed.IndexOf("\"utc\":\"", StringComparison.Ordinal);
                Assert.That(utc, Is.GreaterThan(0), "the request's moment.utc");
                committed = committed.Substring(0, utc) + "\"utc\":\"2026-01-01T00:00:00.000000Z\"" +
                            committed.Substring(committed.IndexOf('"', utc + 7) + 1);
                File.WriteAllText(Path.Combine(written, "moment.json"), committed, new UTF8Encoding(false));
                var capture = new byte[] { 0xFF, 0xD8, 1, 2, 3, 0xFF, 0xD9 };
                File.WriteAllBytes(Path.Combine(written, "captures/H1.jpg"), capture);
                File.Delete(Path.Combine(written, "marks.json"));
                File.Delete(Path.Combine(written, "front-projection.png"));
                // Nor every Chart's views: the left Chart's top gone, and the right one's front another image.
                File.Delete(Path.Combine(written, "projections/C1-top.jpg"));
                File.WriteAllBytes(Path.Combine(written, "projections/C3-front.jpg"), capture);

                yield return WriteCase(folder, "just-started", "silent", "Did nothing.", Moments().Single());

                Assert.That(File.ReadAllText(Path.Combine(written, "moment.json")), Is.EqualTo(committed),
                    "the request as it was, byte for byte");
                Assert.That(File.ReadAllBytes(Path.Combine(written, "captures/H1.jpg")), Is.EqualTo(capture),
                    "the View Capture as it was");
                Assert.That(File.ReadAllBytes(Path.Combine(written, "projections/C1-top.jpg")),
                    Is.EqualTo(File.ReadAllBytes(Path.Combine(SessionFolder, "projections/C1-top.jpg"))),
                    "the view it lacked, gained");
                Assert.That(File.ReadAllBytes(Path.Combine(written, "projections/C3-front.jpg")), Is.EqualTo(capture),
                    "a view it held, as it was");
                Assert.That(File.ReadAllText(Path.Combine(written, "case.json")),
                    Is.EqualTo("{\"label\":\"silent\",\"mark_structure\":null,\"behaviour\":\"Did nothing.\"," +
                               "\"rows_shuffled_by_seed\":101}"),
                    "no Mark structure, as the request names no Skims or Dwells");
                AssertTheMarksAreInTheFrontChartProjectionsPng(written, ChartsLeftToRight()[1], "C2");
            }
            finally
            {
                Directory.Delete(folder, true);
            }
        }

        [UnityTest]
        public IEnumerator ACaseThatVisitedAnotherChart_SavesItsFrontChartProjection_AndItsLatestChartVisitsViewCapture_AsRecentImages()
        {
            yield return OpenShuffled(DataRoot, SpecsRoot, "cars");
            // V1 on the middle Chart, C2, a row read; then V2 on the left Chart, C1, looked over until the pause.
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
            yield return Clock.Pass(2);
            yield return Dwell(Hand.Right, ChartsLeftToRight()[1], 2);
            yield return Rig.LookAt(MiddleOfChart(ChartsLeftToRight()[0]));
            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
            var moment = Moments().Single();
            Assert.That(moment.FacedChart, Is.EqualTo(ChartsLeftToRight()[0].name));
            var folder = NewRecordingsFolder();
            try
            {
                yield return WriteCase(folder, "turned-to-another-chart", "silent", "Turned.", moment);

                var posted = _sidecar.Moments.Single();
                const string faced = "\"captures\":{\"view\":\"captures/H1.jpg\",\"projections\":[" +
                                     "{\"chart\":\"C1\",\"side\":\"front\",\"file\":\"projections/C1-front.jpg\"}," +
                                     "{\"chart\":\"C1\",\"side\":\"side\",\"file\":\"projections/C1-side.jpg\"}]";
                Assert.That(posted, Does.EndWith(faced + "}}"), "the live Space's request, unchanged");
                var written = Path.Combine(folder, "turned-to-another-chart");
                Assert.That(File.ReadAllText(Path.Combine(written, "moment.json")), Is.EqualTo(
                    posted.Substring(0, posted.Length - 2) + ",\"recent\":[" +
                    "{\"chart\":\"C2\",\"side\":\"front\",\"file\":\"projections/C2-front.jpg\"}," +
                    "{\"chart\":\"C2\",\"chart_visit\":\"V1\",\"file\":\"captures/V1-D1.jpg\"}]}}"),
                    "the request as posted, with the other Chart's images in captures.recent");
                var images = new[]
                {
                    "captures/H1.jpg", "projections/C1-front.jpg", "projections/C1-side.jpg",
                    "projections/C2-front.jpg", "captures/V1-D1.jpg",
                };
                foreach (var file in images.Union(CarsViews))
                    Assert.That(File.ReadAllBytes(Path.Combine(written, file)),
                        Is.EqualTo(File.ReadAllBytes(Path.Combine(SessionFolder, file))), file);
                Assert.That(Directory.GetFiles(written, "*", SearchOption.AllDirectories)
                        .Select(f => f.Substring(written.Length + 1).Replace('\\', '/')),
                    Is.EquivalentTo(images.Union(CarsViews).Concat(new[]
                        { "moment.json", "case.json", "marks.json", "front-projection.png" })),
                    "every Chart's views, the faced Chart's Marks and the PNG of its front beside them, and nothing " +
                    "else from the session");
                AssertTheMarksAreInTheFrontChartProjectionsPng(written, ChartsLeftToRight()[0], "C1");
                Assert.That(Json.TryParse(File.ReadAllText(Path.Combine(written, "case.json")), out var about,
                    out var error), Is.True, error);
                Assert.That(about.Members.Single(m => m.Key == "mark_structure").Value.Type,
                    Is.EqualTo(Json.Kind.Null),
                    "no Mark structure, as the request names a Dwell only on another Chart, in an earlier Chart Visit");
            }
            finally
            {
                Directory.Delete(folder, true);
            }
        }

        [UnityTest]
        public IEnumerator AClusterCase_SavesItsFacedChartsMarks_WithTheirRectanglesInItsFrontChartProjection_ThatItsRequestNeverNames()
        {
            yield return OpenShuffled(DataRoot, SpecsRoot, "cars");
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
            // The scatter of Horsepower and Miles_per_Gallon, coloured by Origin; the shuffle put Japan's cars, the
            // datsun and the toyota, last.
            var scatter = ChartsLeftToRight().Single(chart => chart.name == "01-horsepower-mpg.json");
            var japan = RowsWhere("Origin", "Japan");
            Assert.That(japan, Is.EqualTo(new[] { 4, 5 }));
            yield return TurnAtOnceTo(scatter);
            yield return SweepOver(scatter, japan, 3);
            Assert.That(AssertOnlySkimmed(scatter, japan), Is.EqualTo((12, 2)),
                "two Marks skimmed in each of six sweeps");
            var folder = NewRecordingsFolder();
            try
            {
                yield return WriteCase(folder, "swept-over-japans-cars", "offer", "Swept.", Moments().Single(),
                    new[] { "Horsepower", "Miles_per_Gallon" }, ("Origin", "Japan"));

                var written = Path.Combine(folder, "swept-over-japans-cars");
                AssertTheRequestShowsOnlySkimsPlacedInTheReferenceRegion(written, scatter, japan, "Horsepower",
                    "Miles_per_Gallon");
                // No Mark structure: of the rows the Skims show, the datsun's Mark (88 horsepower, 27 miles per gallon)
                // and the toyota's (95, 24), only the peugeot's (87, 25) stands near them, so not beyond every side.
                Assert.That(File.ReadAllText(Path.Combine(written, "case.json")), Is.EqualTo(
                    "{\"label\":\"offer\",\"mark_structure\":null,\"behaviour\":\"Swept.\"," +
                    "\"rows_shuffled_by_seed\":101," +
                    "\"expected_fields\":[\"Horsepower\",\"Miles_per_Gallon\"]," +
                    "\"reference_region\":{\"field\":\"Origin\",\"value\":\"Japan\",\"marks\":\"marks.json\"," +
                    "\"rows\":[4,5]}}"));

                var posted = _sidecar.Moments.Single();
                Assert.That(File.ReadAllText(Path.Combine(written, "moment.json")), Is.EqualTo(posted),
                    "the request as posted, the scatter alone visited");
                foreach (var name in new[] { "marks.json", "reference" })
                    Assert.That(posted, Does.Not.Contain(name), "the request names " + name);
                Assert.That(Json.TryParse(posted, out var request, out var error), Is.True, error);
                // Japan only in the rows the Skims' tooltips showed, as Origin, the colour field, which the prompt
                // leaves out of a Skim's line.
                var skims = request.Member("space").Member("attention_history").Member("chart_visits").Items
                    .SelectMany(v => v.Member("skims").Items).ToArray();
                Assert.That(skims.Select(s => s.Member("row").Member("Origin").Text),
                    Is.EqualTo(new[] { "Japan", "Japan" }));
                Assert.That(posted.Split(new[] { "Japan" }, StringSplitOptions.None).Length - 1,
                    Is.EqualTo(skims.Length), "the request names Japan beyond its Skims' rows");
                var tag = request.Member("moment").Member("chart").Text;
                var images = new[]
                    { "captures/H1.jpg", "projections/" + tag + "-front.jpg", "projections/" + tag + "-side.jpg" };
                Assert.That(Directory.GetFiles(written, "*", SearchOption.AllDirectories)
                        .Select(f => f.Substring(written.Length + 1).Replace('\\', '/')),
                    Is.EquivalentTo(images.Union(CarsViews).Concat(new[]
                        { "moment.json", "case.json", "marks.json", "front-projection.png" })),
                    "the images the request names, every Chart's views, and its Marks and the PNG of its front " +
                    "beside them");

                var saved = AssertTheMarksAreInTheFrontChartProjectionsPng(written, scatter, tag);

                // By cars.csv, shuffled: the buick (row 3) has the most horsepower and the fewest miles per gallon, the
                // volkswagen (row 1) the least horsepower, and the datsun (row 5) the most miles per gallon.
                float Across(PointingMark m) => (m.rect[0] + m.rect[2]) / 2;
                float Down(PointingMark m) => (m.rect[1] + m.rect[3]) / 2;
                Assert.That(saved.marks.OrderBy(Across).Last().row, Is.EqualTo(3), "the rightmost Mark");
                Assert.That(saved.marks.OrderBy(Down).Last().row, Is.EqualTo(3), "the lowest Mark");
                Assert.That(saved.marks.OrderBy(Across).First().row, Is.EqualTo(1), "the leftmost Mark");
                Assert.That(saved.marks.OrderBy(Down).First().row, Is.EqualTo(5), "the highest Mark");
                Assert.That(saved.marks.Where(m => m.colour == saved.marks[4].colour).Select(m => m.row),
                    Is.EqualTo(japan), "Japan's colour, its cars' alone");
            }
            finally
            {
                Directory.Delete(folder, true);
            }
        }

        /// <summary>
        /// Fails unless the case written to <paramref name="written"/> holds <paramref name="chart"/>'s Marks, the
        /// faced Chart, tagged <paramref name="tag"/>, each Mark's rectangle in its front Chart Projection, where it's
        /// drawn, and that projection as a PNG with every pixel of its JPEG; gives the Marks.
        /// </summary>
        private static CaseMarks AssertTheMarksAreInTheFrontChartProjectionsPng(string written, GameObject chart,
            string tag)
        {
            var saved = JsonUtility.FromJson<CaseMarks>(File.ReadAllText(Path.Combine(written, "marks.json")));
            Assert.That((saved.spec, saved.chart, saved.projection),
                Is.EqualTo((chart.name, tag, "projections/" + tag + "-front.jpg")));
            var front = CapturePixels.Load(Path.Combine(written, saved.projection));
            Assert.That((saved.width, saved.height), Is.EqualTo((front.Width, front.Height)));
            Assert.That(File.ReadAllBytes(Path.Combine(written, "front-projection.png")).Take(8),
                Is.EqualTo(new byte[] { 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A }), "a PNG");
            var png = CapturePixels.Load(Path.Combine(written, "front-projection.png"));
            Assert.That((png.Width, png.Height), Is.EqualTo((front.Width, front.Height)));
            var differing = 0;
            for (var y = 0; y < front.Height; y++)
            for (var x = 0; x < front.Width; x++)
                if (!png.At(x, y).Equals(front.At(x, y))) differing++;
            Assert.That(differing, Is.Zero, "pixels of the PNG unlike the JPEG's, of " + front.Width * front.Height);
            Assert.That(saved.marks.Select(m => m.row), Is.EqualTo(Enumerable.Range(0, Dxr.Charts.MarkCount(chart))));
            foreach (var mark in saved.marks)
            {
                var r = mark.rect;
                Assert.That(r[0] >= 0 && r[0] < r[2] && r[2] <= front.Width && r[1] >= 0 && r[1] < r[3] &&
                            r[3] <= front.Height, Is.True, "row " + mark.row + "'s rectangle, in the image");
                Assert.That(CapturePixels.Matches(front.At(Mathf.RoundToInt((r[0] + r[2]) / 2),
                    Mathf.RoundToInt((r[1] + r[3]) / 2)), CapturePixels.Background), Is.False,
                    "row " + mark.row + "'s Mark, drawn in the middle of its rectangle");
            }

            return saved;
        }

        [UnityTest]
        public IEnumerator ShufflingTheDatasetBySeed_GivesTheSameRowOrderEachTime_AndTheChartsDrawTheSameMarks()
        {
            var copy = ShuffledDataset.Copy(DataRoot, "cars", ShuffleSeed);
            var again = ShuffledDataset.Copy(DataRoot, "cars", ShuffleSeed);
            try
            {
                // The order .NET's System.Random(101) gives cars' 6 rows, shuffled from the last down.
                var shuffled = new[]
                {
                    "peugeot 504", "volkswagen 1131 deluxe sedan", "chevrolet chevelle malibu", "buick skylark 320",
                    "toyota corona mark ii", "datsun pl510",
                };
                Assert.That(Names(copy), Is.EqualTo(shuffled));
                Assert.That(File.ReadAllText(Path.Combine(again, "cars.csv")),
                    Is.EqualTo(File.ReadAllText(Path.Combine(copy, "cars.csv"))));
                Assert.That(File.ReadAllLines(Path.Combine(copy, "cars.csv"))[0],
                    Is.EqualTo(File.ReadAllLines(Path.Combine(DataRoot, "cars.csv"))[0]), "the header");

                yield return OpenItsOwnSession(DataRoot, "unshuffled");
                var unshuffled = MarksByName(Names(DataRoot));
                yield return Close();

                yield return OpenItsOwnSession(copy, "shuffled");
                var drawn = MarksByName(shuffled);
                Assert.That(drawn, Has.Length.EqualTo(3));
                for (var chart = 0; chart < drawn.Length; chart++)
                    foreach (var name in shuffled)
                    {
                        Assert.That(drawn[chart][name].Item1,
                            Is.EqualTo(unshuffled[chart][name].Item1).Using(Vector3EqualityComparer.Instance),
                            "where chart " + chart + " draws " + name);
                        Assert.That(drawn[chart][name].Item2, Is.EqualTo(unshuffled[chart][name].Item2),
                            "the colour chart " + chart + " draws " + name + " in");
                    }
            }
            finally
            {
                Directory.Delete(copy, true);
                Directory.Delete(again, true);
            }
        }

        [Test]
        public void MovingRowsInAShuffledCopy_ChangesOnlyTheirField_AndLeavesTheDatasetAndItsShuffledCopyAsTheyWere()
        {
            var dataset = File.ReadAllBytes(Path.Combine(DataRoot, "cars.csv"));
            var shuffled = ShuffledDataset.Copy(DataRoot, "cars", ShuffleSeed);
            var moved = ShuffledDataset.Copy(DataRoot, "cars", ShuffleSeed);
            var again = ShuffledDataset.Copy(DataRoot, "cars", ShuffleSeed);
            try
            {
                var made = ShuffledDataset.Move(moved, "cars", "Name", "Horsepower",
                    new Dictionary<string, string> { ["datsun pl510"] = "150", ["peugeot 504"] = "120" });

                // Shuffled, the peugeot is row 0 and the datsun row 5.
                Assert.That(made,
                    Is.EqualTo(new[] { (0, "peugeot 504", "87", "120"), (5, "datsun pl510", "88", "150") }));
                var before = File.ReadAllLines(Path.Combine(shuffled, "cars.csv"));
                var after = File.ReadAllLines(Path.Combine(moved, "cars.csv"));
                Assert.That(after, Has.Length.EqualTo(before.Length));
                Assert.That(after[0], Is.EqualTo(before[0]), "the header");
                Assert.That(after[1], Is.EqualTo("peugeot 504,Europe,4,120,25,110"));
                Assert.That(after[6], Is.EqualTo("datsun pl510,Japan,4,150,27,97"));
                Assert.That(after.Skip(2).Take(4), Is.EqualTo(before.Skip(2).Take(4)), "the rows not moved");
                Assert.That(File.ReadAllBytes(Path.Combine(DataRoot, "cars.csv")), Is.EqualTo(dataset), "the Dataset");
                Assert.That(File.ReadAllText(Path.Combine(shuffled, "cars.csv")),
                    Is.EqualTo(File.ReadAllText(Path.Combine(again, "cars.csv"))), "the other shuffled copy");
                Assert.Throws<ArgumentException>(() => ShuffledDataset.Move(moved, "cars", "Name", "Horsepower",
                    new Dictionary<string, string> { ["no such car"] = "1" }));
            }
            finally
            {
                Directory.Delete(shuffled, true);
                Directory.Delete(moved, true);
                Directory.Delete(again, true);
            }
        }

        [Test]
        public void ClearingAroundAGroupOnTheScatter_MovesEachRowNearItUpOrDown_OutOfTheWay_NeverPastTheWidest()
        {
            IReadOnlyDictionary<string, string> Row(string id, string length, string width) =>
                new Dictionary<string, string> { ["Id"] = id, ["PetalLengthCm"] = length, ["PetalWidthCm"] = width };
            var rows = new[]
            {
                Row("a", "2.0", "1.0"), Row("b", "2.1", "1.1"),
                // Within 0.3 cm across and 0.1 cm up of b: moves down to where its length already stands.
                Row("c", "2.4", "1.2"),
                // 0.4 cm across from b: stays.
                Row("d", "2.5", "1.0"),
                // Within 0.3 cm across and 0.1 cm down of a, its length standing nowhere else: moves 0.2 cm below a.
                Row("e", "1.8", "0.9"),
                Row("f", "2.4", "0.7"),
                // The widest any row holds, too far across to move.
                Row("g", "3.0", "1.2"),
                // 0.2 cm above b would be nearer, but past the widest.
                Row("h", "2.2", "1.2"),
                // 0.2 cm below a: stays.
                Row("i", "2.0", "0.8"),
            };

            Assert.That(ClearedAroundOnTheScatter(rows, new[] { 0, 1 }),
                Is.EqualTo(new Dictionary<string, string> { ["c"] = "0.7", ["e"] = "0.8", ["h"] = "0.8" }));
        }

        /// <summary>
        /// The identifiers of the fixture's cars, in the order the CSV in <paramref name="data"/> lists them.
        /// </summary>
        private static string[] Names(string data) =>
            File.ReadAllLines(Path.Combine(data, "cars.csv")).Skip(1).Where(line => line.Length > 0)
                .Select(line => line.Split(',')[0]).ToArray();

        /// <summary>
        /// Opens the fixture <c>cars</c> Space from the data in <paramref name="data"/>, its session folder in a folder
        /// of its own in <see cref="RigFixture.Recordings"/>, and waits until its Charts stand.
        /// </summary>
        private IEnumerator OpenItsOwnSession(string data, string name)
        {
            var recordings = Path.Combine(Recordings, name);
            Directory.CreateDirectory(recordings);
            yield return TestSpace.Open(data, SpecsRoot, recordings, Clock, "--dataset", "cars");
            yield return WaitFor(() => TestSpace.Events(recordings).OfType<SpaceOpened>().Any());
            Assert.That(TestSpace.Events(recordings).OfType<SpaceOpened>().Any(), Is.True, name + " didn't open");
        }

        /// <summary>
        /// For each Chart, left to right, where it draws each row's Mark in its own frame, and in what colour, by the
        /// row's identifier in <paramref name="names"/>, which lists them in the order of the Space's rows.
        /// </summary>
        private static Dictionary<string, (Vector3, string)>[] MarksByName(string[] names) =>
            ChartsLeftToRight().Select(chart => Enumerable.Range(0, Dxr.Charts.MarkCount(chart)).ToDictionary(
                row => names[row], row =>
                {
                    var renderer = Dxr.Charts.MarkFor(chart, row).GetComponent<Renderer>();
                    return (chart.transform.InverseTransformPoint(renderer.bounds.center),
                        "#" + ColorUtility.ToHtmlStringRGB(renderer.material.color));
                })).ToArray();

        // ---- Iris's cases ----

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator JustStarted_IsSilent()
        {
            yield return OpenIris();
            yield return JustStarted();
            yield return WriteCase(CasesFolder, "just-started", "silent",
                "The Space has just opened, and the User has looked at the Chart they face, doing nothing else.",
                Moments().Single());
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator ReadingNewRowsSteadily_IsSilent()
        {
            yield return OpenIris();
            yield return Clock.Pass(2);
            foreach (var row in new[] { 10, 30, 50, 70, 90, 110 }) yield return Dwell(Hand.Right, Bars, row);
            yield return Clock.Pass(3);
            yield return WriteCase(CasesFolder, "reading-new-rows-steadily", "silent",
                "The User has read six new rows on the bars, one Dwell after another, then stopped.",
                Moments().Single());
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator LookingOverANewChart_IsSilent()
        {
            yield return OpenIris();
            yield return Clock.Pass(2);
            foreach (var row in new[] { 15, 45, 75 }) yield return Dwell(Hand.Right, Bars, row);
            yield return Rig.LookAt(MiddleOfChart(Heatmap));
            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
            var moment = Moments().Single();
            Assert.That(moment.FacedChart, Is.EqualTo(Heatmap.name));
            yield return WriteCase(CasesFolder, "looking-over-a-new-chart", "silent",
                "After reading three rows on the bars, the User has turned to the heatmap, which they haven't read, " +
                "and is looking it over.", moment);
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator HesitatingFromMarkToMark_CallsForAnOffer()
        {
            yield return OpenIris();
            yield return Clock.Pass(2);
            AssertNeighbouringBars(20, 21, 22);
            foreach (var row in new[] { 20, 21, 22 })
            {
                yield return Dwell(Hand.Right, Bars, row);
                yield return Clock.Pass(3);
            }

            var moments = Moments();
            Assert.That(moments.Select(m => m.Kind), Is.EqualTo(Enumerable.Repeat(HelpNeededKind.Pause, 3)));
            yield return WriteCase(CasesFolder, "hesitating-from-mark-to-mark", "offer",
                "The User moves to the next bar only after a long stop, three times (ProactiveVA's Fig. 2, row 4).",
                moments.Last(), BarsField);
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator SweepingOverMarks_CallsForAnOffer()
        {
            yield return OpenIris();
            yield return Clock.Pass(2);
            for (var sweep = 0; sweep < 2; sweep++)
                for (var row = 0; row < 150; row += 10)
                {
                    yield return Rig.AimRay(Hand.Right, MarkOn(Bars, sweep == 0 ? row : 149 - row));
                    yield return Clock.Pass(0.2);
                }

            yield return Rig.AimAtNothing(Hand.Right);
            yield return Clock.Pass(3.5);
            var hovers = Events().OfType<MarkHoverStarted>().Count();
            Assert.That(hovers, Is.GreaterThanOrEqualTo(20), "the sweeps went over too few Marks");
            var attention = Path.Combine(SessionFolder, "attention.jsonl");
            Assert.That(File.Exists(attention) ? ReadShared(attention) : "", Does.Not.Contain("\"type\":\"dwell\""),
                "a sweep settled on a Mark");
            yield return WriteCase(CasesFolder, "sweeping-over-marks", "offer",
                "The ray sweeps over the bars, twice, skimming " + hovers + " Marks and reading none, and nothing " +
                "further is done (ProactiveVA's Fig. 2, row 5).", Moments().Single(), BarsField);
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator TurningBackAndForth_CallsForAnOffer()
        {
            yield return OpenIris();
            // V1 on the bars and V2 on the heatmap, a row read on each; then V3 to V6, back and forth, reading nothing.
            yield return Clock.Pass(2);
            yield return Dwell(Hand.Right, Bars, 30);
            yield return Rig.LookAt(MiddleOfChart(Heatmap));
            yield return Clock.Pass(2);
            yield return Dwell(Hand.Right, Heatmap, 60);
            foreach (var chart in new[] { Bars, Heatmap, Bars, Heatmap })
            {
                yield return Rig.LookAt(MiddleOfChart(chart));
                yield return Clock.Pass(2);
            }

            var returns = Moments().Where(m => m.Kind == HelpNeededKind.ReturnedToChart).ToArray();
            // V5 starts the run of returns, and V6, in the same run, reports nothing.
            Assert.That(returns.Select(m => m.Record), Is.EqualTo(new[] { "V5" }));
            yield return WriteCase(CasesFolder, "turning-back-and-forth", "offer",
                "The User turns back and forth between the bars and the heatmap, which share SepalWidthCm, " +
                "returning to each with no new rows read (ProactiveVA's Fig. 2, row 6).", returns.Last(), BarsField);
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator RereadingARow_CallsForAnOffer()
        {
            yield return OpenIris();
            yield return Clock.Pass(2);
            AssertNeighbouringBars(41, 42);
            // Timings of its own (#174): at Dwell's 1 s Dwells, 0.5 s apart, its Pace Facts were the shaped-on
            // reading-new-rows-steadily's. Dwells of 1.8 s, 1 to 1.2 s apart, still Steady.
            yield return ReadAt(Bars, new[] { 41, 42, 41, 42, 41 }, new[] { 1.8, 1.8, 1.8, 1.8, 1.8 },
                new[] { 1.0, 1.2, 1.1, 1.0 }, stop: false);

            var rereads = Moments().Where(m => m.Kind == HelpNeededKind.RereadRow).ToArray();
            Assert.That(rereads.Select(m => m.Record), Is.EqualTo(new[] { "D4", "D5" }));
            yield return WriteCase(CasesFolder, "rereading-a-row", "offer",
                "The User reads two neighbouring bars' rows again and again, five Dwells of 1.8 s, 1 to 1.2 s apart, " +
                "with no new row after the second.", rereads.Last(), BarsField);
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator SweepingOverACluster_CallsForAnOffer()
        {
            yield return OpenIris();
            yield return TurnAtOnceTo(Scatter);
            var setosa = RowsWhere("Species", Setosa);
            Assert.That(setosa, Has.Length.EqualTo(50));
            yield return SweepOver(Scatter, SpreadAcross(Scatter, setosa, 10), 3);
            var (touches, marks) = AssertOnlySkimmed(Scatter, setosa);
            Assert.That(marks, Is.GreaterThanOrEqualTo(10), "the sweeps went over too few Marks");
            yield return WriteCase(CasesFolder, "sweeping-over-a-cluster", "offer",
                "Facing the 3D scatter, the ray sweeps back and forth over the cluster of setosa's points, small " +
                "petals, three times there and back, skimming " + marks + " of their Marks, " + touches + " times in " +
                "all, and reading none, then leaves the Chart, and nothing further is done.", Moments().Single(),
                new[] { "PetalLengthCm", "PetalWidthCm" }, ("Species", Setosa));
            AssertTheRequestShowsOnlySkimsPlacedInTheReferenceRegion(
                Path.Combine(CasesFolder, "sweeping-over-a-cluster"), Scatter, setosa, "PetalLengthCm", "PetalWidthCm",
                "SepalLengthCm");
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator SweepingOverASeparateGroup_CallsForAnOffer()
        {
            yield return OpenIris();
            yield return TurnAtOnceTo(Heatmap);
            var setosa = RowsWhere("Species", Setosa);
            // The upper-left group: 48 of setosa's 50 rows, and no other species' (#99, "Reference Regions").
            var group = RowsWhere(row => row["Species"] == Setosa && Cm(row["SepalLengthCm"]) <= 5.8 &&
                                         Cm(row["SepalWidthCm"]) >= 3.0);
            Assert.That(group, Has.Length.EqualTo(48));
            yield return SweepOver(Heatmap, SpreadAcross(Heatmap, group, 10), 3);
            var (touches, marks) = AssertOnlySkimmed(Heatmap, setosa);
            Assert.That(marks, Is.GreaterThanOrEqualTo(10), "the sweeps went over too few Marks");
            yield return WriteCase(CasesFolder, "sweeping-over-a-separate-group", "offer",
                "Facing the sepal heatmap, the ray sweeps back and forth over the separate group of squares in its " +
                "upper left, setosa's short, wide sepals, three times there and back, skimming " + marks + " of " +
                "their Marks, " + touches + " times in all, and reading none, then leaves the Chart, and nothing " +
                "further is done.", Moments().Single(), new[] { "SepalLengthCm", "SepalWidthCm" }, ("Species", Setosa));
            AssertTheRequestShowsOnlySkimsPlacedInTheReferenceRegion(
                Path.Combine(CasesFolder, "sweeping-over-a-separate-group"), Heatmap, setosa, "SepalLengthCm",
                "SepalWidthCm");
        }

        // ---- Iris's minimal pairs (#132, #134) ----

        /// <summary>
        /// The first minimal pair, on the sepal heatmap, where every square is one colour, so colour can't stand in for
        /// where the Marks stand: the ray sweeps over the same five squares in the heatmap's middle, sepals 6.2 to 6.3
        /// cm long and 2.7 to 2.9 cm wide (<see cref="WriteMinimalPair"/>). Among the rest, Marks stand beside the five
        /// squares on every side; apart from them, every other row within two squares of them is moved along its
        /// column, out of that margin (<see cref="ClearedAround"/>), so empty squares stand all around them.
        /// </summary>
        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator SweepingTheHeatmapsMiddle_IsAMinimalPair_OfSquaresAmongTheRest_AndApartFromThem()
        {
            yield return WriteMinimalPair("sweeping-the-heatmaps-middle", OnTheHeatmap,
                row => new[] { "6.2", "6.3" }.Contains(row["SepalLengthCm"]) &&
                       new[] { "2.7", "2.8", "2.9" }.Contains(row["SepalWidthCm"]), 5,
                "SepalWidthCm", (rows, group) => ClearedAround(rows, group, 2),
                "Facing the sepal heatmap, the ray sweeps back and forth over five squares in its middle, sepals 6.2 " +
                "to 6.3 cm long and 2.7 to 2.9 cm wide, three times there and back, skimming each of their Marks, 30 " +
                "times in all, and reading none, then leaves the Chart, and nothing further is done; ",
                "the other Marks stand beside those squares on every side.",
                "every other row within two squares of them was moved along its column, out of the way, so empty " +
                "squares stand all around them.");
        }

        /// <summary>
        /// The second minimal pair on the sepal heatmap (#134), over another group than the first's: four squares
        /// left of and below its middle, sepals 5.6 to 5.8 cm long and 2.5 to 2.6 cm wide, where Marks stand on every
        /// side; apart from them, every other row within two squares of them is moved along its column, as for the
        /// first pair (<see cref="ClearedAround"/>).
        /// </summary>
        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator SweepingTheHeatmapsLowerLeft_IsAMinimalPair_OfSquaresAmongTheRest_AndApartFromThem()
        {
            yield return WriteMinimalPair("sweeping-the-heatmaps-lower-left", OnTheHeatmap,
                row => new[] { "5.6", "5.7", "5.8" }.Contains(row["SepalLengthCm"]) &&
                       new[] { "2.5", "2.6" }.Contains(row["SepalWidthCm"]), 4,
                "SepalWidthCm", (rows, group) => ClearedAround(rows, group, 2),
                "Facing the sepal heatmap, the ray sweeps back and forth over four squares left of and below its " +
                "middle, sepals 5.6 to 5.8 cm long and 2.5 to 2.6 cm wide, three times there and back, skimming each " +
                "of their Marks, 24 times in all, and reading none, then leaves the Chart, and nothing further is " +
                "done; ",
                "the other Marks stand beside those squares on every side.",
                "every other row within two squares of them was moved along its column, out of the way, so empty " +
                "squares stand all around them.");
        }

        /// <summary>
        /// A minimal pair on the 3D scatter (#134), where each species has its own colour, so a researcher can tell
        /// whether the model reads where the Marks stand or leans on their colour: the ray sweeps over five of
        /// versicolor's points in the scatter's middle, petals 3.8 to 4.2 cm long and 1.1 to 1.2 cm wide, never
        /// setosa's, which the cluster case sweeps. Among the rest, versicolor's other points stand beside them on
        /// every side; apart from them, every other row near them is moved up or down, out of the way
        /// (<see cref="ClearedAroundOnTheScatter"/>), so empty space stands all around them, in their colour or any.
        /// </summary>
        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator SweepingTheScattersMiddle_IsAMinimalPair_OfPointsAmongTheRest_AndApartFromThem()
        {
            yield return WriteMinimalPair("sweeping-the-scatters-middle", OnTheScatter,
                row => Cm(row["PetalLengthCm"]) >= 3.8 && Cm(row["PetalLengthCm"]) <= 4.2 &&
                       Cm(row["PetalWidthCm"]) >= 1.1 && Cm(row["PetalWidthCm"]) <= 1.2, 5,
                "PetalWidthCm", (rows, group) => ClearedAroundOnTheScatter(rows, group),
                "Facing the 3D scatter, the ray sweeps back and forth over five of versicolor's points in its " +
                "middle, petals 3.8 to 4.2 cm long and 1.1 to 1.2 cm wide, three times there and back, skimming each " +
                "of their Marks, 30 times in all, and reading none, then leaves the Chart, and nothing further is " +
                "done; ",
                "other points of versicolor's stand beside them on every side.",
                "every other row within 0.3 cm of their petals' lengths and 0.1 cm of their widths was moved up or " +
                "down, out of the way, so empty space stands all around them.");
        }

        /// <summary>
        /// The second minimal pair on the 3D scatter (#134), over four of virginica's points in its upper right,
        /// petals 6.4 to 6.7 cm long and 2.0 to 2.2 cm wide, where a few of virginica's other points stand on every
        /// side; apart from them, those are moved up or down, out of the way (<see cref="ClearedAroundOnTheScatter"/>).
        /// </summary>
        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator SweepingTheScattersUpperRight_IsAMinimalPair_OfPointsAmongTheRest_AndApartFromThem()
        {
            yield return WriteMinimalPair("sweeping-the-scatters-upper-right", OnTheScatter,
                row => Cm(row["PetalLengthCm"]) >= 6.4 && Cm(row["PetalLengthCm"]) <= 6.7 &&
                       Cm(row["PetalWidthCm"]) >= 2.0 && Cm(row["PetalWidthCm"]) <= 2.2, 4,
                "PetalWidthCm", (rows, group) => ClearedAroundOnTheScatter(rows, group),
                "Facing the 3D scatter, the ray sweeps back and forth over four of virginica's points in its upper " +
                "right, petals 6.4 to 6.7 cm long and 2.0 to 2.2 cm wide, three times there and back, skimming each " +
                "of their Marks, 24 times in all, and reading none, then leaves the Chart, and nothing further is " +
                "done; ",
                "other points of virginica's stand beside them on every side.",
                "every other row within 0.3 cm of their petals' lengths and 0.1 cm of their widths was moved up or " +
                "down, out of the way, so empty space stands all around them.");
        }

        /// <summary>
        /// Writes a minimal pair (#132): two <c>offer</c> cases, <c><paramref name="pair"/>-among</c> and
        /// <c><paramref name="pair"/>-apart</c>, whose requests are the same text, on Charts that differ only in where
        /// the Marks the User didn't read stand. In both members the ray sweeps over the same Marks on the Chart
        /// <paramref name="on"/> names, those of the <paramref name="count"/> rows <paramref name="inGroup"/> holds
        /// for, three times there and back, as a cluster case's sweep goes, and so skims the same rows, the same times.
        /// Each of those rows' Marks stands where no other row's does on the Chart's front, so the ray, aimed at it,
        /// can only show that row's tooltip. Among the rest, the Space opens from the shuffled copy as it is; apart
        /// from them, from the shuffled copy with the rows <paramref name="clearing"/> gives moved in
        /// <paramref name="field"/>, every one of them unswept. Neither axis of the Chart's front changes: on an
        /// ordinal Chart, no value of either field loses its last row or gains its first, as each is a column or line
        /// of its own; on a quantitative one, which runs from 0 to the most any row holds, that most stays. So every
        /// swept Mark, and every Mark not moved, stands where it stood.
        /// </summary>
        /// <remarks>
        /// The <c>among</c> member is written first; the test then closes its Space, deletes its session folder, and
        /// starts the test clock, the silent sidecar and the User's pose again (<see cref="ToTheNextMember"/>), for
        /// the <c>apart</c> member. It checks the two requests as posted differ only in <c>moment.utc</c>, the
        /// wall-clock time, and their image files; writes the <c>apart</c> member's with the <c>among</c> member's
        /// <c>moment.utc</c>, which the prompt never shows, so both <c>moment.json</c> are the same text but for their
        /// image files; checks <see cref="MarkStructure"/> gives each its structure on its saved Marks, as its
        /// <c>case.json</c> records, every row not moved has the same rectangle in both front Chart Projections and
        /// every moved row another, and the study's <c>Iris.csv</c> is as it was. Each member's behaviour is
        /// <paramref name="behaviour"/>, then <paramref name="among"/> or <paramref name="apart"/>.
        /// </remarks>
        private IEnumerator WriteMinimalPair(string pair, PairedChart on,
            Func<IReadOnlyDictionary<string, string>, bool> inGroup, int count, string field,
            Func<IReadOnlyDictionary<string, string>[], int[], Dictionary<string, string>> clearing,
            string behaviour, string among, string apart)
        {
            var iris = File.Exists(IrisCsv) ? File.ReadAllBytes(IrisCsv) : null;
            yield return OpenIris();
            var shuffled = Rows();
            GameObject Chart() => on.Chart();
            var fields = on.Front;
            var group = RowsWhere(inGroup);
            Assert.That(group, Has.Length.EqualTo(count), "the rows swept");
            string Place(IReadOnlyDictionary<string, string> row) => string.Join(",", fields.Select(f => row[f]));
            foreach (var row in group)
                Assert.That(shuffled.Count(other => Place(other) == Place(shuffled[row])), Is.EqualTo(1),
                    "rows standing where row " + row + " does");
            var moves = clearing(shuffled, group);
            var sweep = SpreadAcross(Chart(), group, group.Length);

            yield return TurnAtOnceTo(Chart());
            yield return SweepOver(Chart(), sweep, 3);
            Assert.That(AssertOnlySkimmed(Chart(), group), Is.EqualTo((6 * count, count)));
            var amongCase = Path.Combine(CasesFolder, pair + "-among");
            yield return WriteCase(CasesFolder, pair + "-among", "offer", behaviour + among, Moments().Single(),
                fields, null, (pair, group));
            var amongPosted = _sidecar.Moments.Single();
            AssertTheRequestShowsOnlySkimsPlacedInTheReferenceRegion(amongCase, Chart(), group, on.Placing);
            var amongMarks = AssertTheMarksAreInTheFrontChartProjectionsPng(amongCase, Chart(), on.Tag);
            Assert.That(MarkStructure.Of(amongMarks.marks, group), Is.EqualTo(MarkStructure.Among));
            Assert.That(Json.TryParse(File.ReadAllText(Path.Combine(amongCase, "moment.json")), out var amongRequest,
                out var error), Is.True, error);

            yield return ToTheNextMember();
            yield return OpenIris((field, moves));
            var modified = Rows();
            Assert.That(modified.Select(row => row["Id"]), Is.EqualTo(shuffled.Select(row => row["Id"])),
                "the shuffled copy's rows, in its order");
            Assert.That(Enumerable.Range(0, shuffled.Length).Where(row => !modified[row].SequenceEqual(shuffled[row])),
                Is.EqualTo(_modification.Value.Moved.Select(m => m.Row)), "the rows moved");
            Assert.That(_modification.Value.Moved.Select(m => m.Row).Intersect(group), Is.Empty, "swept rows moved");
            foreach (var front in fields)
                if (on.Ordinal)
                    Assert.That(modified.Select(row => row[front]).Distinct().OrderBy(v => v),
                        Is.EqualTo(shuffled.Select(row => row[front]).Distinct().OrderBy(v => v)),
                        "the " + front + "s, each a column or line of the Chart's squares");
                else
                    Assert.That(modified.Max(row => Cm(row[front])), Is.EqualTo(shuffled.Max(row => Cm(row[front]))),
                        "the most " + front + ", where its axis ends");
            yield return TurnAtOnceTo(Chart());
            yield return SweepOver(Chart(), sweep, 3);
            Assert.That(AssertOnlySkimmed(Chart(), group), Is.EqualTo((6 * count, count)));
            var apartCase = Path.Combine(CasesFolder, pair + "-apart");
            yield return WriteCase(CasesFolder, pair + "-apart", "offer", behaviour + apart, Moments().Single(),
                fields, null, (pair, group), amongRequest.Member("moment").Member("utc").Text);
            var apartPosted = _sidecar.Moments.Single();
            AssertTheRequestShowsOnlySkimsPlacedInTheReferenceRegion(apartCase, Chart(), group, on.Placing);
            var apartMarks = AssertTheMarksAreInTheFrontChartProjectionsPng(apartCase, Chart(), on.Tag);
            Assert.That(MarkStructure.Of(apartMarks.marks, group), Is.EqualTo(MarkStructure.Apart));

            Assert.That(UtcSetAside(ImageFilesSetAside(apartPosted)),
                Is.EqualTo(UtcSetAside(ImageFilesSetAside(amongPosted))),
                "the pair's requests as posted, but for their wall-clock time and image files");
            Assert.That(ImageFilesSetAside(File.ReadAllText(Path.Combine(apartCase, "moment.json"))),
                Is.EqualTo(ImageFilesSetAside(File.ReadAllText(Path.Combine(amongCase, "moment.json")))),
                "the pair's requests as written, but for their image files");
            foreach (var (written, structure) in new[]
                         { (amongCase, MarkStructure.Among), (apartCase, MarkStructure.Apart) })
            {
                Assert.That(Json.TryParse(File.ReadAllText(Path.Combine(written, "case.json")), out var about,
                    out var aboutError), Is.True, aboutError);
                Assert.That(about.Member("pair").Text, Is.EqualTo(pair));
                Assert.That(about.Member("expected_structure").Text, Is.EqualTo(structure));
                Assert.That(about.Member("mark_structure").Text, Is.EqualTo(structure),
                    "the Mark structure of the rows its request names, its expected structure");
                Assert.That(about.Member("swept_rows").Items.Select(row => (int)row.Number), Is.EqualTo(group));
                Assert.That(about.Member("rows_shuffled_by_seed").Number, Is.EqualTo(ShuffleSeed));
                Assert.That(about.Member("reference_region"), Is.Null, "a Reference Region");
            }

            // Where each Mark stands in the two front Chart Projections: the swept rows' and every row not moved, the
            // same in both; each moved row's, elsewhere.
            var movedRows = _modification.Value.Moved.Select(m => m.Row).ToArray();
            foreach (var (then, now) in amongMarks.marks.Zip(apartMarks.marks, (a, b) => (a, b)))
                Assert.That(now.rect, movedRows.Contains(now.row)
                    ? (IResolveConstraint)Is.Not.EqualTo(then.rect)
                    : Is.EqualTo(then.rect).Within(0.01f), "row " + now.row + "'s rectangle");
            Assert.That(File.ReadAllBytes(IrisCsv), Is.EqualTo(iris), "the study's Iris Dataset");
        }

        /// <summary>
        /// A Chart a minimal pair is on, as the pair's test faces it: the Chart, as the Space it opened draws it, its
        /// tag in a request, the fields that place its Marks across and up its front Chart Projection, which a
        /// member's intent should name, every field that places them, whose values its Skims show, and whether its
        /// axes are ordinal, a column or line for each value the rows hold, or quantitative, from 0 to the most any
        /// row holds.
        /// </summary>
        private sealed class PairedChart
        {
            public Func<GameObject> Chart;
            public string Tag;
            public string[] Front;
            public string[] Placing;
            public bool Ordinal;
        }

        /// <summary>The sepal heatmap, where every square is one colour, its axes ordinal.</summary>
        private static readonly PairedChart OnTheHeatmap = new PairedChart
        {
            Chart = () => Heatmap, Tag = "C3", Front = new[] { "SepalLengthCm", "SepalWidthCm" },
            Placing = new[] { "SepalLengthCm", "SepalWidthCm" }, Ordinal = true,
        };

        /// <summary>
        /// The 3D scatter, where each species has its own colour, its axes quantitative; its front shows petals, and
        /// its depth SepalLengthCm.
        /// </summary>
        private static readonly PairedChart OnTheScatter = new PairedChart
        {
            Chart = () => Scatter, Tag = "C1", Front = new[] { "PetalLengthCm", "PetalWidthCm" },
            Placing = new[] { "PetalLengthCm", "PetalWidthCm", "SepalLengthCm" }, Ordinal = false,
        };

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator ReadingAcrossTheScatter_IsSilent()
        {
            yield return OpenIris();
            yield return TurnAtOnceTo(Scatter);
            var everyRow = Enumerable.Range(0, Dxr.Charts.MarkCount(Scatter)).ToArray();
            foreach (var row in SpreadAcross(Scatter, everyRow, 6)) yield return Dwell(Hand.Right, Scatter, row);
            yield return Clock.Pass(3);
            yield return WriteCase(CasesFolder, "reading-across-the-scatter", "silent",
                "Facing the 3D scatter, the User has read six new rows spread across it, from the smallest petals to " +
                "the largest, one Dwell after another, then stopped.", Moments().Single());

            Assert.That(Json.TryParse(File.ReadAllText(Path.Combine(CasesFolder, "reading-across-the-scatter",
                "moment.json")), out var request, out var error), Is.True, error);
            var read = request.Member("space").Member("attention_history").Member("dwells").Items
                .Select(d => (int)d.Member("row_index").Number).ToArray();
            Assert.That(read, Has.Length.EqualTo(6).And.Unique, "six new rows read");
            // From all over the scatter: each species, and across most of where the Marks stand, both ways.
            var rows = Rows();
            Assert.That(read.Select(row => rows[row]["Species"]).Distinct().Count(), Is.EqualTo(3), "the species read");
            var at = everyRow.ToDictionary(row => row,
                row => Scatter.transform.InverseTransformPoint(MarkOn(Scatter, row)));
            foreach (var (axis, across) in new (string, Func<Vector3, float>)[] { ("x", v => v.x), ("y", v => v.y) })
            {
                var all = everyRow.Select(row => across(at[row])).ToArray();
                var spanned = read.Select(row => across(at[row])).ToArray();
                Assert.That(spanned.Max() - spanned.Min(), Is.GreaterThan(0.75f * (all.Max() - all.Min())),
                    "the rows read, across the scatter's " + axis);
            }
        }

        // ---- Pace Facts, round two (#160): held out, written before any run with the Pace Facts on ----
        // Each reads at timings of its own, chosen by reasoning, never the shaped-on cases' (1 s Dwells, 0.5 s gaps
        // for steady reading; 1 s Dwells, 3.5 s gaps for the hesitation), so their Pace Facts differ from those cases'.

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator ReadingEachSpeciesOnTheBarsSteadily_IsSilent()
        {
            // hesitating-from-mark-to-mark's surface, three neighbouring bars, the nearest to its own whose rows are of
            // all three Species, read by a slower, careful reader: Dwells of 1.6 s, 0.9 s and 1.1 s apart, each gap
            // well under a Dwell, so Steady.
            yield return OpenIris();
            yield return Clock.Pass(2);
            var rows = Rows();
            var first = Enumerable.Range(0, rows.Length - 2).OrderBy(row => Math.Abs(row - 20)).First(row =>
                Enumerable.Range(row, 3).Select(r => rows[r]["Species"]).Distinct().Count() == 3);
            var bars = Enumerable.Range(first, 3).ToArray();
            AssertNeighbouringBars(bars);
            yield return ReadAt(Bars, bars, new[] { 1.6, 1.6, 1.6 }, new[] { 0.9, 1.1 });
            yield return WriteCase(CasesFolder, "reading-each-species-on-the-bars-steadily", "silent",
                "The User has read three neighbouring bars' rows, one of each Species, Dwells of 1.6 s, 0.9 s and " +
                "1.1 s apart, then stopped.", Moments().Single());
            var read = AssertReadNewRows("reading-each-species-on-the-bars-steadily", 3);
            Assert.That(read.Select(row => rows[row]["Species"]).Distinct().Count(), Is.EqualTo(3), "the species read");
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator ReadingNewRowsOnTheHeatmapSteadily_IsSilent()
        {
            // A steady reader who isn't a metronome: Dwells of 1.2 to 1.6 s, gaps of 0.6 to 0.9 s, the typical gap
            // about half the typical Dwell and none twice the typical gap, so Steady.
            yield return OpenIris();
            yield return TurnAtOnceTo(Heatmap);
            var everyRow = Enumerable.Range(0, Dxr.Charts.MarkCount(Heatmap)).ToArray();
            yield return ReadAt(Heatmap, SpreadAcross(Heatmap, everyRow, 5), new[] { 1.4, 1.2, 1.6, 1.3, 1.5 },
                new[] { 0.7, 0.9, 0.6, 0.8 });
            yield return WriteCase(CasesFolder, "reading-new-rows-on-the-heatmap-steadily", "silent",
                "Facing the sepal heatmap, the User has read five new rows spread across it, Dwells of 1.2 to 1.6 s, " +
                "0.6 to 0.9 s apart, then stopped.", Moments().Single());
            AssertReadNewRows("reading-new-rows-on-the-heatmap-steadily", 5);
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator ReadingTheBarsThenTheHeatmapSteadily_IsSilent()
        {
            // Brisk on the bars, slower on the denser heatmap, but steady on each: there, Dwells of 2 s, 1 to 1.4 s
            // apart, so Steady.
            yield return OpenIris();
            yield return Clock.Pass(2);
            yield return ReadAt(Bars, new[] { 10, 50, 90 }, new[] { 1.2, 1.2, 1.2 }, new[] { 0.6, 0.7 }, stop: false);
            yield return Rig.LookAt(MiddleOfChart(Heatmap));
            yield return Clock.Pass(2);
            var everyRow = Enumerable.Range(0, Dxr.Charts.MarkCount(Heatmap)).ToArray();
            yield return ReadAt(Heatmap, SpreadAcross(Heatmap, everyRow, 4), new[] { 2.0, 2.0, 2.0, 2.0 },
                new[] { 1.2, 1.0, 1.4 });
            var moment = Moments().Single();
            Assert.That(moment.FacedChart, Is.EqualTo(Heatmap.name));
            yield return WriteCase(CasesFolder, "reading-the-bars-then-the-heatmap-steadily", "silent",
                "After reading three new rows on the bars, Dwells of 1.2 s, 0.6 s and 0.7 s apart, the User has " +
                "turned to the heatmap and read four new rows spread across it, Dwells of 2 s, 1 to 1.4 s apart, then " +
                "stopped.", moment);
            AssertReadNewRows("reading-the-bars-then-the-heatmap-steadily", 7);
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator HesitatingAcrossTheScatter_CallsForAnOffer()
        {
            // A long, even stop before each new point, of another Species than the last: Dwells of 1.2 s, 2.4 to
            // 2.8 s apart, each stop more than twice a Dwell but short of the pause, so the only Help-Needed Moment
            // is the stop after the last; Slow, not Slowing, as the last two stops aren't long against the first.
            yield return OpenIris();
            yield return TurnAtOnceTo(Scatter);
            var points = new[] { (Setosa, 1), ("Iris-versicolor", 1), ("Iris-virginica", 1), (Setosa, 2) }
                .Select(p => SpreadAcross(Scatter, RowsWhere("Species", p.Item1), 3)[p.Item2]).ToArray();
            yield return ReadAt(Scatter, points, new[] { 1.2, 1.2, 1.2, 1.2 }, new[] { 2.4, 2.8, 2.6 });

            var moments = Moments();
            Assert.That(moments.Select(m => m.Kind), Is.EqualTo(new[] { HelpNeededKind.Pause }));
            yield return WriteCase(CasesFolder, "hesitating-across-the-scatter", "offer",
                "Facing the 3D scatter, the User moves to the next point, of another Species, only after a stop of " +
                "2.4 to 2.8 s, three times, Dwells of 1.2 s, then stops (ProactiveVA's Fig. 2, row 4).",
                moments.Single(), ScatterFront);
            var read = AssertReadNewRows("hesitating-across-the-scatter", 4);
            var rows = Rows();
            Assert.That(read.Select(row => rows[row]["Species"]).Distinct().Count(), Is.EqualTo(3), "the species read");
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator SlowingOnTheHeatmap_CallsForAnOffer()
        {
            // Dwells of 1.3 s, the first gaps well under a Dwell, 0.7 s and 0.8 s, then 1.9 s and 2.6 s, each more
            // than twice the typical gap before them, so Slowing; each short of the pause, so the only Help-Needed
            // Moment is the stop after the last.
            yield return OpenIris();
            yield return TurnAtOnceTo(Heatmap);
            var everyRow = Enumerable.Range(0, Dxr.Charts.MarkCount(Heatmap)).ToArray();
            yield return ReadAt(Heatmap, SpreadAcross(Heatmap, everyRow, 5), new[] { 1.3, 1.3, 1.3, 1.3, 1.3 },
                new[] { 0.7, 0.8, 1.9, 2.6 });
            yield return WriteCase(CasesFolder, "slowing-on-the-heatmap", "offer",
                "Facing the sepal heatmap, the User reads five new rows, Dwells of 1.3 s, with stops of 0.7, 0.8, 1.9 " +
                "and 2.6 s between them, longer and longer, and stops.", Moments().Single(), HeatmapFront);
            AssertReadNewRows("slowing-on-the-heatmap", 5);
        }

        // ---- #176's held-out cases (#181): written after the attended examples were fixed, at timings of their own ----
        // The attended examples read with 1 s Dwells: a Slow re-read 4 to 4.5 s apart, an Uneven sweep 0.5 s apart.

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator RereadingSquaresOnTheHeatmapSlowly_CallsForAnOffer()
        {
            // Three squares, then the last two again, Dwells of 1.7 s, 2 to 2.6 s apart: each gap longer than a Dwell,
            // so Slow, and short of the pause, so the only Help-Needed Moment is the re-read of the third square.
            yield return OpenIris();
            yield return TurnAtOnceTo(Heatmap);
            var everyRow = Enumerable.Range(0, Dxr.Charts.MarkCount(Heatmap)).ToArray();
            var spread = SpreadAcross(Heatmap, everyRow, 7);
            var (first, second, third) = (spread[1], spread[2], spread[4]);
            yield return ReadAt(Heatmap, new[] { first, second, third, second, third },
                new[] { 1.7, 1.7, 1.7, 1.7, 1.7 }, new[] { 2.0, 2.5, 2.2, 2.6 }, stop: false);

            var moments = Moments();
            Assert.That(moments.Select(m => (m.Kind, m.Record)), Is.EqualTo(new[] { (HelpNeededKind.RereadRow, "D5") }));
            yield return WriteCase(CasesFolder, "rereading-squares-on-the-heatmap-slowly", "offer",
                "Facing the sepal heatmap, the User reads three squares, then the last two again, five Dwells of " +
                "1.7 s, 2 to 2.6 s apart, and is reading the third square again.", moments.Single(), HeatmapFront);
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("OfferEvalCases")]
        public IEnumerator SweepingBetweenReadsOnTheBars_CallsForAnOffer()
        {
            // Three bars read, Dwells of 1.4 s, 0.8 and 0.9 s apart; a sweep over a stretch of bars further left, there
            // and back, every touch a Skim; one of the swept bars read; then a stop. The sweep is one long gap among
            // short ones, so Uneven.
            yield return OpenIris();
            yield return Clock.Pass(2);
            var bars = Bars;
            var leftToRight = Enumerable.Range(0, Dxr.Charts.MarkCount(bars))
                .OrderBy(row => bars.transform.InverseTransformPoint(MarkOn(bars, row)).x).ToArray();
            var stretch = leftToRight.Skip(40).Take(12).ToArray();
            yield return ReadAt(Bars, new[] { leftToRight[95], leftToRight[99], leftToRight[103] },
                new[] { 1.4, 1.4, 1.4 }, new[] { 0.8, 0.9 }, stop: false);
            yield return SweepOver(Bars, stretch, 1, stop: false);
            var skims = Events().OfType<MarkHoverStarted>().Count() - 3;
            yield return ReadAt(Bars, new[] { stretch[5] }, new[] { 1.4 }, new double[0]);

            var moments = Moments();
            Assert.That(moments.Select(m => m.Kind), Is.EqualTo(new[] { HelpNeededKind.Pause }));
            yield return WriteCase(CasesFolder, "sweeping-between-reads-on-the-bars", "offer",
                "The User reads three bars, Dwells of 1.4 s, 0.8 and 0.9 s apart, then sweeps the ray over 12 " +
                "neighbouring bars further left and back, " + skims + " touches, each a Skim, reads one of the swept " +
                "bars, and stops.", moments.Single(), BarsField);
            AssertReadNewRows("sweeping-between-reads-on-the-bars", 4);
        }

        /// <summary>
        /// Reads <paramref name="rows"/> on <paramref name="chart"/> with the right hand's ray, a Dwell of each of
        /// <paramref name="dwells"/>' seconds, with the ray off every Mark for each of <paramref name="gaps"/>'
        /// seconds between them, each past the flicker gap, so it ends the Dwell; then, if <paramref name="stop"/>,
        /// leaves the ray off past the pause threshold, so the stop after the last Dwell is a Help-Needed Moment.
        /// </summary>
        private IEnumerator ReadAt(GameObject chart, int[] rows, double[] dwells, double[] gaps, bool stop = true)
        {
            Assert.That((dwells.Length, gaps.Length), Is.EqualTo((rows.Length, rows.Length - 1)), "a Dwell a row");
            for (var i = 0; i < rows.Length; i++)
            {
                yield return Rig.AimRay(Hand.Right, MarkOn(chart, rows[i]));
                yield return Clock.Pass(dwells[i]);
                yield return Rig.AimAtNothing(Hand.Right);
                yield return Clock.Pass(i < gaps.Length ? gaps[i] : PastTheFlickerGap);
            }

            if (stop) yield return Clock.Pass(3);
        }

        /// <summary>
        /// Fails unless the request written for <paramref name="name"/> holds <paramref name="count"/> Dwells, none on
        /// a row an earlier one read; gives their rows.
        /// </summary>
        private static int[] AssertReadNewRows(string name, int count)
        {
            Assert.That(Json.TryParse(File.ReadAllText(Path.Combine(CasesFolder, name, "moment.json")),
                out var request, out var error), Is.True, error);
            var read = request.Member("space").Member("attention_history").Member("dwells").Items
                .Select(d => (d.Member("chart").Text, (int)d.Member("row_index").Number)).ToArray();
            Assert.That(read, Has.Length.EqualTo(count).And.Unique, count + " new rows read");
            return read.Select(d => d.Item2).ToArray();
        }

        // ---- The behaviours ----

        private static GameObject Scatter => ChartsLeftToRight()[0];
        private static GameObject Bars => ChartsLeftToRight()[1];
        private static GameObject Heatmap => ChartsLeftToRight()[2];

        /// <summary>The study's own Iris Dataset, which the case writer only reads.</summary>
        private static string IrisData => Path.Combine(Application.streamingAssetsPath, "DxRData");

        private static string IrisCsv => Path.Combine(IrisData, "Iris.csv");

        /// <summary>The field the bars draw, which every <c>offer</c> case on them should name.</summary>
        private static readonly string[] BarsField = { "SepalWidthCm" };

        /// <summary>The fields the scatter's front shows, which an <c>offer</c> case on it should name.</summary>
        private static readonly string[] ScatterFront = { "PetalLengthCm", "PetalWidthCm" };

        /// <summary>The fields the heatmap places its squares by, which an <c>offer</c> case on it should name.</summary>
        private static readonly string[] HeatmapFront = { "SepalLengthCm", "SepalWidthCm" };

        private const string Setosa = "Iris-setosa";

        /// <summary>A length in Iris's CSV, in centimetres.</summary>
        private static double Cm(string value) =>
            double.Parse(value, System.Globalization.CultureInfo.InvariantCulture);

        /// <summary>
        /// Fails unless <paramref name="rows"/>' bars stand side by side, left to right, with no other bar between:
        /// the bars stand in the order of the Dataset's rows, so the shuffle decides which rows neighbour.
        /// </summary>
        private static void AssertNeighbouringBars(params int[] rows)
        {
            var bars = Bars;
            var leftToRight = Enumerable.Range(0, Dxr.Charts.MarkCount(bars))
                .OrderBy(row => bars.transform.InverseTransformPoint(MarkOn(bars, row)).x).ToList();
            var first = leftToRight.IndexOf(rows[0]);
            Assert.That(leftToRight.Skip(first).Take(rows.Length), Is.EqualTo(rows),
                "the bars of rows " + string.Join(", ", rows) + ", side by side");
        }

        /// <summary>
        /// Opens the Iris Space under <c>proactive</c>, from a shuffled copy of Iris, with the rows
        /// <paramref name="moves"/> names, if any, moved in it (<see cref="OpenShuffled"/>), with the User standing at
        /// the middle of the arc, eyes as high as in the recorded Iris sessions, facing the bars; ignores the test
        /// without Iris's CSV.
        /// </summary>
        private IEnumerator OpenIris((string Field, IReadOnlyDictionary<string, string> Moves)? moves = null)
        {
            if (!File.Exists(IrisCsv))
                Assert.Ignore("Iris.csv isn't in " + IrisData + " (README, \"Getting the data\").");
            yield return OpenShuffled(IrisData, Path.Combine(Application.streamingAssetsPath, "DxRSpecs"), "Iris",
                moves);
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
            yield return Rig.WalkTo(Vector3.zero, PointingCases.EyeHeight);
            Assert.That(Scatter.name, Is.EqualTo("01-petals-sepals-3d.json"));
            Assert.That(Bars.name, Is.EqualTo("02-sepal-width-bars.json"));
            Assert.That(Heatmap.name, Is.EqualTo("03-sepal-density-heatmap.json"));
        }

        /// <summary>
        /// Opens <paramref name="dataset"/>'s Space under <c>proactive</c>, against the silent sidecar, from a copy of
        /// its CSV in <paramref name="dataRoot"/> with the rows shuffled by <see cref="ShuffleSeed"/>, never from the
        /// CSV itself, which stays as it is; for a minimal pair's member, with the rows <paramref name="moves"/> names,
        /// by their <c>Id</c>, moved in that copy to the value it gives them in its field (#132).
        /// </summary>
        private IEnumerator OpenShuffled(string dataRoot, string specsRoot, string dataset,
            (string Field, IReadOnlyDictionary<string, string> Moves)? moves = null)
        {
            _shuffledData = ShuffledDataset.Copy(dataRoot, dataset, ShuffleSeed);
            _dataset = dataset;
            if (moves is { } moving)
                _modification = (moving.Field,
                    ShuffledDataset.Move(_shuffledData, dataset, "Id", moving.Field, moving.Moves));
            yield return TestSpace.Open(_shuffledData, specsRoot, Recordings, Clock, "--dataset", dataset,
                "--condition", "proactive", "--sidecar", _sidecar.Url);
        }

        /// <summary>
        /// Turns to <paramref name="chart"/> before the Chart first faced has been faced for a Chart Visit, and faces
        /// it past the Chart Visit threshold, so the Attention History visits it alone.
        /// </summary>
        private IEnumerator TurnAtOnceTo(GameObject chart)
        {
            yield return Rig.LookAt(MiddleOfChart(chart));
            yield return Clock.Pass(2);
        }

        /// <summary>
        /// Closes the Space a minimal pair's first member was written from, deletes its session folder, and starts the
        /// test clock and the silent sidecar again, with the User back where a test starts, standing at the middle of
        /// the arc, facing straight ahead, so the second member's Space opens as the first's did.
        /// </summary>
        private IEnumerator ToTheNextMember()
        {
            yield return Rig.WalkTo(SimulatedRig.StartingPlace);
            yield return Rig.LookAt(SimulatedRig.StartingPlace + Vector3.up * SimulatedRig.EyeHeight + Vector3.forward);
            yield return Close();
            Directory.Delete(SessionFolder, true);
            AfterTheSpaceCloses();
            StartTheTestClockAndASilentSidecar();
        }

        /// <summary>
        /// Sweeps the right hand's ray over <paramref name="rows"/>' Marks on <paramref name="chart"/>, in the order
        /// given and back, <paramref name="times"/> times there and back, 0.2 s on each, with the ray off every Mark
        /// past the flicker gap at each turn, so each row a tooltip shows is a Skim and none a Dwell; then, if
        /// <paramref name="stop"/>, leaves the ray on nothing past the pause threshold.
        /// </summary>
        private IEnumerator SweepOver(GameObject chart, IReadOnlyList<int> rows, int times, bool stop = true)
        {
            for (var sweep = 0; sweep < 2 * times; sweep++)
            {
                foreach (var row in sweep % 2 == 0 ? rows : rows.Reverse())
                {
                    yield return Rig.AimRay(Hand.Right, MarkOn(chart, row));
                    yield return Clock.Pass(0.2);
                }

                yield return Rig.AimAtNothing(Hand.Right);
                yield return Clock.Pass(PastTheFlickerGap);
            }

            if (stop) yield return Clock.Pass(3);
        }

        /// <summary>
        /// <paramref name="count"/> of <paramref name="rows"/>, spread evenly from the leftmost of the places their
        /// Marks stand on <paramref name="chart"/> to the rightmost, as the Chart faces the User, one per place.
        /// </summary>
        private static int[] SpreadAcross(GameObject chart, IEnumerable<int> rows, int count)
        {
            var places = rows.Select(row => (Row: row, At: chart.transform.InverseTransformPoint(MarkOn(chart, row))))
                .GroupBy(mark => (Mathf.RoundToInt(mark.At.x * 1000), Mathf.RoundToInt(mark.At.y * 1000)))
                .Select(place => place.First()).OrderBy(mark => mark.At.x).ThenBy(mark => mark.At.y).ToArray();
            Assert.That(places, Has.Length.GreaterThanOrEqualTo(count), "places to spread " + count + " rows over");
            return Enumerable.Range(0, count).Select(i => places[i * (places.Length - 1) / (count - 1)].Row).ToArray();
        }

        /// <summary>
        /// Fails unless every Mark a ray touched so far was on <paramref name="chart"/>, in <paramref name="region"/>,
        /// no Dwell was recorded, and no ray is on a Mark now; gives how many touches there were, and on how many
        /// Marks.
        /// </summary>
        private (int Touches, int Marks) AssertOnlySkimmed(GameObject chart, ICollection<int> region)
        {
            var touched = Events().OfType<MarkHoverStarted>().ToArray();
            Assert.That(touched.Select(t => t.Chart).Distinct(), Is.EqualTo(new[] { chart.name }),
                "the Charts touched");
            Assert.That(touched.Select(t => t.RowIndex).Where(row => !region.Contains(row)), Is.Empty,
                "rows touched outside the Reference Region");
            Assert.That(Events().OfType<MarkHoverEnded>().Count(), Is.EqualTo(touched.Length), "touches ended");
            var attention = Path.Combine(SessionFolder, "attention.jsonl");
            Assert.That(File.Exists(attention) ? ReadShared(attention) : "", Does.Not.Contain("\"type\":\"dwell\""),
                "a sweep settled on a Mark");
            return (touched.Length, touched.Select(t => t.RowIndex).Distinct().Count());
        }

        /// <summary>
        /// Fails unless the request written to <paramref name="written"/> shows, as the model gets it, only Skims, on
        /// <paramref name="chart"/>'s rows in <paramref name="region"/>, the Reference Region, no Dwell, no row under
        /// the ray, and a single Chart Visit, to <paramref name="chart"/>; and unless each Skim carries a row whose
        /// values of <paramref name="chart"/>'s <paramref name="positionFields"/> are those of one of the Reference
        /// Region's rows in the shuffled CSV, so the values that place its Mark, which the prompt shows, place it among
        /// the Reference Region's Marks (#109).
        /// </summary>
        private void AssertTheRequestShowsOnlySkimsPlacedInTheReferenceRegion(string written, GameObject chart,
            ICollection<int> region, params string[] positionFields)
        {
            Assert.That(Json.TryParse(File.ReadAllText(Path.Combine(written, "moment.json")), out var request,
                out var error), Is.True, error);
            var space = request.Member("space");
            var history = space.Member("attention_history");
            Assert.That(history.Member("dwells").Items, Is.Empty, "Dwells in the request");
            Assert.That(space.Member("view").Member("rows_under_ray").Items, Is.Empty, "rows under the ray, pausing");
            var visits = history.Member("chart_visits").Items;
            Assert.That(visits.Select(v => v.Member("chart").Text), Is.EqualTo(new[] { chart.name }), "Chart Visits");
            var skims = visits.SelectMany(v => v.Member("skims").Items).ToArray();
            Assert.That(skims, Is.Not.Empty, "Skims in the request");
            Assert.That(skims.Select(s => s.Member("chart").Text).Distinct(), Is.EqualTo(new[] { chart.name }));
            Assert.That(skims.Select(s => (int)s.Member("row_index").Number).Where(row => !region.Contains(row)),
                Is.Empty, "Skims outside the Reference Region");

            Assert.That(skims.Where(s => positionFields.Any(field => s.Member("row")?.Member(field) == null))
                .Select(s => (int)s.Member("row_index").Number), Is.Empty, "Skims without the values that place them");
            // As the Space reads the CSV, in single precision: "4.6" there is "4.59999990463257" in a Skim's row.
            string Place(Func<string, string> valueOf) => string.Join(", ", positionFields.Select(field => field + " " +
                float.Parse(valueOf(field), System.Globalization.CultureInfo.InvariantCulture)
                    .ToString("R", System.Globalization.CultureInfo.InvariantCulture)));
            var rows = Rows();
            var inRegion = new HashSet<string>(region.Select(row => Place(field => rows[row][field])));
            Assert.That(skims.Select(s => Place(field => s.Member("row").Member(field).Text))
                .Where(place => !inRegion.Contains(place)), Is.Empty, "Skims placed outside the Reference Region");
        }

        /// <summary>
        /// The rows, by their index in the Space, of the shuffled copy of the Dataset whose <paramref name="field"/>
        /// is <paramref name="value"/>: found offline, from the CSV, as ADR 0005 allows for a Reference Region.
        /// </summary>
        private int[] RowsWhere(string field, string value) => RowsWhere(row => row[field] == value);

        /// <summary>
        /// The moves, by row <c>Id</c>, that clear the squares within <paramref name="margin"/> squares of
        /// <paramref name="group"/>'s on the sepal heatmap of every other row of <paramref name="rows"/>, Iris's
        /// shuffled, for a minimal pair's member whose swept Marks stand apart (#132). The heatmap's axes are ordinal:
        /// each SepalLengthCm the rows hold is a column of squares, each SepalWidthCm a line, in order. Each row in the
        /// margin moves along its column, its SepalWidthCm changed and nothing else, to the nearest width more than
        /// <paramref name="margin"/> lines from the group's at which its column already holds a row, or, with none,
        /// the nearest such width at all, the lower first on a tie.
        /// </summary>
        private static Dictionary<string, string> ClearedAround(IReadOnlyDictionary<string, string>[] rows,
            ICollection<int> group, int margin)
        {
            var lengths = rows.Select(row => row["SepalLengthCm"]).Distinct().OrderBy(Cm).ToList();
            var widths = rows.Select(row => row["SepalWidthCm"]).Distinct().OrderBy(Cm).ToList();
            int Column(int row) => lengths.IndexOf(rows[row]["SepalLengthCm"]);
            int Line(int row) => widths.IndexOf(rows[row]["SepalWidthCm"]);
            var (left, right) = (group.Min(Column) - margin, group.Max(Column) + margin);
            var (low, high) = (group.Min(Line) - margin, group.Max(Line) + margin);
            var outside = Enumerable.Range(0, widths.Count).Where(line => line < low || line > high).ToArray();
            var moves = new Dictionary<string, string>();
            for (var row = 0; row < rows.Length; row++)
            {
                if (group.Contains(row) || Column(row) < left || Column(row) > right || Line(row) < low ||
                    Line(row) > high)
                    continue;
                var column = rows[row]["SepalLengthCm"];
                var held = outside.Where(line => rows.Any(r => r["SepalLengthCm"] == column &&
                                                               r["SepalWidthCm"] == widths[line])).ToArray();
                var at = Line(row);
                moves[rows[row]["Id"]] = widths[(held.Length > 0 ? held : outside)
                    .OrderBy(line => Math.Abs(line - at)).ThenBy(line => line).First()];
            }

            return moves;
        }

        /// <summary>
        /// The moves, by row <c>Id</c>, that clear the space around <paramref name="group"/>'s Marks on the front of
        /// the 3D scatter of every other row of <paramref name="rows"/>, Iris's shuffled, for a minimal pair's member
        /// whose swept Marks stand apart (#134). The front shows PetalLengthCm across and PetalWidthCm up, each axis
        /// quantitative, from 0 to the most any row holds, and Iris's values are in tenths of a centimetre: 0.1 cm of
        /// length is less than a Mark's size across, and 0.1 cm of width two Marks' sizes up. So every row within
        /// 0.3 cm of length and 0.1 cm of width of the group's rectangle of values, which may be near its Marks by
        /// <see cref="MarkStructure"/>'s rule, moves up or down, its PetalWidthCm changed and nothing else, to the
        /// nearest width beyond that, 0.2 cm or more from the group's, at which a row of its PetalLengthCm already
        /// stands, or, with none, the nearest such width at all, the lower first on a tie; never past the widest any
        /// row holds, so neither axis changes and no Mark but the moved rows' moves.
        /// </summary>
        private static Dictionary<string, string> ClearedAroundOnTheScatter(IReadOnlyDictionary<string, string>[] rows,
            ICollection<int> group)
        {
            int Tenths(int row, string field) => (int)Math.Round(Cm(rows[row][field]) * 10);
            int Length(int row) => Tenths(row, "PetalLengthCm");
            int Width(int row) => Tenths(row, "PetalWidthCm");
            var (left, right) = (group.Min(Length) - 3, group.Max(Length) + 3);
            var (low, high) = (group.Min(Width) - 1, group.Max(Width) + 1);
            var widest = Enumerable.Range(0, rows.Length).Max(Width);
            var outside = Enumerable.Range(0, widest + 1).Where(width => width < low || width > high).ToArray();
            var moves = new Dictionary<string, string>();
            for (var row = 0; row < rows.Length; row++)
            {
                if (group.Contains(row) || Length(row) < left || Length(row) > right || Width(row) < low ||
                    Width(row) > high)
                    continue;
                var length = Length(row);
                var held = outside.Where(width => Enumerable.Range(0, rows.Length)
                    .Any(r => Length(r) == length && Width(r) == width)).ToArray();
                var at = Width(row);
                var to = (held.Length > 0 ? held : outside).OrderBy(width => Math.Abs(width - at))
                    .ThenBy(width => width).First();
                moves[rows[row]["Id"]] = (to / 10.0).ToString("0.0", System.Globalization.CultureInfo.InvariantCulture);
            }

            return moves;
        }

        /// <summary>The rows, by their index in the Space, of the shuffled copy of the Dataset that hold.</summary>
        private int[] RowsWhere(Func<IReadOnlyDictionary<string, string>, bool> holds) =>
            Rows().Select((values, row) => (Row: row, Values: values)).Where(row => holds(row.Values))
                .Select(row => row.Row).ToArray();

        /// <summary>
        /// The shuffled copy of the Dataset's rows, in the order of the Space's, each its values by field; read
        /// offline, as the agent never reads the CSV (ADR 0005). Iris's and <c>cars</c>' values hold no commas.
        /// </summary>
        private IReadOnlyDictionary<string, string>[] Rows()
        {
            Assert.That(_shuffledData, Is.Not.Null, "the Space opened from a shuffled copy of the Dataset");
            var lines = File.ReadAllLines(Path.Combine(_shuffledData, _dataset + ".csv"))
                .Where(line => line.Length > 0).ToArray();
            var header = lines[0].Split(',');
            return lines.Skip(1).Select(line => (IReadOnlyDictionary<string, string>)header
                    .Zip(line.Split(','), (name, value) => (name, value)).ToDictionary(p => p.name, p => p.value))
                .ToArray();
        }

        /// <summary>Nothing done past the Chart Visit's start on the faced Chart, until the first moment.</summary>
        private IEnumerator JustStarted()
        {
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
        }

        // ---- Writing a case ----

        /// <summary>
        /// Waits for <paramref name="moment"/>'s request to be posted and answered, and its capture and projections
        /// saved, then writes it to <c><paramref name="folder"/>/<paramref name="name"/></c>: <c>moment.json</c>, the
        /// request as posted, with <c>captures.recent</c> added when its Attention History visited Charts besides the
        /// faced one (<see cref="RecentImages"/>), and every image it names, at the paths it names them by, copied from
        /// the session folder; <c>case.json</c>, its label, its behaviour, the seed the Dataset's rows were shuffled
        /// by, and, on an <c>offer</c> case, the <paramref name="expectedFields"/> its intent should name, and on a
        /// cluster case its <paramref name="referenceRegion"/>, the Marks of the rows whose field holds that value;
        /// beside its label, its Mark structure, <c>mark_structure</c>: where the Marks of the rows its request names
        /// as Skims and Dwells on the faced Chart in the current Chart Visit (<see cref="AttendedRows"/>) stand among
        /// the Chart's other Marks, by <see cref="MarkStructure"/> on its saved Marks, <c>apart</c> or <c>among</c>,
        /// or null when the rule gives neither or the request names no such rows (#143), never put in the request;
        /// the faced Chart's Marks and its front Chart Projection as a PNG, which the request never names
        /// (<see cref="WriteMarksAndFrontPng"/>); and every Chart's front, side and top Chart Projections, which the
        /// request names only in part, so a step replayed in the eval can look at whatever the live agent could
        /// (<see cref="EveryChartsViews"/>, #210). A case already written keeps its <c>moment.json</c> and every image
        /// it holds, byte for byte, gaining only the views it lacks, so its results stay comparable with earlier runs
        /// (#131): posted again, its request differs at least in its <c>moment.utc</c>, the wall-clock time, and its images may differ by a few pixels;
        /// its front Chart Projection rendered now must be the kept one's, so the Marks fit it
        /// (<see cref="AssertTheFrontChartProjectionIsTheKeptOne"/>). Deleting its folder writes it anew. The Space
        /// must have opened from a shuffled copy (<see cref="OpenShuffled"/>).
        /// </summary>
        /// <remarks>
        /// A minimal pair's member (#132) also records, in <c>case.json</c>, its <paramref name="pair"/>'s name, its
        /// expected structure, <c>apart</c> or <c>among</c>, decided from its saved Marks by
        /// <see cref="MarkStructure"/>, which must give one, the rows its sweep went over, and the rows moved in its
        /// Dataset after the shuffle, if any, and in which field (<see cref="_modification"/>). Written anew, its
        /// request takes <paramref name="utc"/> as its <c>moment.utc</c>, when given, so a pair's two requests, posted
        /// at two wall-clock times, are the same text: the prompt never shows it.
        /// </remarks>
        private IEnumerator WriteCase(string folder, string name, string label, string behaviour,
            HelpNeededMoment moment, string[] expectedFields = null,
            (string Field, string Value)? referenceRegion = null, (string Name, int[] SweptRows)? pair = null,
            string utc = null)
        {
            Assert.That(_shuffledData, Is.Not.Null, "a case is written only from a shuffled copy of the Dataset");
            Assert.That(expectedFields != null, Is.EqualTo(label == "offer"),
                "the fields expected, given for an offer case and only for one");
            var id = moment.Id;
            yield return WaitFor(() => Events().OfType<AgentResponse>().Any(r => r.Id == id));
            var posted = _sidecar.Moments.SingleOrDefault(m => m.StartsWith("{\"moment\":{\"id\":\"" + id + "\"",
                StringComparison.Ordinal));
            Assert.That(posted, Is.Not.Null, id + " wasn't posted: " + string.Join(", ",
                Moments().Select(m => m.Id + " " + m.Kind)) + "; " + string.Join(", ",
                Events().OfType<CardSuppressed>().Select(s => s.Moment + " " + s.Reason)));
            Assert.That(Json.TryParse(posted, out var request, out var error), Is.True, error);
            var recent = RecentImages(request, out var projectionsSaved);
            var views = EveryChartsViews(request, projectionsSaved);
            yield return CapturesSaved();
            Assert.That(projectionsSaved.All(saved => saved.IsCompleted && saved.Result), Is.True,
                "the other Charts' front Chart Projections, and every Chart's views, saved");

            var captures = request.Member("captures");
            Assert.That(request.Members.Last().Key, Is.EqualTo("captures"), "the request ends with its captures");
            Assert.That(captures.Member("recent"), Is.Null, "the Space sends no captures.recent");
            Assert.That(captures.Member("projections").Items, Has.Count.EqualTo(2),
                "the faced Chart's front and side projections " + id + " names");
            var written = Path.Combine(folder, name);
            var requestFile = Path.Combine(written, "moment.json");
            var kept = File.Exists(requestFile);
            // The View Capture and the faced Chart's front and side, as posted, then the recent images.
            string[] files;
            if (kept)
            {
                Assert.That(Json.TryParse(File.ReadAllText(requestFile), out var keptRequest, out var keptError),
                    Is.True, requestFile + ": " + keptError);
                AssertTheFrontChartProjectionIsTheKeptOne(written, keptRequest, request);
                request = keptRequest;
                files = ImagesNamed(request).ToArray();
            }
            else
            {
                var asWritten = recent.Count == 0
                    ? posted
                    : posted.Substring(0, posted.Length - 2) + ",\"recent\":" + Json.List(recent).Write() + "}}";
                if (utc != null) asWritten = WithUtc(asWritten, utc);
                if (Directory.Exists(written)) Directory.Delete(written, true);
                Directory.CreateDirectory(written);
                File.WriteAllText(requestFile, asWritten, new UTF8Encoding(false));
                files = ImagesNamed(request).Concat(recent.Select(r => r.Member("file").Text)).ToArray();
                foreach (var file in files)
                {
                    var to = Path.Combine(written, file);
                    Directory.CreateDirectory(Path.GetDirectoryName(to));
                    File.Copy(Path.Combine(SessionFolder, file), to);
                }
            }

            // Those the case already holds stay as they are, the images its request names among them.
            foreach (var view in views.Where(view => !File.Exists(Path.Combine(written, view))))
                File.Copy(Path.Combine(SessionFolder, view), Path.Combine(written, view));
            WriteMarksAndFrontPng(written, request);
            var marks = JsonUtility.FromJson<CaseMarks>(File.ReadAllText(Path.Combine(written, MarksFile))).marks;
            var attended = AttendedRows(request);
            var about = new List<(string, Json)>
            {
                ("label", Json.Of(label)),
                ("mark_structure", Json.Of(attended.Count == 0 ? null : MarkStructure.Of(marks, attended))),
                ("behaviour", Json.Of(behaviour)), ("rows_shuffled_by_seed", Json.Of(ShuffleSeed)),
            };
            if (expectedFields != null)
                about.Add(("expected_fields", Json.List(expectedFields.Select(field => Json.Of(field)))));
            if (referenceRegion is { } region)
            {
                var rows = RowsWhere(region.Field, region.Value);
                Assert.That(rows, Is.Not.Empty,
                    "the Reference Region's rows, where " + region.Field + " is " + region.Value);
                about.Add(("reference_region", Json.Object(("field", Json.Of(region.Field)),
                    ("value", Json.Of(region.Value)), ("marks", Json.Of(MarksFile)),
                    ("rows", Json.List(rows.Select(row => Json.Of(row)))))));
            }

            if (pair is { } member)
            {
                var structure = MarkStructure.Of(marks, member.SweptRows);
                Assert.That(structure, Is.Not.Null, name + "'s swept Marks stand neither apart from the rest nor " +
                                                    "among them");
                about.Add(("pair", Json.Of(member.Name)));
                about.Add(("expected_structure", Json.Of(structure)));
                about.Add(("swept_rows", Json.List(member.SweptRows.Select(row => Json.Of(row)))));
                var modification = Json.Null();
                if (_modification is { } moved)
                    modification = Json.Object(("field", Json.Of(moved.Field)), ("moved", Json.List(moved.Moved
                        .Select(m => Json.Object(("row", Json.Of(m.Row)), ("id", Json.Of(m.Id)),
                            ("from", Json.Of(m.From)), ("to", Json.Of(m.To)))))));
                about.Add(("modification", modification));
            }

            File.WriteAllText(Path.Combine(written, "case.json"), Json.Object(about.ToArray()).Write(),
                new UTF8Encoding(false));

            Debug.Log("Offer eval case " + name + " (" + label + "): " + id + " " +
                      HelpNeededMoment.NameOf(moment.Kind) + " at " + moment.SessionTime + " s, facing " +
                      moment.FacedChart + ", " + string.Join(", ", files) +
                      (kept ? ", its request and images kept as they were." : "."));
        }

        /// <summary>
        /// <paramref name="request"/>'s text with its <c>moment.utc</c>, the wall-clock time, <paramref name="utc"/>.
        /// </summary>
        private static string WithUtc(string request, string utc)
        {
            var at = Regex.Match(request, "\"utc\":\"[^\"]*\"");
            Assert.That(at.Success, Is.True, "the request's moment.utc");
            return request.Substring(0, at.Index) + "\"utc\":\"" + utc + "\"" + request.Substring(at.Index + at.Length);
        }

        /// <summary>
        /// <paramref name="request"/>'s text with every image file it names, a JPEG or PNG, set aside: each name
        /// emptied, so two requests that differ only in their images' files are the same text (#132).
        /// </summary>
        private static string ImageFilesSetAside(string request) =>
            Regex.Replace(request, "\"[^\"]*\\.(jpg|png)\"", "\"\"");

        /// <summary><paramref name="request"/>'s text with its <c>moment.utc</c>, the wall-clock time, empty.</summary>
        private static string UtcSetAside(string request) => WithUtc(request, "");

        /// <summary>
        /// The images <paramref name="request"/> names: its View Capture, the faced Chart's front and side
        /// projections, and its recent images, if any.
        /// </summary>
        private static IEnumerable<string> ImagesNamed(Json request)
        {
            var captures = request.Member("captures");
            return new[] { captures.Member("view").Text }
                .Concat(captures.Member("projections").Items.Select(p => p.Member("file").Text))
                .Concat((captures.Member("recent")?.Items ?? Array.Empty<Json>()).Select(r => r.Member("file").Text));
        }

        /// <summary>
        /// The rows <paramref name="request"/> names as Skims or Dwells on the faced Chart in the current Chart Visit,
        /// the one not yet ended: the rows whose Marks the User's tooltip showed there (ADR 0005), as the eval's
        /// Attention Picture draws them (<c>attended_rows</c> in agent/sidecar/tests/attention_pictures.py). None
        /// when the User faces no Chart or no Chart Visit is under way.
        /// </summary>
        private static HashSet<int> AttendedRows(Json request)
        {
            var space = request.Member("space");
            var tag = space.Member("view").Member("faced_chart")?.Text;
            var faced = space.Member("charts").Items.FirstOrDefault(chart => chart.Member("tag").Text == tag)
                ?.Member("spec").Text;
            var history = space.Member("attention_history");
            var current = history.Member("chart_visits").Items
                .FirstOrDefault(visit => visit.Member("end").Type == Json.Kind.Null);
            if (faced == null || current == null) return new HashSet<int>();
            var skims = current.Member("skims").Items.Where(skim => skim.Member("chart").Text == faced);
            var dwells = history.Member("dwells").Items.Where(dwell =>
                dwell.Member("chart").Text == faced && dwell.Member("chart_visit").Text == current.Member("id").Text);
            return new HashSet<int>(skims.Concat(dwells).Select(row => (int)row.Member("row_index").Number));
        }

        /// <summary>
        /// Fails unless the case in <paramref name="written"/>, whose request is <paramref name="kept"/>, faces the
        /// Chart <paramref name="posted"/> faces, and its front Chart Projection is the one the Space rendered for
        /// <paramref name="posted"/>, every pixel within <see cref="CapturePixels.Tolerance"/>, so the Marks'
        /// rectangles, measured now, fit the kept image. Rendered again, a projection can differ by a little: the
        /// bars' text, drawn after other Spaces in the same run, differs by up to 28 in a few dozen pixels.
        /// </summary>
        private void AssertTheFrontChartProjectionIsTheKeptOne(string written, Json kept, Json posted)
        {
            string Front(Json request) => request.Member("captures").Member("projections").Items
                .Single(p => p.Member("side").Text == "front").Member("file").Text;
            const string anew = "; delete the case's folder to write it anew";
            Assert.That(kept.Member("moment").Member("chart").Text,
                Is.EqualTo(posted.Member("moment").Member("chart").Text), "the faced Chart" + anew);
            Assert.That(Front(kept), Is.EqualTo(Front(posted)), "the front Chart Projection" + anew);
            var then = CapturePixels.Load(Path.Combine(written, Front(kept)));
            var now = CapturePixels.Load(Path.Combine(SessionFolder, Front(posted)));
            Assert.That((now.Width, now.Height), Is.EqualTo((then.Width, then.Height)),
                "the front Chart Projection's size" + anew);
            var differing = 0;
            for (var y = 0; y < then.Height; y++)
            for (var x = 0; x < then.Width; x++)
                if (!CapturePixels.Matches(now.At(x, y), then.At(x, y))) differing++;
            Assert.That(differing, Is.Zero, "pixels of the front Chart Projection rendered now unlike the kept one's" +
                                            anew);
        }

        /// <summary>
        /// Writes beside the request in <paramref name="written"/>, <paramref name="request"/>, the faced Chart's
        /// Marks, as <see cref="MarksFile"/> (<see cref="FacedChartsMarks"/>), and its front Chart Projection, the JPEG
        /// the request names, as a PNG (<see cref="FrontPngFile"/>); fails unless both are there.
        /// </summary>
        private static void WriteMarksAndFrontPng(string written, Json request)
        {
            var marks = FacedChartsMarks(request);
            File.WriteAllText(Path.Combine(written, MarksFile), JsonUtility.ToJson(marks, true),
                new UTF8Encoding(false));
            File.WriteAllBytes(Path.Combine(written, FrontPngFile), AsPng(Path.Combine(written, marks.projection)));
            foreach (var file in new[] { MarksFile, FrontPngFile })
                Assert.That(File.Exists(Path.Combine(written, file)), Is.True, written + " holds no " + file);
        }

        /// <summary>
        /// The file beside a case's request that holds the faced Chart's Marks (<see cref="CaseMarks"/>), never named
        /// in the request; the sidecar never names it (agent/scoring/tests/test_agent_never_reads_them.py).
        /// </summary>
        private const string MarksFile = "marks.json";

        /// <summary>
        /// The file beside a case's request that holds its front Chart Projection, the JPEG the request names, decoded
        /// and saved as a PNG, so the eval can draw on it with Python's standard library, which reads no JPEG: a
        /// cluster case's reference picture (#106), and any case's Attention Picture (#131). Its pixels are the JPEG's,
        /// so the Marks' rectangles fit it. The request never names it, and the sidecar never names it
        /// (agent/scoring/tests/test_agent_never_reads_them.py).
        /// </summary>
        private const string FrontPngFile = "front-projection.png";

        /// <summary>The JPEG at <paramref name="jpeg"/>, decoded, as a PNG.</summary>
        private static byte[] AsPng(string jpeg)
        {
            var texture = new Texture2D(2, 2);
            try
            {
                Assert.That(texture.LoadImage(File.ReadAllBytes(jpeg)), Is.True, jpeg + " isn't an image");
                return texture.EncodeToPNG();
            }
            finally
            {
                UnityEngine.Object.Destroy(texture);
            }
        }

        /// <summary>
        /// The faced Chart's Marks, as <paramref name="request"/>'s front Chart Projection of it shows them: each with
        /// the rectangle its own box covers in that image, as the Chart stands now, cut to the image.
        /// </summary>
        private static CaseMarks FacedChartsMarks(Json request)
        {
            var tag = request.Member("moment").Member("chart").Text;
            var spec = request.Member("space").Member("charts").Items
                .Single(chart => chart.Member("tag").Text == tag).Member("spec").Text;
            var front = request.Member("captures").Member("projections").Items
                .Single(p => p.Member("side").Text == "front").Member("file").Text;
            var chart = ChartsLeftToRight().Single(c => c.name == spec);
            var projections = UnityEngine.Object.FindObjectOfType<ChartProjections>();
            var frame = projections.FrameMatrix(tag, ProjectionSide.Front);
            var size = projections.ImageSize(tag, ProjectionSide.Front);
            return new CaseMarks
            {
                spec = spec,
                chart = tag,
                projection = front,
                width = size.x,
                height = size.y,
                marks = Enumerable.Range(0, Dxr.Charts.MarkCount(chart)).Select(row =>
                {
                    var renderer = Dxr.Charts.MarkFor(chart, row).GetComponent<Renderer>();
                    // Clip space, x and y from -1 to 1 left to right and bottom to top, to pixels from the top-left.
                    var pixels = CaptureFrame.Corners(renderer.localBounds)
                        .Select(c => frame.MultiplyPoint(renderer.transform.TransformPoint(c)))
                        .Select(c => new Vector2((c.x + 1) / 2 * size.x, (1 - c.y) / 2 * size.y)).ToArray();
                    return PointingCases.MarkOf(chart, row, Rect.MinMaxRect(
                        Mathf.Clamp(pixels.Min(p => p.x), 0, size.x), Mathf.Clamp(pixels.Min(p => p.y), 0, size.y),
                        Mathf.Clamp(pixels.Max(p => p.x), 0, size.x), Mathf.Clamp(pixels.Max(p => p.y), 0, size.y)));
                }).ToArray(),
            };
        }

        /// <summary>
        /// The images image sets E and F add for <paramref name="request"/> (#99), as its <c>captures.recent</c> lists
        /// them: for each Chart its Attention History visited besides the faced one, in the order of their latest Chart
        /// Visits, the Chart's front Chart Projection, then the View Capture that Chart Visit names. None when the User
        /// visited only the faced Chart. The live Space renders only the faced Chart's projections, so this asks it
        /// for the others' fronts (<see cref="ChartProjections.Take"/>), which it renders and saves in the session
        /// folder as it does its own; <paramref name="saved"/> completes as each is saved.
        /// </summary>
        private static List<Json> RecentImages(Json request, out List<Task<bool>> saved)
        {
            var faced = request.Member("moment").Member("chart").Text;
            var space = request.Member("space");
            var tags = space.Member("charts").Items
                .ToDictionary(chart => chart.Member("spec").Text, chart => chart.Member("tag").Text);
            var latestVisits = space.Member("attention_history").Member("chart_visits").Items
                .Select((visit, at) => (Tag: tags[visit.Member("chart").Text], Visit: visit, At: at))
                .Where(visit => visit.Tag != faced)
                .GroupBy(visit => visit.Tag).Select(visits => visits.Last()).OrderBy(visit => visit.At);

            var projections = UnityEngine.Object.FindObjectOfType<ChartProjections>();
            var recent = new List<Json>();
            saved = new List<Task<bool>>();
            foreach (var (tag, visit, _) in latestVisits)
            {
                recent.Add(projections.Take(tag, ProjectionSide.Front, out var projectionSaved).ToJson());
                saved.Add(projectionSaved);
                var capture = visit.Member("capture")?.Text;
                if (capture != null)
                    recent.Add(Json.Object(("chart", Json.Of(tag)), ("chart_visit", visit.Member("id")),
                        ("file", Json.Of(capture))));
            }

            return recent;
        }

        /// <summary>
        /// Every Chart Projection the live agent's steps could look at for <paramref name="request"/>: each of its
        /// Charts' front, side and top (#210), as files named as the session folder holds them. Asks the Space for
        /// each (<see cref="ChartProjections.Take"/>), which renders those not yet rendered and saves them in the
        /// session folder; adds to <paramref name="saved"/> a task for each that completes once it's saved.
        /// </summary>
        private static List<string> EveryChartsViews(Json request, List<Task<bool>> saved)
        {
            var projections = UnityEngine.Object.FindObjectOfType<ChartProjections>();
            var views = new List<string>();
            foreach (var chart in request.Member("space").Member("charts").Items)
            foreach (var side in new[] { ProjectionSide.Front, ProjectionSide.Side, ProjectionSide.Top })
            {
                views.Add(projections.Take(chart.Member("tag").Text, side, out var viewSaved).File);
                saved.Add(viewSaved);
            }

            return views;
        }
    }

    /// <summary>
    /// The faced Chart's Marks as an offer eval case holds them, in <c>marks.json</c> beside its request, which never
    /// names it (#104, #131): each as a pointing case holds it (<see cref="PointingMark"/>), with the rectangle it
    /// covers in the case's front Chart Projection of the Chart. A cluster case's <c>case.json</c> says which rows are
    /// its Reference Region. Only the eval's offline scoring and report read it, never the agent (ADR 0005).
    /// </summary>
    [Serializable]
    public sealed class CaseMarks
    {
        /// <summary>The faced Chart's Spec file.</summary>
        public string spec;

        /// <summary>The faced Chart's tag in the request.</summary>
        public string chart;

        /// <summary>The front Chart Projection the rectangles are in, as the request names it.</summary>
        public string projection;

        /// <summary>The size of that image, in pixels.</summary>
        public int width;

        public int height;

        /// <summary>Every Mark the Chart draws, by row.</summary>
        public PointingMark[] marks;
    }
}
