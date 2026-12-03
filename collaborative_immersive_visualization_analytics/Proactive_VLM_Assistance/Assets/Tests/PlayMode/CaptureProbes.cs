using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using UnityEngine;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Where things in the Space fall in the 1024x576 frame of a capture of the User's view, as the eye stood when
    /// it was made: the frame's matrix, kept from that moment, so a test can find a Mark, a tooltip or a ray in a
    /// capture the Space saved later. Pixels count right and down from the frame's top-left corner, as the JPEG reads.
    /// </summary>
    /// <remarks>
    /// Golden images break across GPUs, so a capture is checked by projecting what the test knows is in the Space into
    /// the frame and probing the pixels there (<see cref="CapturePixels"/>), not against a stored image.
    /// </remarks>
    public sealed class CaptureFrame
    {
        private readonly Matrix4x4 _matrix;

        private CaptureFrame(Matrix4x4 matrix) => _matrix = matrix;

        /// <summary>The frame of a capture taken now, as the Space's eye stands this frame.</summary>
        public static CaptureFrame Now()
        {
            var capture = Object.FindObjectOfType<ViewCapture>();
            Assert.That(capture, Is.Not.Null, "the Space has no View Capture");
            return new CaptureFrame(capture.FrameMatrix);
        }

        /// <summary>
        /// Where <paramref name="point"/>, in the Space, falls in the frame, in pixels from its top-left corner; it may
        /// fall outside it. Null when it's behind the eye.
        /// </summary>
        public Vector2? Of(Vector3 point)
        {
            var clip = _matrix * new Vector4(point.x, point.y, point.z, 1f);
            if (clip.w <= 0) return null;
            return new Vector2((clip.x / clip.w + 1) / 2 * ViewCapture.Width,
                (1 - clip.y / clip.w) / 2 * ViewCapture.Height);
        }

        /// <summary>Whether <paramref name="pixel"/> is in the frame.</summary>
        public static bool Holds(Vector2 pixel) =>
            pixel.x >= 0 && pixel.x < ViewCapture.Width && pixel.y >= 0 && pixel.y < ViewCapture.Height;

        /// <summary>
        /// Where <paramref name="point"/> falls in the frame; fails the test when it's behind the eye or out of the
        /// frame, so the test can't probe it.
        /// </summary>
        public Vector2 InFrame(Vector3 point, string what = "the point")
        {
            var pixel = Of(point);
            Assert.That(pixel.HasValue && Holds(pixel.Value), Is.True,
                what + " at " + point + " is out of the capture's frame, at " + pixel);
            return pixel.Value;
        }

        /// <summary>
        /// The rectangle a box in the Space covers in the frame, cut to the frame: around the frame positions of its
        /// eight corners.
        /// </summary>
        public Rect Around(Bounds bounds)
        {
            var corners = new List<Vector2>();
            for (var i = 0; i < 8; i++)
            {
                var corner = new Vector3((i & 1) == 0 ? bounds.min.x : bounds.max.x,
                    (i & 2) == 0 ? bounds.min.y : bounds.max.y, (i & 4) == 0 ? bounds.min.z : bounds.max.z);
                var pixel = Of(corner);
                Assert.That(pixel.HasValue, Is.True, "the box " + bounds + " is partly behind the eye");
                corners.Add(pixel.Value);
            }

            var xMin = Mathf.Clamp(corners.Min(c => c.x), 0, ViewCapture.Width);
            var xMax = Mathf.Clamp(corners.Max(c => c.x), 0, ViewCapture.Width);
            var yMin = Mathf.Clamp(corners.Min(c => c.y), 0, ViewCapture.Height);
            var yMax = Mathf.Clamp(corners.Max(c => c.y), 0, ViewCapture.Height);
            return Rect.MinMaxRect(xMin, yMin, xMax, yMax);
        }

        /// <summary>The rectangle what <paramref name="renderer"/> draws covers in the frame, cut to it.</summary>
        public Rect Around(Renderer renderer) => Around(renderer.bounds);

        /// <summary>
        /// The rectangle <paramref name="renderer"/>'s own box covers in the frame, cut to it: its box turned as it is
        /// in the Space, which on a turned Chart is tighter than <see cref="Around(Renderer)"/>'s box along the Space's
        /// axes.
        /// </summary>
        public Rect AroundItsOwnBox(Renderer renderer)
        {
            var pixels = Corners(renderer.localBounds).Select(c =>
            {
                var pixel = Of(renderer.transform.TransformPoint(c));
                Assert.That(pixel.HasValue, Is.True, renderer.name + " is partly behind the eye");
                return pixel.Value;
            }).ToArray();
            return Rect.MinMaxRect(Mathf.Clamp(pixels.Min(p => p.x), 0, ViewCapture.Width),
                Mathf.Clamp(pixels.Min(p => p.y), 0, ViewCapture.Height),
                Mathf.Clamp(pixels.Max(p => p.x), 0, ViewCapture.Width),
                Mathf.Clamp(pixels.Max(p => p.y), 0, ViewCapture.Height));
        }

        /// <summary>The eight corners of a box.</summary>
        public static Vector3[] Corners(Bounds box) => Enumerable.Range(0, 8).Select(i => new Vector3(
            (i & 1) == 0 ? box.min.x : box.max.x, (i & 2) == 0 ? box.min.y : box.max.y,
            (i & 4) == 0 ? box.min.z : box.max.z)).ToArray();

        /// <summary>
        /// Evenly spaced points of the line from <paramref name="from"/> to <paramref name="to"/> in the Space, between
        /// the fractions <paramref name="start"/> and <paramref name="end"/> of the way along, as they fall in the
        /// frame; only those in it.
        /// </summary>
        public Vector2[] Along(Vector3 from, Vector3 to, float start = 0, float end = 1, int points = 20)
        {
            var inFrame = new List<Vector2>();
            for (var i = 0; i < points; i++)
            {
                var pixel = Of(Vector3.Lerp(from, to, Mathf.Lerp(start, end, points == 1 ? 0 : (float)i / (points - 1))));
                if (pixel.HasValue && Holds(pixel.Value)) inFrame.Add(pixel.Value);
            }

            return inFrame.ToArray();
        }
    }

    /// <summary>
    /// The pixels of a capture as the Space saved it, a JPEG, probed for the colours the test expects where it
    /// expects them. Colours match within a tolerance, per channel, since JPEG blurs them, and a probe at a pixel looks
    /// a few pixels around it.
    /// </summary>
    public sealed class CapturePixels
    {
        /// <summary>How far, per channel out of 255, a pixel may be from a colour and still show it.</summary>
        public const int Tolerance = 48;

        /// <summary>How far, in pixels, a probe at a pixel looks around it.</summary>
        public const int Reach = 3;

        /// <summary>
        /// The tolerance for a thin line of a saturated colour, such as a ray: JPEG keeps colour at half the
        /// resolution, so a line a few pixels wide loses some of its colour to the background beside it.
        /// </summary>
        public const int LineTolerance = 80;

        /// <summary>The ray while it's over a Mark: <see cref="SpaceColors.RayOverMark"/>, #1E5AFF.</summary>
        public static readonly Color32 RayOverMark = SpaceColors.RayOverMark;

        /// <summary>The ray while it's over nothing: XRI's own red.</summary>
        public static readonly Color32 RayOverNothing = Color.red;

        /// <summary>DXR's tooltip text, as every text in the Space: <see cref="SpaceColors.Text"/>.</summary>
        public static readonly Color32 Text = SpaceColors.Text;

        /// <summary>What the eye clears to, where nothing is drawn: <see cref="SpaceColors.Background"/>.</summary>
        public static readonly Color32 Background = SpaceColors.Background;

        private readonly Color32[] _pixels;

        /// <summary>The JPEG it was read from.</summary>
        public string File { get; }

        public int Width { get; }
        public int Height { get; }

        private CapturePixels(string file, Color32[] pixels, int width, int height)
        {
            File = file;
            _pixels = pixels;
            Width = width;
            Height = height;
        }

        /// <summary>Reads a capture's JPEG; fails the test when it isn't there or isn't an image.</summary>
        public static CapturePixels Load(string jpeg)
        {
            Assert.That(System.IO.File.Exists(jpeg), Is.True, "no JPEG at " + jpeg);
            var texture = new Texture2D(2, 2);
            try
            {
                Assert.That(texture.LoadImage(System.IO.File.ReadAllBytes(jpeg)), Is.True, jpeg + " isn't an image");
                return new CapturePixels(jpeg, texture.GetPixels32(), texture.width, texture.height);
            }
            finally
            {
                Object.Destroy(texture);
            }
        }

        /// <summary>The pixel at <paramref name="x"/> across and <paramref name="y"/> down from the top-left.</summary>
        public Color32 At(int x, int y) => _pixels[(Height - 1 - y) * Width + x];

        /// <summary>Whether <paramref name="pixel"/> is <paramref name="colour"/>, within the tolerance.</summary>
        public static bool Matches(Color32 pixel, Color32 colour, int tolerance = Tolerance) =>
            Math.Abs(pixel.r - colour.r) <= tolerance && Math.Abs(pixel.g - colour.g) <= tolerance &&
            Math.Abs(pixel.b - colour.b) <= tolerance;

        /// <summary>
        /// Whether any pixel within <paramref name="reach"/> of <paramref name="pixel"/> is the colour, within
        /// <paramref name="tolerance"/>.
        /// </summary>
        public bool Shows(Color32 colour, Vector2 pixel, int reach = Reach, int tolerance = Tolerance)
        {
            var cx = Mathf.RoundToInt(pixel.x);
            var cy = Mathf.RoundToInt(pixel.y);
            for (var y = Math.Max(0, cy - reach); y <= Math.Min(Height - 1, cy + reach); y++)
            for (var x = Math.Max(0, cx - reach); x <= Math.Min(Width - 1, cx + reach); x++)
                if (Matches(At(x, y), colour, tolerance))
                    return true;
            return false;
        }

        /// <summary>
        /// The share of <paramref name="pixels"/>, 0 to 1, that show <paramref name="colour"/>: of points along a ray,
        /// say; 0 for none.
        /// </summary>
        public float ShareShowing(Color32 colour, IReadOnlyCollection<Vector2> pixels, int reach = Reach,
            int tolerance = Tolerance) =>
            pixels.Count == 0 ? 0 : (float)pixels.Count(p => Shows(colour, p, reach, tolerance)) / pixels.Count;

        /// <summary>The share of points along a line, such as a ray, that show its colour, within the line tolerance.</summary>
        public float ShareOfLine(Color32 colour, IReadOnlyCollection<Vector2> pixels) =>
            ShareShowing(colour, pixels, Reach, LineTolerance);

        /// <summary>How many pixels of <paramref name="region"/> are the colour, within the tolerance.</summary>
        public int Count(Color32 colour, Rect region, int tolerance = Tolerance)
        {
            var count = 0;
            for (var y = Math.Max(0, (int)region.yMin); y < Math.Min(Height, Mathf.CeilToInt(region.yMax)); y++)
            for (var x = Math.Max(0, (int)region.xMin); x < Math.Min(Width, Mathf.CeilToInt(region.xMax)); x++)
                if (Matches(At(x, y), colour, tolerance))
                    count++;
            return count;
        }

        /// <summary>
        /// The share of this capture's pixels, 0 to 1, that aren't the colour of the same pixel of
        /// <paramref name="other"/>, within the tolerance; 1 when the two aren't the same size.
        /// </summary>
        public float ShareUnlike(CapturePixels other, int tolerance = Tolerance)
        {
            if (other.Width != Width || other.Height != Height) return 1;
            return (float)_pixels.Where((p, i) => !Matches(p, other._pixels[i], tolerance)).Count() / _pixels.Length;
        }

        public override string ToString() => File;
    }

    /// <summary>
    /// What someone standing at a point in the Space would see: one frame, rendered by a camera of its own, placed
    /// and aimed where the test chooses, and read back. Unlike a capture's, its pixels count right and up from the
    /// bottom-left, as screen points do, so a point found with <see cref="ToScreen"/> reads straight off it.
    /// </summary>
    public sealed class ProbeView : IDisposable
    {
        private readonly Camera _camera;
        private readonly RenderTexture _image;
        private readonly Texture2D _pixels;

        public ProbeView(Vector3 position, Quaternion rotation, float fieldOfView, int width, int height)
        {
            _camera = new GameObject("Probe Camera").AddComponent<Camera>();
            _camera.transform.SetPositionAndRotation(position, rotation);
            _camera.fieldOfView = fieldOfView;
            _image = new RenderTexture(width, height, 24);
            _camera.targetTexture = _image;
            _camera.Render();
            RenderTexture.active = _image;
            _pixels = new Texture2D(width, height, TextureFormat.RGB24, false);
            _pixels.ReadPixels(new Rect(0, 0, width, height), 0, 0);
            RenderTexture.active = null;
        }

        /// <summary>Where <paramref name="point"/>, in the Space, falls in the frame.</summary>
        public Vector3 ToScreen(Vector3 point) => _camera.WorldToScreenPoint(point);

        /// <summary>The pixel at <paramref name="x"/> across and <paramref name="y"/> up from the bottom-left.</summary>
        public Color32 At(int x, int y) => _pixels.GetPixel(x, y);

        public void Dispose()
        {
            Object.Destroy(_camera.gameObject);
            _image.Release();
            Object.Destroy(_pixels);
        }
    }

    /// <summary>
    /// Runs Unity's before-render step (<see cref="Application.onBeforeRender"/>) every frame of a PlayMode test in
    /// batch mode, where nothing is rendered and the step never runs, so what's drawn just before a frame renders is
    /// drawn for a capture too: XRI updates each ray's line there, which a capture would otherwise never show. It runs
    /// in <c>LateUpdate</c>, before the View Capture's, which renders the captures due that frame.
    /// </summary>
    [DefaultExecutionOrder(-1000)]
    public sealed class BeforeRenderInBatchMode : MonoBehaviour
    {
        private static readonly System.Reflection.MethodInfo Invoke =
            Type.GetType("UnityEngine.BeforeRenderHelper, UnityEngine.CoreModule")?.GetMethod("Invoke",
                System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.Public |
                System.Reflection.BindingFlags.NonPublic);

        /// <summary>
        /// Starts running the step every frame, across scene loads, until <see cref="End"/>; nothing outside batch
        /// mode, where Unity runs it itself.
        /// </summary>
        public static BeforeRenderInBatchMode Begin()
        {
            Assert.That(Invoke, Is.Not.Null, "Unity has no BeforeRenderHelper.Invoke to run the before-render step");
            var go = new GameObject("Before Render In Batch Mode");
            DontDestroyOnLoad(go);
            return go.AddComponent<BeforeRenderInBatchMode>();
        }

        /// <summary>Stops running the step.</summary>
        public void End() => Destroy(gameObject);

        /// <summary>How many are running the step every frame.</summary>
        private static int _running;

        /// <summary>
        /// Runs the step once now, in batch mode, unless one started by <see cref="Begin"/> runs it every frame.
        /// </summary>
        public static void RunOnceUnlessRunning()
        {
            if (Application.isBatchMode && _running == 0 && Invoke != null) Invoke.Invoke(null, null);
        }

        private void OnEnable() => _running++;

        private void OnDisable() => _running--;

        private void LateUpdate()
        {
            if (Application.isBatchMode) Invoke.Invoke(null, null);
        }
    }

    /// <summary>Waiting for the Space's captures, which are read back and encoded off the main thread.</summary>
    public static class Captures
    {
        /// <summary>
        /// Waits, a frame at a time, up to <see cref="TestSpace.Patience"/> of real time, for the capture logged as
        /// <paramref name="file"/>, relative to the session folder, to be saved; fails the test if it isn't, or
        /// couldn't be.
        /// </summary>
        public static IEnumerator Saved(string file)
        {
            var capture = Object.FindObjectOfType<ViewCapture>();
            Assert.That(capture, Is.Not.Null, "the Space has no View Capture");
            var saved = capture.Saved(file);
            yield return TestSpace.WaitFor(() => saved.IsCompleted);
            Assert.That(saved.IsCompleted, Is.True, file + " wasn't saved within " + TestSpace.Patience + " s");
            Assert.That(saved.Result, Is.True, file + " couldn't be saved");
        }
    }
}
