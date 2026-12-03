using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using Debug = UnityEngine.Debug;

namespace ProactiveVLM
{
    /// <summary>
    /// The open session's folder: <c>session.json</c>, written once when the Space opens; <c>events.jsonl</c>,
    /// which every event is added to as one line; and <c>attention.jsonl</c>, the Attention History built from those
    /// events as they're logged, which every record is added to as it finishes. Both are flushed at once, so a crash
    /// loses nothing logged, and close when the Space does, after its last event, <c>session_ended</c>.
    /// </summary>
    public sealed class SessionLog : MonoBehaviour
    {
        private ISessionClock _clock;
        private DateTime _startedUtc;
        private StreamWriter _events;
        private StreamWriter _attention;

        /// <summary>This session's folder.</summary>
        public string Folder { get; private set; }

        /// <summary>The session's Attention History so far, built with its thresholds.</summary>
        public AttentionHistory Attention { get; private set; }

        /// <summary>The captures the Attention History called for in its last call, not yet handed out.</summary>
        private readonly List<Capture> _captures = new List<Capture>();

        /// <summary>The captures it took ahead, and those it dropped, in its last call, not yet handed out.</summary>
        private readonly List<int> _aheads = new List<int>(), _dropped = new List<int>();

        /// <summary>
        /// A moment calls for a capture of the User's view (<see cref="AttentionHistory.CaptureDue"/>): to capture
        /// now, or to save one taken ahead. Raised once the event or frame that called for it is logged, so a handler
        /// may log events of its own, after any <see cref="CaptureAhead"/> of the same event or frame.
        /// </summary>
        public event Action<Capture> CaptureDue;

        /// <summary>
        /// A row's tooltip has shown it for the Dwell threshold: capture the view now and keep it, by its number, for
        /// its Dwell (<see cref="AttentionHistory.CaptureAhead"/>). Raised as <see cref="CaptureDue"/> is.
        /// </summary>
        public event Action<int> CaptureAhead;

        /// <summary>
        /// A capture taken ahead won't be saved (<see cref="AttentionHistory.CaptureAheadDropped"/>). Raised last of
        /// the three.
        /// </summary>
        public event Action<int> CaptureAheadDropped;

        /// <summary>The Help-Needed Moments, following the session under every condition.</summary>
        private HelpNeededMoments _helpNeeded;

        /// <summary>
        /// What becomes of each Offer Card the sidecar answers with, following the session for the faced Chart and the
        /// hand that last pointed.
        /// </summary>
        public CardLifecycle Cards { get; private set; }

        /// <summary>
        /// The agent's request for each Help-Needed Moment, built from the session as it stood when the moment was
        /// found.
        /// </summary>
        private MomentRequests _requests;

        /// <summary>
        /// A Help-Needed Moment was found and logged to <c>events.jsonl</c>: its request for the agent, under every
        /// condition, with the capture of the view not yet filled in. Raised last, once the event or frame that brought
        /// it to light is logged, so a handler may log events of its own; not as the session ends, as
        /// <c>session_ended</c> stays the last event.
        /// </summary>
        public event Action<MomentRequest> MomentReady;

        private OpenedSpace _space;

        /// <summary>
        /// Starts the session's clock, <see cref="SpaceLaunch.Clock"/>, for a Space that just opened, and names its
        /// folder in <see cref="SpaceLaunch.Recordings"/>, but writes nothing until <see cref="Begin"/>, so a Space
        /// that then fails to open, such as when its sidecar can't be reached, leaves no folder.
        /// </summary>
        public static SessionLog Prepare(OpenedSpace space)
        {
            var log = new GameObject("Session Log").AddComponent<SessionLog>();
            log._space = space;
            log._startedUtc = DateTime.UtcNow;
            log._clock = SpaceLaunch.Clock;

            var recordings = SpaceLaunch.Recordings;
            var existing = Directory.Exists(recordings)
                ? Directory.GetDirectories(recordings).Select(Path.GetFileName)
                : Enumerable.Empty<string>();
            log.Folder = Path.Combine(recordings, Session.FolderName(log._startedUtc, space.Dataset, existing));
            return log;
        }

