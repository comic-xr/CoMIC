using System.Collections.Generic;
using System.IO;
using System.Linq;
using ProactiveVLM.SpaceModel;
using UnityEngine;

namespace ProactiveVLM
{
    /// <summary>
    /// A Space that opened: its Dataset, its Spec files and their Charts, in arc order, left to right, and its
    /// settings file and Identifier Fields.
    /// </summary>
    public sealed class OpenedSpace
    {
        public string Dataset { get; }
        public IReadOnlyList<SpecFile> Specs { get; }
        public IReadOnlyList<GameObject> Charts { get; }

        /// <summary>The Dataset's settings file beside its Specs; null when it has none.</summary>
        public SpecFile SettingsFile { get; }

        /// <summary>The Dataset's Identifier Fields; empty when it has none.</summary>
        public IReadOnlyList<string> IdentifierFields { get; }

        /// <summary>The Dataset's Analysis Goal; null when its settings file states none.</summary>
        public string AnalysisGoal { get; }

        public OpenedSpace(string dataset, IReadOnlyList<SpecFile> specs, IReadOnlyList<GameObject> charts,
            SpecFile settingsFile, IReadOnlyList<string> identifierFields, string analysisGoal)
        {
            Dataset = dataset;
            Specs = specs;
            Charts = charts;
            SettingsFile = settingsFile;
            IdentifierFields = identifierFields;
            AnalysisGoal = analysisGoal;
        }
    }

    /// <summary>
    /// Opens the Space for <c>--dataset</c>: one DXR Chart per Spec in its Spec folder, standing in an arc around the
    /// user in Spec filename order, or one error straight ahead, where the arc would stand, and in the Console
    /// with no Chart at all. That error is Open a Space's, or the first exception DXR logs while building a Chart,
    /// naming its Spec.
    /// </summary>
    public static class SpaceCharts
    {
        /// <summary>Height of each Chart's bottom edge above the floor.</summary>
        private const float ChartBase = 1f;

        /// <summary>Height of the error text above the floor, about eye level.</summary>
        private const float ErrorHeight = 1.5f;

        /// <returns>The Space as it opened, or null when it didn't and the error shows instead.</returns>
        public static OpenedSpace Open(GameObject chartPrefab)
        {
            var flagError = SpaceLaunch.Session.Error;
            if (flagError != null)
            {
                ShowError(flagError);
                return null;
            }

            var dataset = SpaceLaunch.Dataset;
            var specsRoot = SpaceLaunch.SpecsRoot;
            var folders = Directory.Exists(specsRoot)
                ? Directory.GetDirectories(specsRoot).Select(Path.GetFileName).ToList()
                : new List<string>();
            // Read only a folder that exists by exactly that name, so --dataset can't reach outside the Spec root.
            var isFolder = dataset != null && folders.Contains(dataset);
            var specs = isFolder ? ReadSpecs(Path.Combine(specsRoot, dataset)) : new List<SpecFile>();
            var datasetCsv = isFolder ? ReadDatasetCsv(dataset) : null;

            var opening = SpaceOpener.Open(dataset, folders, specs, datasetCsv);
            if (opening.Error != null)
            {
                ShowError(opening.Error);
                return null;
            }

            Dxr.Charts.UseRoots(SpaceLaunch.DataRoot, specsRoot);
            var chartsParent = new GameObject("Charts");
            var charts = new List<GameObject>();
            foreach (var specFile in opening.SpecFiles)
            {
                var chart = Dxr.Charts.CreateInactive(chartPrefab, dataset + "/" + specFile, chartsParent.transform);
                chart.name = specFile;
                charts.Add(chart);
                var rejection = Build(chart);
                if (rejection != null)
                {
                    // No partial Space: the Charts built so far go too. Deactivated first so the half-built Chart
                    // never runs a frame before Destroy takes it at the end of this one.
                    chartsParent.SetActive(false);
                    Object.Destroy(chartsParent);
                    ShowError(DxrError.For(specFile, rejection));
                    return null;
                }

                // Before the first frame, so the User never sees DXR's colours for the dark background.
                Dxr.Charts.Darken(chart);
            }

            StandInAnArc(charts);
            return new OpenedSpace(dataset,
                opening.SpecFiles.Select(name => specs.Single(s => s.Name == name)).ToList(), charts,
                opening.SettingsFile, opening.IdentifierFields, opening.AnalysisGoal);
        }

