using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// A Card's text as its panel draws it. An Offer Card underlines its key phrases with <c>&lt;u&gt;</c> and
    /// <c>&lt;/u&gt;</c>, which the User never sees as text; no other tag means anything, so any other stays as written.
    /// A TextMesh never wraps, so the text is broken at spaces into lines of what the User reads.
    /// </summary>
    /// <remarks>
    /// The sidecar stops an offer whose underlining isn't well formed (<c>bad_underlining</c>), so the Space should only
    /// get good underlining; anything else is still drawn as well as it can be: a <c>&lt;u&gt;</c> never closed
    /// underlines to the end, and a <c>&lt;/u&gt;</c> closing nothing is dropped.
    /// </remarks>
    public static class CardMarkup
    {
        private const string Open = "<u>";
        private const string Close = "</u>";

        /// <summary>One line of a Card's text, and the stretches of it underlined, by character.</summary>
        public sealed class Line
        {
            public string Text { get; }

            public IReadOnlyList<(int Start, int Length)> Underlined { get; }

            internal Line(string text, IReadOnlyList<(int Start, int Length)> underlined)
            {
                Text = text;
                Underlined = underlined;
            }
        }

        /// <summary>The text as the User reads it, with its underline tags gone.</summary>
        public static string Plain(string text) => Parse(text).Plain;

        /// <summary>
        /// The text broken at spaces into lines of at most <paramref name="columns"/> characters of what the User
        /// reads, as <c>SpaceText.Wrap</c> breaks plain text, each with the stretches of it underlined. A word longer
        /// than a line gets a line of its own.
        /// </summary>
        public static IReadOnlyList<Line> Lines(string text, int columns)
        {
            var (plain, underlined) = Parse(text);
            var lines = new List<Line>();
            var line = new StringBuilder();
            // Where the line being built starts in the plain text.
            var lineStart = 0;
            var position = 0;
            foreach (var word in plain.Split(' '))
            {
                if (line.Length > 0 && line.Length + 1 + word.Length > columns)
                {
                    lines.Add(Finish(line.ToString(), lineStart, underlined));
                    line.Clear();
                    lineStart = position;
                }
                else if (line.Length > 0)
                {
                    line.Append(' ');
                }

                line.Append(word);
                position += word.Length + 1;
            }

            lines.Add(Finish(line.ToString(), lineStart, underlined));
            return lines;
        }

        /// <summary>A line starting at <paramref name="start"/> in the plain text, with what of it is underlined.</summary>
        private static Line Finish(string text, int start, bool[] underlined)
        {
            var spans = new List<(int, int)>();
            var i = 0;
            while (i < text.Length)
            {
                if (!underlined[start + i])
                {
                    i++;
                    continue;
                }

                var from = i;
                while (i < text.Length && underlined[start + i]) i++;
                spans.Add((from, i - from));
            }

            return new Line(text, spans);
        }

        /// <summary>The text without its underline tags, and whether each of its characters is underlined.</summary>
        private static (string Plain, bool[] Underlined) Parse(string text)
        {
            var plain = new StringBuilder();
            var underlined = new List<bool>();
            var open = false;
            var i = 0;
            while (i < text.Length)
            {
                if (string.CompareOrdinal(text, i, Open, 0, Open.Length) == 0)
                {
                    open = true;
                    i += Open.Length;
                }
                else if (string.CompareOrdinal(text, i, Close, 0, Close.Length) == 0)
                {
                    open = false;
                    i += Close.Length;
                }
                else
                {
                    plain.Append(text[i]);
                    underlined.Add(open);
                    i++;
                }
            }

            return (plain.ToString(), underlined.ToArray());
        }
    }
}
