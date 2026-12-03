using System.Collections;
using System.IO;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Capturing the User's view in a fixture Space: on demand, and at the start of a Chart Visit, as a 1024x576 JPEG
    /// in the session folder. What the capture shows, against the left eye's own image, is checked on OpenXR's Mock
    /// Runtime (<see cref="LeftEyeCheckTests"/>).
    /// </summary>
    public class ViewCaptureTests
    {
        private string _recordings;

        [SetUp]
        public void MakeRecordingsFolder()
        {
            _recordings = NewRecordingsFolder();
        }

        [UnityTearDown]
        public IEnumerator RestoreLaunch_AndDeleteTheRecordingsFolder()
        {
            yield return Close();
            Directory.Delete(_recordings, true);
        }

        private IEnumerator Launch(params string[] args) => Open(_recordings, null, args);

        private string SessionFolder => TestSpace.SessionFolder(_recordings);

        /// <summary>Waits for a JPEG to be read back, encoded and written.</summary>
        private static IEnumerator WaitForFile(string path)
        {
            yield return WaitFor(() => File.Exists(path));
            // Written by another thread: give it a moment to finish.
            yield return new WaitForSecondsRealtime(0.2f);
        }

        /// <summary>The size of a JPEG, as Unity decodes it.</summary>
        private static Vector2Int SizeOf(string jpeg)
        {
            var texture = new Texture2D(2, 2);
            Assert.That(texture.LoadImage(File.ReadAllBytes(jpeg)), Is.True, jpeg + " isn't an image");
            var size = new Vector2Int(texture.width, texture.height);
            Object.Destroy(texture);
            return size;
        }

        [UnityTest]
        public IEnumerator Taken_OnDemand_SavesA1024x576Jpeg_InTheSessionFolder_AtThePathItReturns()
        {
            yield return Launch("--dataset", "cars");

            var path = Object.FindObjectOfType<ViewCapture>().Take("captures/on-demand.jpg");
            yield return WaitForFile(path);

            Assert.That(path, Is.EqualTo(Path.Combine(SessionFolder, "captures", "on-demand.jpg")));
            Assert.That(File.Exists(path), Is.True, "no JPEG at " + path);
            Assert.That(SizeOf(path), Is.EqualTo(new Vector2Int(1024, 576)));
        }

        [UnityTest]
        public IEnumerator AChartVisitStarting_IsCaptured_LoggedAsCaptureTaken_AndNamedInTheVisitsRecord()
        {
            yield return Launch("--dataset", "cars", "--chart-visit-threshold", "0.2");
            // With no headset the head stays at the floor, where the rig holds it; with the rig raised to eye height, it
            // faces the middle of the arc.
            GameObject.Find("XR Origin").transform.position = new Vector3(0, 1.2f, 0);
            yield return new WaitForSecondsRealtime(0.5f);
            var path = Path.Combine(SessionFolder, "captures", "V1-start.jpg");
            yield return WaitForFile(path);

            var events = ReadShared(Path.Combine(SessionFolder, "events.jsonl"))
                .Split(new[] { '\n' }, System.StringSplitOptions.RemoveEmptyEntries)
                .Where(l => !l.StartsWith("{\"type\":\"head_sampled\"")).ToArray();
            var taken = events.Select(SessionEvent.Parse).OfType<CaptureTaken>();
            Assert.That(taken.Select(c => c.File + " " + c.ChartVisit + " " + c.Dwell),
                Is.EqualTo(new[] { "captures/V1-start.jpg V1 " }), string.Join("\n", events));
            Assert.That(File.Exists(path), Is.True, "no JPEG at " + path);
            Assert.That(SizeOf(path), Is.EqualTo(new Vector2Int(1024, 576)));
            // Closing the session ends the Visit, whose record names its capture.
            Object.DestroyImmediate(Object.FindObjectOfType<SessionLog>().gameObject);
            Assert.That(ReadShared(Path.Combine(SessionFolder, "attention.jsonl")),
                Does.Contain("\"id\":\"V1\",").And.Contain("\"capture\":\"captures/V1-start.jpg\""));
        }
    }
}
