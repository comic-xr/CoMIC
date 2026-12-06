using System;
using System.Diagnostics;

namespace ProactiveVLM
{
    /// <summary>
    /// The session's clock: how long since the session started. Every <c>session_time</c> in the session's folder is
    /// read from it, through <see cref="SessionLog.Now"/>, so <c>head.csv</c> and <c>events.jsonl</c> share one
    /// clock. A real session keeps a <see cref="StopwatchClock"/>; tests give <see cref="SpaceLaunch.Clock"/> one
    /// they move by hand.
    /// </summary>
    public interface ISessionClock
    {
        /// <summary>The time since the session started.</summary>
        TimeSpan Elapsed { get; }
    }

    /// <summary>The session clock in real time: a stopwatch, started as it's made.</summary>
    public sealed class StopwatchClock : ISessionClock
    {
        private readonly Stopwatch _stopwatch = Stopwatch.StartNew();

        public TimeSpan Elapsed => _stopwatch.Elapsed;
    }
}
