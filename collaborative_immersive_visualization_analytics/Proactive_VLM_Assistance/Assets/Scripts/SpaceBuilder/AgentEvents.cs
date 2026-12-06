using System;
using System.Collections.Generic;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>Something was posted to the agent's sidecar: a Help-Needed Moment's request, or one of its steps.</summary>
    public sealed class AgentRequest : SessionEvent
    {
        internal const string TypeName = "agent_request";

        /// <summary>
        /// The ID of what was posted: the Help-Needed Moment whose request it is, such as <c>H1</c>, or the agent's
        /// step, such as <c>H1-S2</c>.
        /// </summary>
        public string Id { get; }

        /// <summary>Where it was posted: one of the sidecar's endpoints, <c>/moment</c> or <c>/step</c>.</summary>
        public string Url { get; }

        public override string Type => TypeName;

        public AgentRequest(double sessionTime, DateTime utc, string id, string url) : base(sessionTime, utc)
        {
            Id = id;
            Url = url;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("id", Json.Of(Id));
            yield return ("url", Json.Of(Url));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new AgentRequest(sessionTime, utc, EventJson.Text(json, "id"), EventJson.Text(json, "url"));
    }

    /// <summary>
    /// The sidecar answered what was posted to it, or the request failed: how long it took, the HTTP status, and the
    /// sidecar's answer whole, as the condition gave it, so whatever a condition adds to it is logged too. The Card in
    /// it, if any, is still to be shown, or not, by the <see cref="CardLifecycle"/>.
    /// </summary>
    public sealed class AgentResponse : SessionEvent
    {
        internal const string TypeName = "agent_response";

        /// <summary>The ID of what it answers, as its <see cref="AgentRequest"/> logged it.</summary>
        public string Id { get; }

        /// <summary>Seconds from the post to the answer, or to the request failing.</summary>
        public double Latency { get; }

        /// <summary>The HTTP status it answered with; 0 when nothing answered.</summary>
        public long Status { get; }

        /// <summary>Why there is no answer to read, or the request failed; null when it answered with success.</summary>
        public string Error { get; }

        /// <summary>The sidecar's answer, a JSON object; null when there is none to read.</summary>
        private readonly Json _response;

        public override string Type => TypeName;

        private AgentResponse(double sessionTime, DateTime utc, string id, double latency, long status,
            Json response, string error) : base(sessionTime, utc)
        {
            Id = id;
            Latency = latency;
            Status = status;
            _response = response;
            Error = error;
        }

        /// <summary>An answer as it came back.</summary>
        /// <param name="status">The HTTP status; 0 when nothing answered.</param>
        /// <param name="body">What the sidecar answered; null for nothing.</param>
        /// <param name="networkError">Why the request failed, as the network gives it; null when it didn't.</param>
        public static AgentResponse Received(double sessionTime, DateTime utc, string id, double latency,
            long status, string body, string networkError)
        {
            Json response = null;
            if (body != null && Json.TryParse(body, out var json, out _) && json.Type == Json.Kind.Object)
                response = json;
            var error = networkError ??
                        (status == 0 ? "No answer." : response == null ? "The answer isn't a JSON object." : null);
            return new AgentResponse(sessionTime, utc, id, latency, status, response, error);
        }

        /// <summary>One member of the sidecar's answer, as it gave it; null when it has none, or there's no answer to read.</summary>
        internal Json Member(string key) => _response?.Member(key);

        /// <summary>The Card the sidecar proposed; null when it gave none, or none can be read.</summary>
        public Card Card => Card.Read(_response?.Member("card"));

        /// <summary>Why the sidecar gave no Card, as it said, such as <c>model_silent</c>; null when it didn't say.</summary>
        public string Reason
        {
            get
            {
                var reason = _response?.Member("reason");
                return reason?.Type == Json.Kind.String ? reason.Text : null;
            }
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("id", Json.Of(Id));
            yield return ("latency", Json.Of(Latency));
            yield return ("status", Json.Of(Status));
            yield return ("response", _response ?? Json.Null());
            yield return ("error", Json.Of(Error));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json)
        {
            var response = json.Member("response");
            if (response?.Type != Json.Kind.Object && response?.Type != Json.Kind.Null)
                throw new FormatException("\"response\" must be an object or null.");
            return new AgentResponse(sessionTime, utc, EventJson.Text(json, "id"),
                EventJson.Number(json, "latency"), (long)EventJson.Number(json, "status"),
                response.Type == Json.Kind.Object ? response : null, EventJson.TextOrNull(json, "error"));
        }
    }
}
