using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// The settings a researcher writes once for a Dataset, in <see cref="FileName"/> beside its Specs: its Identifier
    /// Fields and its Analysis Goal. A file in a Spec folder whose name starts with an underscore is never a Spec.
    /// </summary>
    internal static class DatasetSettings
    {
        /// <summary>The settings file's name in a Dataset's Spec folder.</summary>
        public const string FileName = "_settings.json";

        private const string IdentifierFieldsKey = "identifierFields";
        private const string AnalysisGoalKey = "analysisGoal";

        /// <summary>Whether a file in a Spec folder is a Spec: every file is, except one whose name starts with '_'.</summary>
        public static bool IsSpec(string fileName) => !fileName.StartsWith("_", StringComparison.Ordinal);

        /// <param name="settings">The settings file, or null when the folder has none.</param>
        /// <param name="csvName">The Dataset's CSV, as the Specs name it.</param>
        /// <param name="datasetCsv">The text of the Dataset's CSV, whose columns the Identifier Fields must be.</param>
        /// <param name="identifierFields">The Identifier Fields, in the order written; empty when there is no file.</param>
        /// <param name="analysisGoal">The Analysis Goal, in the words written; null when the file states none.</param>
        /// <returns>Why the settings can't be used, naming the file; null when they can.</returns>
        public static string Read(SpecFile settings, string csvName, string datasetCsv,
            out IReadOnlyList<string> identifierFields, out string analysisGoal)
        {
            identifierFields = new string[0];
            analysisGoal = null;
            if (settings == null) return null;
            if (!Json.TryParse(settings.Text, out var json, out var jsonError))
                return FileName + ": invalid JSON at " + jsonError;
            if (json.Type != Json.Kind.Object)
                return FileName + ": the settings must be a JSON object, but this is " + json.Description + ".";

            var named = new List<string>();
            string goal = null;
            foreach (var setting in json.Members)
            {
                if (setting.Key == AnalysisGoalKey)
                {
                    var goalMustBe = FileName + ": " + AnalysisGoalKey + " must be text, but it is ";
                    if (setting.Value.Type != Json.Kind.String) return goalMustBe + setting.Value.Description + ".";
                    if (string.IsNullOrWhiteSpace(setting.Value.Text)) return goalMustBe + "blank.";
                    goal = setting.Value.Text;
                    continue;
                }

                // A misspelt setting would otherwise be quietly ignored.
                if (setting.Key != IdentifierFieldsKey)
                    return FileName + ": there is no setting named \"" + setting.Key + "\". The settings are " +
                           IdentifierFieldsKey + " and " + AnalysisGoalKey + ".";
                var mustBe = FileName + ": " + IdentifierFieldsKey + " must be a list of field names, but it ";
                if (setting.Value.Type != Json.Kind.List) return mustBe + "is " + setting.Value.Description + ".";
                foreach (var item in setting.Value.Items)
                {
                    if (item.Type != Json.Kind.String) return mustBe + "holds " + item.Description + ".";
                    named.Add(item.Text);
                }
            }

            if (!Csv.TryRead(datasetCsv, out var records, out var csvError))
                return FileName + ": " + csvName + " can't be read: " + csvError;
            var columns = records.Count == 0 ? new string[0] : records[0].Fields;
            foreach (var field in named)
                if (!columns.Contains(field))
                    return FileName + ": the Identifier Field " + field + " is not a column of " + csvName +
                           ", whose columns are " + (columns.Length == 0 ? "(none)" : string.Join(", ", columns)) + ".";

            identifierFields = named;
            analysisGoal = goal;
            return null;
        }
    }
}
