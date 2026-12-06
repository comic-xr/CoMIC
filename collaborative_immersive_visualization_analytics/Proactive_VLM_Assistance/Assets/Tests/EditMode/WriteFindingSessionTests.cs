using System;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using static ProactiveVLM.Tests.IrisSession;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The golden session in <c>tests/contract/findings/</c>, which the Finding export's tests read: a
    /// <c>session.json</c> and the <c>events.jsonl</c> lines it exports from, each written as the Space writes it, so a
    /// change to their form fails on both sides.
    /// </summary>
    public class WriteFindingSessionTests
    {
        private const string Folder = "findings/2026-10-23T20-46-05Z_Iris";

        private static DateTime At(double t) => Start.AddSeconds(t);

        private static Card Offer(string chart, string text) =>
            new Card(text, chart, new[] { "D2" });

        [Test]
        public void ASessionWithTwoFindings_AndARunThatEndedWithout_IsWrittenAsTheSpaceWritesIt()
        {
            var settings = SessionSettings.FromArgs(new[] { "--condition", "proactive", "--session", "P07" });
            var session = new Session("Iris", IrisSpecs, null, new[] { "Id" }, settings, "0f351b1c0ffee", Start,
                analysisGoal: IrisAnalysisGoal);

            SessionEvent[] events =
            {
                Opened(),
                new CardShown(8, At(8), "H1", Bars, Hand.Right, Offer("C2",
                    "It seems as if you are <u>comparing bar heights</u>. Would you like me to sum them up?")),
                new OfferAccepted(9, At(9), "H1", 1, Bars),
                new FindingShown(17.25, At(17.25), "H1", "H1-S2", Bars, "One colour's bars may stand tallest",
                    "The blue bars seem tallest, at about 3.4 on average (approximate), against roughly 2.8 for the " +
                    "others; `02-sepal-width-bars.json` shows no other split.", new string[0],
                    new[] { "captures/H1.jpg", "projections/C2-front.jpg", "projections/C2-side.jpg",
                        "projections/C2-top.jpg" }),
                new CardFaded(32.25, At(32.25), "H1", 24.25),
                new CardShown(40, At(40), "H3", Petals, Hand.Left, Offer("C1",
                    "It seems as if you are <u>going back and forth</u>. Shall I look for what stands out?")),
                new OfferAccepted(41, At(41), "H3", 1, Petals),
                new AgentUnfinished(45, At(45), "H3", "H3-S1", "model_timeout"),
                new CardShown(70, At(70), "H5", Heatmap, Hand.Right, Offer("C3",
                    "It seems as if you are <u>having difficulties</u>. Would you like me to find the densest area?")),
                new OfferAccepted(71.5, At(71.5), "H5", 1.5, Heatmap),
                new FindingShown(75, At(75), "H5", "H5-S1", Heatmap, "Cells may be densest near the middle",
                    "Most rows seem to fall in 2 or 3 cells around the middle.", new string[0],
                    new[] { "captures/H5.jpg", "projections/C3-front.jpg", "projections/C3-side.jpg" }),
                new SessionEnded(90, At(90)),
            };

            Golden.Write(Folder, "session.json", session.ToJson().TrimEnd('\n'));
            Golden.Write(Folder, "events.jsonl", string.Join("\n", events.Select(e => e.ToJsonLine())));
            foreach (var line in events.Select(e => e.ToJsonLine()))
                Assert.That(SessionEvent.Parse(line).ToJsonLine(), Is.EqualTo(line));
        }
    }
}
