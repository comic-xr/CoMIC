using System;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.XR.Interaction.Toolkit;

namespace ProactiveVLM
{
    /// <summary>
    /// The narrow way our code makes DXR Charts and reads what the rays find on them. DXR is vendored unmodified with no assembly definition, so it compiles
    /// into Assembly-CSharp, which this assembly can't reference; a script beside it implements this and registers
    /// itself in <see cref="Dxr.Charts"/> on startup.
    /// </summary>
    public interface IDxrCharts
    {
        /// <summary>Points DXR at the folders it reads Dataset CSVs and Specs from.</summary>
        void UseRoots(string dataRoot, string specsRoot);

        /// <summary>
        /// A DXR Chart for the Spec at <paramref name="specPath"/> (relative to the Spec root), made from
        /// <paramref name="chartPrefab"/> under <paramref name="parent"/> but not yet built: it is inactive, with its
        /// GUI and Spec rewriting off and its tooltips on. Activating it builds the Chart there and then.
        /// </summary>
        GameObject CreateInactive(GameObject chartPrefab, string specPath, Transform parent);

        /// <summary>
        /// Darkens a built Chart to read against the Space's near-white background: every text in it, hidden or not,
        /// its Filters' included, becomes <see cref="SpaceColors.Text"/>, and every axis line and tick mark
        /// <see cref="SpaceColors.AxisLine"/>, whatever the Spec's <c>axis.color</c>, and its anchor
        /// <see cref="SpaceColors.Anchor"/>. Its Marks keep their colours.
        /// </summary>
        void Darken(GameObject chart);

        /// <summary>How many Marks a built Chart draws: one per row of its data.</summary>
        int MarkCount(GameObject chart);

        /// <summary>
        /// The Mark a ray found, as its Chart's Spec file, its row index among the Chart's Marks, and its row as DXR's
        /// tooltip shows it; null when <paramref name="interactable"/> isn't a Mark, or is gone.
        /// </summary>
        MarkRow ReadMark(IXRInteractable interactable);

        /// <summary>
        /// The Chart whose anchor <paramref name="interactable"/> is, the block the ray grabs to move it; null when
        /// it isn't a Chart's anchor, or is gone.
        /// </summary>
        GameObject AnchoredChart(IXRInteractable interactable);

        /// <summary>
        /// The Mark a built Chart draws for the row at <paramref name="rowIndex"/> among its Marks; null when it draws
        /// none for it.
        /// </summary>
        GameObject MarkFor(GameObject chart, int rowIndex);
    }

    /// <summary>Where the DXR side registers its <see cref="IDxrCharts"/>.</summary>
    public static class Dxr
    {
        private static IDxrCharts _charts;

        public static IDxrCharts Charts
        {
            get => _charts ?? throw new InvalidOperationException(
                "No IDxrCharts is registered. The DXR adapter in Assets/Scripts/Dxr registers one on startup.");
            set => _charts = value;
        }
    }
}
