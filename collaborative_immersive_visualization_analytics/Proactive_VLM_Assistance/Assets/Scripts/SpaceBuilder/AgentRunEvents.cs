using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// The User pressed A on the Offer Card showing, under <c>proactive</c>: the agent starts working on it, in up to
    /// <see cref="AgentRun.MostSteps"/> steps, while the Card shows a line for each.
    /// </summary>
    public sealed class OfferAccepted : SessionEvent
    {
        internal const string TypeName = "offer_accepted";

        /// <summary>The ID of the Help-Needed Moment whose offer it is.</summary>
        public string Moment { get; }

        /// <summary>Seconds from its <c>card_shown</c> to now, to the microsecond.</summary>
        public double ShownFor { get; }

        /// <summary>The Spec file of the Chart the offer shows above, which the agent's Finding will be about.</summary>
        public string Chart { get; }

        public override string Type => TypeName;

        public OfferAccepted(double sessionTime, DateTime utc, string moment, double shownFor, string chart)
            : base(sessionTime, utc)
        {
            Moment = moment;
            ShownFor = shownFor;
            Chart = chart;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("moment", Json.Of(Moment));
            yield return ("shown_for", Json.Of(ShownFor));
            yield return ("chart", Json.Of(Chart));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new OfferAccepted(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Number(json, "shown_for"),
                EventJson.Text(json, "chart"));
    }

    /// <summary>
    /// What one of the agent's steps does besides thinking, to a Chart, by tag: <c>look</c>, at a Chart Projection of it
    /// from a side; or <c>turn</c>, it about the vertical so its front or side faces the User, never its top.
    /// </summary>
    public sealed class StepAction
    {
        internal const string LookKind = "look";
        internal const string TurnKind = "turn";

        /// <summary>What it does: <c>look</c> or <c>turn</c>.</summary>
        public string Kind { get; }

        public bool IsLook => Kind == LookKind;
        public bool IsTurn => Kind == TurnKind;

        /// <summary>The Chart it is about, by tag, such as <c>C2</c>.</summary>
        public string Chart { get; }

        public ProjectionSide Side { get; }

        public StepAction(string kind, string chart, ProjectionSide side)
        {
            Kind = kind;
            Chart = chart;
            Side = side;
        }

        internal Json ToJson() => Json.Object(
            ("kind", Json.Of(Kind)),
            ("chart", Json.Of(Chart)),
            ("side", Json.Of(ChartProjection.NameOf(Side))));

        /// <summary>An action as JSON gives it; null for null.</summary>
        /// <exception cref="FormatException">It isn't an action in the step form.</exception>
        internal static StepAction Read(Json json)
        {
            if (json == null || json.Type == Json.Kind.Null) return null;
            if (json.Type != Json.Kind.Object || json.Members.Count != 3)
                throw new FormatException("An action must be an object of kind, chart and side.");
            var kind = EventJson.Text(json, "kind");
            if (kind != LookKind && kind != TurnKind)
                throw new FormatException("\"" + kind + "\" is not an action a step may take.");
            var side = ChartProjection.SideNamed(EventJson.Text(json, "side"));
            if (kind == TurnKind && side == ProjectionSide.Top)
                throw new FormatException("A Chart is never turned to its top.");
            return new StepAction(kind, EventJson.Text(json, "chart"), side);
        }
    }

    /// <summary>How a <c>turn</c> turns a Chart: about the vertical through its middle, the shorter way round.</summary>
    public static class ChartTurn
    {
        /// <summary>
        /// How far to turn a Chart about the vertical, in degrees from -180 to 180, as Unity turns, positive clockwise
        /// seen from above (+90 brings +x round to -z), so that <paramref name="side"/> faces the User's <paramref name="head"/> across the floor: its front,
        /// its own -z, where the User first faces it from; or its side, its own +x, as its side Chart Projection is
        /// seen. 0 when either has no direction across the floor, as with a head straight above its middle.
        /// </summary>
        /// <param name="chart">Where the Chart stands now.</param>
        /// <param name="middle">The middle of the box around what it draws, in its own frame, which it turns about.</param>
        /// <exception cref="ArgumentException"><paramref name="side"/> is its top, which it is never turned to.</exception>
        public static double Degrees(SpacePose chart, SpaceVector middle, SpaceVector head, ProjectionSide side)
        {
            SpaceVector facing;
            switch (side)
            {
                case ProjectionSide.Front:
                    facing = chart.Rotate(new SpaceVector(0, 0, -1));
                    break;
                case ProjectionSide.Side:
                    facing = chart.Rotate(new SpaceVector(1, 0, 0));
                    break;
                default:
                    throw new ArgumentException("A Chart is never turned to its top.", nameof(side));
            }

            var toHead = head - chart.ToSpace(middle);
            var (ax, az, bx, bz) = (facing.X, facing.Z, toHead.X, toHead.Z);
            if (ax * ax + az * az < 1e-12 || bx * bx + bz * bz < 1e-12) return 0;
            return Math.Atan2(az * bx - ax * bz, ax * bx + az * bz) * 180 / Math.PI;
        }
    }

    /// <summary>
    /// A step's <c>turn</c> turned a Chart about the vertical, smoothly, and it stays turned until the User moves it:
    /// logged once the turn is done, or cut short by the User moving the Chart first, with where it then stands.
    /// </summary>
    public sealed class ChartTurned : SessionEvent
    {
        internal const string TypeName = "chart_turned";

        /// <summary>The ID of the Help-Needed Moment whose offer the agent works on.</summary>
        public string Moment { get; }

        /// <summary>The ID of the step that turned it, such as <c>H1-S2</c>.</summary>
        public string Step { get; }

        /// <summary>The Chart's Spec file.</summary>
        public string Chart { get; }

        /// <summary>The side turned to face the User: its front or side.</summary>
        public ProjectionSide Side { get; }

        /// <summary>How far it was to turn about the vertical, as <see cref="ChartTurn.Degrees"/> gives it.</summary>
        public double Degrees { get; }

        /// <summary>Whether the User moved the Chart before the turn was done, which stops it there.</summary>
        public bool CutShort { get; }

        /// <summary>Where the Chart stands as the turn ends.</summary>
        public SpacePose Pose { get; }

        public override string Type => TypeName;

        public ChartTurned(double sessionTime, DateTime utc, string moment, string step, string chart,
            ProjectionSide side, double degrees, bool cutShort, SpacePose pose) : base(sessionTime, utc)
        {
            Moment = moment;
            Step = step;
            Chart = chart;
            Side = side;
            Degrees = degrees;
            CutShort = cutShort;
            Pose = pose;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields() =>
            new[]
            {
                ("moment", Json.Of(Moment)),
                ("step", Json.Of(Step)),
                ("chart", Json.Of(Chart)),
                ("side", Json.Of(ChartProjection.NameOf(Side))),
                ("degrees", Json.Of(Degrees)),
                ("cut_short", Json.Of(CutShort)),
            }.Concat(Pose.Fields());

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new ChartTurned(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Text(json, "step"),
                EventJson.Text(json, "chart"), ChartProjection.SideNamed(EventJson.Text(json, "side")),
                EventJson.Number(json, "degrees"), EventJson.Bool(json, "cut_short"), SpacePose.Read(json));
    }

    /// <summary>
    /// The agent took one of its steps, as the sidecar answered it: what it did, if anything, and the line the Card
    /// shows for it. A step with a Finding ends the run, and its <see cref="FindingShown"/> follows.
    /// </summary>
    public sealed class AgentStepTaken : SessionEvent
    {
        internal const string TypeName = "agent_step";

        /// <summary>The ID of the Help-Needed Moment whose offer the agent works on.</summary>
        public string Moment { get; }

        /// <summary>The step's ID, such as <c>H1-S2</c>, which its <c>agent_request</c> and <c>agent_response</c> log.</summary>
        public string Step { get; }

        /// <summary>1 for the first step, up to <see cref="AgentRun.MostSteps"/>.</summary>
        public int Number { get; }

        /// <summary>What it did; null for nothing.</summary>
        public StepAction Action { get; }

        /// <summary>The Chart Projection a <c>look</c> asked for, relative to the session folder; null for none.</summary>
        public string Projection { get; }

        /// <summary>The line the Card shows for it.</summary>
        public string Line { get; }

        public override string Type => TypeName;

        public AgentStepTaken(double sessionTime, DateTime utc, string moment, string step, int number,
            StepAction action, string projection, string line) : base(sessionTime, utc)
        {
            Moment = moment;
            Step = step;
            Number = number;
            Action = action;
            Projection = projection;
            Line = line;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("moment", Json.Of(Moment));
            yield return ("step", Json.Of(Step));
            yield return ("number", Json.Of(Number));
            yield return ("action", Action?.ToJson() ?? Json.Null());
            yield return ("projection", Json.Of(Projection));
            yield return ("line", Json.Of(Line));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new AgentStepTaken(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Text(json, "step"),
                (int)EventJson.Number(json, "number"), StepAction.Read(json.Member("action")),
                EventJson.TextOrNull(json, "projection"), EventJson.Text(json, "line"));
    }

    /// <summary>
    /// The agent ended its run with a Finding, which stays on the Chart its offer showed above for the session: a title
    /// and a label, worded as tentative, and the Dwells whose rows it is about, none for a Finding about the whole Chart.
    /// Logged with every image the model was shown when it wrote it, so it can be scored offline.
    /// </summary>
    public sealed class FindingShown : SessionEvent
    {
        internal const string TypeName = "finding_shown";

        /// <summary>The ID of the Help-Needed Moment whose offer the agent worked on.</summary>
        public string Moment { get; }

        /// <summary>The ID of the step that gave it, such as <c>H1-S3</c>.</summary>
        public string Step { get; }

        /// <summary>The Spec file of the Chart it is about and stays on.</summary>
        public string Chart { get; }

        public string Title { get; }

        public string Label { get; }

        /// <summary>
        /// The IDs of the Dwells whose rows it is about, from the moment's Attention History; none for a Finding about
        /// the whole Chart. Logged, never shown.
        /// </summary>
        public IReadOnlyList<string> CitedIds { get; }

        /// <summary>
        /// The images it was read from, relative to the session folder, in the order the model was shown them: the
        /// moment's capture of the view and Chart Projections, then those the run's earlier steps looked at.
        /// </summary>
        public IReadOnlyList<string> Images { get; }

        public override string Type => TypeName;

        public FindingShown(double sessionTime, DateTime utc, string moment, string step, string chart,
            string title, string label, IEnumerable<string> citedIds, IEnumerable<string> images)
            : base(sessionTime, utc)
        {
            Moment = moment;
            Step = step;
            Chart = chart;
            Title = title;
            Label = label;
            CitedIds = citedIds.ToList();
            Images = images.ToList();
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("moment", Json.Of(Moment));
            yield return ("step", Json.Of(Step));
            yield return ("chart", Json.Of(Chart));
            yield return ("title", Json.Of(Title));
            yield return ("label", Json.Of(Label));
            yield return ("cited_ids", Json.List(CitedIds.Select(Json.Of)));
            yield return ("images", Json.List(Images.Select(Json.Of)));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json)
        {
            var images = EventJson.List(json, "images");
            if (images.Any(i => i.Type != Json.Kind.String))
                throw new FormatException("\"images\" must be a list of strings.");
            return new FindingShown(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Text(json, "step"),
                EventJson.Text(json, "chart"), EventJson.Text(json, "title"), EventJson.Text(json, "label"),
                // A Finding logged before cited_ids were (#208) has none, so older sessions still replay.
                json.Member("cited_ids") == null ? Enumerable.Empty<string>() : CitedIdsIn(json),
                images.Select(i => i.Text));
        }

        /// <summary>The <c>cited_ids</c> of a Finding, as the sidecar answers it or the Space logs it.</summary>
        /// <exception cref="FormatException">They aren't a list of strings.</exception>
        internal static IEnumerable<string> CitedIdsIn(Json json)
        {
            var ids = EventJson.List(json, "cited_ids");
            if (ids.Any(i => i.Type != Json.Kind.String))
                throw new FormatException("\"cited_ids\" must be a list of strings.");
            return ids.Select(i => i.Text);
        }
    }

    /// <summary>
    /// The agent's run ended without a Finding, and the Card tells the User it couldn't finish: why, and the step it
    /// stopped at.
    /// </summary>
    public sealed class AgentUnfinished : SessionEvent
    {
        internal const string TypeName = "agent_unfinished";

        /// <summary>The ID of the Help-Needed Moment whose offer the agent worked on.</summary>
        public string Moment { get; }

        /// <summary>The ID of the step it stopped at, such as <c>H1-S2</c>.</summary>
        public string Step { get; }

        /// <summary>
        /// Why: the sidecar's reason, such as <c>model_timeout</c>; <c>request_failed</c>; <c>no_step</c>, the
        /// sidecar gave neither a step nor a reason; <c>invalid_step</c>; <c>unknown_chart</c>; or <c>no_finding</c>,
        /// the last step had none.
        /// </summary>
        public string Reason { get; }

        public override string Type => TypeName;

        public AgentUnfinished(double sessionTime, DateTime utc, string moment, string step, string reason)
            : base(sessionTime, utc)
        {
            Moment = moment;
            Step = step;
            Reason = reason;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("moment", Json.Of(Moment));
            yield return ("step", Json.Of(Step));
            yield return ("reason", Json.Of(Reason));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new AgentUnfinished(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Text(json, "step"),
                EventJson.Text(json, "reason"));
    }

    /// <summary>
    /// The User pressed B while the agent worked, stopping its run, just after its Card's <c>card_dismissed</c>: no
    /// more steps are posted, an answer still to come is logged as <c>agent_response</c> and nothing else, and no
    /// Finding shows.
    /// </summary>
    public sealed class AgentStopped : SessionEvent
    {
        internal const string TypeName = "agent_stopped";

        /// <summary>The ID of the Help-Needed Moment whose offer the agent worked on.</summary>
        public string Moment { get; }

        /// <summary>
        /// The ID of the step it was working on, such as <c>H1-S2</c>: posted and not yet answered, or waiting for the
        /// Chart Projection the last step asked for, and never posted.
        /// </summary>
        public string Step { get; }

        public override string Type => TypeName;

        public AgentStopped(double sessionTime, DateTime utc, string moment, string step) : base(sessionTime, utc)
        {
            Moment = moment;
            Step = step;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("moment", Json.Of(Moment));
            yield return ("step", Json.Of(Step));
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new AgentStopped(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Text(json, "step"));
    }
}
