using System;
using System.Collections.Generic;
using System.Linq;
using ProactiveVLM.SpaceModel;
using static ProactiveVLM.Tests.IrisSession;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// An Iris session as the Space runs it under <c>proactive</c>: each event goes to the Attention History, the
    /// Help-Needed Moments, whose moments get their requests at once, then the Cards and the requests, as
    /// <c>SessionLog</c> does. The clock moves on only at each event and at each time <see cref="Until"/> is given.
    /// </summary>
    internal sealed class OfferSession
    {
        /// <summary>An Offer Card in the form the sidecar answers with.</summary>
        public const string Offer =
            "{\"card_text\":\"It seems as if this Chart is hard to read. Shall I look at it?\"," +
            "\"chart\":\"C2\",\"cited_ids\":[\"D1\"]}";

        public readonly AttentionHistory History;
        public readonly HelpNeededMoments Moments;
        public readonly MomentRequests Requests;
        public readonly CardLifecycle Cards = new CardLifecycle();

        /// <summary>Every moment's request, in the order they fell due.</summary>
        public readonly List<MomentRequest> Reached = new List<MomentRequest>();

        public OfferSession(Thresholds thresholds = null, IEnumerable<SpecFile> specs = null,
            IEnumerable<string> identifierFields = null, string analysisGoal = IrisAnalysisGoal)
        {
            thresholds = thresholds ?? IrisSession.Thresholds();
            History = new AttentionHistory(thresholds);
            Moments = new HelpNeededMoments(History, thresholds);
            Requests = new MomentRequests(History, "Iris", specs ?? IrisSpecs, identifierFields ?? new[] { "Id" },
                analysisGoal);
        }

        public OfferSession Play(params SessionEvent[] events)
        {
            foreach (var e in events)
            {
                Until(e.SessionTime);
                History.Add(e);
                Reached.AddRange(Moments.Follow(e).Select(Requests.For));
                Cards.Follow(e);
                Requests.Follow(e);
            }

            return this;
        }

        /// <summary>One frame, at <paramref name="time"/>.</summary>
        public OfferSession Until(double time)
        {
            History.Advance(time);
            Reached.AddRange(Moments.Advance(time).Select(Requests.For));
            return this;
        }

        /// <summary>The moment with this ID, such as <c>H1</c>.</summary>
        public HelpNeededMoment At(string id) => Reached.Single(t => t.Moment.Id == id).Moment;

        /// <summary>The request of the moment with this ID, such as <c>H1</c>.</summary>
        public MomentRequest RequestAt(string id) => Reached.Single(t => t.Moment.Id == id);

        /// <summary>
        /// The sidecar's answer about a moment arriving at <paramref name="time"/>, as the Cards take it, played into
        /// the session as <c>SessionLog</c> writes it.
        /// </summary>
        public SessionEvent Answer(HelpNeededMoment moment, double time, string card = Offer, string reason = null)
        {
            var body = "{\"moment\":\"" + moment.Id + "\",\"condition\":\"proactive\",\"card\":" + (card ?? "null") +
                       ",\"reason\":" + (reason == null ? "null" : "\"" + reason + "\"") + "}";
            return Respond(moment, time, 200, body, null);
        }

        /// <summary>
        /// The sidecar's answer about a moment, as it came back, arriving at <paramref name="time"/>, as the Cards take
        /// it, played into the session as <c>SessionLog</c> writes it.
        /// </summary>
        public SessionEvent Respond(HelpNeededMoment moment, double time, long status, string body, string networkError)
        {
            var answered = Cards.Answered(moment, AgentResponse.Received(time, Start.AddSeconds(time), moment.Id, 0.03,
                status, body, networkError), time, Start.AddSeconds(time));
            Play(answered);
            return answered;
        }

        /// <summary>A session whose User has read a row on Bars and paused until the moment <c>H1</c> fell due, at 7.</summary>
        public static OfferSession PausedOnBars(Thresholds thresholds = null) => new OfferSession(thresholds)
            .Play(Opened(), InView(0.5, Bars), Faced(1, Bars)).Until(2.5).Play(Hover(3, Bars, 41), Leave(4, Bars, 41))
            .Until(7.1);
    }
}
