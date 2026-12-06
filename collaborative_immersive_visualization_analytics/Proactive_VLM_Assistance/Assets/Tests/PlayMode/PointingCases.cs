using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;
using UnityEngine;
using static ProactiveVLM.Tests.TestSpace;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <summary>One Mark as a pointing case holds it, read by the pointing test's eval and never sent to the model.</summary>
    [Serializable]
    public sealed class PointingMark
    {
        /// <summary>The row the Mark draws, among the Chart's Marks.</summary>
        public int row;

        /// <summary>The middle of the box the Mark draws, in its Chart's own frame.</summary>
        public float[] position;

        /// <summary>The size of that box, in its Chart's own frame.</summary>
        public float[] size;

        /// <summary>The colour it's drawn in, as <c>#RRGGBB</c>.</summary>
        public string colour;

        /// <summary>The rectangle it covers in the crop, in pixels from its top-left: left, top, right, bottom.</summary>
        public float[] rect;
    }

    /// <summary>
    /// What the pointing test's eval gets for one Chart, written as <c>&lt;Spec&gt;.json</c> beside its crop: the Marks
    /// as they stand in the Space and fall in the crop. The eval's rules compute the reference box from them, offline
    /// (ADR 0005); the model gets only the crop.
    /// </summary>
    [Serializable]
    public sealed class PointingCase
    {
        public string spec;

        /// <summary>The crop's file, a PNG, beside this one.</summary>
        public string crop;

        /// <summary>The capture it was cropped from, a JPEG, beside this one.</summary>
        public string capture;

        /// <summary>Where the crop's top-left pixel is in the capture.</summary>
        public int cropLeft;

        public int cropTop;

        public int cropWidth;

        public int cropHeight;

        /// <summary>Where the head stood, in the Space.</summary>
        public float[] head;

        public PointingMark[] marks;
    }

    /// <summary>
    /// Takes the pointing test's captures (#78), one per Chart, from where Users stood, and crops each Chart from its
    /// capture: the frame it was taken with gives where each Mark falls, so the crop's Marks need no person to find them.
    /// </summary>
    public static class PointingCases
    {
        /// <summary>
        /// How far the eyes are above the floor, in metres. In the recorded Iris sessions the User stood at the middle of
        /// the arc, the median within a few centimetres, with the head's median height 1.22 m and 1.26 m in the two
        /// sessions in which the headset stayed on; Charts were mostly 2.2 m to 2.6 m away, near their fronts.
        /// </summary>
        public const float EyeHeight = 1.25f;

        /// <summary>How many pixels the crop keeps around what the Chart draws. Charts stand about 0.3 m apart, so far more
        /// than this from a neighbour in the capture.</summary>
        public const int Margin = 4;

        /// <summary>
        /// Has the User stand at the middle of the arc and face <paramref name="chart"/>, takes a capture, crops the Chart
        /// from it, and writes the crop, the capture and the case to <paramref name="folder"/>; then gives the case to
        /// <paramref name="written"/>.
        /// </summary>
        public static IEnumerator Write(SimulatedRig rig, GameObject chart, string folder, Action<PointingCase> written)
        {
            yield return rig.WalkTo(Vector3.zero, EyeHeight);
            yield return rig.LookAt(MiddleOfChart(chart));

            var stem = Path.GetFileNameWithoutExtension(chart.name);
            var frame = CaptureFrame.Now();
            var view = Object.FindObjectOfType<ViewCapture>();
            Assert.That(view, Is.Not.Null, "the Space has no View Capture");
            var file = "captures/pointing-" + stem + ".jpg";
            var taken = view.Take(file);
            yield return Captures.Saved(file);
            var capture = CapturePixels.Load(taken);

            var drawn = chart.GetComponentsInChildren<Renderer>().Where(r => r.enabled)
                .Select(frame.AroundItsOwnBox).ToArray();
            Assert.That(drawn, Is.Not.Empty, chart.name + " draws nothing");
            var left = Math.Max(0, Mathf.FloorToInt(drawn.Min(r => r.xMin)) - Margin);
            var top = Math.Max(0, Mathf.FloorToInt(drawn.Min(r => r.yMin)) - Margin);
            var right = Math.Min(capture.Width, Mathf.CeilToInt(drawn.Max(r => r.xMax)) + Margin);
            var bottom = Math.Min(capture.Height, Mathf.CeilToInt(drawn.Max(r => r.yMax)) + Margin);

            var pointingCase = new PointingCase
            {
                spec = chart.name,
                crop = stem + ".png",
                capture = stem + "-capture.jpg",
                cropLeft = left,
                cropTop = top,
                cropWidth = right - left,
                cropHeight = bottom - top,
                head = Numbers(Camera.main.transform.position),
                marks = Enumerable.Range(0, Dxr.Charts.MarkCount(chart))
                    .Select(row => MarkOf(chart, row, frame, left, top)).ToArray(),
            };

            Directory.CreateDirectory(folder);
            File.Copy(taken, Path.Combine(folder, pointingCase.capture), true);
            File.WriteAllBytes(Path.Combine(folder, pointingCase.crop), Crop(capture, pointingCase));
            File.WriteAllText(Path.Combine(folder, stem + ".json"), JsonUtility.ToJson(pointingCase, true));
            written(pointingCase);
        }

        private static PointingMark MarkOf(GameObject chart, int row, CaptureFrame frame, int cropLeft, int cropTop)
        {
            var rect = frame.AroundItsOwnBox(Dxr.Charts.MarkFor(chart, row).GetComponent<Renderer>());
            return MarkOf(chart, row, new Rect(rect.x - cropLeft, rect.y - cropTop, rect.width, rect.height));
        }

        /// <summary>
        /// <paramref name="row"/>'s Mark on <paramref name="chart"/> as a pointing case holds it, covering
        /// <paramref name="rect"/> in its image, in pixels from the image's top-left; so the offer eval's cluster cases
        /// hold the faced Chart's Marks in their front Chart Projection the same way (#104).
        /// </summary>
        public static PointingMark MarkOf(GameObject chart, int row, Rect rect)
        {
            var renderer = Dxr.Charts.MarkFor(chart, row).GetComponent<Renderer>();
            var box = renderer.localBounds;
            var corners = CaptureFrame.Corners(box).Select(c => renderer.transform.TransformPoint(c))
                .Select(chart.transform.InverseTransformPoint).ToArray();
            var min = corners.Aggregate(Vector3.Min);
            var max = corners.Aggregate(Vector3.Max);
            return new PointingMark
            {
                row = row,
                position = Numbers((min + max) / 2),
                size = Numbers(max - min),
                colour = "#" + ColorUtility.ToHtmlStringRGB(renderer.material.color),
                rect = new[] { rect.xMin, rect.yMin, rect.xMax, rect.yMax },
            };
        }

        private static float[] Numbers(Vector3 v) => new[] { v.x, v.y, v.z };

        /// <summary>The case's crop of the capture, as a PNG, so the crop loses nothing more than the capture did.</summary>
        private static byte[] Crop(CapturePixels capture, PointingCase pointingCase)
        {
            var width = pointingCase.cropWidth;
            var height = pointingCase.cropHeight;
            var crop = new Texture2D(width, height, TextureFormat.RGB24, false);
            try
            {
                var pixels = new List<Color32>(width * height);
                // A texture's rows go up from the bottom; a capture's are read down from the top.
                for (var y = height - 1; y >= 0; y--)
                for (var x = 0; x < width; x++)
                    pixels.Add(capture.At(pointingCase.cropLeft + x, pointingCase.cropTop + y));
                crop.SetPixels32(pixels.ToArray());
                crop.Apply();
                return crop.EncodeToPNG();
            }
            finally
            {
                Object.Destroy(crop);
            }
        }
    }
}
