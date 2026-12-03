using System;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// What becomes of each Offer Card the sidecar answers with: shown, or suppressed with the reason; then, once shown,
    /// accepted with A, and the agent works on it until its run ends, or dismissed with B, or left until it fades:
    /// ignored, or, once accepted, faded. One Card shows at a time. Each step is a <see cref="SessionEvent"/> for
    /// <c>events.jsonl</c>, so every answer from the sidecar is followed by either a <c>card_shown</c> or a
    /// <c>card_suppressed</c>.
    /// </summary>
    /// <remarks>
    /// It follows the session: each event goes to <see cref="Follow"/>, for the faced Chart and the hand that last
    /// pointed, and each frame to <see cref="Advance"/>, which fades the Card showing <see cref="FadeSeconds"/> after it
    /// showed, or after the agent finished working on it.
    /// </remarks>
    public sealed class CardLifecycle
    {
        /// <summary>
        /// How long an unanswered Card shows before it has faded, and is ignored: a little more than it takes to read
        /// the longest Card, 280 characters. A constant, not a launch flag.
        /// </summary>
        public const double FadeSeconds = 15;

        /// <summary>How long a Card takes to fade out, at the end of its <see cref="FadeSeconds"/>.</summary>
        public const double FadeOutSeconds = 1;

        /// <summary>
        /// The hand that last pointed: the last to start hovering a Mark or grab a Chart; the right, B's, before
        /// either has.
        /// </summary>
        private Hand _lastPointed = Hand.Right;

        /// <summary>The faced Chart's Spec file; null for none.</summary>
        private string _faced;

        /// <summary>When the faced Chart last changed; null before it has.</summary>
        private double? _lastFacingChange;

        /// <summary>The Card showing now; null when none is.</summary>
        public CardShown Showing { get; private set; }

        /// <summary>The Offer Card showing, as A accepted it; null when none is accepted.</summary>
        public OfferAccepted AcceptedOffer { get; private set; }

        /// <summary>When the agent finished working on the accepted offer, for good or not; null while it works.</summary>
        private double? _runEnded;

        /// <summary>
        /// Whether the agent is working on the offer A accepted: from A until <see cref="RunEnded"/>, or until B stops
        /// it (<see cref="Dismiss"/>). Its Card never fades meanwhile, and no other offer is asked for or shown.
        /// </summary>
        public bool Running => AcceptedOffer != null && _runEnded == null;

        /// <summary>Takes in the next event of the session, for the faced Chart and the hand that last pointed.</summary>
        public void Follow(SessionEvent sessionEvent)
        {
            switch (sessionEvent)
            {
                case MarkHoverStarted hover:
                    _lastPointed = hover.Hand;
                    break;
                case ChartGrabbed grabbed:
                    _lastPointed = grabbed.Hand;
                    break;
                case ChartFaced faced when faced.Chart != _faced:
                    _faced = faced.Chart;
                    _lastFacingChange = faced.SessionTime;
                    break;
            }
        }

        /// <summary>
        /// The sidecar answered about <paramref name="moment"/>, or the request failed, at
        /// <paramref name="sessionTime"/>: its Card is shown above the Chart faced then, on the hand that last pointed;
        /// or it is suppressed, for the reason <see cref="WhyNotShown"/> gives.
        /// </summary>
        /// <returns><see cref="CardShown"/> or <see cref="CardSuppressed"/>, to log.</returns>
        public SessionEvent Answered(HelpNeededMoment moment, AgentResponse response, double sessionTime, DateTime utc)
        {
            var card = response.Card;
            var reason = WhyNotShown(moment, response, card);
            if (reason != null) return new CardSuppressed(sessionTime, utc, moment.Id, reason, card);
            Showing = new CardShown(sessionTime, utc, moment.Id, moment.FacedChart, _lastPointed, card);
            return Showing;
        }

        /// <summary>
        /// Why an answer's Card isn't shown; null when it is. With no Card: the sidecar's reason, such as
        /// <c>model_silent</c>; or <c>request_failed</c> when the request failed or the answer can't be read; or
        /// <c>no_card</c> when the sidecar gave neither Card nor reason. With a Card: <c>agent_running</c>, while the
        /// agent works on an offer accepted; <c>stale</c>, when the faced Chart isn't the one faced at
        /// <paramref name="moment"/>, or has changed since, even if the User has turned back to it;
        /// <c>no_faced_chart</c>, when the User faced no Chart to show it above; or <c>card_showing</c>, when another
        /// Card still shows.
        /// </summary>
        private string WhyNotShown(HelpNeededMoment moment, AgentResponse response, Card card)
        {
            if (card == null) return response.Reason ?? (response.Error != null ? "request_failed" : "no_card");
            return WhyNoCardCanShow(moment,
                moment.FacedChart != _faced || _lastFacingChange > moment.SessionTime);
        }

        /// <summary>
        /// Why no Card about <paramref name="moment"/> could show now, the first that applies of
        /// <c>agent_running</c>, <c>stale</c> when <paramref name="stale"/>, <c>no_faced_chart</c> and
        /// <c>card_showing</c>; null when one could.
        /// </summary>
        private string WhyNoCardCanShow(HelpNeededMoment moment, bool stale = false) =>
            Running ? "agent_running"
            : stale ? "stale"
            : moment.FacedChart == null ? "no_faced_chart"
            : Showing != null ? "card_showing" : null;

        /// <summary>
        /// Whether the model is left unasked about <paramref name="moment"/>, as no Card it answered with could show:
        /// <c>agent_running</c>, the agent is working on an offer the User accepted; <c>no_faced_chart</c>, the User
        /// faced no Chart to show it above; or <c>card_showing</c>, another Card shows, so reading it, itself a pause,
        /// doesn't bring a new Card just after it.
        /// </summary>
        /// <returns>The moment passing silently, with why, to log; null when the model is to be asked.</returns>
        public CardSuppressed Unasked(HelpNeededMoment moment, double sessionTime, DateTime utc)
        {
            var reason = WhyNoCardCanShow(moment);
            return reason == null ? null : new CardSuppressed(sessionTime, utc, moment.Id, reason, null);
        }

        /// <summary>
        /// The User pressed B at <paramref name="sessionTime"/>. While the agent works on the offer A accepted, this
        /// stops its run as well: it is no longer <see cref="Running"/>, so the next moment may ask the model again,
        /// and the runtime posts no more of its steps and logs <see cref="AgentStopped"/>.
        /// </summary>
        /// <returns>The Card showing, dismissed; null when none was showing.</returns>
        public CardDismissed Dismiss(double sessionTime, DateTime utc)
        {
            if (Showing == null) return null;
            var dismissed = new CardDismissed(sessionTime, utc, Showing.Moment,
                Math.Round(sessionTime - Showing.SessionTime, 6));
            Clear();
            return dismissed;
        }

        /// <summary>No Card shows any more.</summary>
        private void Clear()
        {
            Showing = null;
            AcceptedOffer = null;
            _runEnded = null;
        }

        /// <summary>
        /// The User pressed A at <paramref name="sessionTime"/>, accepting the Offer Card showing: the agent works on it
        /// from now until <see cref="RunEnded"/>, while the Card stays.
        /// </summary>
        /// <returns>The offer, accepted; null when no Card was showing, or it was accepted already.</returns>
        public OfferAccepted AcceptOffer(double sessionTime, DateTime utc)
        {
            if (Showing == null || AcceptedOffer != null) return null;
            AcceptedOffer = new OfferAccepted(sessionTime, utc, Showing.Moment,
                Math.Round(sessionTime - Showing.SessionTime, 6), Showing.Chart);
            return AcceptedOffer;
        }

        /// <summary>
        /// The agent finished working on the accepted offer at <paramref name="sessionTime"/>, with a Finding or not: its
        /// Card fades <see cref="FadeSeconds"/> from now, unless B dismisses it first.
        /// </summary>
        public void RunEnded(double sessionTime)
        {
            if (Running) _runEnded = sessionTime;
        }

        /// <summary>
        /// When the Card showing started to count down to fading: when it showed; or, for an accepted offer, when the
        /// agent finished working on it, so the User has as long to read how it ended.
        /// </summary>
        private double FadesFrom => _runEnded ?? Showing.SessionTime;

        /// <summary>Moves the session's clock on, as each frame does.</summary>
        /// <returns>
        /// The Card showing, once it has shown for <see cref="FadeSeconds"/>, or for that long since the agent finished
        /// the offer accepted: ignored, or, accepted, faded; null, mostly, and always while the agent works.
        /// </returns>
        public CardGone Advance(double sessionTime, DateTime utc)
        {
            if (Showing == null || Running || sessionTime - FadesFrom < FadeSeconds) return null;
            var shownFor = Math.Round(sessionTime - Showing.SessionTime, 6);
            CardGone gone = AcceptedOffer != null
                ? new CardFaded(sessionTime, utc, Showing.Moment, shownFor)
                : (CardGone)new CardIgnored(sessionTime, utc, Showing.Moment, shownFor);
            Clear();
            return gone;
        }

        /// <summary>
        /// How opaque the Card showing is at <paramref name="sessionTime"/>: 1, whole, then down to 0 over its last
        /// <see cref="FadeOutSeconds"/>; 0 when none is showing; 1 while the agent works.
        /// </summary>
        public double Opacity(double sessionTime)
        {
            if (Showing == null) return 0;
            if (Running) return 1;
            var left = FadesFrom + FadeSeconds - sessionTime;
            return Math.Max(0, Math.Min(1, left / FadeOutSeconds));
        }
    }
}
