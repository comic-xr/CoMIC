using System.Collections.Generic;
using System.Text;

namespace ProactiveVLM.SpaceModel
{
    internal readonly struct CsvRecord
    {
        /// <summary>1-based line on which the record starts.</summary>
        public int Line { get; }
        public string[] Fields { get; }

        public CsvRecord(int line, string[] fields)
        {
            Line = line;
            Fields = fields;
        }
    }

    /// <summary>
    /// Reads RFC 4180 CSV: quoted fields may hold commas, line breaks and doubled quotes. Unquoted fields are
    /// trimmed, empty lines are skipped, and a leading byte order mark is ignored. A line of only spaces is a record
    /// of one empty field, as DXR reads it.
    /// </summary>
    internal static class Csv
    {
        public static bool TryRead(string text, out List<CsvRecord> records, out string error)
        {
            records = new List<CsvRecord>();
            error = null;
            var record = new List<string>();
            var field = new StringBuilder();
            var fieldQuoted = false;
            var recordEmpty = true;
            var inQuotes = false;
            var line = 1;
            var recordLine = 1;
            var quoteLine = 0;
            var i = text.Length > 0 && text[0] == '﻿' ? 1 : 0;

            for (; i < text.Length; i++)
            {
                var c = text[i];
                var lineBreak = c == '\n' || c == '\r';
                if (lineBreak)
                {
                    if (c == '\r' && i + 1 < text.Length && text[i + 1] == '\n') i++;
                    line++;
                }
                else recordEmpty = false;

                if (inQuotes)
                {
                    if (lineBreak) field.Append('\n');
                    else if (c != '"') field.Append(c);
                    else if (i + 1 < text.Length && text[i + 1] == '"') field.Append(text[++i]);
                    else inQuotes = false;
                }
                else if (c == '"')
                {
                    inQuotes = true;
                    fieldQuoted = true;
                    quoteLine = line;
                }
                else if (c == ',')
                {
                    EndField(record, field, fieldQuoted);
                    fieldQuoted = false;
                }
                else if (lineBreak)
                {
                    EndRecord(records, recordLine, record, field, fieldQuoted, recordEmpty);
                    fieldQuoted = false;
                    recordEmpty = true;
                    recordLine = line;
                }
                else field.Append(c);
            }

            if (inQuotes)
            {
                error = "the quote opened on line " + quoteLine + " is never closed.";
                return false;
            }

            EndRecord(records, recordLine, record, field, fieldQuoted, recordEmpty);
            return true;
        }

        private static void EndField(List<string> record, StringBuilder field, bool quoted)
        {
            var value = field.ToString();
            record.Add(quoted ? value : value.Trim());
            field.Clear();
        }

        private static void EndRecord(List<CsvRecord> records, int line, List<string> record, StringBuilder field,
            bool quoted, bool empty)
        {
            EndField(record, field, quoted);
            if (!empty) records.Add(new CsvRecord(line, record.ToArray()));
            record.Clear();
        }
    }
}
