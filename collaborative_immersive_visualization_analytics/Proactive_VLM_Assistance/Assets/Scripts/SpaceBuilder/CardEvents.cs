using System;
using System.Collections.Generic;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// A Card the sidecar proposed was shown: above the Chart the User faced, with a pulse on the hand that last
    /// pointed. It shows until the User dismisses it with B, or it fades.
    /// </summary>
    public sealed class CardShown : SessionEvent
    {
        internal const string TypeName = "card_shown";

        /// <summary>The ID of the Help-Needed Moment whose Card it is.</summary>
        public string Moment { get; }

        /// <summary>The Spec file of the Chart it shows above: the Chart faced at its Help-Needed Moment, and still.</summary>
        public string Chart { get; }

        /// <summary>The hand that last pointed, which the pulse was sent to.</summary>
        public Hand Hand { get; }

        public Card Card { get; }

        public override string Type => TypeName;

        public CardShown(double sessionTime, DateTime utc, string moment, string chart, Hand hand, Card card)
            : base(sessionTime, utc)
        {
            Moment = moment;
            Chart = chart;
            Hand = hand;
            Card = card;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("moment", Json.Of(Moment));
            yield return ("chart", Json.Of(Chart));
            yield return ("hand", HandJson.Of(Hand));
            yield return ("card", Card.ToJson());
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new CardShown(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Text(json, "chart"),
                HandJson.Hand(json), CardIn(json) ?? throw new FormatException("\"card\" must be a Card."));

        /// <summary>The Card in an event's <c>card</c> field, in the response form; null for null.</summary>
        internal static Card CardIn(Json json)
        {
            var card = json.Member("card");
            if (card?.Type == Json.Kind.Null) return null;
            return Card.Read(card) ??
                   throw new FormatException("\"card\" must be a Card in the response form, or null.");
        }
    }

    /// <summary>
    /// No Card was shown for an answer from the sidecar: why not, and the Card it proposed, if any.
    /// </summary>
    public sealed class CardSuppressed : SessionEvent
    {
        internal const string TypeName = "card_suppressed";

        /// <summary>The ID of the Help-Needed Moment whose request the sidecar answered.</summary>
        public string Moment { get; }

        /// <summary>Why no Card was shown, such as <c>stale</c>.</summary>
        public string Reason { get; }

        /// <summary>The Card the sidecar proposed; null when it proposed none.</summary>
        public Card Card { get; }

        public override string Type => TypeName;

        public CardSuppressed(double sessionTime, DateTime utc, string moment, string reason, Card card)
            : base(sessionTime, utc)
        {
            Moment = moment;
            Reason = reason;
            Card = card;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("moment", Json.Of(Moment));
            yield return ("reason", Json.Of(Reason));
            yield return ("card", Card?.ToJson() ?? Json.Null());
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new CardSuppressed(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Text(json, "reason"),
                CardShown.CardIn(json));
    }

    /// <summary>The Card showing went: its Help-Needed Moment, and how long it showed.</summary>
    public abstract class CardGone : SessionEvent
    {
        /// <summary>The ID of the Help-Needed Moment whose Card it was.</summary>
        public string Moment { get; }

        /// <summary>Seconds from its <c>card_shown</c> to now, to the microsecond.</summary>
        public double ShownFor { get; }

        protected CardGone(double sessionTime, DateTime utc, string moment, double shownFor)
            : base(sessionTime, utc)
        {
            Moment = moment;
            ShownFor = shownFor;
        }

        internal override IEnumerable<(string Key, Json Value)> Fields()
        {
            yield return ("moment", Json.Of(Moment));
            yield return ("shown_for", Json.Of(ShownFor));
        }
    }

    /// <summary>The User dismissed the Card showing, with B.</summary>
    public sealed class CardDismissed : CardGone
    {
        internal const string TypeName = "card_dismissed";

        public override string Type => TypeName;

        public CardDismissed(double sessionTime, DateTime utc, string moment, double shownFor)
            : base(sessionTime, utc, moment, shownFor)
        {
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new CardDismissed(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Number(json, "shown_for"));
    }

    /// <summary>The User left the Card showing unanswered until it faded.</summary>
    public sealed class CardIgnored : CardGone
    {
        internal const string TypeName = "card_ignored";

        public override string Type => TypeName;

        public CardIgnored(double sessionTime, DateTime utc, string moment, double shownFor)
            : base(sessionTime, utc, moment, shownFor)
        {
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new CardIgnored(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Number(json, "shown_for"));
    }

    /// <summary>
    /// The Offer Card showing, accepted with A, faded <see cref="CardLifecycle.FadeSeconds"/> after the agent finished
    /// working on it.
    /// </summary>
    public sealed class CardFaded : CardGone
    {
        internal const string TypeName = "card_faded";

        public override string Type => TypeName;

        public CardFaded(double sessionTime, DateTime utc, string moment, double shownFor)
            : base(sessionTime, utc, moment, shownFor)
        {
        }

        internal static SessionEvent Read(double sessionTime, DateTime utc, Json json) =>
            new CardFaded(sessionTime, utc, EventJson.Text(json, "moment"), EventJson.Number(json, "shown_for"));
    }
}