        /// <summary>
        /// Builds a Chart by activating it. DXR builds it in Awake, there and then, and doesn't throw what goes wrong
        /// to us; Unity only logs it. So the log is watched for the build.
        /// </summary>
        /// <returns>The first exception logged while the Chart built, as Unity logs it, or null if none was.</returns>
        private static string Build(GameObject chart)
        {
            string rejection = null;

            void Watch(string message, string stackTrace, LogType type)
            {
                // DXR's Debug.Log lines and its prefabs' missing-script warnings aren't errors.
                if (type == LogType.Exception && rejection == null) rejection = message;
            }

            Application.logMessageReceived += Watch;
            try
            {
                chart.SetActive(true);
            }
            finally
            {
                Application.logMessageReceived -= Watch;
            }

            return rejection;
        }

        /// <summary>
        /// Every .json file in a Spec folder, its settings file included; Open a Space tells the Specs from the
        /// underscore-named files that aren't.
        /// </summary>
        private static List<SpecFile> ReadSpecs(string folder) =>
            Directory.GetFiles(folder, "*.json")
                .Select(path => new SpecFile(Path.GetFileName(path), File.ReadAllText(path)))
                .ToList();

        /// <summary>The text of the Dataset's CSV in the data folder, which every Spec must draw; null when it's missing.</summary>
        private static string ReadDatasetCsv(string dataset)
        {
            var path = Path.Combine(SpaceLaunch.DataRoot, SpaceOpener.CsvName(dataset));
            return File.Exists(path) ? File.ReadAllText(path) : null;
        }

        /// <summary>
        /// Stands the Charts in an arc around the user, first Spec leftmost, each turned to face them. Each is
        /// measured by what it draws, so its axis labels, legend and filters don't overlap its neighbour.
        /// </summary>
        private static void StandInAnArc(List<GameObject> charts)
        {
            // Measured before any is turned, while each Chart's bounds in the Space line up with its own axes.
            var drawn = charts.Select(DrawnBounds).ToList();
            var arc = ChartArranger.Arrange(drawn.Select(b => b.size.x).ToList());
            for (var i = 0; i < charts.Count; i++)
            {
                var place = arc.Charts[i];
                var chart = charts[i].transform;
                var turn = Quaternion.Euler(0f, place.Angle, 0f);
                // The middle of the Chart's front goes on the arc; its origin keeps the Charts' base height.
                var frontMiddle = new Vector3(drawn[i].center.x, chart.position.y, drawn[i].min.z) - chart.position;
                chart.SetPositionAndRotation(new Vector3(place.X, ChartBase, place.Z) - turn * frontMiddle, turn);
            }
        }

        /// <summary>The box around everything a Chart draws, in the Space.</summary>
        private static Bounds DrawnBounds(GameObject chart)
        {
            var renderers = chart.GetComponentsInChildren<Renderer>();
            if (renderers.Length == 0) return new Bounds(chart.transform.position, Vector3.zero);
            var bounds = renderers[0].bounds;
            foreach (var r in renderers) bounds.Encapsulate(r.bounds);
            return bounds;
        }

        /// <summary>
        /// Closes a Space that opened but can't be used, such as when its sidecar can't be reached: every Chart goes,
        /// and the error shows instead, as for any other error.
        /// </summary>
        public static void Close(OpenedSpace space, string error)
        {
            var chartsParent = space.Charts.Count > 0 ? space.Charts[0].transform.parent : null;
            if (chartsParent != null)
            {
                chartsParent.gameObject.SetActive(false);
                Object.Destroy(chartsParent.gameObject);
            }

            ShowError(error);
        }

        private static void ShowError(string error)
        {
            Debug.LogError(error);
            // Where the arc's middle would stand, with no Chart on it.
            var middle = ChartArranger.Arrange(new float[0]).Middle;
            var text = SpaceText.Create("Space Error", null, 0.06f);
            text.transform.position = new Vector3(middle.X, ErrorHeight, middle.Z);
            text.color = SpaceColors.Error;
            text.text = SpaceText.Wrap(error, 48);
        }
    }
}
