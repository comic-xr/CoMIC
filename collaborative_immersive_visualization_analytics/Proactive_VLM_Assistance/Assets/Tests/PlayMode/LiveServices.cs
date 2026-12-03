using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Text;
using System.Threading.Tasks;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using static ProactiveVLM.Tests.FakeSidecar;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// What the live tests share: the real sidecar's and model server's URLs, a check that both answer, which ignores
    /// the test when either doesn't, and reading the JSON they write.
    /// </summary>
    public static class LiveServices
    {
        /// <summary>
        /// How long, in real time, a live test waits for an answer: past the Space's own 60 s limit on a request, so the
        /// Space, not the test, gives up first, and past a moment's two model calls, the Observation and the judgement,
        /// of up to 25 s each by the sidecar's model timeout.
        /// </summary>
        public const float ModelPatience = 70;

        /// <summary>The sidecar's URL: <c>LIVE_SIDECAR_URL</c>, or the README's default.</summary>
        public static string SidecarUrl => Setting("LIVE_SIDECAR_URL", "http://127.0.0.1:8765");

        /// <summary>The model server's base URL: <c>LIVE_MODEL_URL</c>, or the sidecar's default.</summary>
        public static string ModelUrl => Setting("LIVE_MODEL_URL", "http://127.0.0.1:8000/v1");

        private static string Setting(string variable, string fallback)
        {
            var value = Environment.GetEnvironmentVariable(variable);
            return string.IsNullOrWhiteSpace(value) ? fallback : value.Trim().TrimEnd('/');
        }

        /// <summary>
        /// The models the model server serves, from <c>GET &lt;model url&gt;/models</c>; ignores the test, before it
        /// opens anything, when it or the sidecar doesn't answer at its URL.
        /// </summary>
        public static string[] ModelsServed_OrIgnore()
        {
            if (Get(SidecarUrl + "/", out _, out var sidecarError) == 0)
                Assert.Ignore("The agent's sidecar doesn't answer at " + SidecarUrl + " (" + sidecarError + "). " +
                              "Start it as the README says, or set LIVE_SIDECAR_URL.");
            var status = Get(ModelUrl + "/models", out var models, out var modelError);
            if (status != 200)
                Assert.Ignore("The model server doesn't answer at " + ModelUrl + "/models (" +
                              (status == 0 ? modelError : "HTTP " + status) + "). " +
                              "Start it as the README says, or set LIVE_MODEL_URL.");
            return Items(Member(models, "data")).Select(m => Unquote(Member(m, "id"))).ToArray();
        }

        /// <summary>
        /// Checks <c>session.json</c>'s condition and model: the one the sidecar calls, on the model server checked,
        /// and one it serves.
        /// </summary>
        public static void AssertTheSessionCallsTheModelServed(string sessionFolder, string condition, string[] served)
        {
            var session = TestSpace.ReadShared(Path.Combine(sessionFolder, "session.json"));
            Assert.That(Member(session, "condition"), Is.EqualTo("\"" + condition + "\""));
            var model = Member(session, "model");
            Assert.That(model, Is.Not.Null.And.Not.EqualTo("null"), "session.json has no model");
            Assert.That(Unquote(Member(model, "base_url")).TrimEnd('/'), Is.EqualTo(ModelUrl),
                "the sidecar calls another model server than the one checked");
            Assert.That(served, Does.Contain(Unquote(Member(model, "model"))),
                "the sidecar calls a model the model server doesn't serve");
        }

        /// <summary>A GET, given 3 s: its HTTP status and body, or 0 and why nothing answered.</summary>
        /// <remarks>
        /// On a thread-pool thread, waited for no longer than that: on Unity's main thread, a GET to a port nothing
        /// listens on never returned, whatever its timeout.
        /// </remarks>
        private static int Get(string url, out string body, out string error)
        {
            var get = Task.Run(() =>
            {
                var status = GetHere(url, out var answer, out var why);
                return (status, answer, why);
            });
            if (!get.Wait(TimeSpan.FromSeconds(3)))
            {
                body = null;
                error = "no answer in 3 s";
                return 0;
            }

            body = get.Result.answer;
            error = get.Result.why;
            return get.Result.status;
        }

        private static int GetHere(string url, out string body, out string error)
        {
            body = null;
            error = null;
            var request = (HttpWebRequest)WebRequest.Create(url);
            request.Timeout = 2000;
            try
            {
                using (var response = (HttpWebResponse)request.GetResponse())
                using (var reader = new StreamReader(response.GetResponseStream()))
                {
                    body = reader.ReadToEnd();
                    return (int)response.StatusCode;
                }
            }
            catch (WebException e) when (e.Response is HttpWebResponse answered)
            {
                using (answered) return (int)answered.StatusCode;
            }
            catch (WebException e)
            {
                error = e.Message;
                return 0;
            }
        }

        // ---- Reading a live session ----

        /// <summary>
        /// The lines of the sidecar's <c>triggers.jsonl</c> in the session folder in <paramref name="recordings"/>, one
        /// for each moment and step it was asked about; none before it wrote one.
        /// </summary>
        public static string[] SidecarLog(string recordings)
        {
            var folder = TestSpace.SessionFolder(recordings);
            return folder != null && File.Exists(Path.Combine(folder, "triggers.jsonl"))
                ? TestSpace.Lines(recordings, "triggers.jsonl")
                : new string[0];
        }

        /// <summary>
        /// <paramref name="moment"/>'s line of <c>triggers.jsonl</c>; null when the sidecar logged none. Fails the test
        /// when it logged more than one, as the Space posts each moment once.
        /// </summary>
        public static string MomentLine(string[] lines, string moment)
        {
            var found = MomentLines(lines, moment);
            Assert.That(found.Length, Is.LessThanOrEqualTo(1),
                "triggers.jsonl has " + found.Length + " lines for " + moment + ", not one");
            return found.FirstOrDefault();
        }

        /// <summary>Every line of <c>triggers.jsonl</c> for <paramref name="moment"/>, as the sidecar logged them.</summary>
        private static string[] MomentLines(string[] lines, string moment) =>
            lines.Where(t => Member(t, "moment") == "\"" + moment + "\"").ToArray();

        /// <summary>
        /// Each moment, its request, answer and offer, and what became of each Offer Card shown, in order, as text.
        /// </summary>
        public static string Timeline(SessionEvent[] events) => string.Join(", ", events.Select(e =>
        {
            switch (e)
            {
                case HelpNeededMoment m: return m.Id + " " + HelpNeededMoment.NameOf(m.Kind) + " at " + m.SessionTime;
                case AgentRequest r: return "agent_request " + r.Id;
                case AgentResponse r: return "agent_response " + r.Id + " " + r.Status;
                case CardShown s: return "card_shown " + s.Moment;
                case CardSuppressed s: return "card_suppressed " + s.Moment + " " + s.Reason;
                case CardDismissed d: return "card_dismissed " + d.Moment;
                case CardIgnored i: return "card_ignored " + i.Moment;
                case OfferAccepted a: return "offer_accepted " + a.Moment;
                case FindingShown f: return "finding_shown " + f.Moment + " on " + f.Chart;
                case AgentUnfinished u: return "agent_unfinished " + u.Moment + " " + u.Reason;
                case AgentStopped s: return "agent_stopped " + s.Moment;
                case CardFaded f: return "card_faded " + f.Moment;
                default: return null;
            }
        }).Where(e => e != null));

        /// <summary>
        /// For the test log, a line per moment: its kind, then, for each one posted, the HTTP status, the sidecar's
        /// latency and the model call's, the model's finish reason, token counts and why, and the offer shown or why
        /// there is none.
        /// </summary>
        public static string Summary(SessionEvent[] events, string[] lines)
        {
            var text = new StringBuilder("The live session, a line per Help-Needed Moment:\n");
            foreach (var m in events.OfType<HelpNeededMoment>())
            {
                text.Append("  ").Append(m.Id).Append(' ').Append(HelpNeededMoment.NameOf(m.Kind)).Append(" at ")
                    .Append(m.SessionTime).Append(" s: ");
                var response = events.OfType<AgentResponse>().FirstOrDefault(r => r.Id == m.Id);
                var logged = MomentLines(lines, m.Id);
                var line = logged.FirstOrDefault();
                var shown = events.OfType<CardShown>().FirstOrDefault(s => s.Moment == m.Id);
                var suppressed = events.OfType<CardSuppressed>().FirstOrDefault(s => s.Moment == m.Id);
                text.Append("status ").Append(response?.Status.ToString() ?? "none");
                if (line != null)
                    text.Append(", latency ").Append(Member(line, "latency")).Append(" s, model ")
                        .Append(Member(line, "model_latency")).Append(" s, finish_reason ")
                        .Append(Member(line, "finish_reason")).Append(", usage ")
                        .Append(Member(line, "usage")).Append(", why ").Append(Member(line, "why"));
                else text.Append(", no triggers.jsonl line");
                if (logged.Length > 1) text.Append(", and ").Append(logged.Length - 1).Append(" more triggers.jsonl lines");
                if (shown != null) text.Append(", offer shown: \"").Append(shown.Card.Text).Append('"');
                else if (suppressed != null)
                    text.Append(", no offer shown: ").Append(suppressed.Reason)
                        .Append(suppressed.Card != null ? " (\"" + suppressed.Card.Text + "\")" : "");
                text.Append('\n');
            }

            return text.Append("Events: ").Append(Timeline(events)).ToString();
        }

        // ---- Reading JSON ----

        /// <summary>The JSON text of each item of the JSON list <paramref name="list"/>, as written.</summary>
        public static IEnumerable<string> Items(string list)
        {
            if (list == null || list == "null") yield break;
            var depth = 0;
            var start = -1;
            for (var i = 0; i < list.Length; i++)
            {
                var c = list[i];
                if (c == '"')
                {
                    if (depth == 1 && start < 0) start = i;
                    for (i++; list[i] != '"'; i++)
                        if (list[i] == '\\') i++;
                }
                else if (c == '[' || c == '{')
                {
                    if (depth == 1 && start < 0) start = i;
                    depth++;
                }
                else if (c == ']' || c == '}')
                {
                    if (--depth == 0 && start >= 0) yield return list.Substring(start, i - start).Trim();
                }
                else if (depth == 1 && c == ',')
                {
                    yield return list.Substring(start, i - start).Trim();
                    start = -1;
                }
                else if (depth == 1 && start < 0 && !char.IsWhiteSpace(c)) start = i;
            }
        }

        /// <summary>The text of the JSON string <paramref name="json"/>; null for JSON's null or nothing.</summary>
        public static string Unquote(string json)
        {
            if (json == null || json == "null") return null;
            var text = new StringBuilder();
            for (var i = 1; i < json.Length - 1; i++)
            {
                if (json[i] != '\\')
                {
                    text.Append(json[i]);
                    continue;
                }

                var escaped = json[++i];
                switch (escaped)
                {
                    case 'n': text.Append('\n'); break;
                    case 't': text.Append('\t'); break;
                    case 'r': text.Append('\r'); break;
                    case 'b': text.Append('\b'); break;
                    case 'f': text.Append('\f'); break;
                    case 'u':
                        text.Append((char)int.Parse(json.Substring(i + 1, 4), NumberStyles.HexNumber));
                        i += 4;
                        break;
                    default: text.Append(escaped); break;
                }
            }

            return text.ToString();
        }
    }
}
