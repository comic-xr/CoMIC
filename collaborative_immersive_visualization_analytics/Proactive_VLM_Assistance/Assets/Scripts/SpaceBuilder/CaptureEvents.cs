using System;
using System.Collections.Generic;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// The User's view was captured: as the Attention History called for (<see cref="AttentionHistory.CaptureDue"/>),
    /// at a Chart Visit's start, rendered then, or for a Dwell, rendered ahead while its tooltip showed its row and
    /// logged as the Dwell is finished; or for the agent, at a Help-Needed Moment it's asked about, rendered then.
    /// Saved as a JPEG in the session folder once read back and encoded.
    /// </summary>
    public sealed class CaptureTaken : SessionEvent
    {
        internal const string TypeName = "capture_taken";

        /// <summary>The JPEG, relative to the session folder, such as <c>captures/V1-start.jpg</c>.</summary>
        public string File { get; }

        /// <summary>The ID of the Chart Visit it's for; null for a moment's, or a Dwell's in no Chart Visit.</summary>
        public string ChartVisit { get; }

        /// <summary>The ID of the Dwell it's for; null for a Visit's start, or a moment's.</summary>
        public string Dwell { get; }

        /// <summary>
        /// The ID of the Help-Needed Moment whose request shows it to the agent, such as <c>H1</c>; null for a Visit's
        /// or a Dwell's.
        /// </summary>
        public string Moment { get; }

        public override string Type => TypeName;

        public CaptureTaken(double sessionTime, DateTime utc, string file, string chartVisit, string dwell,
            string moment = null)
            : base(sessionTime, utc)
        {
            File = file;
            ChartVisit = chartVisit;
            Dwell = dwell;
            Moment = moment;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("file", Json.Of(File));
            yield return ("chart_visit", Json.Of(ChartVisit));
            yield return ("dwell", Json.Of(Dwell));
            yield return ("moment", Json.Of(Moment));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new CaptureTaken(sessionTime, utc, EventJson.Text(json, "file"), EventJson.TextOrNull(json, "chart_visit"),
                EventJson.TextOrNull(json, "dwell"), EventJson.TextOrNull(json, "moment"));
    }
}
