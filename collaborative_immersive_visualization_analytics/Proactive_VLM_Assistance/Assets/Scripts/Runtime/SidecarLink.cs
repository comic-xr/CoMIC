using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using System.Threading.Tasks;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.Networking;

namespace ProactiveVLM
{
    /// <summary>
    /// The Space's link to the agent's sidecar (ADR 0007): the health check as the Space opens, then at each
    /// Help-Needed Moment a capture of the User's view and the faced Chart's Chart Projections, and the moment's request
    /// posted to the sidecar once they're saved. Each request and answer is logged to <c>events.jsonl</c>, and nothing
    /// waits on the network on the main thread. Anything else can capture the view and post the same way
    /// (<see cref="CaptureView"/>, <see cref="Post(string, string, string, Task, Action{AgentResponse})"/>).
    /// </summary>
    public sealed class SidecarLink : MonoBehaviour
    {
        /// <summary>How long the health check may take; a sidecar on this PC answers at once.</summary>
        private const int HealthTimeoutSeconds = 5;

        /// <summary>How long a post may take: the sidecar times its own model calls out sooner.</summary>
        private const int PostTimeoutSeconds = 60;

        private SessionLog _log;
        private ViewCapture _capture;
        private ChartProjections _projections;
        private string _momentUrl;

        /// <summary>The posts the sidecar hasn't answered yet.</summary>
        private readonly HashSet<UnityWebRequest> _unanswered = new HashSet<UnityWebRequest>();

        /// <summary>
        /// The sidecar answered about a Help-Needed Moment, or the request failed, as logged to <c>events.jsonl</c>:
        /// the moment, and the answer, with the Card the sidecar proposed, if any, still to be shown or not.
        /// </summary>
        public event Action<HelpNeededMoment, AgentResponse> Answered;

        /// <summary>
        /// A Help-Needed Moment's request was posted, or is about to be once its captures are saved, with its captures
        /// filled in, so an offer it brings can be worked on with the same request.
        /// </summary>
        public event Action<MomentRequest> MomentPosted;

        /// <summary>
        /// Checks the sidecar at <paramref name="sidecarUrl"/> answers, giving it the session's folder and condition,
        /// without waiting on the main thread.
        /// </summary>
        /// <param name="failed">Told why, naming the URL, when the sidecar can't be reached or refuses the session.</param>
        /// <param name="model">
        /// Told the model the sidecar calls and its settings, as JSON text for <c>session.json</c>, or null when it
        /// calls none, once it has answered with success.
        /// </param>
        public static IEnumerator Check(string sidecarUrl, string sessionFolder, Condition condition,
            Action<string> failed, Action<string> model = null)
        {
            using (var request = JsonPost(Sidecar.HealthUrl(sidecarUrl), Sidecar.HealthBody(sessionFolder, condition)))
            {
                request.timeout = HealthTimeoutSeconds;
                yield return request.SendWebRequest();
                var error = Sidecar.HealthError(sidecarUrl, request.responseCode, request.downloadHandler.text,
                    request.error);
                if (error != null) failed(error);
                else model?.Invoke(Sidecar.HealthModel(request.downloadHandler.text));
            }
        }

        /// <summary>
        /// Posts each Help-Needed Moment's request (<see cref="SessionLog.MomentReady"/>) to the sidecar at
        /// <paramref name="sidecarUrl"/>, with a capture of the User's view and the Chart Projections
        /// <paramref name="projections"/> renders.
        /// </summary>
        public static SidecarLink Begin(SessionLog log, ViewCapture capture, ChartProjections projections,
            string sidecarUrl)
        {
            var link = new GameObject("Sidecar Link").AddComponent<SidecarLink>();
            link._log = log;
            link._capture = capture;
            link._projections = projections;
            link._momentUrl = Sidecar.MomentUrl(sidecarUrl);
            log.MomentReady += link.PostMoment;
            return link;
        }

