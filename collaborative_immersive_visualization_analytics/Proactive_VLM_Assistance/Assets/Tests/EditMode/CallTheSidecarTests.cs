using System;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// What the Space says to the agent's sidecar under <c>proactive</c>, and the error that keeps the Space closed when
    /// the health check fails.
    /// </summary>
    public class CallTheSidecarTests
    {
        private const string Url = "http://127.0.0.1:8765";

        [Test]
        public void TheEndpoints_AreJoinedOnToTheSidecarUrl()
        {
            Assert.That(Sidecar.HealthUrl(Url), Is.EqualTo("http://127.0.0.1:8765/health"));
            Assert.That(Sidecar.MomentUrl(Url), Is.EqualTo("http://127.0.0.1:8765/moment"));
            Assert.That(Sidecar.StepUrl(Url), Is.EqualTo("http://127.0.0.1:8765/step"));
        }

        [Test]
        public void TheHealthCheck_GivesTheSessionFolderAndCondition()
        {
            Assert.That(Sidecar.HealthBody(@"C:\Recordings\2026-10-23T20-46-05Z_Iris", Condition.Proactive),
                Is.EqualTo("{\"session_folder\":\"C:\\\\Recordings\\\\2026-10-23T20-46-05Z_Iris\"," +
                           "\"condition\":\"proactive\"}"));
        }

        [Test]
        public void AHealthCheckAnswered200_IsNoError()
        {
            Assert.That(Sidecar.HealthError(Url, 200, "{\"status\":\"ok\"}", null), Is.Null);
        }

        [Test]
        public void ASidecarThatCantBeReached_IsAnError_NamingItsUrl_AndWhatToDo()
        {
            Assert.That(Sidecar.HealthError(Url, 0, null, "Cannot connect to destination host"), Is.EqualTo(
                "The agent's sidecar at http://127.0.0.1:8765 can't be reached (Cannot connect to destination " +
                "host). Start it as the README says, or launch with --condition none."));
        }

        [Test]
        public void ASidecarThatRefusesTheSession_IsAnError_NamingItsUrl_AndGivingItsReason()
        {
            Assert.That(Sidecar.HealthError(Url, 422,
                    "{\"error\":\"The sidecar can't answer under --condition \\\"linker\\\", only under proactive.\"}",
                    "HTTP/1.1 422 Unprocessable Entity"),
                Is.EqualTo("The agent's sidecar at http://127.0.0.1:8765 refused the session (HTTP 422): The " +
                           "sidecar can't answer under --condition \"linker\", only under proactive."));
        }

        [TestCase("Not Found")]
        [TestCase("{\"detail\":\"Not Found\"}")]
        [TestCase(null)]
        public void AnythingElseAnsweringThere_IsAnError_NamingItsUrl_AndTheStatus(string body)
        {
            Assert.That(Sidecar.HealthError(Url, 404, body, "HTTP/1.1 404 Not Found"), Is.EqualTo(
                "The agent's sidecar at http://127.0.0.1:8765 refused the session (HTTP 404). Is something else " +
                "listening there?"));
        }

        [Test]
        public void AHealthCheckAnswer_GivesTheModelTheSidecarCalls_ForSessionJson()
        {
            var body = "{\"status\":\"ok\",\"session_folder\":\"C:/Recordings/s\",\"condition\":\"proactive\"," +
                       "\"model\":{\"base_url\":\"http://127.0.0.1:8000/v1\",\"model\":\"Qwen/Qwen3.5-9B\"," +
                       "\"timeout_seconds\":30,\"enable_thinking\":false,\"top_p\":0.8}}";

            Assert.That(Sidecar.HealthModel(body), Is.EqualTo(
                "{\"base_url\":\"http://127.0.0.1:8000/v1\",\"model\":\"Qwen/Qwen3.5-9B\",\"timeout_seconds\":30," +
                "\"enable_thinking\":false,\"top_p\":0.8}"));
        }

        [TestCase("{\"status\":\"ok\",\"condition\":\"proactive\",\"model\":null}")]
        [TestCase("{\"status\":\"ok\"}")]
        [TestCase("{\"status\":\"ok\",\"model\":\"Qwen/Qwen3.5-9B\"}")]
        [TestCase("ok")]
        [TestCase(null)]
        public void AHealthCheckAnswerWithNoModelObject_GivesNoModel(string body)
        {
            Assert.That(Sidecar.HealthModel(body), Is.Null);
        }

        // ---- Each post, and the sidecar's answer, logged to events.jsonl ----

        private static readonly DateTime Start = new DateTime(2026, 10, 23, 20, 46, 5, DateTimeKind.Utc);

        private const string OfferCard =
            "{\"card_text\":\"It seems as if <u>this row</u> is hard to read. Shall I look?\"," +
            "\"chart\":\"C2\",\"cited_ids\":[\"D1\",\"D7\"]}";

        [Test]
        public void ARequest_IsOneLineOfEventsJsonl_NamingWhatWasPostedAndWhereItWent_AndReadsBack()
        {
            var request = new AgentRequest(33.02, Start.AddSeconds(33.02), "H9", "http://127.0.0.1:8765/moment");

            Assert.That(request.ToJsonLine(), Is.EqualTo(
                "{\"type\":\"agent_request\",\"session_time\":33.02,\"utc\":\"2026-10-23T20:46:38.020000Z\"," +
                "\"id\":\"H9\",\"url\":\"http://127.0.0.1:8765/moment\"}"));
            var read = (AgentRequest)SessionEvent.Parse(request.ToJsonLine());
            Assert.That(new[] { read.Id, read.Url }, Is.EqualTo(new[] { "H9", "http://127.0.0.1:8765/moment" }));
        }

        [Test]
        public void AResponseWithACard_IsLoggedWhole_WithItsLatencyAndStatus_AndGivesItsCard()
        {
            var body = "{\"moment\":\"H9\",\"condition\":\"proactive\",\"card\":" + OfferCard + ",\"reason\":null}";

            var response = AgentResponse.Received(33.25, Start.AddSeconds(33.25), "H9", 0.031, 200, body, null);

            Assert.That(response.ToJsonLine(), Is.EqualTo(
                "{\"type\":\"agent_response\",\"session_time\":33.25,\"utc\":\"2026-10-23T20:46:38.250000Z\"," +
                "\"id\":\"H9\",\"latency\":0.031,\"status\":200,\"response\":" + body + ",\"error\":null}"));
            Assert.That(response.Error, Is.Null);
            Assert.That(response.Reason, Is.Null);
            var card = response.Card;
            Assert.That(card.Text, Is.EqualTo("It seems as if <u>this row</u> is hard to read. Shall I look?"));
            Assert.That(card.Chart, Is.EqualTo("C2"));
            Assert.That(card.CitedIds, Is.EqualTo(new[] { "D1", "D7" }));
        }

        [Test]
        public void AResponseWithNoCard_GivesTheSidecarsReason()
        {
            var response = AgentResponse.Received(26.1, Start.AddSeconds(26.1), "H5", 0.004, 200,
                "{\"moment\":\"H5\",\"condition\":\"proactive\",\"card\":null,\"reason\":\"model_silent\"}", null);

            Assert.That(response.Card, Is.Null);
            Assert.That(response.Reason, Is.EqualTo("model_silent"));
            Assert.That(response.Error, Is.Null);
        }

        [TestCase("link", TestName = "A Link Card")]
        [TestCase("attention", TestName = "An attention Card")]
        [TestCase("offer", TestName = "An offer with its rung")]
        public void ACardOfTheOldDesign_IsNoCard(string rung)
        {
            var response = AgentResponse.Received(26.1, Start.AddSeconds(26.1), "H5", 0.004, 200,
                "{\"card\":{\"rung\":\"" + rung + "\",\"card_text\":\"You have read 9 of this Chart's 150 Marks.\"," +
                "\"chart\":null,\"cited_ids\":[]},\"reason\":null}", null);

            Assert.That(response.Card, Is.Null);
        }

        [Test]
        public void AnOffer_MayBeAboutNoChart()
        {
            var response = AgentResponse.Received(26.1, Start.AddSeconds(26.1), "H5", 0.004, 200,
                "{\"card\":{\"card_text\":\"It seems as if you are looking around.\"," +
                "\"chart\":null,\"cited_ids\":[]},\"reason\":null}", null);

            Assert.That(response.Card.Chart, Is.Null);
            Assert.That(response.Card.CitedIds, Is.Empty);
        }

        [Test]
        public void NoAnswer_IsLoggedWithTheNetworksError_AndGivesNoCard()
        {
            var response = AgentResponse.Received(33.25, Start.AddSeconds(33.25), "H9", 2.5, 0, null,
                "Cannot connect to destination host");

            Assert.That(response.ToJsonLine(), Does.EndWith(
                "\"id\":\"H9\",\"latency\":2.5,\"status\":0,\"response\":null," +
                "\"error\":\"Cannot connect to destination host\"}"));
            Assert.That(response.Card, Is.Null);
            Assert.That(response.Reason, Is.Null);
        }

        [Test]
        public void AnErrorAnswer_IsLoggedWhole_WithTheStatus_AndGivesNoCard()
        {
            var body = "{\"moment\":\"H9\",\"condition\":\"proactive\",\"error\":\"The moment isn't in the " +
                       "moment's form: space: Field required.\",\"card\":null,\"reason\":\"invalid_moment\"}";

            var response = AgentResponse.Received(33.25, Start.AddSeconds(33.25), "H9", 0.01, 422, body,
                "HTTP/1.1 422 Unprocessable Entity");

            Assert.That(response.ToJsonLine(), Does.EndWith(
                "\"status\":422,\"response\":" + body + ",\"error\":\"HTTP/1.1 422 Unprocessable Entity\"}"));
            Assert.That(response.Card, Is.Null);
            Assert.That(response.Reason, Is.EqualTo("invalid_moment"));
        }

        [TestCase("Internal Server Error")]
        [TestCase("[1, 2]")]
        public void AnAnswerThatIsntAJsonObject_IsLoggedAsAnError_AndGivesNoCard(string body)
        {
            var response = AgentResponse.Received(33.25, Start.AddSeconds(33.25), "H9", 0.01, 200, body, null);

            Assert.That(response.ToJsonLine(), Does.EndWith(
                "\"status\":200,\"response\":null,\"error\":\"The answer isn't a JSON object.\"}"));
            Assert.That(response.Card, Is.Null);
        }

        [Test]
        public void AResponse_ReadsBack()
        {
            var body = "{\"moment\":\"H9\",\"card\":" + OfferCard + ",\"reason\":null}";
            var line = AgentResponse.Received(33.25, Start.AddSeconds(33.25), "H9", 0.031, 200, body, null)
                .ToJsonLine();

            var read = (AgentResponse)SessionEvent.Parse(line);

            Assert.That(read.ToJsonLine(), Is.EqualTo(line));
            Assert.That(new object[] { read.Id, read.Latency, read.Status, read.Card.Text },
                Is.EqualTo(new object[] { "H9", 0.031, 200L,
                    "It seems as if <u>this row</u> is hard to read. Shall I look?" }));
        }
    }
}
