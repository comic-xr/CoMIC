using System.Collections;
using System.Collections.Generic;
using System.Threading.Tasks;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.InputSystem;

namespace ProactiveVLM
{
    /// <summary>
    /// Under <c>proactive</c>, A on the right controller accepts the Offer Card showing, and the agent works on it in up
    /// to <see cref="AgentRun.MostSteps"/> steps, each posted to the sidecar's <c>/step</c> with the run's state once the
    /// Chart Projection the last step asked for is saved, while the Card shows a line for each step. A step's turn turns
    /// its Chart (<see cref="ChartTurns"/>), and the next step is posted without waiting for it. The run ends in a
    /// Finding, shown on its Chart (<see cref="FindingView"/>), or tells the User it couldn't finish; or B, which
    /// dismisses the Card (<see cref="CardView"/>), stops it, and nothing more comes of it, though a turn already under
    /// way finishes. What becomes of each step is logged to <c>events.jsonl</c>; the run is decided in
    /// <see cref="AgentRun"/>, and this only carries it out. Nothing waits on the network on the main thread.
    /// </summary>
    public sealed class AgentSteps : MonoBehaviour
    {
        private SessionLog _log;
        private SidecarLink _link;
        private CardView _cards;
        private ChartProjections _projections;
        private FindingView _findings;
        private ChartTurns _turns;
        private InputAction _accept;
        private string _stepUrl;

        /// <summary>Each Help-Needed Moment's request posted, by its ID, for the offer it may bring.</summary>
        private readonly Dictionary<string, MomentRequest> _posted = new Dictionary<string, MomentRequest>();

        /// <summary>The run going on; null when the agent isn't working.</summary>
        private AgentRun _run;

        /// <summary>
        /// Works on the offers <paramref name="cards"/> shows that <paramref name="acceptOffer"/>, A, accepts, through
        /// <paramref name="link"/> to the sidecar at <paramref name="sidecarUrl"/>; A is disposed with this.
        /// </summary>
        public static AgentSteps Begin(SessionLog log, SidecarLink link, CardView cards, ChartProjections projections,
            FindingView findings, ChartTurns turns, InputAction acceptOffer, string sidecarUrl)
        {
            var steps = new GameObject("Agent Steps").AddComponent<AgentSteps>();
            steps._log = log;
            steps._link = link;
            steps._cards = cards;
            steps._projections = projections;
            steps._findings = findings;
            steps._turns = turns;
            steps._accept = acceptOffer;
            steps._stepUrl = Sidecar.StepUrl(sidecarUrl);
            acceptOffer.Enable();
            link.MomentPosted += steps.Posted;
            cards.Gone += steps.CardGone;
            return steps;
        }

        private void Posted(MomentRequest request) => _posted[request.Moment.Id] = request;

        /// <summary>
        /// B dismissed the Card of the run going on, which stops it: logged just after its <c>card_dismissed</c>, and no
        /// more steps are posted. An answer still to come is logged by the link, and <see cref="Stepped"/> drops it.
        /// </summary>
        private void CardGone(CardGone gone)
        {
            if (_run == null || !(gone is CardDismissed) || gone.Moment != _run.Moment) return;
            _log.Write(new AgentStopped(gone.SessionTime, gone.Utc, _run.Moment, _run.StepId));
            _run = null;
        }

        private void Update()
        {
            if (_log == null || _cards == null || !_accept.WasPressedThisFrame() || _cards.Showing == null) return;
            var (time, utc) = _log.Now();
            var offer = _log.Cards.Showing;
            // Only a moment posted brings an offer.
            if (!_posted.TryGetValue(offer.Moment, out var request)) return;
            var accepted = _log.Cards.AcceptOffer(time, utc);
            if (accepted == null) return;
            _log.Write(accepted);
            _run = new AgentRun(offer, request);
            _cards.Rewrite(_run.Lines);
            PostStep(Task.CompletedTask);
        }

        /// <summary>Posts the run's next step once <paramref name="ready"/> is done, unless B has stopped it by then.</summary>
        private void PostStep(Task ready) => StartCoroutine(PostWhenReady(_run, ready));

        private IEnumerator PostWhenReady(AgentRun run, Task ready)
        {
            while (!ready.IsCompleted) yield return null;
            if (run != _run) yield break;
            _link.Post(run.StepId, _stepUrl, run.StepJson(), ready, answer => Stepped(run, answer));
        }

        /// <summary>
        /// Logs what became of a step, renders the projection a look asked for, shows the Finding, and posts the next
        /// step, or ends the run.
        /// </summary>
        private void Stepped(AgentRun run, AgentResponse answer)
        {
            if (_log == null || run != _run) return;
            var (time, utc) = _log.Now();
            var step = run.StepId;
            var outcome = run.Answered(answer, time, utc);
            foreach (var sessionEvent in outcome.Events) _log.Write(sessionEvent);
            var ready = Task.CompletedTask;
            if (outcome.Look != null)
            {
                _projections.Take(outcome.Look.Chart, outcome.Look.Side, out var saved);
                ready = saved;
            }

            // Carried out even as its Finding ends the run.
            if (outcome.Turn != null) _turns.Turn(run.Moment, step, outcome.Turn);
            if (outcome.Finding != null) _findings.Show(outcome.Finding);
            _cards.Rewrite(run.Lines);
            if (outcome.GoesOn)
            {
                PostStep(ready);
                return;
            }

            _log.Cards.RunEnded(time);
            _run = null;
        }

        private void OnDestroy()
        {
            if (_link != null) _link.MomentPosted -= Posted;
            if (_cards != null) _cards.Gone -= CardGone;
            _accept?.Dispose();
        }
    }
}
