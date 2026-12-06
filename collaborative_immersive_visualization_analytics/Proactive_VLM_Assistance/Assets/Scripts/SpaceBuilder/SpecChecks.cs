using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// The checks every Spec in a folder passes before DXR builds anything. Each check runs across the whole folder
    /// before the next starts, and the first failure is the only error.
    /// </summary>
    internal static class SpecChecks
    {
        /// <param name="dataset">The Dataset the folder is for; every Spec draws its CSV.</param>
        /// <param name="specs">The folder's Specs, in the order their Charts are built.</param>
        /// <param name="datasetCsv">The text of the Dataset's CSV, or null when there is no such file.</param>
        /// <returns>The first failure, naming its Spec, or null when every Spec passes.</returns>
        public static string FirstError(string dataset, IReadOnlyList<SpecFile> specs, string datasetCsv)
        {
            var parsed = new List<(string Name, Json Json)>();
            foreach (var spec in specs)
            {
                if (!Json.TryParse(spec.Text, out var json, out var error))
                    return spec.Name + ": invalid JSON at " + error;
                if (json.Type != Json.Kind.Object)
                    return spec.Name + ": a Spec must be a JSON object, but this is " + json.Description + ".";
                parsed.Add((spec.Name, json));
            }

            var csvName = SpaceOpener.CsvName(dataset);
            foreach (var (name, json) in parsed)
            {
                var url = Member(Member(json, "data"), "url");
                var mustDraw = ", but every Spec in the " + dataset + " folder must draw " + csvName + ".";
                if (url == null) return name + ": it has no data url" + mustDraw;
                if (url.Type != Json.Kind.String) return name + ": its data url is " + url.Description + mustDraw;
                if (url.Text != csvName) return name + ": its data url is \"" + url.Text + "\"" + mustDraw;
                if (datasetCsv == null)
                    return name + ": it draws " + csvName + ", but there is no " + csvName + " in the data folder.";
            }

            foreach (var (name, json) in parsed)
            {
                // DXR links a Chart only when linked is exactly the string "true"; the boolean true doesn't link.
                var linked = Member(Member(json, "data"), "linked");
                if (!IsString(linked, "true"))
                    return name + ": its data must declare \"linked\": \"true\", so that its Filters reach every " +
                           "Chart in the Space.";
            }

            foreach (var (name, json) in parsed)
                foreach (var channel in Channels(json))
                    if (IsString(Member(channel.Value, "type"), "temporal"))
                    {
                        var what = Text(Member(channel.Value, "field")) ?? "The " + channel.Key + " channel";
                        return name + ": " + what +
                               " is marked temporal, but DXR has no time scale. Mark it ordinal instead.";
                    }

            List<CsvRecord> records = null;
            foreach (var (name, json) in parsed)
                foreach (var field in FieldsReadAsNumbers(json))
                {
                    if (records == null)
                    {
                        if (!Csv.TryRead(datasetCsv, out records, out var csvError))
                            return name + ": " + csvName + " can't be read: " + csvError;
                        var misread = RowDxrMisreads(records, csvName);
                        if (misread != null) return name + ": " + misread;
                    }

                    var error = FirstUnreadableValue(records, field, csvName);
                    if (error != null) return name + ": " + error;
                }

            return null;
        }

        /// <summary>The channels DXR gives a scale of its own when the Spec names none (DXR's Mark.InferScaleType).</summary>
        private static readonly HashSet<string> ScaledChannels = new HashSet<string>
        {
            "x", "y", "z", "width", "height", "depth", "length", "size", "opacity", "color", "shape",
            "xrotation", "yrotation", "zrotation", "xdirection", "ydirection", "zdirection",
        };

        /// <summary>The channels whose value a Mark takes as text rather than a number: a colour, or text itself.</summary>
        private static readonly HashSet<string> TextChannels = new HashSet<string>
        {
            "color", "shape", "text", "anchor", "following",
        };

        /// <summary>
        /// The channels whose domain DXR works out from every value as a number, whatever the field's type, unless
        /// the Spec gives the domain. DXR's Mark.InferDomain means this only for quantitative fields, but an
        /// operator-precedence slip applies it to these three always.
        /// </summary>
        private static readonly HashSet<string> AlwaysMeasuredChannels = new HashSet<string>
        {
            "opacity", "ydirection", "zdirection",
        };

        /// <summary>
        /// The fields DXR reads as numbers: those an encoding channel marks quantitative, scales linearly or
        /// sequentially, or passes unscaled to a Mark that reads a number; those of the channels DXR always measures
        /// as numbers; and those a threshold or range filter works on.
        /// </summary>
        private static IEnumerable<string> FieldsReadAsNumbers(Json spec)
        {
            foreach (var channel in Channels(spec))
            {
                var field = Text(Member(channel.Value, "field"));
                if (field != null && ReadsAsNumbers(channel.Key, channel.Value)) yield return field;
            }

            var interactions = Member(spec, "interaction");
            if (interactions?.Type != Json.Kind.List) yield break;
            foreach (var interaction in interactions.Items)
            {
                var type = Member(interaction, "type");
                var field = Text(Member(interaction, "field"));
                if ((IsString(type, "thresholdFilter") || IsString(type, "rangeFilter")) && field != null)
                    yield return field;
            }
        }

        /// <summary>Whether DXR reads every value of the field in the encoding channel <paramref name="name"/> as a number.</summary>
        private static bool ReadsAsNumbers(string name, Json channel)
        {
            if (IsString(Member(channel, "type"), "quantitative")) return true;

            var scale = Member(channel, "scale");
            // With no scale type given, DXR scales a channel it knows by the field's type, which isn't quantitative
            // here, and passes any other channel's values straight to the Mark.
            var scaleType = Text(Member(scale, "type")) ?? (ScaledChannels.Contains(name) ? null : "none");
            switch (scaleType)
            {
                case "linear":
                case "sequential":
                    return true;
                case "none":
                    return !TextChannels.Contains(name);
            }

            var domain = Member(scale, "domain");
            return AlwaysMeasuredChannels.Contains(name) && (domain == null || domain.Type == Json.Kind.Null);
        }

        /// <summary>
        /// Why DXR would read some row of the CSV differently from ours, naming its line; null when it wouldn't. Our
        /// reader keeps a quoted line break in its value, but DXR starts a new row at every line break.
        /// </summary>
        private static string RowDxrMisreads(List<CsvRecord> records, string csvName)
        {
            foreach (var record in records)
                if (record.Fields.Any(f => f.Contains("\n")))
                    return "the quoted value on line " + record.Line + " of " + csvName +
                           " runs onto the next line, but DXR reads each line as a row.";
            return null;
        }

        /// <summary>
        /// Why some value of <paramref name="field"/> isn't a number DXR can read, naming its line; null when every
        /// value reads, or when the CSV has no such field, which DXR reports itself.
        /// </summary>
        private static string FirstUnreadableValue(List<CsvRecord> records, string field, string csvName)
        {
            if (records.Count == 0) return null;
            var column = Array.IndexOf(records[0].Fields, field);
            if (column < 0) return null;
            foreach (var record in records.Skip(1))
            {
                // A short row leaves DXR with no value at all, which it fails to parse like a blank one.
                var value = column < record.Fields.Length ? record.Fields[column] : "";
                if (string.IsNullOrWhiteSpace(value))
                    return field + " is blank on line " + record.Line + " of " + csvName;
                if (!ReadsAsNumber(value))
                    return field + " is \"" + value + "\" on line " + record.Line + " of " + csvName +
                           ", which DXR can't read as a number";
            }

            return null;
        }

        /// <summary>DXR's rule: <c>float.Parse</c> with its default styles and the current culture.</summary>
        private static bool ReadsAsNumber(string value) =>
            float.TryParse(value, NumberStyles.Float | NumberStyles.AllowThousands, CultureInfo.CurrentCulture, out _);

        /// <summary>The Spec's encoding channels, by name, in the order written.</summary>
        private static IEnumerable<KeyValuePair<string, Json>> Channels(Json spec)
        {
            var encoding = Member(spec, "encoding");
            return encoding?.Type == Json.Kind.Object
                ? encoding.Members
                : Enumerable.Empty<KeyValuePair<string, Json>>();
        }

        /// <summary>The text of a JSON string, or null when <paramref name="json"/> isn't one.</summary>
        private static string Text(Json json) => json?.Type == Json.Kind.String ? json.Text : null;

        private static bool IsString(Json json, string text) => Text(json) == text;

        /// <summary>
        /// The value of <paramref name="key"/> in <paramref name="json"/>, or null when it isn't an object or has no
        /// such key.
        /// </summary>
        private static Json Member(Json json, string key) =>
            json?.Type == Json.Kind.Object ? json.Members.FirstOrDefault(m => m.Key == key).Value : null;
    }
}
