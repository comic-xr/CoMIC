using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// One thing that happened in a session, as one line of <c>events.jsonl</c>: a JSON object with its
    /// <c>type</c>, its <c>session_time</c> and its <c>utc</c> time, then its own fields.
    /// </summary>
    /// <remarks>
    /// To add an event type: subclass this, write its fields in <see cref="Fields"/>, and add a reader for its
    /// <see cref="Type"/> to <see cref="Readers"/>.
    /// </remarks>
    public abstract class SessionEvent
    {
        /// <summary>Seconds since the session started, on a clock that only goes forward.</summary>
        public double SessionTime { get; }

        /// <summary>When it happened, in UTC, to the microsecond.</summary>
        public DateTime Utc { get; }

        /// <summary>Its <c>type</c> in the JSON line, such as <c>space_opened</c>.</summary>
        public abstract string Type { get; }

        protected SessionEvent(double sessionTime, DateTime utc)
        {
            SessionTime = sessionTime;
            Utc = utc;
        }

        /// <summary>Its fields after the type and both clocks, in the order they're written.</summary>
        internal abstract IEnumerable<(string Key, Json Value)> Fields();

        /// <summary>How each type's own fields are read back, by its <see cref="Type"/>.</summary>
        private static readonly Dictionary<string, Func<double, DateTime, Json, SessionEvent>> Readers =
            new Dictionary<string, Func<double, DateTime, Json, SessionEvent>>
            {
                [SpaceOpened.TypeName] = SpaceOpened.Read,
                [ChartsInView.TypeName] = ChartsInView.Read,
                [ChartFaced.TypeName] = ChartFaced.Read,
                [HeadSampled.TypeName] = HeadSampled.Read,
                [MarkHoverStarted.TypeName] = MarkHoverStarted.Read,
                [MarkHoverEnded.TypeName] = MarkHoverEnded.Read,
                [ChartGrabbed.TypeName] = ChartGrabbed.Read,
                [ChartReleased.TypeName] = ChartReleased.Read,
                [ButtonPressed.TypeName] = ButtonPressed.Read,
                [ButtonReleased.TypeName] = ButtonReleased.Read,
                [HelpNeededMoment.TypeName] = HelpNeededMoment.Read,
                [SessionEnded.TypeName] = SessionEnded.Read,
                [CaptureTaken.TypeName] = CaptureTaken.Read,
                [ProjectionTaken.TypeName] = ProjectionTaken.Read,
                [ChartTurned.TypeName] = ChartTurned.Read,
                [AgentRequest.TypeName] = AgentRequest.Read,
                [AgentResponse.TypeName] = AgentResponse.Read,
                [CardShown.TypeName] = CardShown.Read,
                [CardSuppressed.TypeName] = CardSuppressed.Read,
                [CardDismissed.TypeName] = CardDismissed.Read,
                [CardIgnored.TypeName] = CardIgnored.Read,
                [CardFaded.TypeName] = CardFaded.Read,
                [OfferAccepted.TypeName] = OfferAccepted.Read,
                [AgentStepTaken.TypeName] = AgentStepTaken.Read,
                [FindingShown.TypeName] = FindingShown.Read,
                [AgentUnfinished.TypeName] = AgentUnfinished.Read,
                [AgentStopped.TypeName] = AgentStopped.Read,
            };

        /// <summary>This event as one line of JSON, without the line break.</summary>
        public string ToJsonLine()
        {
            var head = new[]
            {
                ("type", Json.Of(Type)),
                ("session_time", Json.Of(SessionTime)),
                ("utc", Json.Of(UtcText(Utc))),
            };
            return Json.Object(head.Concat(Fields()).ToArray()).Write();
        }

        private const string UtcFormat = "yyyy-MM-dd'T'HH:mm:ss.ffffff'Z'";

        /// <summary>A UTC time as every session file writes it: ISO 8601, to the microsecond.</summary>
        internal static string UtcText(DateTime utc) => utc.ToString(UtcFormat, CultureInfo.InvariantCulture);

        /// <summary>Reads back an event <see cref="ToJsonLine"/> wrote.</summary>
        /// <exception cref="FormatException">The line isn't such an event.</exception>
        public static SessionEvent Parse(string line)
        {
            if (!Json.TryParse(line, out var json, out var error)) throw new FormatException(error);
            var type = EventJson.Text(json, "type");
            if (!Readers.TryGetValue(type, out var read))
                throw new FormatException("\"" + type + "\" is not a session event type.");
            var utc = DateTime.ParseExact(EventJson.Text(json, "utc"), UtcFormat, CultureInfo.InvariantCulture,
                DateTimeStyles.AdjustToUniversal | DateTimeStyles.AssumeUniversal);
            return read(EventJson.Number(json, "session_time"), utc, json);
        }

        /// <summary>Reads back each event of a session's <c>events.jsonl</c>, in order.</summary>
        /// <exception cref="FormatException">A line isn't a session event; the message gives its line number.</exception>
        internal static IEnumerable<SessionEvent> ParseLog(string eventsJsonl)
        {
            var lines = eventsJsonl.Split('\n');
            for (var i = 0; i < lines.Length; i++)
            {
                var line = lines[i].TrimEnd('\r');
                if (line.Trim().Length == 0) continue;
                SessionEvent sessionEvent;
                try
                {
                    sessionEvent = Parse(line);
                }
                catch (FormatException e)
                {
                    throw new FormatException("events.jsonl line " + (i + 1) + ": " + e.Message, e);
                }

                yield return sessionEvent;
            }
        }
    }

    /// <summary>Where something stands in the Space, in metres, and how it's turned, as a quaternion.</summary>
    public sealed partial class SpacePose
    {
        public double X { get; }
        public double Y { get; }
        public double Z { get; }
        public double Qx { get; }
        public double Qy { get; }
        public double Qz { get; }
        public double Qw { get; }

        public SpacePose(double x, double y, double z, double qx, double qy, double qz, double qw)
        {
            X = x;
            Y = y;
            Z = z;
            Qx = qx;
            Qy = qy;
            Qz = qz;
            Qw = qw;
        }

        /// <summary>Its <c>position</c> and <c>rotation</c> fields: <c>[x, y, z]</c> and <c>[x, y, z, w]</c>.</summary>
        internal IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("position", Json.List(new[] { X, Y, Z }.Select(Json.Of)));
            yield return ("rotation", Json.List(new[] { Qx, Qy, Qz, Qw }.Select(Json.Of)));
        }

        internal static SpacePose Read(Json json)
        {
            var p = EventJson.Numbers(json, "position", 3);
            var q = EventJson.Numbers(json, "rotation", 4);
            return new SpacePose(p[0], p[1], p[2], q[0], q[1], q[2], q[3]);
        }
    }

    /// <summary>
    /// One Chart as the Space opened: its Spec file, its pose, the box around everything it draws, and how many Marks
    /// it draws.
    /// </summary>
    public sealed class ChartOpened
    {
        public string Spec { get; }
        public SpacePose Pose { get; }

        /// <summary>The least corner of the box around everything it draws, in its own frame.</summary>
        public SpaceVector Min { get; }

        /// <summary>The greatest corner of that box, in its own frame.</summary>
        public SpaceVector Max { get; }

        public int Marks { get; }

        public ChartOpened(string spec, SpacePose pose, SpaceVector min, SpaceVector max, int marks)
        {
            Spec = spec;
            Pose = pose;
            Min = min;
            Max = max;
            Marks = marks;
        }
    }

    /// <summary>
    /// The Space opened: every Chart, in arc order, left to right, with where it stands and the box around what it
    /// draws in its own frame, so viewpoints can be put in each Chart's own frame, about its middle, and how many
    /// Marks it draws, so Mark coverage can be checked. Always the first event.
    /// </summary>
    public sealed class SpaceOpened : SessionEvent
    {
        internal const string TypeName = "space_opened";

        public IReadOnlyList<ChartOpened> Charts { get; }

        public override string Type => TypeName;

        public SpaceOpened(double sessionTime, DateTime utc, IEnumerable<ChartOpened> charts)
            : base(sessionTime, utc)
        {
            Charts = charts.ToList();
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("charts", Json.List(Charts.Select(c =>
                Json.Object(new[] { ("spec", Json.Of(c.Spec)) }
                    .Concat(c.Pose.Fields())
                    .Append(("bounds", Json.Object(("min", Vector(c.Min)), ("max", Vector(c.Max)))))
                    .Append(("marks", Json.Of(c.Marks)))
                    .ToArray()))));
        }

        private static Json Vector(SpaceVector v) => Json.List(new[] { v.X, v.Y, v.Z }.Select(Json.Of));

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new SpaceOpened(sessionTime, utc, EventJson.List(json, "charts").Select(c =>
            {
                var bounds = c.Member("bounds");
                if (bounds?.Type != Json.Kind.Object) throw new FormatException("\"bounds\" must be an object.");
                var min = EventJson.Numbers(bounds, "min", 3);
                var max = EventJson.Numbers(bounds, "max", 3);
                return new ChartOpened(EventJson.Text(c, "spec"), SpacePose.Read(c),
                    new SpaceVector(min[0], min[1], min[2]), new SpaceVector(max[0], max[1], max[2]),
                    (int)EventJson.Number(c, "marks"));
            }));
    }

    /// <summary>
    /// The session ended: the Space is closing, and its log with it. Always the last event of a session that closed,
    /// rather than crashed. The rays let go of what they hover after it, unlogged, so it is when every tooltip still
    /// showing went away.
    /// </summary>
    public sealed class SessionEnded : SessionEvent
    {
        internal const string TypeName = "session_ended";

        public override string Type => TypeName;

        public SessionEnded(double sessionTime, DateTime utc) : base(sessionTime, utc)
        {
        }

        internal override IEnumerable<(string Key, Json Value)> Fields() => Enumerable.Empty<(string, Json)>();

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new SessionEnded(sessionTime, utc);
    }

    /// <summary>Reading an event's fields, each one required, failing with which field is wrong.</summary>
    internal static class EventJson
    {
        public static string Text(Json json, string key) =>
            Field(json, key, Json.Kind.String, "a string").Text;

        public static string TextOrNull(Json json, string key)
        {
            var value = json.Member(key);
            if (value?.Type != Json.Kind.String && value?.Type != Json.Kind.Null)
                throw new FormatException("\"" + key + "\" must be a string or null.");
            return value.Type == Json.Kind.String ? value.Text : null;
        }

        public static double Number(Json json, string key) =>
            Field(json, key, Json.Kind.Number, "a number").Number;

        public static bool Bool(Json json, string key) =>
            Field(json, key, Json.Kind.Boolean, "true or false").Boolean;

        public static IReadOnlyList<Json> List(Json json, string key) =>
            Field(json, key, Json.Kind.List, "a list").Items;

        public static double[] Numbers(Json json, string key, int count)
        {
            var items = List(json, key);
            if (items.Count != count || items.Any(i => i.Type != Json.Kind.Number))
                throw new FormatException("\"" + key + "\" must be a list of " + count + " numbers.");
            return items.Select(i => i.Number).ToArray();
        }

        private static Json Field(Json json, string key, Json.Kind kind, string what)
        {
            var value = json.Member(key);
            if (value?.Type != kind) throw new FormatException("\"" + key + "\" must be " + what + ".");
            return value;
        }
    }
}
