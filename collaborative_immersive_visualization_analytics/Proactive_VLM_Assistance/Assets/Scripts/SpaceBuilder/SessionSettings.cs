using System;
using System.Collections.Generic;
using System.Globalization;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>Whether a session runs the agent.</summary>
    public enum Condition
    {
        /// <summary>Log only: no agent.</summary>
        None,

        /// <summary>Offer Cards at Help-Needed Moments, when the VLM judges the User needs help.</summary>
        Proactive,
    }

    /// <summary>
    /// The thresholds the Attention History and the Help-Needed Moments are built with. Staleness is "the faced Chart
    /// changed" and has none.
    /// </summary>
    public sealed class Thresholds
    {
        /// <summary>How long the ray must rest on one Mark for a Dwell.</summary>
        public double DwellSeconds { get; set; } = 0.8;

        /// <summary>How soon a ray may leave a Mark and come back to it within the same Dwell.</summary>
        public double FlickerGapSeconds { get; set; } = 0.3;

        /// <summary>How long the User must face one Chart for a Chart Visit.</summary>
        public double ChartVisitSeconds { get; set; } = 1.5;

        /// <summary>How long thinkTime must last for a Help-Needed Moment: the pause threshold.</summary>
        public double PauseSeconds { get; set; } = 3;
    }

    /// <summary>A session's launch flags, each with its default when absent; or the one error a bad flag gives.</summary>
    public sealed class SessionSettings
    {
        /// <summary>The folder session folders go in, as given with <c>--recordings</c>; null for the default.</summary>
        public string Recordings { get; private set; }

        /// <summary>The researcher's name for the session, as given with <c>--session</c>; null when there is none.</summary>
        public string SessionId { get; private set; }

        public Condition Condition { get; private set; } = Condition.None;

        public Thresholds Thresholds { get; } = new Thresholds();

        /// <summary>
        /// Where the agent's sidecar listens, as given with <c>--sidecar</c>, without a trailing slash; by default
        /// <see cref="DefaultSidecarUrl"/>. Every condition but <c>none</c> calls it.
        /// </summary>
        public string SidecarUrl { get; private set; } = DefaultSidecarUrl;

        /// <summary>Whether the condition runs the agent, so the session calls the sidecar: not under <c>none</c>.</summary>
        public bool CallsSidecar => Condition != Condition.None;

        /// <summary>The sidecar's own default: <c>python -m agent.sidecar</c> listens there.</summary>
        public const string DefaultSidecarUrl = "http://127.0.0.1:8765";

        /// <summary>Why the flags can't be used; null when they can.</summary>
        public string Error { get; private set; }

        /// <param name="args">The command line, which may hold other flags, such as <c>--dataset</c>.</param>
        public static SessionSettings FromArgs(IReadOnlyList<string> args)
        {
            var settings = new SessionSettings();
            var thresholds = settings.Thresholds;
            for (var i = 0; i < args.Count; i++)
            {
                var flag = args[i];
                var read = Reader(flag, settings, thresholds);
                if (read == null) continue;
                // Another flag can't be a value: a value never starts with "--".
                var value = i + 1 < args.Count && !args[i + 1].StartsWith("--") ? args[++i] : null;
                var error = value == null ? flag + " needs a value after it." : read(value);
                if (error != null) return new SessionSettings { Error = error };
            }

            return settings;
        }

        /// <summary>
        /// What reads the value after <paramref name="flag"/> into the settings, giving the error when the value is
        /// bad; null when it isn't a session flag.
        /// </summary>
        private static Func<string, string> Reader(string flag, SessionSettings settings, Thresholds thresholds)
        {
            switch (flag)
            {
                case "--recordings": return value => { settings.Recordings = value; return null; };
                case "--session": return value => { settings.SessionId = value; return null; };
                case "--condition": return value =>
                {
                    if (!Conditions.TryGetValue(value, out var condition))
                        return flag + " must be none or proactive, not \"" + value + "\".";
                    settings.Condition = condition;
                    return null;
                };
                case "--sidecar": return value =>
                {
                    // Only a scheme, host and port: the sidecar's endpoints are joined on to it.
                    if (!Uri.TryCreate(value, UriKind.Absolute, out var url) ||
                        (url.Scheme != Uri.UriSchemeHttp && url.Scheme != Uri.UriSchemeHttps) ||
                        url.AbsolutePath.Trim('/') != "" || url.Query != "" || url.Fragment != "")
                        return flag + " must be an http URL, such as " + DefaultSidecarUrl + ", not \"" + value +
                               "\".";
                    settings.SidecarUrl = value.TrimEnd('/');
                    return null;
                };
                case "--dwell-threshold":
                    return Seconds(flag, Defaults.DwellSeconds, s => thresholds.DwellSeconds = s);
                case "--flicker-gap":
                    return Seconds(flag, Defaults.FlickerGapSeconds, s => thresholds.FlickerGapSeconds = s);
                case "--chart-visit-threshold":
                    return Seconds(flag, Defaults.ChartVisitSeconds, s => thresholds.ChartVisitSeconds = s);
                case "--pause-threshold":
                    return Seconds(flag, Defaults.PauseSeconds, s => thresholds.PauseSeconds = s);
                default: return null;
            }
        }

        /// <summary>The thresholds when no flag is given, quoted in errors as examples.</summary>
        private static readonly Thresholds Defaults = new Thresholds();

        private static readonly Dictionary<string, Condition> Conditions = new Dictionary<string, Condition>
        {
            ["none"] = Condition.None,
            ["proactive"] = Condition.Proactive,
        };

        /// <summary>Reads a number of seconds, 0 or more, the same way in every culture.</summary>
        private static Func<string, string> Seconds(string flag, double example, Action<double> set) => value =>
        {
            if (!double.TryParse(value, NumberStyles.Float, CultureInfo.InvariantCulture, out var seconds) ||
                double.IsNaN(seconds) || double.IsInfinity(seconds) || seconds < 0)
                return flag + " must be a number of seconds, 0 or more (such as " +
                       example.ToString(CultureInfo.InvariantCulture) + "), not \"" + value + "\".";
            set(seconds);
            return null;
        };
    }
}
