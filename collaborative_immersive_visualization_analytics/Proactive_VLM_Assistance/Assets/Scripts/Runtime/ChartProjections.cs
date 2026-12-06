using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;

namespace ProactiveVLM
{
    /// <summary>
    /// Renders Chart Projections for the agent, never for the User: a flat view of one Chart, straight along its own
    /// front, side or top axis, through an orthographic camera that is disabled, so it never renders by itself or to
    /// either eye. Each is saved as a JPEG in the session folder, as a capture of the view is, read back from the GPU
    /// asynchronously and encoded on a worker thread, and logged as <c>projection_taken</c>.
    /// </summary>
    /// <remarks>
    /// The camera frames the box around everything the Chart draws, measured in its own frame as the Space opens, with
    /// <see cref="Margin"/> around it, and the image has the box's own shape, its longer side
    /// <see cref="LongSide"/> pixels. Its near and far planes bracket the box along the axis it looks down, so a
    /// neighbouring Chart standing in front of the Chart or behind it, as seen from that side, isn't drawn; and the frame
    /// is cut to the box, so one beside it isn't either, nor the Card above it. Each Chart's projections are kept for the
    /// session, rendered the first time they're asked for, or again at the next ask after a save failed: a Chart
    /// looks the same from its own axes wherever it stands, until Filters work and change what it draws (#39).
    /// </remarks>
    public sealed class ChartProjections : MonoBehaviour
    {
        /// <summary>The longer side of a projection's image, in pixels.</summary>
        public const int LongSide = 1024;

        /// <summary>The shorter side's least, in pixels, for a Chart that is very flat from one side.</summary>
        private const int LeastSide = 64;

        /// <summary>How far the frame and the near and far planes stand outside the Chart's box, in metres.</summary>
        public const float Margin = 0.02f;

        /// <summary>How far from the Chart's box the camera stands, in metres.</summary>
        private const float Distance = 1f;

        private const int Quality = 90;

        /// <summary>A Chart, with the box around what it draws in its own frame, as <see cref="HeadTracker.Box"/> has it.</summary>
        private sealed class Chart
        {
            public GameObject Object;
            public Vector3 Min;
            public Vector3 Max;
        }

        /// <summary>One projection asked for: its Chart, its side, and its JPEG once rendered, read back and encoded.</summary>
        private sealed class Shot
        {
            public Chart Chart;
            public ProjectionSide Side;

            public readonly TaskCompletionSource<byte[]> Jpeg =
                new TaskCompletionSource<byte[]>(TaskCreationOptions.RunContinuationsAsynchronously);
        }

        private SessionLog _log;
        private Camera _camera;

        /// <summary>The Space's Charts, by tag, as the agent's requests tag them: <c>C1</c>, <c>C2</c>, … in arc order.</summary>
        private Dictionary<string, Chart> _charts;

        /// <summary>Each projection asked for so far, by Chart tag and side: whether its latest try to save it succeeded.</summary>
        private readonly Dictionary<(string, ProjectionSide), Task<bool>> _saved =
            new Dictionary<(string, ProjectionSide), Task<bool>>();

        /// <summary>The projections still to render, one a frame, so a moment's two don't share a frame.</summary>
        private readonly Queue<Shot> _due = new Queue<Shot>();

        /// <summary>Starts rendering projections of <paramref name="space"/>'s Charts for a session that just began.</summary>
        public static ChartProjections Begin(SessionLog log, OpenedSpace space)
        {
            var go = new GameObject("Chart Projection");
            go.SetActive(false);
            var camera = go.AddComponent<Camera>();
            camera.enabled = false;
            camera.orthographic = true;
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = SpaceColors.Background;
            camera.stereoTargetEye = StereoTargetEyeMask.None;
            var projections = go.AddComponent<ChartProjections>();
            projections._log = log;
            projections._camera = camera;
            projections._charts = space.Charts.Select((chart, i) =>
            {
                var (min, max) = HeadTracker.Box(chart);
                return (Tag: "C" + (i + 1), Chart: new Chart { Object = chart, Min = min, Max = max });
            }).ToDictionary(c => c.Tag, c => c.Chart);
            go.SetActive(true);
            return projections;
        }

