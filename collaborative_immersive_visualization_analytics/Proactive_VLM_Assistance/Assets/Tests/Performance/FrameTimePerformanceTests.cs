using System;
using System.Collections;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using Unity.PerformanceTesting;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;
using Debug = UnityEngine.Debug;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Frame-time regression tests: a User turns from Chart to Chart in the Iris Space on the simulated rig, Dwelling
    /// on Marks, each Dwell captured, and every frame is timed, with the frames a capture is taken on apart. A test
    /// fails when the median frame time, or the median capture frame time, is past its margin over the stored
    /// baseline. They render, so need graphics, and are kept out of the default PlayMode run: run them by their
    /// category, <c>Performance</c> (README, "Frame-time tests").
    /// </summary>
    public class FrameTimePerformanceTests
    {
        private const string OnlyWhenAskedFor = "Frame-time tests run only when asked for, by -testCategory Performance";

        /// <summary>The stored baseline, one entry per condition.</summary>
        private static readonly string BaselineFile =
            Path.GetFullPath("Assets/Tests/Performance/Baseline~/frame-times.json");

        /// <summary>This assembly's own data, not the PlayMode suite's (<see cref="TestSpace.Fixtures"/>).</summary>
        private static readonly string IrisFixtures = Path.GetFullPath("Assets/Tests/Performance/Fixtures~");

        /// <summary>
        /// A quarter again over the baseline, plus 0.1 ms on the median frame time and 1.5 ms on the capture frames',
        /// on a machine as fast as when it was measured: the tightest that kept every run of a few back to back green.
        /// </summary>
        private static readonly FrameTimeMargins Margins = new FrameTimeMargins(0.25, 0.1, 1.5);

        /// <summary>The rows Dwelled on in each lap of the arc, the same on every Chart.</summary>
        private static readonly int[][] Rows = { new[] { 10, 60 }, new[] { 110, 35 }, new[] { 85, 135 } };

        private string _recordings;
        private SimulatedRig _rig;
        private HandClock _clock;
        private FakeSidecar _sidecar;
        private FrameTimeProbe _probe;
        private BeforeRenderInBatchMode _beforeRender;

        [SetUp]
        public void MakeRecordingsFolder_AndConnectTheRig()
        {
            _recordings = NewRecordingsFolder();
            _clock = new HandClock();
            _sidecar = null;
            // NUnit keeps this instance between tests, so a rig that fails to connect mustn't leave the last one.
            _rig = null;
            _rig = SimulatedRig.Connect();
            // So each frame draws the rays' lines, as on the headset, and the captures show them.
            _beforeRender = BeforeRenderInBatchMode.Begin();
        }

        [UnityTearDown]
        public IEnumerator CloseTheSpace_DisconnectTheRig_StopTheSidecar_AndDeleteTheRecordingsFolder()
        {
            yield return Close();
            if (_rig != null) yield return _rig.Disconnect();
            if (_beforeRender != null) _beforeRender.End();
            _sidecar?.Dispose();
            Directory.Delete(_recordings, true);
        }

        [UnityTest, Performance, Explicit(OnlyWhenAskedFor)]
        public IEnumerator TurningFromChartToChart_AndDwelling_UnderNone_StaysWithinTheBaseline()
        {
            // Three laps of the three Charts: each Visit captured at its start, and each of its two Dwells.
            yield return MeasureTheScenario(27, "none");
        }

        [UnityTest, Performance, Explicit(OnlyWhenAskedFor)]
        public IEnumerator TurningFromChartToChart_AndDwelling_UnderProactive_WithTheFakeSidecar_StaysWithinTheBaseline()
        {
            _sidecar = FakeSidecar.AsUnderProactive(moment => (null, "model_silent"), _clock);
            // A pause threshold of 1 s, so moments fall due as the User holds still on each Chart and as each Dwell
            // goes on, each captured and posted with the faced Chart's front and side Chart Projections, each Chart's
            // rendered once. The sidecar stays silent, so no Card holds the next moment back.
            yield return MeasureTheScenario(ProactiveCaptureFrames, "proactive", "--sidecar", _sidecar.Url,
                "--pause-threshold", "1");
        }

        /// <summary>
        /// The capture frames timed under <c>proactive</c>: the 27 of each Visit's start and Dwells, as under
        /// <c>none</c>; 30 of the moments' captures of the view, a pause before and after each Visit starts and as
        /// each Dwell goes on, but for a row read again, as the same rows are read on each Chart of a lap, whose
        /// moment shares its Dwell's frame; and 2 for the two Charts first faced once measuring starts, each side
        /// projection on the frame after its front's, which shares its moment's. The middle Chart's were rendered in
        /// the first Visit, which isn't measured. Measured, not derived: the scenario runs the same every time.
        /// </summary>
        private const int ProactiveCaptureFrames = 59;

        /// <summary>
        /// Opens the Iris Space under <paramref name="condition"/>, runs the scenario, timing its frames, and checks
        /// them against the baseline, or stores them as it when <c>FRAME_TIME_BASELINE</c> is <c>refresh</c>.
        /// </summary>
        /// <param name="captureFrames">How many of the frames timed the scenario takes a capture on.</param>
        private IEnumerator MeasureTheScenario(int captureFrames, string condition, params string[] args)
        {
            yield return Open(Path.Combine(IrisFixtures, "DxRData"),
                Path.GetFullPath("Assets/StreamingAssets/DxRSpecs"), _recordings, _clock,
                new[] { "--dataset", "Iris", "--condition", condition }.Concat(args).ToArray());
            yield return WaitFor(SessionStarted);
            Assert.That(SessionStarted(), "the session didn't start");
            _probe = FrameTimeProbe.Begin(_clock);
            var charts = ChartsLeftToRight();
            Assert.That(charts, Has.Length.EqualTo(3));
            var before = Calibrate();

            // A first Visit and Dwell, unmeasured, so what runs once, on the first capture or Card, has run.
            yield return Visit(charts[1], Rows[0]);
            _probe.Measuring = true;
            foreach (var lap in Rows)
            foreach (var chart in new[] { charts[2], charts[0], charts[1] })
                yield return Visit(chart, lap);
            _probe.Measuring = false;
            // The slower of the two, so a machine busy during either half of the run is given its due.
            var after = Calibrate();
            var calibration = new FrameTimeCalibration(Math.Max(before.CpuMs, after.CpuMs),
                Math.Max(before.GpuMs, after.GpuMs));

            Assert.That(_probe.CaptureFrames.Count, Is.EqualTo(captureFrames), "capture frames timed");
            var run = new FrameTimes(_probe.Frames, _probe.CaptureFrames);
            Report(condition, run, calibration);
            var measured = new FrameTimeBaseline
            {
                condition = condition, median_ms = Math.Round(run.Median, 3),
                capture_median_ms = Math.Round(run.CaptureMedian, 3),
                cpu_calibration_ms = Math.Round(calibration.CpuMs, 3),
                gpu_calibration_ms = Math.Round(calibration.GpuMs, 3),
            };
            if (Environment.GetEnvironmentVariable("FRAME_TIME_BASELINE") == "refresh")
            {
                FrameTimeBaselines.Read(BaselineFile).With(measured).Write(BaselineFile);
                Debug.Log("Stored the frame-time baseline under " + condition + " in " + BaselineFile);
                yield break;
            }

            var baseline = FrameTimeBaselines.Read(BaselineFile).For(condition);
            Assert.That(baseline, Is.Not.Null, "no frame-time baseline under " + condition + " in " + BaselineFile +
                                               "; store one with FRAME_TIME_BASELINE=refresh (README, \"Frame-time tests\")");
            Assert.That(FrameTimeCheck.Regressions(run, calibration, baseline, Margins), Is.Empty,
                "frame times under " + condition + " regressed against the baseline");
        }

        /// <summary>Whether the session has started, and the User faced a Chart at its start.</summary>
        private bool SessionStarted() => Events(_recordings).OfType<ChartFaced>().Any();

        /// <summary>
        /// Turns to <paramref name="chart"/>, facing it past the Chart Visit threshold, and Dwells on each of
        /// <paramref name="rows"/>' Marks in turn, the right ray then the left.
        /// </summary>
        private IEnumerator Visit(GameObject chart, int[] rows)
        {
            yield return TurnTo(MiddleOfHeadTrackerBox(chart));
            yield return Hold(1.8);
            for (var i = 0; i < rows.Length; i++)
            {
                var hand = i % 2 == 0 ? Hand.Right : Hand.Left;
                yield return _rig.AimRay(hand, MiddleOf(Dxr.Charts.MarkFor(chart, rows[i])));
                yield return Hold(1.2);
                yield return _rig.AimAtNothing(hand);
                // Past the flicker gap, so the Dwell ends.
                yield return Hold(0.6);
            }
        }

        private Vector3 _lookingAt = SimulatedRig.StartingPlace + Vector3.up * SimulatedRig.EyeHeight + Vector3.forward;

        /// <summary>Turns the head to <paramref name="point"/> in a few steps, as a User turns.</summary>
        private IEnumerator TurnTo(Vector3 point)
        {
            var from = _lookingAt;
            const int steps = 6;
            for (var step = 1; step <= steps; step++)
                yield return _rig.LookAt(Vector3.Lerp(from, point, (float)step / steps));
            _lookingAt = point;
        }

        /// <summary>Lets <paramref name="seconds"/> pass on the session's clock, a Quest 2 frame each frame.</summary>
        private IEnumerator Hold(double seconds)
        {
            var until = _clock.Elapsed + TimeSpan.FromSeconds(seconds);
            while (_clock.Elapsed < until) yield return null;
        }

        /// <summary>
        /// The middle of the box the Space keeps around everything a Chart draws (<see cref="HeadTracker.Box"/>), in
        /// the Chart's own frame, where the baseline's scenario looks: not <see cref="TestSpace.MiddleOfChart"/>, the
        /// middle of its box along the Space's axes.
        /// </summary>
        private static Vector3 MiddleOfHeadTrackerBox(GameObject chart)
        {
            var (min, max) = HeadTracker.Box(chart);
            return chart.transform.position + chart.transform.rotation * ((min + max) / 2);
        }

        /// <summary>
        /// How long this machine takes, now, over a fixed piece of work on the main thread, and over a capture-sized
        /// render read back from the GPU and waited for, as a capture is in batch mode: the median of several goes of
        /// each, in milliseconds. The limits grow with them on a machine slower, or busier, than the baseline's.
        /// </summary>
        private static FrameTimeCalibration Calibrate()
        {
            const int goes = 15;
            var stopwatch = new Stopwatch();
            var cpu = new double[goes];
            for (var go = 0; go < goes; go++)
            {
                stopwatch.Restart();
                var numbers = new double[200000];
                var seed = 12345u;
                for (var i = 0; i < numbers.Length; i++) numbers[i] = (seed = seed * 1664525 + 1013904223) / 4294967296.0;
                Array.Sort(numbers);
                cpu[go] = stopwatch.Elapsed.TotalMilliseconds;
            }

            var gpu = new double[goes];
            var texture = new RenderTexture(ViewCapture.Width, ViewCapture.Height, 24, RenderTextureFormat.ARGB32);
            try
            {
                for (var go = 0; go < goes; go++)
                {
                    stopwatch.Restart();
                    Graphics.Blit(Texture2D.grayTexture, texture);
                    AsyncGPUReadback.Request(texture, 0, TextureFormat.RGBA32).WaitForCompletion();
                    gpu[go] = stopwatch.Elapsed.TotalMilliseconds;
                }
            }
            finally
            {
                texture.Release();
                Object.Destroy(texture);
            }

            Array.Sort(cpu);
            Array.Sort(gpu);
            return new FrameTimeCalibration(cpu[goes / 2], gpu[goes / 2]);
        }

        /// <summary>
        /// Reports the run through the performance testing package, every frame's time and every capture frame's,
        /// and logs its medians and worst frames.
        /// </summary>
        private void Report(string condition, FrameTimes run, FrameTimeCalibration calibration)
        {
            var frames = new SampleGroup("Frame time", SampleUnit.Millisecond);
            var captures = new SampleGroup("Capture frame time", SampleUnit.Millisecond);
            foreach (var time in _probe.Frames) Measure.Custom(frames, time);
            foreach (var time in _probe.CaptureFrames) Measure.Custom(captures, time);
            Measure.Custom(new SampleGroup("CPU calibration", SampleUnit.Millisecond), calibration.CpuMs);
            Measure.Custom(new SampleGroup("GPU calibration", SampleUnit.Millisecond), calibration.GpuMs);
            Debug.Log(string.Format(CultureInfo.InvariantCulture,
                "Frame times under {0}: {1} frames, median {2:F2} ms, worst {3:F2} ms; {4} capture frames, median " +
                "{5:F2} ms, worst {6:F2} ms; calibration {7:F2} ms on the CPU, {8:F2} ms on the GPU", condition,
                run.Frames, run.Median, run.Worst, run.CaptureFrames, run.CaptureMedian, run.CaptureWorst,
                calibration.CpuMs, calibration.GpuMs));
        }
    }
}
