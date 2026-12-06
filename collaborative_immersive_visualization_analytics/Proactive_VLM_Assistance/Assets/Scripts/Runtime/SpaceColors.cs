using UnityEngine;

namespace ProactiveVLM
{
    /// <summary>
    /// The colours of the Space: a fixed near-white background, and the text, lines and feedback drawn to read
    /// against it. They're the same for every Dataset and Spec; Mark colours stay up to the Spec.
    /// </summary>
    public static class SpaceColors
    {
        /// <summary>What the XR camera clears to: a very light grey rather than white, so it doesn't glare.</summary>
        public static readonly Color Background = new Color(0.94f, 0.94f, 0.95f);

        /// <summary>All text in the Space: near-black, #222222.</summary>
        public static readonly Color Text = new Color32(0x22, 0x22, 0x22, 0xFF);

        /// <summary>Every Chart's axis lines: mid-dark grey, #555555, so they sit behind the Marks.</summary>
        public static readonly Color AxisLine = new Color32(0x55, 0x55, 0x55, 0xFF);

        /// <summary>The DXR anchor a User grabs to move a Chart: near-black, #222222, so it stands out from the axes.</summary>
        public static readonly Color Anchor = new Color32(0x22, 0x22, 0x22, 0xFF);

        /// <summary>A Space error: dark red, #B02020.</summary>
        public static readonly Color Error = new Color32(0xB0, 0x20, 0x20, 0xFF);

        /// <summary>The panel behind a Card's text: a pale yellow note, #FFF4C8, set off from the background.</summary>
        public static readonly Color CardBackground = new Color32(0xFF, 0xF4, 0xC8, 0xFF);

        /// <summary>
        /// The panel behind a Finding's title and label: a pale blue note, #DCEAF8, so it isn't taken for a Card, which
        /// goes when answered, where a Finding stays.
        /// </summary>
        public static readonly Color FindingBackground = new Color32(0xDC, 0xEA, 0xF8, 0xFF);

        /// <summary>The leader line from a Finding to its Chart: the axes' mid-dark grey, #555555.</summary>
        public static readonly Color FindingLeader = new Color32(0x55, 0x55, 0x55, 0xFF);

        /// <summary>The controller ray while it's over a Mark: saturated blue.</summary>
        public static readonly Color RayOverMark = new Color32(0x1E, 0x5A, 0xFF, 0xFF);
    }
}