        /// <summary>
        /// The projection of the Chart tagged <paramref name="chart"/> from <paramref name="side"/>, for the agent:
        /// rendered in a frame soon and saved, and logged as <c>projection_taken</c>, the first time it's asked for,
        /// or again after its save failed; the one already saved, or being saved, every time after.
        /// </summary>
        /// <param name="saved">
        /// Completes once the JPEG is saved, with true, or with false when it couldn't be, which is logged as an error.
        /// </param>
        /// <exception cref="ArgumentException">The Space has no Chart tagged <paramref name="chart"/>.</exception>
        public ChartProjection Take(string chart, ProjectionSide side, out Task<bool> saved)
        {
            if (!_charts.TryGetValue(chart, out var drawn))
                throw new ArgumentException("The Space has no Chart tagged " + chart + ".", nameof(chart));
            var projection = new ChartProjection(chart, side);
            // Reused while it's being saved or once it's saved; one whose save failed is rendered again, over the same file.
            if (_saved.TryGetValue((chart, side), out saved) &&
                (!saved.IsCompleted || (saved.Status == TaskStatus.RanToCompletion && saved.Result)))
                return projection;

            var shot = new Shot { Chart = drawn, Side = side };
            _due.Enqueue(shot);
            var path = Path.GetFullPath(Path.Combine(_log.Folder, projection.File));
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            saved = shot.Jpeg.Task.ContinueWith(jpeg =>
            {
                if (jpeg.Result == null) return false;
                try
                {
                    File.WriteAllBytes(path, jpeg.Result);
                    return true;
                }
                catch (Exception e)
                {
                    Debug.LogError("The Chart Projection " + path + " could not be saved: " + e.Message);
                    return false;
                }
            }, TaskScheduler.Default);
            _saved[(chart, side)] = saved;
            var (time, utc) = _log.Now();
            _log.Write(new ProjectionTaken(time, utc, projection.File, drawn.Object.name, side));
            return projection;
        }

        /// <summary>Completes once every projection asked for so far is saved, or couldn't be.</summary>
        public Task AllSaved => Task.WhenAll(_saved.Values);

        /// <summary>
        /// Where a point in the Space falls in the projection of the Chart tagged <paramref name="chart"/> from
        /// <paramref name="side"/>, as the Chart stands now: in clip space, as the camera's projection and view put it,
        /// x and y from -1 to 1 across the image, left to right and bottom to top, and z from -1 at the near plane to 1
        /// at the far.
        /// </summary>
        public Matrix4x4 FrameMatrix(string chart, ProjectionSide side)
        {
            var lens = LensOf(_charts[chart], side);
            return lens.Projection * lens.View;
        }

        /// <summary>The size in pixels of the image of the Chart tagged <paramref name="chart"/> from <paramref name="side"/>.</summary>
        public Vector2Int ImageSize(string chart, ProjectionSide side) => LensOf(_charts[chart], side).Size;