        /// <summary>
        /// Captures the view for a Help-Needed Moment, as <c>captures/&lt;moment&gt;.jpg</c>, with the faced Chart's
        /// front and side Chart Projections, and posts its request once all three are saved; or logs why the model is
        /// left unasked, when no offer could show.
        /// </summary>
        private void PostMoment(MomentRequest request)
        {
            var (time, utc) = _log.Now();
            var unasked = _log.Cards.Unasked(request.Moment, time, utc);
            if (unasked != null)
            {
                _log.Write(unasked);
                return;
            }

            request.ViewCapture = CaptureView(request.Moment.Id, out var saved);
            // A moment is never posted facing no Chart: Unasked says no_faced_chart.
            var faced = request.Space.TagOf(request.Moment.FacedChart);
            var front = _projections.Take(faced, ProjectionSide.Front, out var frontSaved);
            var side = _projections.Take(faced, ProjectionSide.Side, out var sideSaved);
            request.Projections = new[] { front, side };
            Post(request.Moment, _momentUrl, request.ToJson(), Task.WhenAll(saved, frontSaved, sideSaved));
            MomentPosted?.Invoke(request);
        }

        /// <summary>
        /// Captures the User's view for something about to be posted, as <c>captures/&lt;id&gt;.jpg</c>, and logs it to
        /// <c>events.jsonl</c> under <paramref name="id"/>.
        /// </summary>
        /// <param name="saved">Done once the capture is saved, or can't be, which the capture logs as an error.</param>
        /// <returns>The capture's file, relative to the session folder.</returns>
        public string CaptureView(string id, out Task<bool> saved)
        {
            var file = "captures/" + id + ".jpg";
            _capture.Take(file, out saved);
            var (time, utc) = _log.Now();
            _log.Write(new CaptureTaken(time, utc, file, null, null, id));
            return file;
        }

        /// <summary>
        /// Posts <paramref name="body"/> about a Help-Needed Moment, as <see cref="Answered"/> tells:
        /// as <see cref="Post(string, string, string, Task, Action{AgentResponse})"/>, logged under its ID.
        /// </summary>
        public void Post(HelpNeededMoment moment, string url, string body, Task ready) =>
            Post(moment.Id, url, body, ready, answer => Answered?.Invoke(moment, answer));

        /// <summary>
        /// Posts <paramref name="body"/> to <paramref name="url"/> on the sidecar once <paramref name="ready"/> is
        /// done, without waiting on the main thread. The request and the answer are logged to <c>events.jsonl</c> under
        /// <paramref name="id"/>, and <paramref name="answered"/> is told the answer, or that the request failed. A
        /// Space closing first aborts the request, and no one is told.
        /// </summary>
        public void Post(string id, string url, string body, Task ready, Action<AgentResponse> answered) =>
            StartCoroutine(Send(id, url, body, ready, answered));

        private IEnumerator Send(string id, string url, string body, Task ready, Action<AgentResponse> answered)
        {
            // The sidecar is given the captures on disk. One that can't be saved is logged as an error by the capture;
            // the post still goes, naming a file that isn't there.
            while (!ready.IsCompleted) yield return null;
            using (var request = JsonPost(url, body))
            {
                request.timeout = PostTimeoutSeconds;
                var (sent, utc) = _log.Now();
                _log.Write(new AgentRequest(sent, utc, id, url));
                _unanswered.Add(request);
                yield return request.SendWebRequest();
                _unanswered.Remove(request);
                // On the session clock, as every time in the session's folder is.
                var (time, answeredUtc) = _log.Now();
                var answer = AgentResponse.Received(time, answeredUtc, id, Math.Round(time - sent, 6),
                    request.responseCode,
                    request.responseCode == 0 ? null : request.downloadHandler.text, request.error);
                _log.Write(answer);
                answered(answer);
            }
        }

        /// <summary>A POST of a raw JSON body, in UTF-8, as the sidecar reads it.</summary>
        private static UnityWebRequest JsonPost(string url, string json)
        {
            var request = new UnityWebRequest(url, UnityWebRequest.kHttpVerbPOST)
            {
                uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(json)),
                downloadHandler = new DownloadHandlerBuffer(),
            };
            request.SetRequestHeader("Content-Type", "application/json");
            return request;
        }

        private void OnDestroy()
        {
            if (_log != null) _log.MomentReady -= PostMoment;

            // A Space closing stops each Send where it waits, never leaving its using block, so the requests still
            // waiting for an answer are aborted and disposed here, or they leak their native buffers.
            foreach (var request in _unanswered)
            {
                request.Abort();
                request.Dispose();
            }

            _unanswered.Clear();
        }
    }
}
