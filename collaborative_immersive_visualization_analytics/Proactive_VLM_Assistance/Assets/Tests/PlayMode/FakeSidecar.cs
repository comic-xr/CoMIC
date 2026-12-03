using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// A stand-in for the agent's sidecar on a free port of 127.0.0.1, under the test's control: it answers each
    /// request as told, and on demand refuses the health check, holds back its answers to moments, or stops, as the
    /// real one does when it is started wrong, slow or killed. It keeps every request it receives, with whether the
    /// captures a moment names were already saved when it came.
    /// </summary>
    /// <remarks>
    /// Each request is answered on its own thread, so a held-back answer never holds back the next request, and
    /// nothing that happens to one (the Space closing its end, the sidecar stopping) ever throws on a thread, which
    /// Unity would log as an error and fail the test with.
    /// </remarks>
    public sealed class FakeSidecar : IDisposable
    {
        /// <summary>The model it says it calls, as JSON.</summary>
        public const string Model =
            "{\"base_url\":\"http://127.0.0.1:8000/v1\",\"model\":\"Qwen/Qwen3.5-9B\",\"enable_thinking\":false}";

        /// <summary>Where it listens, a scheme, host and port, as <c>--sidecar</c> takes it.</summary>
        public string Url { get; }

        /// <summary>
        /// Every request received, in order, with whether the captures its moment names were saved first: the view's,
        /// and every Chart Projection's (true when it names none).
        /// </summary>
        public ConcurrentQueue<(string Path, string Body, bool ViewSavedFirst, bool ProjectionsSavedFirst)> Received
        {
            get;
        } = new ConcurrentQueue<(string, string, bool, bool)>();

        /// <summary>The bodies of the Help-Needed Moments' requests received, in order.</summary>
        public string[] Moments => Received.Where(r => r.Path == "/moment").Select(r => r.Body).ToArray();

        /// <summary>The bodies of the agent's steps received, in order.</summary>
        public string[] Steps => Received.Where(r => r.Path == "/step").Select(r => r.Body).ToArray();

        /// <summary>
        /// How long it holds back each answer to a moment or step, in seconds on <see cref="_clock"/>, from when it
        /// came; 0, the default, answers at once. One already held keeps the delay it came under.
        /// </summary>
        public double Delay { get; set; }

        private HttpListener _listener;
        private readonly Func<string, string, (int Status, string Body)> _answer;
        private readonly ISessionClock _clock;
        private volatile string _refusal;
        private volatile bool _stopped;
        private string _sessionFolder;

        /// <param name="answer">The status and body to answer a request with, from its path and body.</param>
        /// <param name="clock">
        /// The clock <see cref="Delay"/> is measured on: the session's own, such as a <see cref="HandClock"/>, so an
        /// answer comes once the test has moved it on that far; real time when none is given.
        /// </param>
        public FakeSidecar(Func<string, string, (int Status, string Body)> answer, ISessionClock clock = null)
        {
            _answer = answer;
            _clock = clock ?? new StopwatchClock();
            // The port is free when chosen but may be taken before it's listened on, by another test run on this PC.
            for (var attempt = 1;; attempt++)
            {
                Url = "http://127.0.0.1:" + FreePort();
                _listener = new HttpListener();
                _listener.Prefixes.Add(Url + "/");
                try
                {
                    _listener.Start();
                    break;
                }
                catch (Exception) when (attempt < 5)
                {
                    _listener.Close();
                }
            }

            new Thread(Serve) { IsBackground = true, Name = "Fake sidecar" }.Start();
        }

        /// <summary>
        /// A sidecar that answers as the real one does under <c>proactive</c>: the health check with success, and the
        /// model it calls (<see cref="Model"/>); each Help-Needed Moment as <paramref name="answer"/> says, given the
        /// moment's ID, with the Offer Card as JSON, or with null and the reason; and each of the agent's steps as
        /// <paramref name="step"/> says, given the step's ID, such as <c>H1-S2</c>, with its action and Finding as JSON,
        /// or null, and the reason, or null; with no <paramref name="step"/>, every step with the reason
        /// <c>model_error</c>. Unlike the real one, it calls no model, runs no check and writes no
        /// <c>triggers.jsonl</c>.
        /// </summary>
        public static FakeSidecar AsUnderProactive(Func<string, (string Card, string Reason)> answer,
            ISessionClock clock = null, Func<string, (string Action, string Finding, string Reason)> step = null) =>
            new FakeSidecar((path, body) =>
        {
            if (path == "/health") return (200, "{\"status\":\"ok\",\"model\":" + Model + "}");
            if (path == "/step")
            {
                var id = Regex.Match(body, "^\\{\"step\":\\{\"id\":\"([^\"]+)\"").Groups[1].Value;
                var (action, finding, none) = step?.Invoke(id) ?? (null, null, "model_error");
                return (200, "{\"step\":\"" + id + "\",\"condition\":\"proactive\",\"why\":" +
                             (none == null ? "\"Scripted.\"" : "null") + ",\"action\":" + (action ?? "null") +
                             ",\"finding\":" + (finding ?? "null") + ",\"reason\":" +
                             (none == null ? "null" : "\"" + none + "\"") + "}");
            }

            var moment = Regex.Match(body, "^\\{\"moment\":\\{\"id\":\"([^\"]+)\"").Groups[1].Value;
            var (card, reason) = answer(moment);
            return (200, "{\"moment\":\"" + moment + "\",\"condition\":\"proactive\",\"why\":\"Scripted.\",\"card\":" +
                         (card ?? "null") + ",\"reason\":" + (reason == null ? "null" : "\"" + reason + "\"") + "}");
        }, clock);

        /// <summary>
        /// From now on, answers the health check with HTTP 503 and <paramref name="error"/>, refusing the session, as
        /// the real sidecar does with its model server down. Moments and steps are answered as before.
        /// </summary>
        public void RefuseHealthChecks(string error = "The fake sidecar refuses every session.") => _refusal = error;

        /// <summary>
        /// Stops listening, as when the sidecar is killed: nothing answers at its URL any more, and any answer it was
        /// holding back is never given, its connection closed.
        /// </summary>
        public void Stop()
        {
            _stopped = true;
            try
            {
                _listener.Close();
            }
            catch (Exception)
            {
                // Already closed.
            }
        }

        public void Dispose() => Stop();

        /// <summary>A port on 127.0.0.1 that nothing listens on, as the system picks one.</summary>
        public static int FreePort()
        {
            var listener = new TcpListener(IPAddress.Loopback, 0);
            listener.Start();
            var port = ((IPEndPoint)listener.LocalEndpoint).Port;
            listener.Stop();
            return port;
        }

        /// <summary>
        /// The JSON text of the top-level member <paramref name="key"/> of the JSON object <paramref name="json"/>, as
        /// written; null when it has none.
        /// </summary>
        public static string Member(string json, string key)
        {
            var depth = 0;
            for (var i = 0; i < json.Length; i++)
            {
                var c = json[i];
                if (c == '"')
                {
                    var end = EndOfString(json, i);
                    if (depth == 1 && json.Substring(i + 1, end - i - 1) == key && Next(json, end + 1) == ':')
                    {
                        var start = json.IndexOf(':', end + 1) + 1;
                        while (char.IsWhiteSpace(json[start])) start++;
                        return json.Substring(start, EndOfValue(json, start) - start);
                    }

                    i = end;
                }
                else if (c == '{' || c == '[') depth++;
                else if (c == '}' || c == ']') depth--;
            }

            return null;
        }

        /// <summary>The index of the quote closing the string that opens at <paramref name="start"/>.</summary>
        private static int EndOfString(string json, int start)
        {
            for (var i = start + 1;; i++)
                if (json[i] == '\\') i++;
                else if (json[i] == '"') return i;
        }

        private static char Next(string json, int from)
        {
            while (from < json.Length && char.IsWhiteSpace(json[from])) from++;
            return from < json.Length ? json[from] : '\0';
        }

        /// <summary>The index just past the JSON value starting at <paramref name="start"/>.</summary>
        private static int EndOfValue(string json, int start)
        {
            var depth = 0;
            for (var i = start; i < json.Length; i++)
            {
                var c = json[i];
                if (c == '"')
                {
                    i = EndOfString(json, i);
                    if (depth == 0) return i + 1;
                }
                else if (c == '{' || c == '[') depth++;
                else if (c == '}' || c == ']')
                {
                    if (depth == 0) return i;
                    if (--depth == 0) return i + 1;
                }
                else if (depth == 0 && (c == ',' || char.IsWhiteSpace(c))) return i;
            }

            return json.Length;
        }

        private void Serve()
        {
            while (!_stopped)
            {
                HttpListenerContext context;
                try
                {
                    context = _listener.GetContext();
                }
                catch (Exception)
                {
                    return; // Stopped.
                }

                new Thread(() => Answer(context)) { IsBackground = true, Name = "Fake sidecar answer" }.Start();
            }
        }

        private void Answer(HttpListenerContext context)
        {
            try
            {
                var came = _clock.Elapsed;
                string body;
                using (var reader = new StreamReader(context.Request.InputStream, Encoding.UTF8))
                    body = reader.ReadToEnd();
                var path = context.Request.Url.AbsolutePath;
                var folder = Regex.Match(body, "\"session_folder\":\"((?:[^\"\\\\]|\\\\.)*)\"");
                if (folder.Success) _sessionFolder = folder.Groups[1].Value.Replace("\\\\", "\\");
                Received.Enqueue((path, body, Saved(body, "\"view\":\"([^\"]+)\""),
                    Regex.Matches(body, "\"file\":\"(projections/[^\"]+)\"").Cast<Match>()
                        .All(m => Saved(m.Value, "\"file\":\"([^\"]+)\""))));

                int status;
                string answer;
                var refusal = _refusal;
                if (path == "/health" && refusal != null)
                    (status, answer) = (503, "{\"error\":\"" + refusal.Replace("\\", "\\\\").Replace("\"", "\\\"") +
                                             "\"}");
                else
                    (status, answer) = _answer(path, body);

                if (path != "/health")
                {
                    var delay = TimeSpan.FromSeconds(Delay);
                    while (!_stopped && _clock.Elapsed - came < delay) Thread.Sleep(5);
                }

                if (_stopped)
                {
                    context.Response.Abort();
                    return;
                }

                var bytes = Encoding.UTF8.GetBytes(answer);
                context.Response.StatusCode = status;
                context.Response.ContentType = "application/json";
                context.Response.ContentLength64 = bytes.Length;
                context.Response.OutputStream.Write(bytes, 0, bytes.Length);
                context.Response.Close();
            }
            catch (Exception)
            {
                // The Space closed its end, or the sidecar stopped, while it answered: there's no one to answer.
                try
                {
                    context.Response.Abort();
                }
                catch (Exception)
                {
                    // Already gone.
                }
            }
        }

        /// <summary>Whether the capture the first group of <paramref name="pattern"/> names in a request is on disk.</summary>
        private bool Saved(string body, string pattern)
        {
            var file = Regex.Match(body, pattern);
            return file.Success && _sessionFolder != null &&
                   File.Exists(Path.Combine(_sessionFolder, file.Groups[1].Value));
        }
    }
}
