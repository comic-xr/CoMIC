using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// One file in a Dataset's Spec folder: its file name and its text. A Spec, or the Dataset's settings file when
    /// its name starts with an underscore.
    /// </summary>
    public sealed class SpecFile
    {
        public string Name { get; }
        public string Text { get; }

        public SpecFile(string name, string text)
        {
            Name = name;
            Text = text;
        }
    }

    /// <summary>What opening a Space comes to: the Spec files to build, in order, or exactly one error.</summary>
    public sealed class SpaceOpening
    {
        /// <summary>The Spec file names to build, one Chart each, in order; null when there is an error.</summary>
        public IReadOnlyList<string> SpecFiles { get; }

        /// <summary>Why the Space can't open; null when it opens.</summary>
        public string Error { get; }

        /// <summary>
        /// The Dataset's Identifier Fields, from the settings file beside its Specs; empty when it has none, and null
        /// when there is an error.
        /// </summary>
        public IReadOnlyList<string> IdentifierFields { get; }

        /// <summary>The Dataset's Analysis Goal, from its settings file; null when it states none.</summary>
        public string AnalysisGoal { get; }

        /// <summary>The Dataset's settings file, which named the Identifier Fields; null when it has none.</summary>
        public SpecFile SettingsFile { get; }

        private SpaceOpening(IReadOnlyList<string> specFiles, IReadOnlyList<string> identifierFields,
            string analysisGoal, SpecFile settingsFile, string error)
        {
            SpecFiles = specFiles;
            IdentifierFields = identifierFields;
            AnalysisGoal = analysisGoal;
            SettingsFile = settingsFile;
            Error = error;
        }

        public static SpaceOpening Open(IReadOnlyList<string> specFiles, IReadOnlyList<string> identifierFields,
            string analysisGoal, SpecFile settingsFile) =>
            new SpaceOpening(specFiles, identifierFields, analysisGoal, settingsFile, null);

        public static SpaceOpening Fail(string error) => new SpaceOpening(null, null, null, null, error);
    }

    /// <summary>Open a Space: decides, before anything is drawn, which Charts the Space for a Dataset holds.</summary>
    public static class SpaceOpener
    {
        /// <summary>The file name of a Dataset's CSV in the data folder, as every Spec's data <c>url</c> names it.</summary>
        public static string CsvName(string dataset) => dataset + ".csv";

        /// <param name="dataset">The name given with <c>--dataset</c>, or null when there was none.</param>
        /// <param name="specFolders">The names of the Spec folders that exist, one per Dataset.</param>
        /// <param name="specs">
        /// The .json files in the folder named <paramref name="dataset"/>: its Specs, and its settings file if it has
        /// one. A file whose name starts with an underscore is never a Spec.
        /// </param>
        /// <param name="datasetCsv">
        /// The text of the Dataset's CSV, <see cref="CsvName"/> in the data folder, which the Specs are checked
        /// against; null when there is no such file.
        /// </param>
        public static SpaceOpening Open(string dataset, IEnumerable<string> specFolders, IEnumerable<SpecFile> specs,
            string datasetCsv)
        {
            var folderNames = specFolders.OrderBy(f => f, StringComparer.Ordinal).ToList();
            var folders = folderNames.Count == 0 ? "(none)" : string.Join(", ", folderNames);
            if (dataset == null)
                return SpaceOpening.Fail(
                    "No --dataset was given. Launch with --dataset <name>, where <name> is one of the Spec folders: " +
                    folders + ".");
            if (!folderNames.Contains(dataset, StringComparer.Ordinal))
                return SpaceOpening.Fail(
                    "There is no Spec folder named \"" + dataset + "\". The Spec folders are: " + folders + ".");

            var files = specs.ToList();
            var ordered = files.Where(s => DatasetSettings.IsSpec(s.Name)).OrderBy(s => s.Name, StringComparer.Ordinal)
                .ToList();
            if (ordered.Count == 0)
                return SpaceOpening.Fail(
                    "The Spec folder \"" + dataset + "\" has no Specs. Add one .json Spec per Chart to it.");

            var error = SpecChecks.FirstError(dataset, ordered, datasetCsv);
            if (error != null) return SpaceOpening.Fail(error);

            var settings = files.FirstOrDefault(f => f.Name == DatasetSettings.FileName);
            error = DatasetSettings.Read(settings, CsvName(dataset), datasetCsv, out var identifierFields,
                out var analysisGoal);
            return error != null
                ? SpaceOpening.Fail(error)
                : SpaceOpening.Open(ordered.Select(s => s.Name).ToList(), identifierFields, analysisGoal, settings);
        }
    }
}
