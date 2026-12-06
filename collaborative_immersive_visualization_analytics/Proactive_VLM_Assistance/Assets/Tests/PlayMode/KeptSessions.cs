using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;
using UnityEngine;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Keeping each test's session folders, and a video of what the User saw, to look at after a run: off unless
    /// <c>KEEP_TEST_SESSIONS</c> names a folder. With it on, each test that opens a Space (<see cref="TestSpace.Open"/>)
    /// records the User's view from then until it closes the Space (<see cref="TestSpace.Close"/>), and keeps its
    /// session folders and the video in <c>&lt;folder&gt;/&lt;Fixture&gt;.&lt;Test&gt;/</c>. The frame-time tests,
    /// in category <c>Performance</c>, never record, so they don't time the recorder, nor does the demo, in category
    /// <c>Demo</c>, which records and keeps its own take (<see cref="DemoVideoTests"/>).
    /// </summary>
    public static class KeptSessions
    {
        /// <summary>The environment variable naming the folder to keep sessions in.</summary>
        public const string Variable = "KEEP_TEST_SESSIONS";

        /// <summary>The video's frame: the captures'.</summary>
        public const int VideoWidth = ViewCapture.Width;

        public const int VideoHeight = ViewCapture.Height;

        public const int FramesPerSecond = 30;

        /// <summary>
        /// The most video time one frame of the test adds, in seconds, however far the session clock jumped or however
        /// long the frame took in real time.
        /// </summary>
        public const double LongestGap = 10;

        /// <summary>The video's name in a kept test's folder.</summary>
        public const string VideoFile = "view.mp4";

        /// <summary>
        /// The folder sessions are kept in, from <c>KEEP_TEST_SESSIONS</c>; null, keeping nothing, when it's unset or
        /// empty.
        /// </summary>
        public static string Folder { get; set; } = FromSetting(Environment.GetEnvironmentVariable(Variable));

        /// <summary>The folder a setting names, in full; null for none.</summary>
        public static string FromSetting(string value) =>
            string.IsNullOrWhiteSpace(value) ? null : Path.GetFullPath(value.Trim());

        private static ViewRecorder _recorder;

        /// <summary>Whether the User's view is being recorded, for the test running.</summary>
        public static bool Recording => _recorder != null;

        /// <summary>
        /// A Space is opening, on <see cref="SpaceLaunch.Clock"/>: with the setting on, starts recording the User's view
        /// for the test running, unless it's a frame-time test, the demo or already recording.
        /// </summary>
        internal static void Opening()
        {
            var categories = TestContext.CurrentContext.Test.Properties["Category"];
            if (Folder == null || categories.Contains("Performance") || categories.Contains(DemoVideoTests.DemoCategory)) return;
            var clock = SpaceLaunch.Clock as HandClock;
            var test = TestFolderName();
            if (_recorder != null && _recorder.Test == test)
            {
                _recorder.Clock = clock;
                return;
            }

            // One a test never closed is kept as it is.
            Keep();
            var folder = Path.Combine(Folder, test);
            try
            {
                if (Directory.Exists(folder)) Directory.Delete(folder, true);
                Directory.CreateDirectory(folder);
                _recorder = ViewRecorder.Begin(test, Path.Combine(folder, VideoFile), clock);
            }
            catch (Exception e)
            {
                // A warning, not an error, which would fail the test: the setting is there to look at a test, not to
                // fail it. A file open in another process, such as a video in a player, can hold the folder.
                Debug.LogWarning("This test won't be kept, as " + folder + " can't be replaced: " + e.Message);
            }
        }

        /// <summary>
        /// The Space has closed and its captures are saved: stops recording and keeps the test's session folders
        /// beside its video. Nothing when not recording. What can't be kept gets a warning, as in
        /// <see cref="Opening"/>, so a teardown always goes on past it, to give the Input System back.
        /// </summary>
        internal static void Keep()
        {
            if (_recorder == null) return;
            var recorder = _recorder;
            _recorder = null;
            var folder = Path.GetDirectoryName(recorder.Video);
            try
            {
                var sessions = recorder.End().Where(Directory.Exists).ToArray();
                Directory.CreateDirectory(folder);
                // One session's files go in the test's folder; more each go in a folder named as their own.
                foreach (var session in sessions)
                    CopyFolder(session, sessions.Length == 1 ? folder : Path.Combine(folder, Path.GetFileName(session)));
            }
            catch (Exception e)
            {
                Debug.LogWarning("This test's sessions couldn't all be kept in " + folder + ": " + e.Message);
            }
        }

        /// <summary>
        /// The longest a kept test's folder name may be, so its files' paths stay within Windows' 260 characters,
        /// past which Media Foundation, which writes the video, can't create it.
        /// </summary>
        public const int LongestName = 100;

        /// <summary>The folder the running test's session is kept in (<see cref="FolderName"/>).</summary>
        private static string TestFolderName()
        {
            var test = TestContext.CurrentContext.Test;
            return FolderName(test.ClassName.Substring(test.ClassName.LastIndexOf('.') + 1), test.Name);
        }

        /// <summary>
        /// <c>&lt;fixture&gt;.&lt;test&gt;</c>, with what can't be in a file name replaced by <c>_</c>, cut to
        /// <see cref="LongestName"/> when longer, ending in <c>~</c> and a hash of the whole name, so two names cut
        /// the same stay apart.
        /// </summary>
        public static string FolderName(string fixture, string test)
        {
            var name = new string((fixture + "." + test)
                .Select(c => Path.GetInvalidFileNameChars().Contains(c) ? '_' : c).ToArray());
            if (name.Length <= LongestName) return name;
            // FNV-1a, so the hash is the same in every run.
            var hash = 2166136261;
            foreach (var c in name) hash = (hash ^ c) * 16777619;
            return name.Substring(0, LongestName - 9) + "~" + hash.ToString("x8");
        }

        /// <summary>Copies a folder's files, reading any another process may still have open.</summary>
        private static void CopyFolder(string from, string to)
        {
            Directory.CreateDirectory(to);
            foreach (var file in Directory.GetFiles(from))
            {
                using (var source = new FileStream(file, FileMode.Open, FileAccess.Read,
                           FileShare.ReadWrite | FileShare.Delete))
                using (var copy = File.Create(Path.Combine(to, Path.GetFileName(file))))
                    source.CopyTo(copy);
            }

            foreach (var folder in Directory.GetDirectories(from))
                CopyFolder(folder, Path.Combine(to, Path.GetFileName(folder)));
        }

        /// <summary>The session folders of the Space's sessions open now.</summary>
        internal static IEnumerable<string> OpenSessions() =>
            Object.FindObjectsOfType<SessionLog>().Select(l => l.Folder).Where(f => f != null);

        /// <summary>Notes the sessions open now as the test's, as the Space is about to close them.</summary>
        internal static void Closing()
        {
            if (_recorder != null) _recorder.Note(OpenSessions());
        }
    }
}
