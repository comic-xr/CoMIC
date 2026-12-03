using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// An Offer Card, in the form the sidecar's answer gives one: its text, the Chart it's about by tag, and the IDs
    /// of the records it cites.
    /// </summary>
    public sealed class Card
    {
        /// <summary>What the User reads, its key phrases underlined with <c>&lt;u&gt;…&lt;/u&gt;</c>.</summary>
        public string Text { get; }

        /// <summary>The Chart it's about, by tag, such as <c>C2</c>; null for none.</summary>
        public string Chart { get; }

        /// <summary>The IDs of the Dwells and Chart Visits it cites, such as <c>D3</c>.</summary>
        public IReadOnlyList<string> CitedIds { get; }

        internal Card(string text, string chart, IEnumerable<string> citedIds)
        {
            Text = text;
            Chart = chart;
            CitedIds = citedIds.ToList();
        }

        /// <summary>The members of a Card in the response form, in order.</summary>
        private static readonly string[] Members = { "card_text", "chart", "cited_ids" };

        /// <summary>As the response form has it: <c>card_text</c>, <c>chart</c> and <c>cited_ids</c>.</summary>
        internal Json ToJson() => Json.Object(
            ("card_text", Json.Of(Text)),
            ("chart", Json.Of(Chart)),
            ("cited_ids", Json.List(CitedIds.Select(Json.Of))));

        /// <summary>
        /// Reads back a Card in the response form, as the sidecar answers with it; null for null, or for anything not
        /// in that form, such as one with a member it doesn't list, as a Card of the old design has its <c>rung</c>.
        /// </summary>
        internal static Card Read(Json json)
        {
            if (json?.Type != Json.Kind.Object || json.Members.Any(m => !Members.Contains(m.Key))) return null;
            var text = json.Member("card_text");
            var chart = json.Member("chart");
            var cited = json.Member("cited_ids");
            if (text?.Type != Json.Kind.String || (chart?.Type != Json.Kind.String && chart?.Type != Json.Kind.Null) ||
                cited?.Type != Json.Kind.List || cited.Items.Any(i => i.Type != Json.Kind.String))
                return null;
            return new Card(text.Text, chart.Text, cited.Items.Select(i => i.Text));
        }
    }
}
