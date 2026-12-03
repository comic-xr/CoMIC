using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;

namespace ProactiveVLM.Tests
{
    /// <summary>Reading JSON text, such as a Spec, into a value; or an error saying where it stops being JSON.</summary>
    public class JsonTests
    {
        private static Json Parse(string text)
        {
            Assert.That(Json.TryParse(text, out var value, out var error), Is.True, error);
            Assert.That(error, Is.Null);
            return value;
        }

        private static string ParseError(string text)
        {
            Assert.That(Json.TryParse(text, out var value, out var error), Is.False, "expected the JSON to be rejected");
            Assert.That(value, Is.Null);
            return error;
        }

        [Test]
        public void Object_KeepsItsKeysInTheOrderWritten()
        {
            var value = Parse(@"{ ""mark"": ""point"", ""data"": { ""url"": ""sales.csv"" }, ""a"": 1 }");

            Assert.That(value.Type, Is.EqualTo(Json.Kind.Object));
            Assert.That(value.Members.Select(m => m.Key), Is.EqualTo(new[] { "mark", "data", "a" }));
            Assert.That(value.Members[0].Value.Text, Is.EqualTo("point"));
            Assert.That(value.Members[1].Value.Members.Single().Value.Text, Is.EqualTo("sales.csv"));
        }

        [Test]
        public void EveryKindOfValue_IsRead()
        {
            var items = Parse("[ {}, [], \"s\", -1.5e3, true, false, null ]").Items;

            Assert.That(items.Select(i => i.Type), Is.EqualTo(new[]
            {
                Json.Kind.Object, Json.Kind.List, Json.Kind.String, Json.Kind.Number, Json.Kind.Boolean,
                Json.Kind.Boolean, Json.Kind.Null,
            }));
            Assert.That(items.Select(i => i.Description), Is.EqualTo(new[]
            {
                "an object", "a list", "a string", "a number", "true", "false", "null",
            }));
            Assert.That(items[3].Text, Is.EqualTo("-1.5e3"));
        }

        [Test]
        public void StringEscapes_AreDecoded()
        {
            var value = Parse(@"""a\""b\\c\/d\n\t\u0041""");

            Assert.That(value.Text, Is.EqualTo("a\"b\\c/d\n\tA"));
        }

        [Test]
        public void LineAndColumn_CountFromOne_AcrossLines()
        {
            var error = ParseError("{\n  \"columns\": {\n    \"Sales\" { }\n  }\n}");

            Assert.That(error, Is.EqualTo("line 3, column 13: expected ':' after the key \"Sales\"."));
        }

        [TestCase(null, "line 1, column 1: expected a value but the JSON ended.")]
        [TestCase("", "line 1, column 1: expected a value but the JSON ended.")]
        [TestCase("{ \"a\": 1", "line 1, column 9: expected ',' or '}'.")]
        [TestCase("{} extra", "line 1, column 4: expected nothing after the end of the JSON.")]
        [TestCase("{ \"a\": tru }", "line 1, column 8: expected a value; did you mean true?")]
        [TestCase("{ \"a\": \"unterminated }", "line 1, column 23: a string is missing its closing '\"'.")]
        [TestCase("{ \"a\": \"\\u 041\" }", "line 1, column 11: expected four hex digits after \\u.")]
        [TestCase("{ \"a\": \"\\q\" }", "line 1, column 10: '\\q' is not an escape JSON knows.")]
        [TestCase("{ \"a\": 1.2.3 }", "line 1, column 8: \"1.2.3\" is not a number.")]
        [TestCase("{ a: 1 }", "line 1, column 3: expected a key in double quotes.")]
        [TestCase("{ \"a\": 1, \"a\": 2 }", "line 1, column 11: the key \"a\" appears twice in one object.")]
        public void InvalidJson_IsAnErrorSayingWhereAndWhy(string text, string expected)
        {
            Assert.That(ParseError(text), Is.EqualTo(expected));
        }
    }
}
