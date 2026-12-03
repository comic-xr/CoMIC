using System;
using System.Collections;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// A session clock that stands still until a test moves it, so a test can hold a hover for 2 s, or wait out a
    /// Card, in a few frames. Give it to <see cref="SpaceLaunch.Clock"/> before launching the Space; it reads 0 as the
    /// session starts.
    /// </summary>
    public sealed class HandClock : ISessionClock
    {
        public TimeSpan Elapsed { get; private set; }

        /// <summary>Moves the clock on by <paramref name="seconds"/>, to the tick.</summary>
        public void Advance(double seconds) =>
            Elapsed += TimeSpan.FromTicks((long)Math.Round(seconds * TimeSpan.TicksPerSecond));

        /// <summary>
        /// Lets <paramref name="seconds"/> pass, then waits a frame, so the Space sees the clock move as it would
        /// over those seconds' frames: what the time alone finishes, such as a Dwell past its flicker gap, is done.
        /// </summary>
        public IEnumerator Pass(double seconds)
        {
            Advance(seconds);
            yield return null;
        }
    }
}
