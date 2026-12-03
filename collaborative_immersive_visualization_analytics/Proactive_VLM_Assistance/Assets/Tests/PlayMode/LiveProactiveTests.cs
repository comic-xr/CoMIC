using System;
using System.Collections;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.FakeSidecar;
using static ProactiveVLM.Tests.LiveServices;
using static ProactiveVLM.Tests.TestSpace;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The real chain under <c>--condition proactive</c>: the Space, on the simulated rig and the test clock, posts its
    /// Help-Needed Moments to the agent's sidecar running as its own Python process, which calls the model server, so
    /// nothing in it is a fake. It needs both running, and graphics, and is kept out of the default PlayMode run: run it
    /// by its category, <c>Live</c> (README, "Live test"). It skips when either doesn't answer at its URL.
    /// </summary>
    /// <remarks>
    /// The fixture <c>cars</c> Space: a Dwell on the middle Chart, then a pause, <c>H1</c>; then the User turns to the
    /// left Chart, back, and to the left again with no new row read, <c>H2</c>. Each answer is waited for, in real
    /// time, before the User moves on, so an offer isn't stale as it arrives; whether the model offers when it should is
    /// the offer eval's to measure, not this test's.
    /// </remarks>
    public class LiveProactiveTests : RigFixture
    {
        private const string OnlyWhenAskedFor =
            "The live test runs only when asked for, by -testCategory Live, with the sidecar and model server running";

        [SetUp]
        public void StartTheTestClock() => Clock = new HandClock();

        [UnityTest, Explicit(OnlyWhenAskedFor), Category("Live")]
        public IEnumerator APause_ThenARepeatedReturn_AreAnsweredByTheRealSidecarAndModel()
        {
            var served = ModelsServed_OrIgnore();
            yield return Open("--dataset", "cars", "--condition", "proactive", "--sidecar", SidecarUrl);
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
            var charts = ChartsLeftToRight();

            // V1 on the middle Chart, D1 on it, then a pause: H1.
            yield return Clock.Pass(2);
            yield return Dwell(Hand.Right, charts[1], 3);
            yield return Clock.Pass(3);
            yield return AnsweredAndCleared(MomentOf(HelpNeededKind.Pause));
            // V2 on the left Chart, V3 back on the middle, V4 on the left again with no row read since V2: H2.
            foreach (var chart in new[] { charts[0], charts[1], charts[0] })
            {
                yield return Rig.LookAt(MiddleOfChart(chart));
                yield return Clock.Pass(2);
            }

            yield return AnsweredAndCleared(MomentOf(HelpNeededKind.ReturnedToChart));

            var events = Events();
            var lines = SidecarLog(Recordings);
            Debug.Log(Summary(events, lines));

            AssertTheSessionCallsTheModelServed(SessionFolder, "proactive", served);

            // Each moment posted, then answered with success.
            var moments = events.OfType<HelpNeededMoment>().Select(m => m.Id).ToArray();
            Assert.That(moments, Is.EqualTo(new[] { "H1", "H2" }), "the moments");
            Assert.That(events.OfType<AgentRequest>().Select(r => r.Id), Is.EqualTo(moments), "the posts");
            foreach (var id in moments)
            {
                var request = Array.FindIndex(events, e => e is AgentRequest r && r.Id == id);
                var answer = Array.FindIndex(events, e => e is AgentResponse r && r.Id == id);
                Assert.That(answer, Is.GreaterThan(request), "no agent_response after " + id + "'s agent_request");
                var response = (AgentResponse)events[answer];
                Assert.That((response.Status, response.Error), Is.EqualTo((200L, (string)null)), "the answer to " + id);
            }

            // triggers.jsonl, which only the sidecar writes: a line per moment posted, each with the model's call.
            Assert.That(lines.Select(l => Unquote(Member(l, "moment"))), Is.EqualTo(moments), "triggers.jsonl's lines");
            foreach (var line in lines)
            {
                var id = Unquote(Member(line, "moment"));
                foreach (var key in new[] { "raw_output", "finish_reason", "usage", "model_latency" })
                    Assert.That(Member(line, key), Is.Not.Null.And.Not.EqualTo("null"), id + "'s " + key);
                Assert.That(Member(line, "condition"), Is.EqualTo("\"proactive\""));
                Assert.That(Member(Member(Member(line, "trigger"), "moment"), "id"), Is.EqualTo("\"" + id + "\""));
            }

            // Each answer is followed by its offer shown, one that passed every check, or by why nothing shows.
            foreach (var id in moments)
            {
                var answer = Array.FindIndex(events, e => e is AgentResponse r && r.Id == id);
                var line = Line(lines, id);
                switch (answer + 1 < events.Length ? events[answer + 1] : null)
                {
                    case CardShown shown:
                        Assert.That(shown.Moment, Is.EqualTo(id));
                        var card = Member(line, "card");
                        Assert.That(card, Is.Not.EqualTo("null"), id + "'s offer shown, but the sidecar logged none");
                        Assert.That(Unquote(Member(card, "card_text")), Is.EqualTo(shown.Card.Text));
                        Assert.That(Items(Member(line, "checks")).Select(c => Member(c, "passed")),
                            Is.Not.Empty.And.All.EqualTo("true"), id + "'s offer's checks");
                        break;
                    case CardSuppressed suppressed:
                        Assert.That(suppressed.Moment, Is.EqualTo(id));
                        Assert.That(suppressed.Reason, Is.Not.Null.And.Not.Empty, id + "'s card_suppressed");
                        if (Member(line, "card") == "null")
                            Assert.That(Unquote(Member(line, "reason")), Is.EqualTo(suppressed.Reason),
                                id + "'s reason, as the sidecar gave it");
                        break;
                    default:
                        Assert.Fail("the answer to " + id + " isn't followed by card_shown or card_suppressed");
                        break;
                }
            }
        }

        // ---- Reaching each moment ----

        /// <summary>The latest moment of <paramref name="kind"/>; fails the test when there was none.</summary>
        private HelpNeededMoment MomentOf(HelpNeededKind kind)
        {
            var moment = Events().OfType<HelpNeededMoment>().LastOrDefault(m => m.Kind == kind);
            Assert.That(moment, Is.Not.Null,
                "no " + HelpNeededMoment.NameOf(kind) + " moment, after " + Timeline(Events()));
            return moment;
        }

        /// <summary>
        /// Waits, in real time, for the sidecar's answer to <paramref name="moment"/>, then dismisses its offer with B
        /// if one shows, so the next moment is posted.
        /// </summary>
        private IEnumerator AnsweredAndCleared(HelpNeededMoment moment)
        {
            var id = moment.Id;
            yield return WaitFor(() => Events().OfType<AgentResponse>().Any(r => r.Id == id), ModelPatience);
            Assert.That(Events().OfType<AgentResponse>().Select(r => r.Id), Does.Contain(id),
                "no answer to " + id + " in " + ModelPatience + " s, after " + Timeline(Events()));
            // Its card_shown or card_suppressed is written with the answer.
            yield return null;
            if (!Events().OfType<CardShown>().Any(s => s.Moment == id)) yield break;
            yield return PressAndRelease(TouchButton.B);
        }

        // ---- Reading the session folder ----

        /// <summary><paramref name="moment"/>'s line of <c>triggers.jsonl</c>; fails the test without one.</summary>
        private static string Line(string[] lines, string moment)
        {
            var line = MomentLine(lines, moment);
            Assert.That(line, Is.Not.Null, "triggers.jsonl has no line for " + moment);
            return line;
        }
    }
}