        /// <summary>
        /// Starts the session <see cref="Prepare"/> made ready: makes its folder, writes <c>session.json</c>, and logs
        /// the Space opening as the first event.
        /// </summary>
        /// <param name="model">
        /// The model the agent's sidecar calls and its settings, as JSON text from its health check; null for none.
        /// </param>
        public void Begin(string model = null)
        {
            var space = _space;
            Directory.CreateDirectory(Folder);

            var session = new Session(space.Dataset, space.Specs, space.SettingsFile, space.IdentifierFields,
                SpaceLaunch.Session, AppCommit(), _startedUtc, model, space.AnalysisGoal);
            File.WriteAllText(Path.Combine(Folder, "session.json"), session.ToJson(), new UTF8Encoding(false));
            _events = Create(Folder, "events.jsonl");
            _attention = Create(Folder, "attention.jsonl");
            Attention = new AttentionHistory(SpaceLaunch.Session.Thresholds);
            Attention.CaptureDue += _captures.Add;
            Attention.CaptureAhead += _aheads.Add;
            Attention.CaptureAheadDropped += _dropped.Add;
            _helpNeeded = new HelpNeededMoments(Attention, SpaceLaunch.Session.Thresholds);
            Cards = new CardLifecycle();
            _requests = new MomentRequests(Attention, space.Dataset, space.Specs, space.IdentifierFields,
                space.AnalysisGoal);

            var (time, utc) = Now();
            Write(new SpaceOpened(time, utc, space.Charts.Select(chart =>
            {
                var (min, max) = HeadTracker.Box(chart);
                return new ChartOpened(chart.name, PoseOf(chart.transform), VectorOf(min), VectorOf(max),
                    Dxr.Charts.MarkCount(chart));
            })));
            Debug.Log("Session log: " + Folder);
        }

        /// <summary>
        /// The session time, in seconds since the session started on its clock, and the time in UTC: the session's
        /// start in UTC plus that time, so both keep to the one clock.
        /// </summary>
        public (double SessionTime, DateTime Utc) Now()
        {
            var elapsed = _clock.Elapsed;
            return (elapsed.TotalSeconds, _startedUtc + elapsed);
        }

        /// <summary>A file in the session's folder, which others may read while the session runs but none may write.</summary>
        private static StreamWriter Create(string folder, string name)
        {
            var stream = new FileStream(Path.Combine(folder, name), FileMode.CreateNew, FileAccess.Write,
                FileShare.Read);
            return new StreamWriter(stream, new UTF8Encoding(false)) { AutoFlush = true, NewLine = "\n" };
        }

        /// <summary>
        /// Adds one event to <c>events.jsonl</c>, and any Attention History records it finishes to
        /// <c>attention.jsonl</c>; nothing once the session has closed.
        /// </summary>
        public void Write(SessionEvent sessionEvent)
        {
            if (_events == null) return;
            // Help-Needed Moments are timed when they fell due, so those due by now go first, keeping the log in order.
            Write(Attention.Advance(sessionEvent.SessionTime));
            var moments = Found(_helpNeeded.Advance(sessionEvent.SessionTime));
            _events.WriteLine(sessionEvent.ToJsonLine());
            Write(Attention.Add(sessionEvent));
            moments.AddRange(Found(_helpNeeded.Follow(sessionEvent)));
            Cards.Follow(sessionEvent);
            _requests.Follow(sessionEvent);
            HandOutCaptures();
            if (!(sessionEvent is SessionEnded)) HandOut(moments);
        }

        private void Write(IEnumerable<AttentionRecord> records)
        {
            foreach (var record in records) _attention.WriteLine(record.ToJsonLine());
        }

        /// <summary>Logs the Help-Needed Moments just found, and gives each one's request, as the session stands now.</summary>
        private List<MomentRequest> Found(IEnumerable<HelpNeededMoment> moments) => moments.Select(moment =>
        {
            _events.WriteLine(moment.ToJsonLine());
            return _requests.For(moment);
        }).ToList();

