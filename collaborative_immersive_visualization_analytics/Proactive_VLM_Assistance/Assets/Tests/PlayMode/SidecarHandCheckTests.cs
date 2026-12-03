using System;
using System.Collections;
using System.IO;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The Quest 2 hand checks of the agent's sidecar under <c>--condition proactive</c> (#57), run on the simulated
    /// rig and the test clock against a <see cref="FakeSidecar"/>, which refuses, holds back its answers or stops
    /// when told, as the real one does when started wrong, slow or killed.
    /// </summary>
    /// <remarks>
    /// In the <c>cars</c> Space the User starts facing the middle Chart. Its Chart Visit starts at 1.5 s, an action, so
    /// with nothing more done the moment <c>H1</c> falls due at 4.5 s.
    /// </remarks>
    public class SidecarHandCheckTests : RigFixture
    {
        private FakeSidecar _sidecar;

        [SetUp]
        public void StartTheTestClockAndTheSidecar()
        {
            Clock = new HandClock();
            _sidecar = FakeSidecar.AsUnderProactive(moment => (null, "model_silent"), Clock);
        }

        protected override void AfterTheSpaceCloses()
        {
            _sidecar?.Dispose();
            _sidecar = null;
        }

        /// <summary>Opens the fixture <c>cars</c> Space under <c>proactive</c>, calling the fake sidecar.</summary>
        private IEnumerator OpenUnderProactive() =>
            Open("--dataset", "cars", "--condition", "proactive", "--sidecar", _sidecar.Url);

        /// <summary>
        /// Opens the Space as <see cref="OpenUnderProactive"/> does, then waits for the sidecar to answer its health
        /// check, the session to start and the head to be sampled at 0, so the clock moved from then on is the
        /// session's, and the User has faced the middle Chart since 0.
        /// </summary>
        private IEnumerator OpenAndStart()
        {
            yield return OpenUnderProactive();
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
            Assert.That(Events().OfType<ChartFaced>().Select(f => f.SessionTime), Is.EqualTo(new[] { 0.0 }),
                "the session didn't start facing a Chart");
        }

        /// <summary>Waits until <c>events.jsonl</c> has the sidecar's answer about <paramref name="moment"/>.</summary>
        private IEnumerator Answered(string moment)
        {
            yield return WaitFor(() => Events().OfType<AgentResponse>().Any(r => r.Id == moment));
            Assert.That(Events().OfType<AgentResponse>().Select(r => r.Id), Does.Contain(moment),
                "no answer about " + moment + ", after " +
                string.Join(", ", Events().Select(e => e.Type + " at " + e.SessionTime)));
        }

        /// <summary>Each Help-Needed Moment, its capture, request and answer in <c>events.jsonl</c>, in order, as text.</summary>
        private string[] AgentEvents() => Events().Select(e =>
        {
            switch (e)
            {
                case HelpNeededMoment m: return "help_needed_moment " + m.Id;
                case CaptureTaken c when c.Moment != null: return "capture_taken " + c.Moment + " " + c.File;
                case AgentRequest r: return "agent_request " + r.Id;
                case AgentResponse r: return "agent_response " + r.Id + " " + r.Status;
                default: return null;
            }
        }).Where(e => e != null).ToArray();

        private static string ShownText() =>
            string.Join(" ", Object.FindObjectsOfType<TextMesh>().Select(t => t.text.Replace('\n', ' ')));

        // ---- The health check ----

        [UnityTest]
        public IEnumerator WithTheSidecarRefusing_OpensNoChart_ShowsTheErrorNamingItsUrl_AndLeavesNoFolder()
        {
            _sidecar.RefuseHealthChecks("The model server at http://127.0.0.1:8000/v1 can't be reached.");
            var error = "The agent's sidecar at " + _sidecar.Url + " refused the session (HTTP 503): The model " +
                        "server at http://127.0.0.1:8000/v1 can't be reached.";
            LogAssert.Expect(LogType.Error, error);

            yield return OpenUnderProactive();
            yield return WaitFor(() => GameObject.Find("Space Error") != null);
            yield return null;

            Assert.That(ChartsLeftToRight(), Is.Empty);
            Assert.That(ShownText(), Does.Contain(error));
            Assert.That(Directory.GetDirectories(Recordings), Is.Empty);
            Assert.That(_sidecar.Received.Select(r => r.Path), Is.EqualTo(new[] { "/health" }));
        }

        [UnityTest]
        public IEnumerator WithTheSidecarRunning_OpensAsUnderNone_AndSessionJsonNamesTheConditionSidecarAndModel()
        {
            yield return OpenUnderProactive();
            yield return WaitFor(() =>
                SessionFolder != null && File.Exists(Path.Combine(SessionFolder, "session.json")));

            Assert.That(ChartsLeftToRight().Select(c => c.name),
                Is.EqualTo(new[] { "01-horsepower-mpg.json", "02-cylinders-horsepower.json", "10-displacement-3d.json" }));
            Assert.That(GameObject.Find("Space Error"), Is.Null);
            var json = File.ReadAllText(Path.Combine(SessionFolder, "session.json"));
            Assert.That(json, Does.Contain("  \"condition\": \"proactive\",\n"));
            Assert.That(json, Does.Contain("  \"sidecar\": \"" + _sidecar.Url + "\",\n"));
            Assert.That(json, Does.Contain("    \"model\": \"Qwen/Qwen3.5-9B\",\n"));
            Assert.That(_sidecar.Received.Select(r => r.Path), Is.EqualTo(new[] { "/health" }));
        }

        // ---- Moments and answers ----

        [UnityTest]
        public IEnumerator AMoment_IsCaptured_ThenPosted_AndAnswered_InThatOrder()
        {
            yield return OpenAndStart();

            // Facing the middle Chart from the start, both hands still, past the Chart Visit and the pause.
            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
            yield return Answered("H1");

            Assert.That(AgentEvents(), Is.EqualTo(new[]
            {
                "help_needed_moment H1", "capture_taken H1 captures/H1.jpg", "agent_request H1",
                "agent_response H1 200",
            }));
            var response = Events().OfType<AgentResponse>().Single();
            Assert.That((response.Card, response.Reason), Is.EqualTo(((Card)null, "model_silent")));
            var moment = _sidecar.Moments.Single();
            Assert.That(FakeSidecar.Member(FakeSidecar.Member(moment, "moment"), "id"), Is.EqualTo("\"H1\""));
            Assert.That(FakeSidecar.Member(FakeSidecar.Member(moment, "captures"), "view"),
                Is.EqualTo("\"captures/H1.jpg\""));
        }

        [UnityTest]
        public IEnumerator AMomentsCapture_ShowsTheSameViewAsTheVisitsStartCapture_TheHeadUnmoved()
        {
            yield return OpenAndStart();
            // A green block up and to the left of the head direction, nearer than the Charts, so where it falls tells
            // two views apart.
            var head = Camera.main.transform;
            var marker = GameObject.CreatePrimitive(PrimitiveType.Cube);
            Object.DestroyImmediate(marker.GetComponent<Collider>());
            marker.transform.position = head.position + head.forward * 1.2f - head.right * 0.45f + head.up * 0.2f;
            marker.transform.rotation = head.rotation;
            marker.transform.localScale = Vector3.one * 0.12f;
            var green = new Color32(0, 255, 0, 255);
            marker.GetComponent<Renderer>().material = new Material(Shader.Find("Unlit/Color")) { color = green };
            var at = CaptureFrame.Now().InFrame(marker.transform.position, "the marker");

            // Facing the middle Chart from the start: V1 starts at 1.5 s, and H1 falls due at 4.5 s.
            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
            yield return Answered("H1");

            Assert.That(Events().OfType<CaptureTaken>().Select(c => c.File),
                Is.EquivalentTo(new[] { "captures/V1-start.jpg", "captures/H1.jpg" }));
            yield return Captures.Saved("captures/V1-start.jpg");
            yield return Captures.Saved("captures/H1.jpg");
            var start = CapturePixels.Load(Path.Combine(SessionFolder, "captures", "V1-start.jpg"));
            var moment = CapturePixels.Load(Path.Combine(SessionFolder, "captures", "H1.jpg"));
            foreach (var capture in new[] { start, moment })
            {
                Assert.That(capture.Shows(green, at), Is.True, "the marker isn't where it should be in " + capture);
                Assert.That(capture.Shows(green, new Vector2(ViewCapture.Width - at.x, at.y)), Is.False,
                    capture + " is mirrored");
            }

            Assert.That(moment.ShareUnlike(start), Is.LessThan(0.001f), moment + " against " + start);
        }

        // ---- A slow or stopped sidecar ----

        [UnityTest]
        public IEnumerator ASidecarSlowToAnswer_IsWaitedFor_WithoutHoldingUpTheSpace_AndItsLatencyLogged()
        {
            _sidecar.Delay = 3;
            yield return OpenAndStart();

            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
            yield return WaitFor(() => _sidecar.Moments.Length > 0);
            // The Space carries on while it waits: the clock moves and the head is still sampled.
            yield return Clock.Pass(2.9);
            yield return new WaitForSecondsRealtime(0.5f);

            Assert.That(_sidecar.Moments, Has.Length.EqualTo(1));
            Assert.That(Events().OfType<AgentResponse>(), Is.Empty, "answered before the delay passed");
            Assert.That(Events().OfType<HeadSampled>().Max(h => h.SessionTime), Is.GreaterThan(7.5));

            yield return Clock.Pass(0.1);
            yield return Answered("H1");

            var request = Events().OfType<AgentRequest>().Single();
            var response = Events().OfType<AgentResponse>().Single();
            Assert.That(response.Status, Is.EqualTo(200));
            Assert.That(request.SessionTime, Is.EqualTo(5).Within(1e-6));
            Assert.That(response.Latency, Is.EqualTo(3).Within(1e-6), "on the session clock");
        }

        [UnityTest]
        public IEnumerator ClosingTheSpaceWhileTheSidecarHoldsItsAnswer_LeavesNoRequestUndisposed()
        {
            _sidecar.Delay = 60;
            yield return OpenAndStart();
            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
            yield return WaitFor(() => _sidecar.Moments.Length > 0);
            Assert.That(Events().OfType<AgentRequest>().Select(r => r.Id), Is.EqualTo(new[] { "H1" }));

            // The Space closes with the answer still to come, then the sidecar stops, so the request ends.
            foreach (var root in SceneManager.GetActiveScene().GetRootGameObjects()) Object.Destroy(root);
            yield return null;
            _sidecar.Stop();
            yield return new WaitForSecondsRealtime(1);
            // A request left undisposed logs an error as it's collected, which fails the test: as the next scene loads,
            // when Unity lets go of what the closed Space held, or here.
            yield return Resources.UnloadUnusedAssets();
            GC.Collect();
            GC.WaitForPendingFinalizers();
            yield return null;
        }

        [UnityTest]
        public IEnumerator StoppingTheSidecarMidSession_ThenReachingAMoment_LogsStatus0AndAnError_AndCarriesOn()
        {
            yield return OpenAndStart();
            var chart = ChartsLeftToRight()[1];

            _sidecar.Stop();
            // H1, on the middle Chart.
            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
            yield return Answered("H1");

            var response = Events().OfType<AgentResponse>().Single();
            Assert.That(response.Status, Is.EqualTo(0));
            Assert.That(response.Error, Is.Not.Null.And.Not.Empty);
            Assert.That(response.Card, Is.Null);
            // The Space carries on: a Dwell, then a pause, still reaches a moment, which is still posted.
            yield return Dwell(Hand.Right, chart, 0);
            yield return Clock.Pass(3);
            yield return Answered("H2");
            Assert.That(AgentEvents(), Is.EqualTo(new[]
            {
                "help_needed_moment H1", "capture_taken H1 captures/H1.jpg", "agent_request H1", "agent_response H1 0",
                "help_needed_moment H2", "capture_taken H2 captures/H2.jpg", "agent_request H2", "agent_response H2 0",
            }));
            Assert.That(ChartsLeftToRight(), Has.Length.EqualTo(3));
            Assert.That(GameObject.Find("Space Error"), Is.Null);
        }
    }
}
