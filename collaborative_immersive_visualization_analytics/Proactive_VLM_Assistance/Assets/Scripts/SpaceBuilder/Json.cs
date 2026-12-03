using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// A JSON value: an object, a list, a string, a number, true or false, or null. Objects keep their keys in the
    /// order written. Read from text with <see cref="TryParse"/>, or built and written back with <see cref="Write"/>.
    /// </summary>
    internal sealed class Json
    {
        public enum Kind
        {
            Object,
            List,
            String,
            Number,
            Boolean,
            Null,
        }

        public Kind Type { get; private set; }
        public IReadOnlyList<KeyValuePair<string, Json>> Members { get; private set; }
        public IReadOnlyList<Json> Items { get; private set; }
        public string Text { get; private set; }
        public bool Boolean { get; private set; }

        /// <summary>"an object", "a list", "a string" and so on, for error messages.</summary>
        public string Description
        {
            get
            {
                switch (Type)
                {
                    case Kind.Object: return "an object";
                    case Kind.List: return "a list";
                    case Kind.String: return "a string";
                    case Kind.Number: return "a number";
                    case Kind.Boolean: return Boolean ? "true" : "false";
                    default: return "null";
                }
            }
        }

        /// <summary>The value of <paramref name="key"/> when this is an object that has it; otherwise null.</summary>
        public Json Member(string key) =>
            Type == Kind.Object ? Members.FirstOrDefault(m => m.Key == key).Value : null;

        public static Json Object(params (string Key, Json Value)[] members) => new Json
        {
            Type = Kind.Object,
            Members = members.Select(m => new KeyValuePair<string, Json>(m.Key, m.Value)).ToList(),
        };

        public static Json List(IEnumerable<Json> items) => new Json { Type = Kind.List, Items = items.ToList() };

        /// <summary>A string, or null for a null string.</summary>
        public static Json Of(string text) => text == null ? Null() : new Json { Type = Kind.String, Text = text };

        /// <summary>A number, written in the fewest digits that read back to exactly it.</summary>
        public static Json Of(double number)
        {
            if (double.IsNaN(number) || double.IsInfinity(number))
                throw new ArgumentException("JSON has no number " + number + ".", nameof(number));
            return new Json { Type = Kind.Number, Text = number.ToString("R", CultureInfo.InvariantCulture) };
        }

        public static Json Of(bool boolean) => new Json { Type = Kind.Boolean, Boolean = boolean };

        public static Json Null() => new Json { Type = Kind.Null };

        /// <summary>The number this holds, read the same way in every culture.</summary>
        public double Number => double.Parse(Text, NumberStyles.Float, CultureInfo.InvariantCulture);

        /// <summary>
        /// This value as JSON text: on one line, or <paramref name="indented"/> by two spaces a level, one member or
        /// item a line.
        /// </summary>
        public string Write(bool indented = false)
        {
            var text = new StringBuilder();
            Write(text, indented, 0);
            return text.ToString();
        }

        private void Write(StringBuilder text, bool indented, int depth)
        {
            switch (Type)
            {
                case Kind.Object:
                    WriteAll(text, '{', '}', Members, indented, depth, (member, _, inner) =>
                    {
                        WriteString(text, member.Key);
                        text.Append(indented ? ": " : ":");
                        member.Value.Write(text, indented, inner);
                    });
                    break;
                case Kind.List:
                    // A list of plain values, such as a position, stays on one line.
                    var flat = Items.All(i => i.Type != Kind.Object && i.Type != Kind.List);
                    WriteAll(text, '[', ']', Items, indented && !flat, depth, (item, index, inner) =>
                    {
                        if (flat && indented && index > 0) text.Append(' ');
                        item.Write(text, indented, inner);
                    });
                    break;
                case Kind.String: WriteString(text, Text); break;
                case Kind.Number: text.Append(Text); break;
                case Kind.Boolean: text.Append(Boolean ? "true" : "false"); break;
                default: text.Append("null"); break;
            }
        }

        private static void WriteAll<T>(StringBuilder text, char open, char close, IReadOnlyList<T> all,
            bool indented, int depth, Action<T, int, int> write)
        {
            text.Append(open);
            for (var i = 0; i < all.Count; i++)
            {
                if (i > 0) text.Append(',');
                if (indented) text.Append('\n').Append(' ', 2 * (depth + 1));
                write(all[i], i, depth + 1);
            }

            if (indented && all.Count > 0) text.Append('\n').Append(' ', 2 * depth);
            text.Append(close);
        }

        private static void WriteString(StringBuilder text, string s)
        {
            text.Append('"');
            foreach (var c in s)
            {
                switch (c)
                {
                    case '"': text.Append("\\\""); break;
                    case '\\': text.Append("\\\\"); break;
                    case '\n': text.Append("\\n"); break;
                    case '\r': text.Append("\\r"); break;
                    case '\t': text.Append("\\t"); break;
                    default:
                        if (c < ' ') text.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
                        else text.Append(c);
                        break;
                }
            }

            text.Append('"');
        }

        /// <summary>
        /// Reads one JSON value that fills <paramref name="text"/>; false with an error saying the line and column
        /// where the text stops being JSON. Rejects an object that has the same key twice.
        /// </summary>
        public static bool TryParse(string text, out Json value, out string error)
        {
            var reader = new Reader(text ?? "");
            try
            {
                reader.SkipSpace();
                value = reader.ReadValue();
                reader.SkipSpace();
                if (!reader.AtEnd) throw reader.Fail("expected nothing after the end of the JSON.");
                error = null;
                return true;
            }
            catch (FormatException e)
            {
                value = null;
                error = e.Message;
                return false;
            }
        }

        private sealed class Reader
        {
            private readonly string _text;
            private int _at;

            public Reader(string text)
            {
                _text = text;
            }

            public bool AtEnd => _at >= _text.Length;

            /// <param name="sentence">What went wrong, as a sentence with its closing full stop or question mark.</param>
            public FormatException Fail(string sentence)
            {
                var line = 1;
                var column = 1;
                for (var i = 0; i < _at && i < _text.Length; i++)
                {
                    if (_text[i] == '\n')
                    {
                        line++;
                        column = 1;
                    }
                    else column++;
                }

                return new FormatException("line " + line + ", column " + column + ": " + sentence);
            }

            public void SkipSpace()
            {
                while (!AtEnd && (_text[_at] == ' ' || _text[_at] == '\t' || _text[_at] == '\n' || _text[_at] == '\r'))
                    _at++;
            }

            public Json ReadValue()
            {
                if (AtEnd) throw Fail("expected a value but the JSON ended.");
                var c = _text[_at];
                switch (c)
                {
                    case '{': return ReadObject();
                    case '[': return ReadList();
                    case '"': return new Json { Type = Kind.String, Text = ReadString() };
                    case 't': return ReadWord("true", new Json { Type = Kind.Boolean, Boolean = true });
                    case 'f': return ReadWord("false", new Json { Type = Kind.Boolean, Boolean = false });
                    case 'n': return ReadWord("null", new Json { Type = Kind.Null });
                }

                if (c == '-' || (c >= '0' && c <= '9')) return ReadNumber();
                throw Fail("expected a value but found '" + c + "'.");
            }

            private Json ReadObject()
            {
                _at++;
                var members = new List<KeyValuePair<string, Json>>();
                var keys = new HashSet<string>();
                SkipSpace();
                if (Next('}')) return new Json { Type = Kind.Object, Members = members };
                while (true)
                {
                    SkipSpace();
                    if (AtEnd || _text[_at] != '"') throw Fail("expected a key in double quotes.");
                    var keyAt = _at;
                    var key = ReadString();
                    if (!keys.Add(key))
                    {
                        _at = keyAt;
                        throw Fail("the key \"" + key + "\" appears twice in one object.");
                    }

                    SkipSpace();
                    if (!Next(':')) throw Fail("expected ':' after the key \"" + key + "\".");
                    SkipSpace();
                    members.Add(new KeyValuePair<string, Json>(key, ReadValue()));
                    SkipSpace();
                    if (Next('}')) return new Json { Type = Kind.Object, Members = members };
                    if (!Next(',')) throw Fail("expected ',' or '}'.");
                }
            }

            private Json ReadList()
            {
                _at++;
                var items = new List<Json>();
                SkipSpace();
                if (Next(']')) return new Json { Type = Kind.List, Items = items };
                while (true)
                {
                    SkipSpace();
                    items.Add(ReadValue());
                    SkipSpace();
                    if (Next(']')) return new Json { Type = Kind.List, Items = items };
                    if (!Next(',')) throw Fail("expected ',' or ']'.");
                }
            }

            private string ReadString()
            {
                _at++;
                var text = new StringBuilder();
                while (true)
                {
                    if (AtEnd) throw Fail("a string is missing its closing '\"'.");
                    var c = _text[_at++];
                    if (c == '"') return text.ToString();
                    if (c == '\n') throw Fail("a string is missing its closing '\"' before the end of the line.");
                    if (c != '\\')
                    {
                        text.Append(c);
                        continue;
                    }

                    if (AtEnd) throw Fail("a string is missing its closing '\"'.");
                    var escape = _text[_at++];
                    switch (escape)
                    {
                        case '"': text.Append('"'); break;
                        case '\\': text.Append('\\'); break;
                        case '/': text.Append('/'); break;
                        case 'b': text.Append('\b'); break;
                        case 'f': text.Append('\f'); break;
                        case 'n': text.Append('\n'); break;
                        case 'r': text.Append('\r'); break;
                        case 't': text.Append('\t'); break;
                        case 'u':
                            // HexNumber alone would let spaces through, as in "\u 041".
                            if (_at + 4 > _text.Length || !_text.Substring(_at, 4).All(Uri.IsHexDigit) ||
                                !int.TryParse(_text.Substring(_at, 4), NumberStyles.HexNumber,
                                    CultureInfo.InvariantCulture, out var code))
                                throw Fail("expected four hex digits after \\u.");
                            text.Append((char)code);
                            _at += 4;
                            break;
                        default:
                            _at--;
                            throw Fail("'\\" + escape + "' is not an escape JSON knows.");
                    }
                }
            }

            private Json ReadNumber()
            {
                var start = _at;
                while (!AtEnd && "+-.eE0123456789".IndexOf(_text[_at]) >= 0) _at++;
                var text = _text.Substring(start, _at - start);
                if (!double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out _))
                {
                    _at = start;
                    throw Fail("\"" + text + "\" is not a number.");
                }

                return new Json { Type = Kind.Number, Text = text };
            }

            private Json ReadWord(string word, Json value)
            {
                if (string.CompareOrdinal(_text, _at, word, 0, word.Length) != 0)
                    throw Fail("expected a value; did you mean " + word + "?");
                _at += word.Length;
                return value;
            }

            private bool Next(char c)
            {
                if (AtEnd || _text[_at] != c) return false;
                _at++;
                return true;
            }
        }
    }
}
