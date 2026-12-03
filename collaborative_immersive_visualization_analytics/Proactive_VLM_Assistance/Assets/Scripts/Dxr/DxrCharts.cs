using System.Collections.Generic;
using System.IO;
using System.Linq;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.XR.Interaction.Toolkit;

namespace ProactiveVLM
{
    /// <summary>
    /// Makes DXR Charts for our runtime, and reads what the rays find on them. This folder has no assembly definition on purpose: the script compiles into
    /// Assembly-CSharp beside the vendored DXR, the only place <c>DxR.Vis</c> can be named, and hands itself to
    /// <see cref="Dxr.Charts"/> before the first scene loads.
    /// </summary>
    internal sealed class DxrCharts : IDxrCharts
    {
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        private static void Register() => Dxr.Charts = new DxrCharts();

        public void UseRoots(string dataRoot, string specsRoot)
        {
            // DXR appends these to the StreamingAssets path as they are, so they are given relative to it.
            DxR.Parser.dataBaseDir = RelativeToStreamingAssets(dataRoot);
            DxR.Parser.specsBaseDir = RelativeToStreamingAssets(specsRoot);
        }

        private static string RelativeToStreamingAssets(string folder) =>
            "/" + Path.GetRelativePath(Application.streamingAssetsPath, folder).Replace('\\', '/') + "/";

        public GameObject CreateInactive(GameObject chartPrefab, string specPath, Transform parent)
        {
            // Vis builds the whole Chart in Awake, so it is made under an inactive holder, where Awake waits, and set
            // up before anything activates it. Toggling the prefab itself would edit the asset in the editor.
            var holder = new GameObject("Chart Holder");
            holder.SetActive(false);
            var chart = Object.Instantiate(chartPrefab, holder.transform);
            var vis = chart.GetComponent<DxR.Vis>();
            vis.visSpecsURL = specPath;
            vis.enableGUI = false;
            vis.enableSpecsExpansion = false;
            vis.enableTooltip = true;
            vis.verbose = false;

            chart.SetActive(false);
            chart.transform.SetParent(parent, false);
            Object.Destroy(holder);
            return chart;
        }

        public void Darken(GameObject chart)
        {
            // A Mark's text, as a text Mark draws, keeps the colour its Spec gives it.
            var markTexts = new HashSet<TextMesh>(
                chart.GetComponentsInChildren<DxR.Mark>(true).SelectMany(m => m.GetComponentsInChildren<TextMesh>(true)));
            // Inactive ones too: DXR builds the tooltip hidden, and only shows it when the ray is over a Mark.
            foreach (var text in chart.GetComponentsInChildren<TextMesh>(true))
                if (!markTexts.Contains(text))
                    text.color = SpaceColors.Text;

            // The line and tick marks, even where the Spec gives its own axis.color, so every Chart's axes look the
            // same. Not the axis's texts, darkened above, nor the slider DXR shows for a Filter on the axis.
            foreach (var axis in chart.GetComponentsInChildren<DxR.Axis>(true))
            {
                var slider = axis.transform.Find("AxisLine/Slider");
                var sliderParts = slider == null
                    ? new HashSet<Renderer>()
                    : new HashSet<Renderer>(slider.GetComponentsInChildren<Renderer>(true));
                foreach (var part in axis.GetComponentsInChildren<Renderer>(true))
                    // Each tick mark shares DXR's default material with the Marks, so .material gives it its own.
                    if (!sliderParts.Contains(part) && part.GetComponent<TextMesh>() == null)
                        part.material.color = SpaceColors.AxisLine;
            }

            // The anchor shares DXR's default white material with the Marks too, so it gets its own.
            var anchor = chart.transform.Find("DxRAnchor");
            if (anchor != null)
                anchor.GetComponent<Renderer>().material.color = SpaceColors.Anchor;
        }

        public int MarkCount(GameObject chart) => chart.GetComponent<DxR.Vis>().GetNumMarkInstances();

        public MarkRow ReadMark(IXRInteractable interactable)
        {
            // A destroyed Mark still is one to C#, but not to Unity.
            if (!(interactable is DxR.Mark mark) || mark == null || mark.datum == null) return null;
            var vis = mark.GetComponentInParent<DxR.Vis>();
            if (vis == null) return null;
            // Vis makes one Mark per row, in the data's order, so a Mark's place among them is its row index.
            var rowIndex = vis.markInstances.IndexOf(mark.gameObject);
            // The tooltip lists the datum's fields in the dictionary's order, which is the CSV's.
            return rowIndex < 0 ? null : new MarkRow(vis.gameObject.name, rowIndex, mark.datum);
        }

        public GameObject AnchoredChart(IXRInteractable interactable)
        {
            // The anchor moves its parent, which is the Chart.
            if (!(interactable is MoveObjectWithControllers anchor) || anchor == null) return null;
            var vis = anchor.transform.parent == null ? null : anchor.transform.parent.GetComponent<DxR.Vis>();
            return vis == null ? null : vis.gameObject;
        }

        public GameObject MarkFor(GameObject chart, int rowIndex)
        {
            // The same order ReadMark reads a row index from.
            var marks = chart.GetComponent<DxR.Vis>().markInstances;
            return rowIndex >= 0 && rowIndex < marks.Count ? marks[rowIndex] : null;
        }
    }
}
