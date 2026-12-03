using System;
using System.Collections;
using System.IO;
using System.Linq;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// What the PlayMode tests share: opening a Space, waiting on it in real time, reading what its session folder
    /// holds while it still writes there, and finding its Charts and Marks.
    /// </summary>
    public static class TestSpace
    {
        /// <summary>
        /// The PlayMode suite's own Specs and data. Unity doesn't import folders ending in <c>~</c>, so they never
        /// reach a build.
        /// </summary>
        public static readonly string Fixtures = Path.GetFullPath("Assets/Tests/PlayMode/Fixtures~");

        public static readonly string DataRoot = Path.Combine(Fixtures, "DxRData");
        public static readonly string SpecsRoot = Path.Combine(Fixtures, "DxRSpecs");

        /// <summary>How long, in real time, a test waits for the Space before it gives up.</summary>
        public const float Patience = 30;

        /// <summary>
        /// Seconds on the session's clock that see a Dwell's flicker gap, 0.3 s by default, pass with some to spare:
        /// once a ray has left its Mark this long, the Dwell has ended and is written.
        /// </summary>
        public const double PastTheFlickerGap = 0.5;

        // ---- Opening a Space ----

        /// <summary>A new, empty temporary folder for a test's session folders, outside <c>Recordings/</c>.</summary>
        public static string NewRecordingsFolder()
        {
            var folder = Path.Combine(Path.GetTempPath(), "proactive-vlm-tests", Path.GetRandomFileName());
            Directory.CreateDirectory(folder);
            return folder;
        }

        /// <summary>
        /// Opens the Space scene with <paramref name="args"/> against the fixture Specs and data, its session folder
        /// in <paramref name="recordings"/> when given, on <paramref name="clock"/> when given, and waits a frame. With
        /// <c>KEEP_TEST_SESSIONS</c> set, it starts recording the User's view (<see cref="KeptSessions"/>).
        /// </summary>
        public static IEnumerator Open(string recordings, HandClock clock, params string[] args) =>
            Open(DataRoot, SpecsRoot, recordings, clock, args);

        /// <summary>As <see cref="Open(string, HandClock, string[])"/>, against other Specs and data.</summary>
        public static IEnumerator Open(string dataRoot, string specsRoot, string recordings, HandClock clock,
            params string[] args)
        {
            if (clock != null) SpaceLaunch.Clock = clock;
            SpaceLaunch.Args = recordings == null ? args : args.Concat(new[] { "--recordings", recordings }).ToArray();
            SpaceLaunch.DataRoot = dataRoot;
            SpaceLaunch.SpecsRoot = specsRoot;
            KeptSessions.Opening();
            yield return SceneManager.LoadSceneAsync(SpaceLaunch.SceneName);
            yield return null;
        }

        /// <summary>
        /// Closes the Space's session, as a test's <c>[UnityTearDown]</c> does before deleting its session folders:
        /// goes back to the app's own command line, folders and clock, ends the session, and waits for its captures.
        /// With <c>KEEP_TEST_SESSIONS</c> set, it then stops recording and keeps the test's session folders and video
        /// (<see cref="KeptSessions"/>).
        /// </summary>
        public static IEnumerator Close()
        {
            SpaceLaunch.Reset();
            KeptSessions.Closing();
            // The Space keeps events.jsonl open until its session log goes, as it would with the scene.
            foreach (var log in Object.FindObjectsOfType<SessionLog>()) Object.Destroy(log.gameObject);
            yield return null;
            yield return CapturesSaved();
            KeptSessions.Keep();
        }

        // ---- Waiting ----

        /// <summary>
        /// Waits, a frame at a time, up to <paramref name="seconds"/> of real time, until <paramref name="done"/>. Real
        /// time, not the frames' summed deltas, so one slow frame, such as one that takes a capture, doesn't end it.
        /// </summary>
        public static IEnumerator WaitFor(Func<bool> done, float seconds = Patience)
        {
            var deadline = Time.realtimeSinceStartup + seconds;
            while (!done() && Time.realtimeSinceStartup < deadline) yield return null;
        }

        /// <summary>
        /// Waits, up to <see cref="Patience"/>, for every capture and Chart Projection the Space was saving, so none is
        /// still being written into a session folder as it's deleted.
        /// </summary>
        public static IEnumerator CapturesSaved()
        {
            var deadline = Time.realtimeSinceStartup + Patience;
            foreach (var capture in Object.FindObjectsOfType<ViewCapture>())
            {
                var saved = capture.AllSaved;
                yield return WaitFor(() => saved.IsCompleted, deadline - Time.realtimeSinceStartup);
            }

            foreach (var projections in Object.FindObjectsOfType<ChartProjections>())
            {
                var saved = projections.AllSaved;
                yield return WaitFor(() => saved.IsCompleted, deadline - Time.realtimeSinceStartup);
            }
        }

        // ---- Reading the session folder ----

        /// <summary>A file the Space may still have open for writing.</summary>
        public static string ReadShared(string path)
        {
            using (var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
            using (var reader = new StreamReader(stream))
                return reader.ReadToEnd();
        }

        /// <summary>The session's folder, the one in <paramref name="recordings"/>; null before it began.</summary>
        public static string SessionFolder(string recordings) =>
            Directory.GetDirectories(recordings).SingleOrDefault();

        /// <summary>The lines of a file in the session's folder, such as <c>head.csv</c>.</summary>
        public static string[] Lines(string recordings, string file) =>
            ReadShared(Path.Combine(Directory.GetDirectories(recordings).Single(), file))
                .Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries);

        /// <summary><c>events.jsonl</c>'s events so far; none before the session began.</summary>
        public static SessionEvent[] Events(string recordings)
        {
            var folder = SessionFolder(recordings);
            if (folder == null || !File.Exists(Path.Combine(folder, "events.jsonl"))) return new SessionEvent[0];
            return Lines(recordings, "events.jsonl").Select(SessionEvent.Parse).ToArray();
        }

        // ---- What the Space shows ----

        public static GameObject[] ChartsLeftToRight() =>
            GameObject.FindGameObjectsWithTag("DxRVis").OrderBy(c => c.transform.position.x).ToArray();

        /// <summary>The middle of what a Mark draws, in the Space: where a ray aimed at it lands.</summary>
        /// <remarks>
        /// From its renderer, which follows the Mark's transform at once, not its collider, whose bounds stay where
        /// the last physics step left them, and none may have run since the Chart moved onto the arc.
        /// </remarks>
        public static Vector3 MiddleOf(GameObject mark) => mark.GetComponent<Renderer>().bounds.center;

        /// <summary>The middle of the Mark for <paramref name="row"/> on <paramref name="chart"/>.</summary>
        public static Vector3 MarkOn(GameObject chart, int row) => MiddleOf(Dxr.Charts.MarkFor(chart, row));

        /// <summary>
        /// The box around everything a Chart draws, in the Space, from its renderers that are on: one that's off draws
        /// nothing, so it isn't in the box.
        /// </summary>
        public static Bounds BoundsOf(GameObject chart)
        {
            var renderers = chart.GetComponentsInChildren<Renderer>().Where(r => r.enabled).ToArray();
            var bounds = renderers[0].bounds;
            foreach (var r in renderers) bounds.Encapsulate(r.bounds);
            return bounds;
        }

        /// <summary>The middle of everything a Chart draws, in the Space.</summary>
        public static Vector3 MiddleOfChart(GameObject chart) => BoundsOf(chart).center;

        /// <summary>The block a Chart is grabbed by, which DXR moves it with.</summary>
        public static Transform AnchorOf(GameObject chart) => chart.transform.Find("DxRAnchor");

        /// <summary>The middle of what a Chart's anchor draws, where a ray aimed at it lands.</summary>
        public static Vector3 MiddleOfAnchor(GameObject chart) => MiddleOf(AnchorOf(chart).gameObject);
    }
}
