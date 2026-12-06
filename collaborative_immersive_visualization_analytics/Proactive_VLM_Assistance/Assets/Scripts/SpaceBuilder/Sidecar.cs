namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// What the Space says to the agent's sidecar (ADR 0007): the health check as the Space opens, which gives it the
    /// session folder and condition; the endpoints each Help-Needed Moment's request and each of the agent's steps are
    /// posted to, under <c>proactive</c>; and the error that keeps the Space closed when the health check fails.
    /// </summary>
    public static class Sidecar
    {
        /// <param name="sidecarUrl"><c>--sidecar</c>'s URL, without a trailing slash.</param>
        public static string HealthUrl(string sidecarUrl) => sidecarUrl + "/health";

        /// <summary>Where each Help-Needed Moment's request is posted.</summary>
        /// <param name="sidecarUrl"><c>--sidecar</c>'s URL, without a trailing slash.</param>
        public static string MomentUrl(string sidecarUrl) => sidecarUrl + "/moment";

        /// <summary>Where each of the agent's steps on an accepted offer is posted.</summary>
        /// <param name="sidecarUrl"><c>--sidecar</c>'s URL, without a trailing slash.</param>
        public static string StepUrl(string sidecarUrl) => sidecarUrl + "/step";

        /// <summary>The health check's body: the folder the session will write to, and its condition.</summary>
        public static string HealthBody(string sessionFolder, Condition condition) => Json.Object(
            ("session_folder", Json.Of(sessionFolder)),
            ("condition", Json.Of(condition.ToString().ToLowerInvariant()))).Write();

        /// <summary>Why the health check failed, naming the sidecar's URL; null when it answered with success.</summary>
        /// <param name="sidecarUrl"><c>--sidecar</c>'s URL.</param>
        /// <param name="status">The HTTP status it answered with; 0 when nothing answered.</param>
        /// <param name="body">What it answered; null for nothing.</param>
        /// <param name="networkError">Why the request failed, as the network gives it; null when it didn't.</param>
        public static string HealthError(string sidecarUrl, long status, string body, string networkError)
        {
            var sidecar = "The agent's sidecar at " + sidecarUrl;
            if (status == 0)
                return sidecar + " can't be reached (" + (networkError ?? "no answer") +
                       "). Start it as the README says, or launch with --condition none.";
            if (status >= 200 && status < 300) return null;
            var refused = sidecar + " refused the session (HTTP " + status + ")";
            var error = ErrorIn(body);
            return error != null ? refused + ": " + error : refused + ". Is something else listening there?";
        }

        /// <summary>
        /// The model the sidecar calls, with its settings, from its answer to the health check, as JSON text for
        /// <c>session.json</c>; null when it gave none.
        /// </summary>
        /// <param name="body">What the sidecar answered the health check with; null for nothing.</param>
        public static string HealthModel(string body)
        {
            if (body == null || !Json.TryParse(body, out var json, out _)) return null;
            var model = json.Member("model");
            return model?.Type == Json.Kind.Object ? model.Write() : null;
        }

        /// <summary>The sentence in a sidecar's <c>{"error": "..."}</c> answer; null for any other answer.</summary>
        private static string ErrorIn(string body)
        {
            if (body == null || !Json.TryParse(body, out var json, out _)) return null;
            var error = json.Member("error");
            return error?.Type == Json.Kind.String ? error.Text : null;
        }
    }
}
