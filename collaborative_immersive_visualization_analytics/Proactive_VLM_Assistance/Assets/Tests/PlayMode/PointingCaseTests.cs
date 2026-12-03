using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The pointing test's cases (#78): a capture from near each Chart's front, its Chart cropped, and its Marks mapped
    /// into the crop. The default run checks that on the fixture <c>cars</c> Space; the <c>PointingTest</c> category writes
    /// the real Iris Space's to <c>Recordings/pointing-test</c>, for the eval against the model (README, "The pointing
    /// test").
    /// </summary>
    public class PointingCaseTests : RigFixture
    {
        private const string OnlyWhenAskedFor =
            "The pointing test's cases are written only when asked for, by -testCategory PointingTest";

        /// <summary>The share of a Chart's Marks that must be drawn at the place their case gives in the crop.</summary>
        private const float ShareDrawnAtTheirPlace = 0.8f;

        [SetUp]
        public void StartTheTestClock() => Clock = new HandClock();

        [UnityTest]
        public IEnumerator EachChartsCrop_IsCutFromItsCapture_AndItsMarksFallWhereItsCaseSays()
        {
            yield return Open("--dataset", "cars");
            yield return WaitFor(() => Object.FindObjectOfType<ViewCapture>() != null);
            var folder = Path.Combine(Recordings, "cases");

            foreach (var chart in ChartsLeftToRight())
            {
                PointingCase pointingCase = null;
                yield return PointingCases.Write(Rig, chart, folder, written => pointingCase = written);

                var crop = CapturePixels.Load(Path.Combine(folder, pointingCase.crop));
                var capture = CapturePixels.Load(Path.Combine(folder, pointingCase.capture));
                Assert.That(pointingCase.spec, Is.EqualTo(chart.name));
                Assert.That((crop.Width, crop.Height), Is.EqualTo((pointingCase.cropWidth, pointingCase.cropHeight)));
                Assert.That(crop.Width, Is.LessThan(capture.Width), "the crop is the whole capture across");
                foreach (var (x, y) in new[] { (0, 0), (crop.Width - 1, 0), (crop.Width / 2, crop.Height / 2),
                             (0, crop.Height - 1), (crop.Width - 1, crop.Height - 1) })
                    Assert.That(CapturePixels.Matches(crop.At(x, y),
                            capture.At(pointingCase.cropLeft + x, pointingCase.cropTop + y), 0), Is.True,
                        chart.name + "'s crop at " + (x, y));

                Assert.That(pointingCase.marks, Has.Length.EqualTo(Dxr.Charts.MarkCount(chart)));
                foreach (var mark in pointingCase.marks)
                {
                    Assert.That(mark.rect[0], Is.GreaterThanOrEqualTo(0), chart.name + " row " + mark.row);
                    Assert.That(mark.rect[1], Is.GreaterThanOrEqualTo(0), chart.name + " row " + mark.row);
                    Assert.That(mark.rect[2], Is.LessThanOrEqualTo(crop.Width), chart.name + " row " + mark.row);
                    Assert.That(mark.rect[3], Is.LessThanOrEqualTo(crop.Height), chart.name + " row " + mark.row);
                }

                // The Chart's own scatter of spheres, lit, so not quite their colour: at the place the case gives, nearly
                // every Mark is drawn. Upside down, where the same scatter leaves more background, far fewer are.
                if (chart.name != "01-horsepower-mpg.json") continue;
                Assert.That(ShareDrawn(crop, pointingCase, upsideDown: false), Is.GreaterThan(ShareDrawnAtTheirPlace));
                Assert.That(ShareDrawn(crop, pointingCase, upsideDown: true),
                    Is.LessThan(ShareDrawn(crop, pointingCase, upsideDown: false) - 0.2f));
            }
        }

        /// <summary>The share of the case's Marks whose middle in the crop isn't the Space's background.</summary>
        private static float ShareDrawn(CapturePixels crop, PointingCase pointingCase, bool upsideDown)
        {
            var drawn = 0;
            foreach (var mark in pointingCase.marks)
            {
                var y = (mark.rect[1] + mark.rect[3]) / 2;
                var x = Mathf.RoundToInt((mark.rect[0] + mark.rect[2]) / 2);
                var row = Mathf.Clamp(Mathf.RoundToInt(upsideDown ? crop.Height - y : y), 0, crop.Height - 1);
                if (!CapturePixels.Matches(crop.At(x, row), CapturePixels.Background)) drawn++;
            }

            return (float)drawn / pointingCase.marks.Length;
        }

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("PointingTest")]
        public IEnumerator TheIrisSpacesCharts_AreWrittenAsCases_ForTheEval()
        {
            var data = Path.Combine(Application.streamingAssetsPath, "DxRData");
            if (!File.Exists(Path.Combine(data, "Iris.csv")))
                Assert.Ignore("Iris.csv isn't in " + data + " (README, \"Getting the data\").");
            var folder = Path.GetFullPath(Path.Combine("Recordings", "pointing-test"));
            if (Directory.Exists(folder)) Directory.Delete(folder, true);

            yield return TestSpace.Open(data, Path.Combine(Application.streamingAssetsPath, "DxRSpecs"), Recordings, Clock,
                "--dataset", "Iris");
            yield return WaitFor(() => Object.FindObjectOfType<ViewCapture>() != null);

            var charts = ChartsLeftToRight();
            Assert.That(charts.Select(c => c.name).OrderBy(n => n), Is.EqualTo(new[]
                { "01-petals-sepals-3d.json", "02-sepal-width-bars.json", "03-sepal-density-heatmap.json" }));
            var written = new List<PointingCase>();
            foreach (var chart in charts)
                yield return PointingCases.Write(Rig, chart, folder, written.Add);

            foreach (var c in written)
                Debug.Log("Pointing case " + c.spec + ": crop " + c.cropWidth + "x" + c.cropHeight + " at (" + c.cropLeft +
                          ", " + c.cropTop + "), " + c.marks.Length + " Marks, head at (" + string.Join(", ", c.head) +
                          ").");
        }
    }
}