        /// <summary>Raises <see cref="MomentReady"/> for each moment just logged.</summary>
        private void HandOut(IEnumerable<MomentRequest> moments)
        {
            foreach (var moment in moments) MomentReady?.Invoke(moment);
        }

        /// <summary>
        /// Raises <see cref="CaptureAhead"/>, <see cref="CaptureDue"/> and <see cref="CaptureAheadDropped"/> for each
        /// capture the Attention History just took ahead, called for and dropped, in that order, so one taken ahead
        /// and saved in one call is taken before it's saved.
        /// </summary>
        private void HandOutCaptures()
        {
            if (_aheads.Count + _captures.Count + _dropped.Count == 0) return;
            var aheads = _aheads.ToList();
            var due = _captures.ToList();
            var dropped = _dropped.ToList();
            _aheads.Clear();
            _captures.Clear();
            _dropped.Clear();
            foreach (var ahead in aheads) CaptureAhead?.Invoke(ahead);
            foreach (var capture in due) CaptureDue?.Invoke(capture);
            foreach (var drop in dropped) CaptureAheadDropped?.Invoke(drop);
        }

        // A Dwell finishes once the flicker gap has passed, and a Chart Visit starts once the User has faced its
        // Chart for the threshold, with or without a new event, so the clock moves on every frame.
        private void Update()
        {
            if (_events == null) return;
            var (time, _) = Now();
            Write(Attention.Advance(time));
            var moments = Found(_helpNeeded.Advance(time));
            HandOutCaptures();
            HandOut(moments);
        }

        private void OnDestroy()
        {
            if (_events == null) return;
            // The rays let go of what they hover as the scene closes, after this, so this is when the tooltips still
            // showing went away.
            var (time, utc) = Now();
            Write(new SessionEnded(time, utc));
            _events.Dispose();
            _attention.Dispose();
            _events = null;
        }

        /// <summary>A transform's pose in the Space, each float written as it reads, not widened.</summary>
        public static SpacePose PoseOf(Transform transform)
        {
            var p = transform.position;
            var q = transform.rotation;
            return new SpacePose(D(p.x), D(p.y), D(p.z), D(q.x), D(q.y), D(q.z), D(q.w));
        }

        /// <summary>A point, each float written as it reads, not widened.</summary>
        private static SpaceVector VectorOf(Vector3 v) => new SpaceVector(D(v.x), D(v.y), D(v.z));

        /// <summary>A float as the double its shortest text reads as, so 0.1f logs as 0.1.</summary>
        private static double D(float f) =>
            double.Parse(f.ToString("R", CultureInfo.InvariantCulture), CultureInfo.InvariantCulture);

        /// <summary>
        /// The commit the app runs from, with <c>-dirty</c> when tracked files have changed since, as git gives it
        /// in the project folder; or why it isn't known, such as in a build.
        /// </summary>
        private static string AppCommit()
        {
            var project = Path.GetDirectoryName(Application.dataPath);
            var commit = Git(project, "rev-parse HEAD", out _);
            if (commit == null) return "unknown: git could not read the commit in " + project;
            Git(project, "diff --quiet HEAD", out var changed);
            return commit + (changed == 1 ? "-dirty" : "");
        }

        /// <summary>What git prints, trimmed, or null when it can't run or fails.</summary>
        private static string Git(string folder, string arguments, out int exitCode)
        {
            exitCode = -1;
            try
            {
                var start = new ProcessStartInfo("git", arguments)
                {
                    WorkingDirectory = folder,
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true,
                };
                using (var git = Process.Start(start))
                {
                    var output = git.StandardOutput.ReadToEnd();
                    if (!git.WaitForExit(5000)) return null;
                    exitCode = git.ExitCode;
                    return exitCode == 0 ? output.Trim() : null;
                }
            }
            catch (Exception)
            {
                // No git on the PATH, as on a study PC running a build.
                return null;
            }
        }
    }
}
