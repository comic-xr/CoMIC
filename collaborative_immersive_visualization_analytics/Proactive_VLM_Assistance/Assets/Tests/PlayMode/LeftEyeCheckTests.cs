using System;
using System.Collections;
using System.IO;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;
using Object = UnityEngine.Object;
using XRSettings = UnityEngine.XR.XRSettings;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// #53's Left Eye Check, run on OpenXR's Mock Runtime (<see cref="MockOpenXR"/>) instead of the headset, with the
    /// simulated rig and the test clock: a capture taken with the check on is the middle 16:9 band of the left eye's
    /// own image, its full width, from the same place, upright and not mirrored, the tooltip and the blue ray in the
    /// same place. It needs the editor's window, so it's ignored in batch mode.
    /// </summary>
    /// <remarks>
    /// The two images are compared a block at a time, each block's mean colour, so JPEG and resampling don't count:
    /// next to no block of the capture may differ from the same place in the band, while many must differ from the
    /// band mirrored, upside down, shifted or cut from the wrong height, so a match can't come from two blank images.
    /// </remarks>
    [NeedsTheEditorWindow]
    public class LeftEyeCheckTests
    {
        /// <summary>The side of a block compared, in the capture's pixels: 64x36 blocks in all.</summary>
        private const int Block = 16;

        /// <summary>
        /// How far, per channel out of 255, a block's mean colour may be from the band's and still match: JPEG blurs a
        /// saturated colour a pixel or two across a block's edge.
        /// </summary>
        private const int BlockTolerance = 32;

        /// <summary>
        /// The darkest a pixel of the Space can be, per channel out of 255, JPEG's blur allowed for: its darkest colour
        /// is #222222. Darker is the black the headset's lens leaves in the eye's corners (its occlusion mesh), which
        /// reaches into the band's sides, where the capture shows the Space; blocks holding any of it are left out.
        /// </summary>
        private const int Occluded = 8;

        /// <summary>The most blocks of a capture that may differ from the band it is: thin lines fall differently.</summary>
        private const int MatchBlocks = 2;

        /// <summary>The least blocks of a capture that must differ from a band it isn't.</summary>
        private const int MismatchBlocks = 10;

        /// <summary>
        /// The least dark pixels a tooltip's text puts in the box around it, in a capture of the left eye: fewer than
        /// with no headset, as the eye sees wider, so the text is smaller.
        /// </summary>
        private const int TooltipTextPixels = 12;

        private string _recordings;
        private MockOpenXR _xr;
        private SimulatedRig _rig;
        private HandClock _clock;

        [UnitySetUp]
        public IEnumerator MakeRecordingsFolder_StartTheMockRuntime_AndConnectTheRig()
        {
            _recordings = NewRecordingsFolder();
            // NUnit keeps this instance between tests, so a rig that fails to connect mustn't leave the last one.
            _rig = null;
            _xr = new MockOpenXR();
            yield return _xr.Start();
            // After the Mock Runtime has added its own headset and controllers, which the rig's fixture then hides.
            _rig = SimulatedRig.Connect();
        }

        [UnityTearDown]
        public IEnumerator RestoreLaunch_DisconnectTheRig_StopTheMockRuntime_AndDeleteTheRecordingsFolder()
        {
            yield return Close();
            if (_rig != null) yield return _rig.Disconnect();
            _xr?.Stop();
            Directory.Delete(_recordings, true);
        }

        /// <summary>Opens the fixture Space on the test clock, with the Left Eye Check on.</summary>
        private IEnumerator Launch(params string[] args)
        {
            _clock = new HandClock();
            yield return Open(_recordings, _clock, args);
            var capture = Object.FindObjectOfType<ViewCapture>();
            Assert.That(capture, Is.Not.Null, "the session didn't begin");
            capture.LeftEyeCheck = true;
        }

        private string SessionFolder => TestSpace.SessionFolder(_recordings);

        /// <summary>
        /// Waits for the capture logged as <paramref name="file"/> to be saved, and for the left eye's own image beside
        /// it, and reads both.
        /// </summary>
        private IEnumerator Load(string file, Action<Picture, Picture> read)
        {
            yield return Captures.Saved(file);
            var path = Path.Combine(SessionFolder, file);
            var leftEye = Path.Combine(Path.GetDirectoryName(path), Path.GetFileNameWithoutExtension(path) +
                                                                    "-left-eye.jpg");
            yield return WaitFor(() => File.Exists(leftEye));
            Assert.That(File.Exists(leftEye), Is.True, "the Left Eye Check saved no image of the left eye for " + file);
            // Written as the frame ends: give it a moment to finish.
            yield return new WaitForSecondsRealtime(0.2f);
            read(Picture.Load(path), Picture.Load(leftEye));
        }

        /// <summary>
        /// Asserts the capture is the middle band of the left eye's image, its full width, and is told apart from the
        /// band mirrored, upside down, shifted or cut higher.
        /// </summary>
        private static void AssertIsTheLeftEyesMiddleBand(Picture shot, Picture leftEye, string file)
        {
            Assert.That(new Vector2Int(leftEye.Width, leftEye.Height),
                Is.EqualTo(new Vector2Int(XRSettings.eyeTextureWidth, XRSettings.eyeTextureHeight)),
                "the left eye's image for " + file + " isn't the size the eye renders at");
            var match = Difference(shot, leftEye, Band.Middle);
            var others = new[] { Band.Mirrored, Band.UpsideDown, Band.Shifted, Band.Higher }
                .ToDictionary(b => b, b => Difference(shot, leftEye, b));
            Debug.Log("Blocks of " + file + " that differ from the left eye's middle band: " + match + "; from it " +
                      string.Join(", ", others.Select(o => o.Key + ": " + o.Value)));
            Assert.That(match, Is.LessThanOrEqualTo(MatchBlocks),
                "blocks of " + file + " that differ from the middle band of the left eye's image");
            foreach (var other in others)
                Assert.That(other.Value, Is.GreaterThanOrEqualTo(MismatchBlocks),
                    "blocks of " + file + " that differ from the band " + other.Key + ", so the comparison can't " +
                    "tell them apart");
        }

        /// <summary>A cube of an unlit colour, 15 cm a side, at a point in the Space, turned as the head is.</summary>
        private static void PlaceMarker(Vector3 at, Color32 colour)
        {
            var marker = GameObject.CreatePrimitive(PrimitiveType.Cube);
            Object.DestroyImmediate(marker.GetComponent<Collider>());
            marker.transform.position = at;
            marker.transform.rotation = Camera.main.transform.rotation;
            marker.transform.localScale = Vector3.one * 0.15f;
            marker.GetComponent<Renderer>().material = new Material(Shader.Find("Unlit/Color")) { color = colour };
        }

        [UnityTest]
        public IEnumerator FacingAChart_ItsVisitsStartCapture_IsTheMiddleBandOfTheLeftEyesImage_UprightAndNotMirrored()
        {
            yield return Launch("--dataset", "cars");
            yield return _rig.LookAt(MiddleOfChart(ChartsLeftToRight()[1]));
            // Markers up and to the left of the head direction, and down and to the right, so a mirrored or flipped
            // band can't match.
            var head = Camera.main.transform;
            var ahead = head.position + head.forward * 2;
            PlaceMarker(ahead - head.right * 0.4f + head.up * 0.25f, new Color32(0, 255, 0, 255));
            PlaceMarker(ahead + head.right * 0.5f - head.up * 0.2f, new Color32(0, 0, 255, 255));

            yield return _clock.Pass(2);

            yield return Load("captures/V1-start.jpg",
                (shot, leftEye) => AssertIsTheLeftEyesMiddleBand(shot, leftEye, "captures/V1-start.jpg"));
        }

        [UnityTest]
        public IEnumerator TurningToAChart_WithARayOnOneOfItsMarks_ThenDwelling_ItsCapturesAndTheLeftEyeShowTheTooltipAndBlueRayInTheSamePlace()
        {
            yield return Launch("--dataset", "cars");
            var charts = ChartsLeftToRight();
            yield return _rig.LookAt(MiddleOfChart(charts[1]));
            yield return _clock.Pass(2);
            var chart = charts[2];
            var mark = Dxr.Charts.MarkFor(chart, 2);
            yield return _rig.AimRay(Hand.Right, MiddleOf(mark));

            // The new Visit starts with the ray already on the Mark; the Dwell is captured 0.8 s in.
            yield return _rig.LookAt(MiddleOfChart(chart));
            var expected = CaptureCheckTests.RayOnMark(CaptureFrame.Now(), chart, Hand.Right, mark);
            yield return _clock.Pass(2);
            yield return _rig.AimRay(Hand.Right, CaptureCheckTests.AboveChart(chart));
            yield return _clock.Pass(PastTheFlickerGap);

            // The new Visit's start, and the Dwell's.
            var files = CapturesTaken().Where(f => f != "captures/V1-start.jpg").ToArray();
            Assert.That(files, Has.Length.EqualTo(2).And.Contains("captures/V2-start.jpg"));
            foreach (var file in files)
                yield return Load(file, (shot, leftEye) =>
                {
                    // The tooltip and the blue ray are in the capture, so the comparison covers them.
                    var capture = CapturePixels.Load(Path.Combine(SessionFolder, file));
                    Assert.That(capture.Count(CapturePixels.Text, expected.Tooltip),
                        Is.GreaterThanOrEqualTo(TooltipTextPixels), capture + " shows no tooltip text");
                    Assert.That(capture.ShareOfLine(CapturePixels.RayOverMark, expected.Ray),
                        Is.GreaterThanOrEqualTo(0.8f), capture + " shows no blue ray to the Mark");
                    AssertIsTheLeftEyesMiddleBand(shot, leftEye, file);
                });
        }

        /// <summary>The <c>file</c> of each <c>capture_taken</c> so far.</summary>
        private string[] CapturesTaken() =>
            Events(_recordings).OfType<CaptureTaken>().Select(c => c.File).ToArray();

        /// <summary>Which band of the left eye's image a capture is compared with.</summary>
        private enum Band
        {
            /// <summary>The middle 16:9 band, its full width: what the capture should be.</summary>
            Middle,
            /// <summary>The middle band, left and right swapped.</summary>
            Mirrored,
            /// <summary>The middle band, upside down.</summary>
            UpsideDown,
            /// <summary>The middle band, a 32nd of its width to the right.</summary>
            Shifted,
            /// <summary>A band of the same size, an eighth of the image higher.</summary>
            Higher,
        }

        /// <summary>
        /// How many blocks of a capture differ from the same place in a band of the left eye's image: whose mean colour
        /// is further from the band's than the tolerance in some channel, those the eye's lens blacks out left out.
        /// </summary>
        private static int Difference(Picture shot, Picture leftEye, Band band)
        {
            // The band is the left eye's full width; a capture pixel is this many of the eye's.
            var scale = (float)leftEye.Width / shot.Width;
            var top = (leftEye.Height - shot.Height * scale) / 2;
            if (band == Band.Higher) top -= leftEye.Height / 8f;
            var shift = band == Band.Shifted ? leftEye.Width / 32f : 0;
            var side = Block * scale;

            var differing = 0;
            for (var by = 0; by < shot.Height / Block; by++)
            for (var bx = 0; bx < shot.Width / Block; bx++)
            {
                var x = bx * Block;
                var y = by * Block;
                var ex = (band == Band.Mirrored ? shot.Width - x - Block : x) * scale + shift;
                var ey = top + (band == Band.UpsideDown ? shot.Height - y - Block : y) * scale;
                if (leftEye.Holds(Occluded, ex, ey, side, side)) continue;
                var expected = shot.Mean(x, y, Block, Block);
                var actual = leftEye.Mean(ex, ey, side, side);
                var furthest = Mathf.Max(Math.Abs(expected.r - actual.r), Math.Abs(expected.g - actual.g),
                    Math.Abs(expected.b - actual.b));
                if (furthest * 255 > BlockTolerance) differing++;
            }

            return differing;
        }

        /// <summary>A JPEG's pixels, counted right and down from its top-left corner, as it reads.</summary>
        private sealed class Picture
        {
            public readonly int Width;
            public readonly int Height;
            private readonly Color32[] _pixels;

            private Picture(int width, int height, Color32[] pixels)
            {
                Width = width;
                Height = height;
                _pixels = pixels;
            }

            public static Picture Load(string path)
            {
                var texture = new Texture2D(2, 2);
                try
                {
                    Assert.That(texture.LoadImage(File.ReadAllBytes(path)), Is.True, path + " isn't an image");
                    // Unity's rows run up from the bottom.
                    var rows = texture.GetPixels32();
                    var pixels = new Color32[rows.Length];
                    for (var y = 0; y < texture.height; y++)
                        Array.Copy(rows, (texture.height - 1 - y) * texture.width, pixels, y * texture.width,
                            texture.width);
                    return new Picture(texture.width, texture.height, pixels);
                }
                finally
                {
                    Object.Destroy(texture);
                }
            }

            /// <summary>
            /// Whether a rectangle, cut to the picture, holds a pixel no lighter than <paramref name="darkest"/> in
            /// every channel, out of 255.
            /// </summary>
            public bool Holds(int darkest, float x, float y, float width, float height)
            {
                var (x0, x1, y0, y1) = Cut(x, y, width, height);
                for (var py = y0; py < y1; py++)
                for (var px = x0; px < x1; px++)
                {
                    var c = _pixels[py * Width + px];
                    if (c.r <= darkest && c.g <= darkest && c.b <= darkest) return true;
                }

                return false;
            }

            /// <summary>The mean colour of a rectangle, cut to the picture; the background's where it's all outside.</summary>
            public Color Mean(float x, float y, float width, float height)
            {
                var (x0, x1, y0, y1) = Cut(x, y, width, height);
                if (x1 <= x0 || y1 <= y0) return SpaceColors.Background;
                float r = 0, g = 0, b = 0;
                for (var py = y0; py < y1; py++)
                for (var px = x0; px < x1; px++)
                {
                    var c = _pixels[py * Width + px];
                    r += c.r;
                    g += c.g;
                    b += c.b;
                }

                var n = (x1 - x0) * (y1 - y0) * 255f;
                return new Color(r / n, g / n, b / n);
            }

            private (int X0, int X1, int Y0, int Y1) Cut(float x, float y, float width, float height) =>
                (Mathf.Clamp(Mathf.RoundToInt(x), 0, Width), Mathf.Clamp(Mathf.RoundToInt(x + width), 0, Width),
                    Mathf.Clamp(Mathf.RoundToInt(y), 0, Height), Mathf.Clamp(Mathf.RoundToInt(y + height), 0, Height));
        }
    }
}