        /// <summary>
        /// The camera's view and projection, and the image's size, for a projection of <paramref name="chart"/> from
        /// <paramref name="side"/>, as it stands now. Front looks along its own z axis, as the User first faces it; side,
        /// from its right, back along its x axis, its front on the image's left; top, down its y axis, its front at the
        /// image's bottom.
        /// </summary>
        private static (Matrix4x4 View, Matrix4x4 Projection, Vector2Int Size) LensOf(Chart chart, ProjectionSide side)
        {
            var min = chart.Min;
            var max = chart.Max;
            var middle = (min + max) / 2;
            var size = max - min;
            Vector3 eye, forward, up;
            float width, height, depth;
            switch (side)
            {
                case ProjectionSide.Front:
                    (eye, forward, up) = (new Vector3(middle.x, middle.y, min.z - Distance), Vector3.forward, Vector3.up);
                    (width, height, depth) = (size.x, size.y, size.z);
                    break;
                case ProjectionSide.Side:
                    (eye, forward, up) = (new Vector3(max.x + Distance, middle.y, middle.z), Vector3.left, Vector3.up);
                    (width, height, depth) = (size.z, size.y, size.x);
                    break;
                default:
                    (eye, forward, up) = (new Vector3(middle.x, max.y + Distance, middle.z), Vector3.down,
                        Vector3.forward);
                    (width, height, depth) = (size.x, size.z, size.y);
                    break;
            }

            var t = chart.Object.transform;
            var position = t.position + t.rotation * eye;
            var rotation = t.rotation * Quaternion.LookRotation(forward, up);
            // A camera looks down its own -z.
            var view = Matrix4x4.Scale(new Vector3(1, 1, -1)) * Matrix4x4.TRS(position, rotation, Vector3.one).inverse;
            var halfWidth = width / 2 + Margin;
            var halfHeight = height / 2 + Margin;
            var projection = Matrix4x4.Ortho(-halfWidth, halfWidth, -halfHeight, halfHeight, Distance - Margin,
                Distance + depth + Margin);
            var pixels = halfWidth >= halfHeight
                ? new Vector2Int(LongSide, Math.Max(LeastSide, Mathf.RoundToInt(LongSide * halfHeight / halfWidth)))
                : new Vector2Int(Math.Max(LeastSide, Mathf.RoundToInt(LongSide * halfWidth / halfHeight)), LongSide);
            return (view, projection, pixels);
        }

        // After every Update, as a capture of the view is rendered, and at most one a frame.
        private void LateUpdate()
        {
            if (_due.Count > 0) Render(_due.Dequeue());
        }

        /// <summary>
        /// Renders a projection and has it read back, then encoded off the main thread, giving the shot its JPEG, or
        /// null when it couldn't be read back or encoded.
        /// </summary>
        private void Render(Shot shot)
        {
            if (shot.Chart.Object == null)
            {
                shot.Jpeg.SetResult(null);
                return;
            }

            var (view, projection, size) = LensOf(shot.Chart, shot.Side);
            var texture = new RenderTexture(size.x, size.y, 24, RenderTextureFormat.ARGB32) { name = "Chart Projection" };
            _camera.targetTexture = texture;
            _camera.worldToCameraMatrix = view;
            _camera.projectionMatrix = projection;
            _camera.Render();
            _camera.targetTexture = null;
            var readback = AsyncGPUReadback.Request(texture, 0, TextureFormat.RGBA32, request =>
            {
                try
                {
                    if (request.hasError)
                    {
                        Debug.LogError("A Chart Projection could not be read back from the GPU.");
                        shot.Jpeg.SetResult(null);
                        return;
                    }

                    // The data lives only during this callback.
                    var pixels = request.GetData<byte>().ToArray();
                    Task.Run(() =>
                    {
                        try
                        {
                            shot.Jpeg.SetResult(ImageConversion.EncodeArrayToJPG(pixels,
                                GraphicsFormat.R8G8B8A8_UNorm, (uint)size.x, (uint)size.y, 0, Quality));
                        }
                        catch (Exception e)
                        {
                            Debug.LogError("A Chart Projection could not be encoded: " + e.Message);
                            shot.Jpeg.SetResult(null);
                        }
                    });
                }
                finally
                {
                    texture.Release();
                    Destroy(texture);
                }
            });
            // As for a capture of the view (ViewCapture.Render): batch mode presents no frame, so the readback is
            // waited for now.
            if (Application.isBatchMode) readback.WaitForCompletion();
        }

        private void OnDestroy()
        {
            // Those never rendered are never saved.
            foreach (var shot in _due) shot.Jpeg.TrySetResult(null);
            _due.Clear();
        }
    }
}
