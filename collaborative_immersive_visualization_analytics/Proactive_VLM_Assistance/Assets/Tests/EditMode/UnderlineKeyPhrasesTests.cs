using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// How a Card's text reads on its panel: its key phrases underlined with <c>&lt;u&gt;</c> and <c>&lt;/u&gt;</c>,
    /// which the User never sees as text, broken into lines of at most 40 characters of what they read.
    /// </summary>
    public class UnderlineKeyPhrasesTests
    {
        /// <summary>Each line as the User reads it, with what it underlines in square brackets.</summary>
        private static string[] Lines(string text, int columns = 40) =>
            CardMarkup.Lines(text, columns).Select(line =>
            {
                var shown = line.Text;
                foreach (var (start, length) in line.Underlined.Reverse())
                    shown = shown.Insert(start + length, "]").Insert(start, "[");
                return shown;
            }).ToArray();

        [Test]
        public void TheTags_AreNeverShown_AndTheirPhrasesAreUnderlined()
        {
            Assert.That(Lines("It seems as if <u>this is hard</u>."), Is.EqualTo(new[] { "It seems as if [this is hard]." }));
        }

        [Test]
        public void TheTextIsBrokenIntoLines_ByWhatTheUserReads_NotCountingTheTags()
        {
            // 42 characters read, with 14 more of tags: the tags alone would break it at "a".
            var lines = Lines("It seems as if there is <u>a lot</u> to <u>see</u> here.");

            Assert.That(lines, Is.EqualTo(new[] { "It seems as if there is [a lot] to [see]", "here." }));
        }

        [Test]
        public void APhraseBrokenAcrossLines_IsUnderlinedOnEach_ButNotTheSpaceAtTheBreak()
        {
            var lines = Lines("Would you like me to <u>look for what stands out</u>?", 30);

            Assert.That(lines, Is.EqualTo(new[] { "Would you like me to [look for]", "[what stands out]?" }));
        }

        [Test]
        public void AnUnderlinedWordLongerThanALine_GetsALineOfItsOwn_Underlined()
        {
            var lines = Lines("Compare <u>`01-petals-sepals-3d.json`</u> now.", 20);

            Assert.That(lines, Is.EqualTo(new[] { "Compare", "[`01-petals-sepals-3d.json`]", "now." }));
        }

        [Test]
        public void TextWithNoTags_ReadsAsWritten_WithNothingUnderlined()
        {
            var text = "You read this row's tooltip 24 s ago, 5 Dwells back, on this Chart.";

            var lines = CardMarkup.Lines(text, 40);

            Assert.That(string.Join(" ", lines.Select(l => l.Text)), Is.EqualTo(text));
            Assert.That(lines.SelectMany(l => l.Underlined), Is.Empty);
        }

        [Test]
        public void UnderliningTheSidecarWouldStop_IsStillDrawnAsWellAsItCanBe()
        {
            // The sidecar stops an offer whose underlining isn't well formed; a Card shown anyway loses no words.
            Assert.That(Lines("A <u>b c"), Is.EqualTo(new[] { "A [b c]" }), "never closed");
            Assert.That(Lines("A b</u> c"), Is.EqualTo(new[] { "A b c" }), "closing nothing");
            Assert.That(Lines("A <b>c</b>"), Is.EqualTo(new[] { "A <b>c</b>" }), "another tag");
        }

        [Test]
        public void ThePlainText_IsWhatTheUserReads()
        {
            Assert.That(CardMarkup.Plain("It seems as if <u>this is hard</u>. Shall I <u>look</u>?"),
                Is.EqualTo("It seems as if this is hard. Shall I look?"));
        }
    }
}
