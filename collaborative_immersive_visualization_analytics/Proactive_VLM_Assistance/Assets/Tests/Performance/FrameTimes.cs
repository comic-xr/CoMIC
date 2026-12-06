using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The frame times of one run of a scenario, in milliseconds: every frame's, and apart, those of the frames a
    /// capture of the User's view was taken on, each with its median and worst.
    /// </summary>
    public sealed class FrameTimes
    {
        public FrameTimes(IEnumerable<double> frames, IEnumerable<double> captureFrames)
        {
            var all = frames.ToArray();
            var captures = captureFrames.ToArray();
            Frames = all.Length;
            Median = MedianOf(all);
            Worst = all.Max();
            CaptureFrames = captures.Length;
            CaptureMedian = MedianOf(captures);
            CaptureWorst = captures.Max();
        }

        /// <summary>How many frames were measured, capture frames among them.</summary>
        public int Frames { get; }

        public double Median { get; }
        public double Worst { get; }

        /// <summary>How many of the frames had a capture taken on them.</summary>
        public int CaptureFrames { get; }

        public double CaptureMedian { get; }
        public double CaptureWorst { get; }

        private static double MedianOf(double[] times)
        {
            var sorted = times.OrderBy(t => t).ToArray();
            var middle = sorted.Length / 2;
            return sorted.Length % 2 == 1 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
        }
    }
}
