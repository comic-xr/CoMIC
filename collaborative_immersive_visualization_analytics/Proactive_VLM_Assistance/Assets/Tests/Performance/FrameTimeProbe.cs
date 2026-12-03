using System.Collections.Generic;
using System.Diagnostics;
using UnityEngine;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Times every frame while <see cref="Measuring"/>, from the start of its Update to the start of the next, and
    /// notes the frames a capture of the User's view or a Chart Projection is rendered on; and moves the session's clock, and Unity's own
    /// game time, on by a Quest 2 frame, 1/72 s, every frame, so the session runs at the headset's rate however fast
    /// the editor runs its frames.
    /// </summary>
    /// <remarks>
    /// It runs before every other script's Update, so a frame's time holds everything the Space does in it, a
    /// capture's render late in the frame included. A capture is known by its camera, the Space's
    /// <c>View Capture</c>, rendering, however the capture was called for; a projection by its own,
    /// <c>Chart Projection</c>.
    /// </remarks>
    [DefaultExecutionOrder(-32000)]
    public sealed class FrameTimeProbe : MonoBehaviour
    {
        /// <summary>A Quest 2 frame, in seconds: what the session's clock moves on by every frame.</summary>
        public const double QuestFrame = 1 / 72.0;

        private readonly Stopwatch _stopwatch = Stopwatch.StartNew();
        private readonly List<double> _frames = new List<double>();
        private readonly List<double> _captureFrames = new List<double>();
        private readonly HashSet<int> _captured = new HashSet<int>();
        private HandClock _clock;
        private double _frameStarted;
        private int _frame = -1;

        /// <summary>Whether frames are timed. Frames before and after aren't; the clock moves on regardless.</summary>
        public bool Measuring { get; set; }

        /// <summary>Every frame's time measured so far, in milliseconds, in order.</summary>
        public IReadOnlyList<double> Frames => _frames;

        /// <summary>The times of the frames measured so far that a capture was rendered on.</summary>
        public IReadOnlyList<double> CaptureFrames => _captureFrames;

        /// <summary>Starts moving <paramref name="clock"/> on a Quest 2 frame every frame, and timing frames when told.</summary>
        public static FrameTimeProbe Begin(HandClock clock)
        {
            var probe = new GameObject("Frame Time Probe").AddComponent<FrameTimeProbe>();
            probe._clock = clock;
            // Batch mode runs frames as fast as it can, a fraction of a millisecond each, and the physics steps the
            // rays raycast on come by game time, so a move the rig waits a step for would take a hundred frames.
            Time.captureFramerate = 72;
            return probe;
        }

        private void OnDestroy() => Time.captureFramerate = 0;

        private void OnEnable() => Camera.onPostRender += Rendered;

        private void OnDisable() => Camera.onPostRender -= Rendered;

        private void Rendered(Camera camera)
        {
            if (camera.name == "View Capture" || camera.name == "Chart Projection") _captured.Add(Time.frameCount);
        }

        private void Update()
        {
            var now = _stopwatch.Elapsed.TotalMilliseconds;
            // The frame that just ended, timed only when it was measured from its start.
            if (_frame == Time.frameCount - 1)
            {
                var time = now - _frameStarted;
                _frames.Add(time);
                if (_captured.Contains(_frame)) _captureFrames.Add(time);
            }

            _captured.RemoveWhere(f => f < Time.frameCount);
            _frame = Measuring ? Time.frameCount : -1;
            _frameStarted = now;
            _clock.Advance(QuestFrame);
        }
    }
}
