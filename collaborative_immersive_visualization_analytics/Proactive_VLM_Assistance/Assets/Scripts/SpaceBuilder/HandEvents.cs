using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>Which of the User's hands, and so which controller and ray.</summary>
    public enum Hand
    {
        Left,
        Right,
    }

    /// <summary>A controller button whose presses are logged, so later work can tell when one is held.</summary>
    public enum ControllerButton
    {
        Trigger,

        /// <summary>The grip, which also grabs a Chart's anchor.</summary>
        Grip,
    }

    /// <summary>
    /// One Mark as the ray finds it: its Chart's Spec file, its row index, and its row as DXR's tooltip shows it.
    /// </summary>
    /// <remarks>
    /// The row index is the Mark's place among its Chart's Marks. Every Chart draws the same CSV through the same
    /// parser, so it names the same row on every Chart; but DXR drops rows with a blank field before making Marks, so
    /// it can differ from the row's line in the CSV.
    /// </remarks>
    public sealed class MarkRow
    {
        /// <summary>The Spec file of the Chart the Mark is on.</summary>
        public string Chart { get; }

        public int RowIndex { get; }

        /// <summary>Every field of the row and its value, as the tooltip shows them, in the tooltip's order.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> Row { get; }

        public MarkRow(string chart, int rowIndex, IEnumerable<KeyValuePair<string, string>> row)
        {
            Chart = chart;
            RowIndex = rowIndex;
            Row = row.ToList();
        }

        /// <summary>
        /// The row's value of each Identifier Field it has, in the order the Identifier Fields are named; empty when
        /// the Dataset has none.
        /// </summary>
        public IReadOnlyList<KeyValuePair<string, string>> IdentifierValues(IEnumerable<string> identifierFields) =>
            identifierFields.SelectMany(f => Row.Where(field => field.Key == f)).ToList();
    }

    /// <summary>A ray started hovering a Mark. Every hover is logged, however short; a Dwell is built from them.</summary>
    public sealed class MarkHoverStarted : SessionEvent
    {
        internal const string TypeName = "mark_hover_started";

        public Hand Hand { get; }
        public string Chart { get; }
        public int RowIndex { get; }

        /// <summary>The row's Identifier Field values, so the row can be found in the CSV even when DXR dropped some.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> Identifiers { get; }

        /// <summary>The row as DXR's tooltip shows it, so a Dwell holds what the User read.</summary>
        public IReadOnlyList<KeyValuePair<string, string>> Row { get; }

        public override string Type => TypeName;

        public MarkHoverStarted(double sessionTime, DateTime utc, Hand hand, MarkRow mark,
            IEnumerable<string> identifierFields)
            : this(sessionTime, utc, hand, mark.Chart, mark.RowIndex, mark.IdentifierValues(identifierFields), mark.Row)
        {
        }

        private MarkHoverStarted(double sessionTime, DateTime utc, Hand hand, string chart, int rowIndex,
            IEnumerable<KeyValuePair<string, string>> identifiers, IEnumerable<KeyValuePair<string, string>> row)
            : base(sessionTime, utc)
        {
            Hand = hand;
            Chart = chart;
            RowIndex = rowIndex;
            Identifiers = identifiers.ToList();
            Row = row.ToList();
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("hand", HandJson.Of(Hand));
            yield return ("chart", Json.Of(Chart));
            yield return ("row_index", Json.Of(RowIndex));
            yield return ("identifiers", HandJson.Of(Identifiers));
            yield return ("row", HandJson.Of(Row));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new MarkHoverStarted(sessionTime, utc, HandJson.Hand(json), EventJson.Text(json, "chart"),
                HandJson.RowIndex(json), HandJson.Fields(json, "identifiers"), HandJson.Fields(json, "row"));
    }

    /// <summary>A ray stopped hovering a Mark: it moved off, or the Mark went.</summary>
    public sealed class MarkHoverEnded : SessionEvent
    {
        internal const string TypeName = "mark_hover_ended";

        public Hand Hand { get; }
        public string Chart { get; }
        public int RowIndex { get; }
        public IReadOnlyList<KeyValuePair<string, string>> Identifiers { get; }

        public override string Type => TypeName;

        public MarkHoverEnded(double sessionTime, DateTime utc, Hand hand, MarkRow mark,
            IEnumerable<string> identifierFields)
            : this(sessionTime, utc, hand, mark.Chart, mark.RowIndex, mark.IdentifierValues(identifierFields))
        {
        }

        private MarkHoverEnded(double sessionTime, DateTime utc, Hand hand, string chart, int rowIndex,
            IEnumerable<KeyValuePair<string, string>> identifiers)
            : base(sessionTime, utc)
        {
            Hand = hand;
            Chart = chart;
            RowIndex = rowIndex;
            Identifiers = identifiers.ToList();
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("hand", HandJson.Of(Hand));
            yield return ("chart", Json.Of(Chart));
            yield return ("row_index", Json.Of(RowIndex));
            yield return ("identifiers", HandJson.Of(Identifiers));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new MarkHoverEnded(sessionTime, utc, HandJson.Hand(json), EventJson.Text(json, "chart"),
                HandJson.RowIndex(json), HandJson.Fields(json, "identifiers"));
    }

    /// <summary>A ray grabbed or let go of a Chart's anchor, with where the Chart stood at that moment.</summary>
    public abstract class ChartGrabEvent : SessionEvent
    {
        public Hand Hand { get; }

        /// <summary>The Spec file of the Chart whose anchor it was.</summary>
        public string Chart { get; }

        public SpacePose Pose { get; }

        protected ChartGrabEvent(double sessionTime, DateTime utc, Hand hand, string chart, SpacePose pose)
            : base(sessionTime, utc)
        {
            Hand = hand;
            Chart = chart;
            Pose = pose;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields() =>
            new[] { ("hand", HandJson.Of(Hand)), ("chart", Json.Of(Chart)) }.Concat(Pose.Fields());
    }

    /// <summary>
    /// A ray grabbed a Chart's anchor. DXR ignores the first grab after the Space opens, so the Chart may not move
    /// until the next; the grab is logged all the same.
    /// </summary>
    public sealed class ChartGrabbed : ChartGrabEvent
    {
        internal const string TypeName = "chart_grabbed";

        public override string Type => TypeName;

        public ChartGrabbed(double sessionTime, DateTime utc, Hand hand, string chart, SpacePose pose)
            : base(sessionTime, utc, hand, chart, pose)
        {
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new ChartGrabbed(sessionTime, utc, HandJson.Hand(json), EventJson.Text(json, "chart"),
                SpacePose.Read(json));
    }

    /// <summary>A ray let go of a Chart's anchor, wherever the grab left the Chart.</summary>
    public sealed class ChartReleased : ChartGrabEvent
    {
        internal const string TypeName = "chart_released";

        public override string Type => TypeName;

        public ChartReleased(double sessionTime, DateTime utc, Hand hand, string chart, SpacePose pose)
            : base(sessionTime, utc, hand, chart, pose)
        {
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new ChartReleased(sessionTime, utc, HandJson.Hand(json), EventJson.Text(json, "chart"),
                SpacePose.Read(json));
    }

    /// <summary>A trigger or grip went down or came up on one controller, whatever the ray points at.</summary>
    public abstract class ButtonEvent : SessionEvent
    {
        public Hand Hand { get; }
        public ControllerButton Button { get; }

        protected ButtonEvent(double sessionTime, DateTime utc, Hand hand, ControllerButton button)
            : base(sessionTime, utc)
        {
            Hand = hand;
            Button = button;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("hand", HandJson.Of(Hand));
            yield return ("button", Json.Of(Button.ToString().ToLowerInvariant()));
        }

        internal static ControllerButton ReadButton(Json json)
        {
            var button = EventJson.Text(json, "button");
            if (button == "trigger") return ControllerButton.Trigger;
            if (button == "grip") return ControllerButton.Grip;
            throw new FormatException("\"button\" must be \"trigger\" or \"grip\".");
        }
    }

    /// <summary>A trigger or grip was pressed.</summary>
    public sealed class ButtonPressed : ButtonEvent
    {
        internal const string TypeName = "button_pressed";

        public override string Type => TypeName;

        public ButtonPressed(double sessionTime, DateTime utc, Hand hand, ControllerButton button)
            : base(sessionTime, utc, hand, button)
        {
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new ButtonPressed(sessionTime, utc, HandJson.Hand(json), ReadButton(json));
    }

    /// <summary>A trigger or grip was let go.</summary>
    public sealed class ButtonReleased : ButtonEvent
    {
        internal const string TypeName = "button_released";

        public override string Type => TypeName;

        public ButtonReleased(double sessionTime, DateTime utc, Hand hand, ControllerButton button)
            : base(sessionTime, utc, hand, button)
        {
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new ButtonReleased(sessionTime, utc, HandJson.Hand(json), ReadButton(json));
    }

    /// <summary>Writing and reading the fields the hand events share.</summary>
    internal static class HandJson
    {
        public static Json Of(Hand hand) => Json.Of(hand.ToString().ToLowerInvariant());

        /// <summary>Fields and their values as one object, in order.</summary>
        public static Json Of(IEnumerable<KeyValuePair<string, string>> fields) =>
            Json.Object(fields.Select(f => (f.Key, Json.Of(f.Value))).ToArray());

        public static Hand Hand(Json json)
        {
            var hand = EventJson.Text(json, "hand");
            if (hand == "left") return SpaceModel.Hand.Left;
            if (hand == "right") return SpaceModel.Hand.Right;
            throw new FormatException("\"hand\" must be \"left\" or \"right\".");
        }

        public static int RowIndex(Json json) => (int)EventJson.Number(json, "row_index");

        /// <summary>An object of fields and their values, each a string, in order.</summary>
        public static IEnumerable<KeyValuePair<string, string>> Fields(Json json, string key)
        {
            var fields = json.Member(key);
            if (fields?.Type != Json.Kind.Object || fields.Members.Any(f => f.Value.Type != Json.Kind.String))
                throw new FormatException("\"" + key + "\" must be an object whose values are strings.");
            return fields.Members.Select(f => new KeyValuePair<string, string>(f.Key, f.Value.Text));
        }
    }
}
