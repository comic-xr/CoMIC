using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>What became of one of the agent's steps, for the runtime to log and carry out.</summary>
    public sealed class StepOutcome
    {
        /// <summary>
        /// What to log, in order: <c>agent_step</c>, then <c>finding_shown</c> when it gave the Finding; or
        /// <c>agent_unfinished</c>.
        /// </summary>
        public IReadOnlyList<SessionEvent> Events { get; }

        /// <summary>The Chart Projection a <c>look</c> asked for, to render before the next step; null for none.</summary>
        public ChartProjection Look { get; }

        /// <summary>
        /// The <c>turn</c> to carry out, its Chart by tag and the side to face the User, even as the run ends with its
        /// Finding; null for none.
        /// </summary>
        public StepAction Turn { get; }

        /// <summary>The Finding it ended the run with, also in <see cref="Events"/>; null for none.</summary>
        public FindingShown Finding { get; }

        /// <summary>Whether the next step is to be posted, once <see cref="Look"/>, if any, is saved.</summary>
        public bool GoesOn { get; }

        internal StepOutcome(IEnumerable<SessionEvent> events, ChartProjection look, StepAction turn,
            FindingShown finding, bool goesOn)
        {
            Events = events.ToList();
            Look = look;
            Turn = turn;
            Finding = finding;
            GoesOn = goesOn;
        }
    }

    /// <summary>
    /// The agent working on the Offer Card the User accepted with A, under <c>proactive</c>: up to
    /// <see cref="MostSteps"/> steps, one model call each, posted to the sidecar one at a time with the run's state, each
    /// answered with at most one action, a <c>look</c> at a Chart Projection or a <c>turn</c> of a Chart to show the
    /// User its front or side, and maybe the Finding, which ends the run.
    /// The last step must carry it. The Card shows a line for each step (<see cref="Lines"/>). The step's form is fixed
    /// by the golden files in <c>tests/contract/steps/</c>.
    /// </summary>
    /// <remarks>
    /// The runtime drives it: it posts <see cref="StepJson"/> as <see cref="StepId"/>, gives the answer to
    /// <see cref="Answered"/>, logs what that returns, renders the projection a look asked for, and posts the next step
    /// once it is saved, so the model is shown it.
    /// </remarks>
    public sealed class AgentRun
    {
        /// <summary>The most steps the agent takes, so the User waits about 12 s.</summary>
        public const int MostSteps = 3;

        private readonly CardShown _offer;
        private readonly MomentRequest _request;

        /// <summary>Each step taken so far, with what it said and the projection it asked for.</summary>
        private readonly List<(AgentStepTaken Step, string Why, ChartProjection Projection)> _steps =
            new List<(AgentStepTaken, string, ChartProjection)>();

        /// <summary>How the run ended, as the Card's last line says; null while it goes on.</summary>
        private string _ending;

        /// <param name="offer">The Offer Card accepted, as shown.</param>
        /// <param name="request">Its Help-Needed Moment's request, as posted, its captures filled in.</param>
        public AgentRun(CardShown offer, MomentRequest request)
        {
            _offer = offer;
            _request = request;
        }

        /// <summary>The ID of the Help-Needed Moment whose offer it works on.</summary>
        public string Moment => _offer.Moment;

        /// <summary>Whether it has ended, with a Finding or not.</summary>
        public bool Ended => _ending != null;

        /// <summary>The number of the step to be posted next, or the last one, once ended.</summary>
        private int Number => _steps.Count + 1;

        /// <summary>The ID of the step to be posted next, such as <c>H1-S2</c>, which its request and answer are logged by.</summary>
        public string StepId => Moment + "-S" + Number;

        /// <summary>
        /// The step to post next, as one JSON object: the step's ID and number; the offer; each step taken so far, with
        /// why, what it did and the projection it asked for; and the moment's request as posted.
        /// </summary>
        public string StepJson(bool indented = false) => Json.Object(
            ("step", Json.Object(
                ("id", Json.Of(StepId)),
                ("number", Json.Of(Number)),
                ("most", Json.Of(MostSteps)))),
            ("offer", _offer.Card.ToJson()),
            ("steps", Json.List(_steps.Select(taken => Json.Object(
                ("id", Json.Of(taken.Step.Step)),
                ("number", Json.Of(taken.Step.Number)),
                ("why", Json.Of(taken.Why)),
                ("action", taken.Step.Action?.ToJson() ?? Json.Null()),
                ("projection", taken.Projection?.ToJson() ?? Json.Null()))))),
            ("trigger", _request.ToJsonValue())).Write(indented);

        /// <summary>
        /// What the Card shows: a line for each step taken, then the step being worked on, or how the run ended.
        /// </summary>
        public IReadOnlyList<string> Lines => _steps.Select(s => s.Step.Line)
            .Append(_ending ?? "Working on it: step " + Number + " of " + MostSteps + "…").ToList();

        /// <summary>
        /// The sidecar answered the step posted as <see cref="StepId"/>, or the request failed, at
        /// <paramref name="sessionTime"/>: the step is taken, and the run goes on, or ends with its Finding; or the run
        /// ends unfinished, when there's no step to take, it can't be carried out, or the last step has no Finding.
        /// </summary>
        public StepOutcome Answered(AgentResponse response, double sessionTime, DateTime utc)
        {
            if (Ended) throw new InvalidOperationException("The run of " + Moment + " has ended.");
            var id = StepId;
            StepAction action;
            (string Title, string Label, IEnumerable<string> CitedIds)? finding;
            try
            {
                var reason = WhyNoStep(response);
                if (reason != null) return Unfinished(sessionTime, utc, id, reason);
                action = StepAction.Read(response.Member("action"));
                finding = FindingIn(response.Member("finding"));
            }
            catch (FormatException)
            {
                return Unfinished(sessionTime, utc, id, "invalid_step");
            }

            if (action != null && _request.Space.Charts.All(c => c.Tag != action.Chart))
                return Unfinished(sessionTime, utc, id, "unknown_chart");
            if (finding == null && Number == MostSteps) return Unfinished(sessionTime, utc, id, "no_finding");

            var look = action?.IsLook == true ? new ChartProjection(action.Chart, action.Side) : null;
            var turn = action?.IsTurn == true ? action : null;
            var step = new AgentStepTaken(sessionTime, utc, Moment, id, Number, action, look?.File,
                Number + ". " + LineFor(action, finding != null));
            // Shown to the model so far: the moment's images, then those earlier steps looked at.
            var images = ImagesShown();
            _steps.Add((step, WhyIn(response), look));
            if (finding == null) return new StepOutcome(new SessionEvent[] { step }, look, turn, null, true);

            var shown = new FindingShown(sessionTime, utc, Moment, id, _offer.Chart, finding.Value.Title,
                finding.Value.Label, finding.Value.CitedIds, images);
            _ending = "Done: what I see is noted below the Chart.";
            return new StepOutcome(new SessionEvent[] { step, shown }, look, turn, shown, false);
        }

        /// <summary>Why the sidecar's answer gives no step to take; null when it gives one.</summary>
        private static string WhyNoStep(AgentResponse response)
        {
            if (response.Error != null) return "request_failed";
            var reason = response.Member("reason");
            if (reason?.Type == Json.Kind.String) return reason.Text;
            if (reason?.Type != Json.Kind.Null) throw new FormatException("\"reason\" must be a string or null.");
            return response.Member("action") == null || response.Member("finding") == null ? "no_step" : null;
        }

        private static (string Title, string Label, IEnumerable<string> CitedIds)? FindingIn(Json json)
        {
            if (json.Type == Json.Kind.Null) return null;
            if (json.Type != Json.Kind.Object || json.Members.Count != 3)
                throw new FormatException("A Finding must be an object of title, label and cited_ids.");
            return (EventJson.Text(json, "title"), EventJson.Text(json, "label"), FindingShown.CitedIdsIn(json));
        }

        private static string WhyIn(AgentResponse response)
        {
            var why = response.Member("why");
            return why?.Type == Json.Kind.String ? why.Text : null;
        }

        private IEnumerable<string> ImagesShown() =>
            new[] { _request.ViewCapture }.Where(file => file != null)
                .Concat(_request.Projections.Select(p => p.File))
                .Concat(_steps.Where(s => s.Projection != null).Select(s => s.Projection.File))
                .Distinct()
                .ToList();

        /// <summary>The Card's line for a step: what it did, naming the offer's own Chart as this Chart.</summary>
        private string LineFor(StepAction action, bool withFinding)
        {
            if (action == null) return withFinding ? "Wrote down what I see" : "Thought it over";
            var spec = _request.Space.Charts.Single(c => c.Tag == action.Chart).Spec;
            var chart = spec == _offer.Chart ? "this Chart" : "`" + spec + "`";
            var side = ChartProjection.NameOf(action.Side);
            return action.IsTurn
                ? "Turned " + chart + " to show you its " + side
                : "Looked at " + chart + " from the " + side;
        }

        private StepOutcome Unfinished(double sessionTime, DateTime utc, string step, string reason)
        {
            _ending = reason == "no_finding"
                ? "Sorry, I couldn't settle on what this Chart shows."
                : "Sorry, I couldn't finish.";
            return new StepOutcome(new SessionEvent[] { new AgentUnfinished(sessionTime, utc, Moment, step, reason) },
                null, null, null, false);
        }
    }
}
