using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using UnityEngine;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// One condition's stored baseline: its median frame time and median capture frame time, in milliseconds, and
    /// how long the machine took over the calibration workloads as they were measured (<see cref="FrameTimeCalibration"/>).
    /// </summary>
    /// <remarks>Its fields are named as its JSON has them, for <c>JsonUtility</c>.</remarks>
    [Serializable]
    public sealed class FrameTimeBaseline
    {
        public string condition;
        public double median_ms;
        public double capture_median_ms;
        public double cpu_calibration_ms;
        public double gpu_calibration_ms;
    }

    /// <summary>
    /// How long the machine takes, now, over a fixed piece of work on the main thread (<see cref="CpuMs"/>) and over
    /// a fixed render read back from the GPU (<see cref="GpuMs"/>), in milliseconds: how fast, or how busy, it is.
    /// </summary>
    public readonly struct FrameTimeCalibration
    {
        public FrameTimeCalibration(double cpuMs, double gpuMs)
        {
            CpuMs = cpuMs;
            GpuMs = gpuMs;
        }

        public double CpuMs { get; }
        public double GpuMs { get; }
    }

    /// <summary>The stored baselines, one per condition, as the baseline file holds them.</summary>
    [Serializable]
    public sealed class FrameTimeBaselines
    {
        public List<FrameTimeBaseline> baselines = new List<FrameTimeBaseline>();

        /// <summary>The baselines in <paramref name="file"/>; none when it doesn't exist.</summary>
        public static FrameTimeBaselines Read(string file) => File.Exists(file)
            ? JsonUtility.FromJson<FrameTimeBaselines>(File.ReadAllText(file))
            : new FrameTimeBaselines();

        /// <summary>The baseline under <paramref name="condition"/>; null when none is stored.</summary>
        public FrameTimeBaseline For(string condition) => baselines.FirstOrDefault(b => b.condition == condition);

        /// <summary>These baselines with <paramref name="baseline"/> in place of any under its condition.</summary>
        public FrameTimeBaselines With(FrameTimeBaseline baseline)
        {
            var kept = baselines.Where(b => b.condition != baseline.condition);
            return new FrameTimeBaselines
            {
                baselines = kept.Concat(new[] { baseline }).OrderBy(b => b.condition, StringComparer.Ordinal).ToList(),
            };
        }

        public void Write(string file)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            File.WriteAllText(file, JsonUtility.ToJson(this, true).Replace("\r\n", "\n") + "\n");
        }
    }

    /// <summary>
    /// How far over its baseline a median may go before it is a regression: a share of the baseline, plus a few
    /// milliseconds, which keeps a short frame's limit from being a small fraction of a millisecond over it.
    /// </summary>
    public readonly struct FrameTimeMargins
    {
        public FrameTimeMargins(double relative, double medianMs, double captureMs)
        {
            Relative = relative;
            MedianMs = medianMs;
            CaptureMs = captureMs;
        }

        /// <summary>The share of the baseline added to it, such as 0.5 for half again.</summary>
        public double Relative { get; }

        /// <summary>The milliseconds added to the median frame time's limit.</summary>
        public double MedianMs { get; }

        /// <summary>The milliseconds added to the median capture frame time's limit.</summary>
        public double CaptureMs { get; }
    }

    /// <summary>Whether a run's frame times regressed against the baseline.</summary>
    public static class FrameTimeCheck
    {
        /// <summary>
        /// Each regression of <paramref name="run"/> against <paramref name="baseline"/>, as a sentence; none when its
        /// medians are within <paramref name="margins"/>. On a machine slower or busier now than when the baseline was
        /// measured, by <paramref name="now"/> against the baseline's calibrations, the limits grow with it: both with
        /// the CPU, and the capture frames', which wait for the GPU, with the GPU too. On a faster one they stay as the
        /// baseline set them.
        /// </summary>
        public static string[] Regressions(FrameTimes run, FrameTimeCalibration now, FrameTimeBaseline baseline,
            FrameTimeMargins margins)
        {
            var cpu = Math.Max(1, now.CpuMs / baseline.cpu_calibration_ms);
            var gpu = Math.Max(1, now.GpuMs / baseline.gpu_calibration_ms);
            var regressions = new List<string>();
            void Check(string what, double measured, double baselineMs, double slower, double slackMs)
            {
                var limit = baselineMs * slower * (1 + margins.Relative) + slackMs;
                if (measured > limit + 1e-9)
                    regressions.Add(string.Format(CultureInfo.InvariantCulture,
                        "{0} {1:F2} ms is over its limit of {2:F2} ms (baseline {3:F2} ms)", what, measured, limit,
                        baselineMs));
            }

            Check("median frame time", run.Median, baseline.median_ms, cpu, margins.MedianMs);
            Check("median capture frame time", run.CaptureMedian, baseline.capture_median_ms, Math.Max(cpu, gpu),
                margins.CaptureMs);
            return regressions.ToArray();
        }
    }
}
