using System.IO;
using NUnit.Framework;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// What the frame-time regression tests report from a run's frame times, and when they call it a regression
    /// against the stored baseline. Plain tests, in the default PlayMode run.
    /// </summary>
    public class FrameTimeTests
    {
        [Test]
        public void ARunsFrameTimes_ReportTheirMedianAndWorst_AndTheCaptureFramesApart()
        {
            var run = new FrameTimes(new[] { 3.0, 1.0, 2.0, 10.0, 12.0, 4.0 }, new[] { 10.0, 12.0 });

            Assert.That((run.Frames, run.Median, run.Worst), Is.EqualTo((6, 3.5, 12.0)));
            Assert.That((run.CaptureFrames, run.CaptureMedian, run.CaptureWorst), Is.EqualTo((2, 11.0, 12.0)));
        }

        // A baseline of a 4 ms median and 20 ms capture frames, on a machine whose calibrations took 10 ms on the CPU
        // and 2 ms on the GPU; a margin of half again plus 1 ms on the median, and half again plus 5 ms on capture
        // frames.
        private static readonly FrameTimeBaseline Baseline = new FrameTimeBaseline
        {
            condition = "none", median_ms = 4, capture_median_ms = 20, cpu_calibration_ms = 10,
            gpu_calibration_ms = 2,
        };

        private static readonly FrameTimeCalibration AsFast = new FrameTimeCalibration(10, 2);

        private static readonly FrameTimeMargins Margins = new FrameTimeMargins(0.5, 1, 5);

        private static FrameTimes Run(double median, double captureMedian) =>
            new FrameTimes(new[] { median, median, captureMedian }, new[] { captureMedian });

        [Test]
        public void RefreshingOneConditionsBaseline_ReplacesItsEntry_AndKeepsTheOthers()
        {
            var file = Path.Combine(Path.GetTempPath(), Path.GetRandomFileName());
            try
            {
                Assert.That(FrameTimeBaselines.Read(file).For("none"), Is.Null, "a baseline before any was stored");
                FrameTimeBaselines.Read(file).With(Baseline).Write(file);
                var proactive = new FrameTimeBaseline
                {
                    condition = "proactive", median_ms = 5, capture_median_ms = 25, cpu_calibration_ms = 10,
                    gpu_calibration_ms = 2,
                };
                FrameTimeBaselines.Read(file).With(proactive).Write(file);
                var none = new FrameTimeBaseline
                {
                    condition = "none", median_ms = 3.5, capture_median_ms = 18.25, cpu_calibration_ms = 9,
                    gpu_calibration_ms = 1.5,
                };
                FrameTimeBaselines.Read(file).With(none).Write(file);

                var stored = FrameTimeBaselines.Read(file);
                Assert.That(Entry(stored.For("none")), Is.EqualTo(("none", 3.5, 18.25, 9.0, 1.5)));
                Assert.That(Entry(stored.For("proactive")), Is.EqualTo(("proactive", 5.0, 25.0, 10.0, 2.0)));
            }
            finally
            {
                File.Delete(file);
            }
        }

        private static (string, double, double, double, double) Entry(FrameTimeBaseline b) =>
            (b.condition, b.median_ms, b.capture_median_ms, b.cpu_calibration_ms, b.gpu_calibration_ms);

        [Test]
        public void ARunWithinTheMarginsOfTheBaseline_IsNoRegression()
        {
            // Limits of 4 x 1.5 + 1 = 7 ms and 20 x 1.5 + 5 = 35 ms.
            Assert.That(FrameTimeCheck.Regressions(Run(7, 35), AsFast, Baseline, Margins), Is.Empty);
        }

        [Test]
        public void AMedianPastItsMargin_IsARegression_NamingTheMedianItsBaselineAndLimit()
        {
            Assert.That(FrameTimeCheck.Regressions(Run(7.1, 35), AsFast, Baseline, Margins), Is.EqualTo(new[]
            {
                "median frame time 7.10 ms is over its limit of 7.00 ms (baseline 4.00 ms)",
            }));
        }

        [Test]
        public void ACaptureFrameMedianPastItsMargin_IsARegression()
        {
            Assert.That(FrameTimeCheck.Regressions(Run(7, 36), AsFast, Baseline, Margins), Is.EqualTo(new[]
            {
                "median capture frame time 36.00 ms is over its limit of 35.00 ms (baseline 20.00 ms)",
            }));
        }

        [Test]
        public void OnACpuSlowerThanTheBaselines_BothLimitsGrowWithIt()
        {
            // The CPU's calibration took twice as long: limits of 4 x 2 x 1.5 + 1 = 13 ms and 20 x 2 x 1.5 + 5 = 65 ms.
            var slower = new FrameTimeCalibration(20, 2);
            Assert.That(FrameTimeCheck.Regressions(Run(13, 65), slower, Baseline, Margins), Is.Empty);
            Assert.That(FrameTimeCheck.Regressions(Run(13.1, 65.1), slower, Baseline, Margins), Has.Length.EqualTo(2));
        }

        [Test]
        public void OnAGpuSlowerThanTheBaselines_OnlyTheCaptureFramesLimitGrowsWithIt()
        {
            // A capture waits for the GPU; other frames, in batch mode, don't. The GPU's calibration took three times
            // as long: a capture frame limit of 20 x 3 x 1.5 + 5 = 95 ms, the median's still 7 ms.
            var slower = new FrameTimeCalibration(10, 6);
            Assert.That(FrameTimeCheck.Regressions(Run(7, 95), slower, Baseline, Margins), Is.Empty);
            Assert.That(FrameTimeCheck.Regressions(Run(7.1, 95.1), slower, Baseline, Margins), Has.Length.EqualTo(2));
        }

        [Test]
        public void OnAMachineFasterThanTheBaselines_TheLimitsStayAsTheBaselineSetThem()
        {
            var faster = new FrameTimeCalibration(5, 1);
            Assert.That(FrameTimeCheck.Regressions(Run(7, 35), faster, Baseline, Margins), Is.Empty);
            Assert.That(FrameTimeCheck.Regressions(Run(7.1, 35.1), faster, Baseline, Margins), Has.Length.EqualTo(2));
        }
    }
}
