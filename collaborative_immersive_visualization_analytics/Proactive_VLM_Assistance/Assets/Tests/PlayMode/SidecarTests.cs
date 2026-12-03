using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Opening the fixture <c>cars</c> Space under <c>proactive</c>, which calls the agent's sidecar: with no sidecar
    /// the Space refuses to open; with one, each Help-Needed Moment's request is posted to it.
    /// </summary>
    public class SidecarTests
    {
        private string _recordings;
        private FakeSidecar _sidecar;

        [SetUp]
        public void MakeRecordingsFolder()
        {
            _recordings = NewRecordingsFolder();
        }

        [UnityTearDown]
        public IEnumerator RestoreLaunch_StopTheSidecar_AndDeleteTheRecordingsFolder()
        {
            yield return Close();
            _sidecar?.Dispose();
            _sidecar = null;
            Directory.Delete(_recordings, true);
        }

        private IEnumerator Launch(params string[] args) => Open(_recordings, null, args);

        private static string[] ChartNames() =>
            GameObject.FindGameObjectsWithTag("DxRVis").Select(c => c.name).ToArray();

        private static string ShownText() =>
            string.Join(" ", Object.FindObjectsOfType<TextMesh>().Select(t => t.text.Replace('\n', ' ')));

        [UnityTest]
        public IEnumerator WithNoSidecar_OpensNoChart_ShowsTheErrorNamingTheUrl_AndLeavesNoSessionFolder()
        {
            var url = "http://127.0.0.1:" + FakeSidecar.FreePort();
            LogAssert.Expect(LogType.Error, new Regex("^The agent's sidecar at " + Regex.Escape(url) +
                                                      @" can't be reached \(.+\)\. Start it as the README says, " +
                                                      @"or launch with --condition none\.$"));

            yield return Launch("--dataset", "cars", "--condition", "proactive", "--sidecar", url);
            yield return WaitFor(() => GameObject.Find("Space Error") != null);
            yield return null;

            Assert.That(ChartNames(), Is.Empty);
            Assert.That(ShownText(), Does.Contain("The agent's sidecar at " + url + " can't be reached"));
            Assert.That(Directory.GetDirectories(_recordings), Is.Empty);
        }

        [UnityTest]
        public IEnumerator ASidecarThatRefusesTheSession_StopsTheSpace_WithItsReason()
        {
            _sidecar = new FakeSidecar((path, body) =>
                (422, "{\"error\":\"The sidecar answers only under --condition proactive, not \\\"none\\\".\"}"));
            const string error = "The agent's sidecar at {0} refused the session (HTTP 422): The sidecar answers " +
                                 "only under --condition proactive, not \"none\".";
            LogAssert.Expect(LogType.Error, string.Format(error, _sidecar.Url));

            yield return Launch("--dataset", "cars", "--condition", "proactive", "--sidecar", _sidecar.Url);
            yield return WaitFor(() => GameObject.Find("Space Error") != null);
            yield return null;

            Assert.That(ChartNames(), Is.Empty);
            Assert.That(Directory.GetDirectories(_recordings), Is.Empty);
        }

        private const string Text = "It seems as if you are looking for something. Shall I look at this Chart with you?";

        private const string Offer =
            "{\"card_text\":\"" + Text + "\",\"chart\":\"C2\",\"cited_ids\":[]}";

        /// <summary>
        /// Launches under <c>proactive</c> with a quick Chart Visit and pause, then raises the head, which with no
        /// headset stays at the floor, to eye height: it faces the middle of the arc, a Chart Visit starts, and the
        /// moment <c>H1</c> falls due a second after.
        /// </summary>
        private IEnumerator LaunchAndFaceTheMiddleChart()
        {
            yield return Launch("--dataset", "cars", "--condition", "proactive", "--sidecar", _sidecar.Url,
                "--chart-visit-threshold", "0.2", "--pause-threshold", "1");
            yield return WaitFor(() => Directory.GetDirectories(_recordings).Length > 0);
        }

        private static void RaiseTheHead() => GameObject.Find("XR Origin").transform.position = new Vector3(0, 1.2f, 0);

        [UnityTest]
        public IEnumerator WithASidecar_GivesItTheSession_ThenPostsEachMomentsRequest_WithItsCapture()
        {
            _sidecar = FakeSidecar.AsUnderProactive(moment => (Offer, null));

            yield return LaunchAndFaceTheMiddleChart();
            var folder = Directory.GetDirectories(_recordings).Single();
            var answers = new List<(string Moment, AgentResponse Response)>();
            Object.FindObjectOfType<SidecarLink>().Answered += (m, r) => answers.Add((m.Id, r));
            RaiseTheHead();
            yield return WaitFor(() => answers.Count > 0);

            Assert.That(ChartNames(), Has.Length.EqualTo(3));
            var received = _sidecar.Received.ToArray();
            Assert.That(received.Select(r => r.Path), Is.EqualTo(new[] { "/health", "/moment" }));
            Assert.That(received[0].Body, Is.EqualTo(
                "{\"session_folder\":\"" + folder.Replace("\\", "\\\\") + "\",\"condition\":\"proactive\"}"));
            var moment = received[1].Body;
            Assert.That(moment, Does.StartWith("{\"moment\":{\"id\":\"H1\",\"kind\":\"pause\","));
            Assert.That(moment, Does.Contain("\"captures\":{\"view\":\"captures/H1.jpg\","));
            Assert.That(received[1].ViewSavedFirst, Is.True, "the moment came before its capture was saved");

            var events = ReadShared(Path.Combine(folder, "events.jsonl"))
                .Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries)
                .Where(l => !l.StartsWith("{\"type\":\"head_sampled\"")).Select(SessionEvent.Parse).ToArray();
            var capture = events.OfType<CaptureTaken>().Single(c => c.Moment != null);
            Assert.That(new[] { capture.File, capture.ChartVisit, capture.Dwell, capture.Moment },
                Is.EqualTo(new[] { "captures/H1.jpg", null, null, "H1" }));
            var request = events.OfType<AgentRequest>().Single();
            Assert.That(new[] { request.Id, request.Url }, Is.EqualTo(new[] { "H1", _sidecar.Url + "/moment" }));
            var response = events.OfType<AgentResponse>().Single();
            Assert.That(response.Id, Is.EqualTo("H1"));
            Assert.That(response.Status, Is.EqualTo(200));
            Assert.That(response.Latency, Is.GreaterThan(0).And.LessThan(5));
            Assert.That(response.Card.Text, Is.EqualTo(Text));
            Assert.That(Array.IndexOf(events, request), Is.GreaterThan(Array.IndexOf(events, capture)));
            Assert.That(response.SessionTime, Is.GreaterThanOrEqualTo(request.SessionTime));
            Assert.That(answers.Select(a => a.Moment + " " + a.Response.Card.Chart), Is.EqualTo(new[] { "H1 C2" }));
        }

        [UnityTest]
        public IEnumerator SessionJson_RecordsTheModelTheSidecarCalls()
        {
            _sidecar = new FakeSidecar((path, body) => path == "/health"
                ? (200, "{\"status\":\"ok\",\"condition\":\"proactive\",\"model\":{\"base_url\":" +
                        "\"http://127.0.0.1:8000/v1\",\"model\":\"Qwen/Qwen3.5-9B\",\"enable_thinking\":false}}")
                : (200, "{\"card\":null,\"reason\":\"model_silent\"}"));

            yield return Launch("--dataset", "cars", "--condition", "proactive", "--sidecar", _sidecar.Url);
            yield return WaitFor(() => Directory.GetDirectories(_recordings).Length > 0);
            yield return null;

            var json = File.ReadAllText(Path.Combine(Directory.GetDirectories(_recordings).Single(), "session.json"));
            Assert.That(json, Does.Contain(
                "  \"model\": {\n" +
                "    \"base_url\": \"http://127.0.0.1:8000/v1\",\n" +
                "    \"model\": \"Qwen/Qwen3.5-9B\",\n" +
                "    \"enable_thinking\": false\n" +
                "  },\n"));
        }

        [UnityTest]
        public IEnumerator AnOfferTheSidecarAnswersWith_ShowsAboveTheFacedChart_AndIsLogged()
        {
            _sidecar = FakeSidecar.AsUnderProactive(moment => (Offer, null));

            yield return LaunchAndFaceTheMiddleChart();
            var folder = Directory.GetDirectories(_recordings).Single();
            var view = Object.FindObjectOfType<CardView>();
            RaiseTheHead();
            yield return WaitFor(() => view.Showing != null);
            yield return null;

            var shown = view.Showing;
            Assert.That(new[] { shown.Moment, shown.Chart, shown.Card.Chart },
                Is.EqualTo(new[] { "H1", "02-cylinders-horsepower.json", "C2" }), "above the middle Chart, faced");
            Assert.That(ShownText(), Does.Contain(Text));
            var chart = GameObject.Find(shown.Chart).GetComponentsInChildren<Renderer>()
                .Select(r => r.bounds).Aggregate((a, b) =>
                {
                    a.Encapsulate(b);
                    return a;
                });
            var panel = view.Placement.Find("Card Panel").GetComponent<Renderer>().bounds;
            Assert.That(panel.min.y, Is.GreaterThan(chart.max.y), "the Card never covers its Chart");
            Assert.That(panel.min.y, Is.LessThan(chart.max.y + 0.2f), "but stands just above it");
            Assert.That(chart.center.x, Is.InRange(panel.min.x, panel.max.x));
            Assert.That(panel.size.x, Is.GreaterThan(0.3f));

            var events = ReadShared(Path.Combine(folder, "events.jsonl"))
                .Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries)
                .Where(l => !l.StartsWith("{\"type\":\"head_sampled\"")).Select(SessionEvent.Parse).ToList();
            var response = events.OfType<AgentResponse>().Single();
            var logged = events.OfType<CardShown>().Single();
            Assert.That(events.IndexOf(logged), Is.EqualTo(events.IndexOf(response) + 1));
            Assert.That(logged.ToJsonLine(), Is.EqualTo(shown.ToJsonLine()));
            Assert.That(logged.Hand, Is.EqualTo(Hand.Right), "no hand had pointed yet");
        }

        [UnityTest]
        public IEnumerator TheLink_PostsSomethingOtherThanAMomentsRequest_WithAViewCapture_LoggedAsAMomentIs()
        {
            _sidecar = new FakeSidecar((path, body) => path == "/health"
                ? (200, "{\"status\":\"ok\"}")
                : (200, "{\"answer\":\"to what was asked\"}"));
            // The head stays at the floor, facing no Chart, and the pause never ends, so no moment is found.
            yield return Launch("--dataset", "cars", "--condition", "proactive", "--sidecar", _sidecar.Url,
                "--pause-threshold", "1000");
            yield return WaitFor(() => Directory.GetDirectories(_recordings).Length > 0);
            var folder = Directory.GetDirectories(_recordings).Single();
            var link = Object.FindObjectOfType<SidecarLink>();
            AgentResponse answer = null;

            var file = link.CaptureView("M1", out var saved);
            link.Post("M1", _sidecar.Url + "/other", "{\"view\":\"" + file + "\"}", saved, a => answer = a);
            yield return WaitFor(() => answer != null);
            yield return null;

            Assert.That(file, Is.EqualTo("captures/M1.jpg"));
            var posted = _sidecar.Received.Single(r => r.Path != "/health");
            Assert.That(new[] { posted.Path, posted.Body },
                Is.EqualTo(new[] { "/other", "{\"view\":\"captures/M1.jpg\"}" }));
            Assert.That(posted.ViewSavedFirst, Is.True, "it came before its capture was saved");

            var events = ReadShared(Path.Combine(folder, "events.jsonl"))
                .Split(new[] { '\n' }, StringSplitOptions.RemoveEmptyEntries)
                .Where(l => !l.StartsWith("{\"type\":\"head_sampled\"")).Select(SessionEvent.Parse).ToList();
            var capture = events.OfType<CaptureTaken>().Single();
            Assert.That(new[] { capture.File, capture.ChartVisit, capture.Dwell, capture.Moment },
                Is.EqualTo(new[] { "captures/M1.jpg", null, null, "M1" }));
            var request = events.OfType<AgentRequest>().Single();
            Assert.That(new[] { request.Id, request.Url }, Is.EqualTo(new[] { "M1", _sidecar.Url + "/other" }));
            var response = events.OfType<AgentResponse>().Single();
            Assert.That(response.Id, Is.EqualTo("M1"));
            Assert.That(response.Status, Is.EqualTo(200));
            Assert.That(response.ToJsonLine(), Does.Contain("\"response\":{\"answer\":\"to what was asked\"}"));
            Assert.That(answer.ToJsonLine(), Is.EqualTo(response.ToJsonLine()));
            Assert.That(events.OfType<CardSuppressed>(), Is.Empty, "its answer goes to whoever posted it, not to the Cards");
        }
    }
}
