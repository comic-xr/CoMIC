using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Security.Cryptography;
using System.Text;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// What identifies one session and lets it be reproduced: the Dataset and its Specs, the launch flags, the app's
    /// commit and when it started. Written as the session folder's <c>session.json</c>.
    /// </summary>
    public sealed class Session
    {
        private readonly string _dataset;
        private readonly IReadOnlyList<SpecFile> _specs;
        private readonly SpecFile _datasetSettings;
        private readonly IReadOnlyList<string> _identifierFields;
        private readonly SessionSettings _settings;
        private readonly string _appCommit;
        private readonly DateTime _startedUtc;
        private readonly string _model;
        private readonly string _analysisGoal;

        /// <param name="specs">The Spec files the Space opened, in arc order.</param>
        /// <param name="datasetSettings">The Dataset's settings file beside its Specs, or null when it has none.</param>
        /// <param name="identifierFields">The Dataset's Identifier Fields, from that file; empty when it has none.</param>
        /// <param name="appCommit">The commit the app was built from, or a stand-in saying why it isn't known.</param>
        /// <param name="model">
        /// The model the sidecar calls and its settings, a JSON object as its health check gave it
        /// (<see cref="Sidecar.HealthModel"/>); null when no model is called.
        /// </param>
        /// <param name="analysisGoal">The Dataset's Analysis Goal, from its settings file; null when it states none.</param>
        public Session(string dataset, IEnumerable<SpecFile> specs, SpecFile datasetSettings,
            IEnumerable<string> identifierFields, SessionSettings settings, string appCommit, DateTime startedUtc,
            string model = null, string analysisGoal = null)
        {
            _model = model;
            _analysisGoal = analysisGoal;
            _dataset = dataset;
            _specs = specs.ToList();
            _datasetSettings = datasetSettings;
            _identifierFields = identifierFields.ToList();
            _settings = settings;
            _appCommit = appCommit;
            _startedUtc = startedUtc;
        }

        /// <summary>
        /// The name of a new session's folder: its start in UTC, to the second, then its Dataset, such as
        /// <c>2026-10-23T20-46-05Z_Iris</c>, so folders sort by start. A session started in the same second as one in
        /// <paramref name="existing"/> takes the next free <c>-2</c>, <c>-3</c>, and so on, never overwriting it.
        /// </summary>
        /// <param name="existing">The names of the folders already in the recordings folder.</param>
        public static string FolderName(DateTime startedUtc, string dataset, IEnumerable<string> existing)
        {
            var taken = new HashSet<string>(existing, StringComparer.OrdinalIgnoreCase);
            var name = startedUtc.ToString("yyyy-MM-dd'T'HH-mm-ss'Z'", CultureInfo.InvariantCulture) + "_" + dataset;
            if (!taken.Contains(name)) return name;
            for (var n = 2;; n++)
                if (!taken.Contains(name + "-" + n))
                    return name + "-" + n;
        }

        /// <summary>
        /// <c>session.json</c>: the session ID, the Dataset, the condition, the sidecar's URL and the model it calls
        /// with its settings (each null when there is none), the start in UTC, the app commit, every
        /// Spec file with the SHA-256 of its text in UTF-8, the Dataset's settings file the same way (null when it has
        /// none), its Identifier Fields, its Analysis Goal (null when it states none), and every threshold. Indented,
        /// ending in a line break.
        /// </summary>
        public string ToJson()
        {
            var t = _settings.Thresholds;
            return Json.Object(
                ("session_id", Json.Of(_settings.SessionId)),
                ("dataset", Json.Of(_dataset)),
                ("condition", Json.Of(_settings.Condition.ToString().ToLowerInvariant())),
                ("sidecar", Json.Of(_settings.CallsSidecar ? _settings.SidecarUrl : null)),
                ("model", _model != null && Json.TryParse(_model, out var model, out _) ? model : Json.Null()),
                ("started_utc", Json.Of(SessionEvent.UtcText(_startedUtc))),
                ("app_commit", Json.Of(_appCommit)),
                ("specs", Json.List(_specs.Select(FileJson))),
                ("dataset_settings", _datasetSettings == null ? Json.Null() : FileJson(_datasetSettings)),
                ("identifier_fields", Json.List(_identifierFields.Select(Json.Of))),
                ("analysis_goal", Json.Of(_analysisGoal)),
                ("thresholds", Json.Object(
                    ("dwell_seconds", Json.Of(t.DwellSeconds)),
                    ("flicker_gap_seconds", Json.Of(t.FlickerGapSeconds)),
                    ("chart_visit_seconds", Json.Of(t.ChartVisitSeconds)),
                    ("pause_seconds", Json.Of(t.PauseSeconds))))
            ).Write(indented: true) + "\n";
        }

        /// <summary>A file by its name and the SHA-256 of its text in UTF-8.</summary>
        private static Json FileJson(SpecFile file) => Json.Object(
            ("file", Json.Of(file.Name)),
            ("sha256", Json.Of(Sha256(file.Text))));

        private static string Sha256(string text)
        {
            using (var sha = SHA256.Create())
                return string.Concat(sha.ComputeHash(Encoding.UTF8.GetBytes(text)).Select(b => b.ToString("x2")));
        }
    }
}
