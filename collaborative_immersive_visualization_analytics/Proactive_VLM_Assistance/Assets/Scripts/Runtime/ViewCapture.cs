using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Threading.Tasks;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;
using UnityEngine.XR;

namespace ProactiveVLM
{
    /// <summary>
    /// Captures what the User sees, as a 1024x576 JPEG in the session folder, without stalling a frame: a second
    /// camera, a child of the head's and disabled so it never renders by itself or to either eye, is given the left
    /// eye's view and projection and rendered on demand, late in the frame, so it shows what the left eye shows,
    /// tooltip and rays included. The image is read back from the GPU asynchronously and encoded to JPEG on a worker
    /// thread. A capture taken ahead, for a Dwell while its tooltip shows its row, is kept in memory until it is saved
    /// for its Dwell or dropped.
    /// </summary>
    /// <remarks>
    /// The left eye's view is nearly square, so the capture keeps the middle 16:9 band of it, the full width or the
    /// full height, whichever fits, rather than stretching it. With no headset, it captures the head camera's view.
    /// </remarks>
    public sealed class ViewCapture : MonoBehaviour
    {
        public const int Width = 1024;
        public const int Height = 576;
        private const int Quality = 90;

        [Tooltip("Also save the left eye's own image, synchronously, beside each capture as <name>-left-eye.jpg, " +
                 "to check the two match. It stalls the frame, so leave it off in study sessions.")]
        [SerializeField] private bool leftEyeCheck;

        /// <summary>Whether each capture also saves the left eye's own image beside it (the Left Eye Check).</summary>
        public bool LeftEyeCheck
        {
            get => leftEyeCheck;
            set => leftEyeCheck = value;
        }

        /// <summary>
        /// One capture: its JPEG, once rendered, read back and encoded (null when it couldn't be); and, for the check,
        /// the left eye's own image, and where it goes once known.
        /// </summary>
        private sealed class Shot
        {
            public readonly TaskCompletionSource<byte[]> Jpeg =
                new TaskCompletionSource<byte[]>(TaskCreationOptions.RunContinuationsAsynchronously);

            public byte[] LeftEye;
            public string LeftEyePath;
        }

        private Camera _eye;
        private Camera _camera;
        private RenderTexture _texture;
        private string _folder;

        /// <summary>The captures to render late this frame.</summary>
        private readonly List<Shot> _due = new List<Shot>();

        /// <summary>The captures taken ahead, by number, until saved for their Dwell or dropped.</summary>
        private readonly Dictionary<int, Shot> _ahead = new Dictionary<int, Shot>();

        /// <summary>Each capture to be saved, by its file relative to the session folder: whether it was.</summary>
        private readonly Dictionary<string, Task<bool>> _saved = new Dictionary<string, Task<bool>>();

        /// <summary>
        /// Starts capturing <paramref name="eye"/>'s view for a session that just began, at each moment its Attention
        /// History calls for (<see cref="SessionLog.CaptureDue"/>), logging each as <c>capture_taken</c> as it's
        /// called for: taken then, or, for a Dwell, taken ahead (<see cref="SessionLog.CaptureAhead"/>) and saved then.
        /// </summary>
        public static ViewCapture Begin(SessionLog log, Camera eye)
        {
            var go = new GameObject("View Capture");
            go.SetActive(false);
            var camera = go.AddComponent<Camera>();
            // The same clear colour, culling and clip planes as the eye; CopyFrom also copies its pose.
            camera.CopyFrom(eye);
            go.transform.SetParent(eye.transform, false);
            go.transform.localPosition = Vector3.zero;
            go.transform.localRotation = Quaternion.identity;
            go.transform.localScale = Vector3.one;
            camera.enabled = false;
            camera.stereoTargetEye = StereoTargetEyeMask.None;
            var capture = go.AddComponent<ViewCapture>();
            capture._eye = eye;
            capture._camera = camera;
            capture._texture = new RenderTexture(Width, Height, 24, RenderTextureFormat.ARGB32) { name = "View Capture" };
            camera.targetTexture = capture._texture;
            capture._folder = log.Folder;
            go.SetActive(true);

            log.CaptureAhead += capture.TakeAhead;
            log.CaptureAheadDropped += capture.DropAhead;
            log.CaptureDue += due =>
            {
                if (due.Ahead != null) capture.SaveAhead(due.Ahead.Value, due.File);
                else capture.Take(due.File);
                var (time, utc) = log.Now();
                log.Write(new CaptureTaken(time, utc, due.File, due.ChartVisit, due.Dwell));
            };
            return capture;
        }

        /// <summary>
        /// Captures the User's view late in this frame, once everything has moved, and saves it as a JPEG, once read
        /// back and encoded, a few frames later.
        /// </summary>
        /// <param name="file">Where to save it, relative to the session folder, such as <c>captures/V1-start.jpg</c>.</param>
        /// <returns>The JPEG's full path, where it will be.</returns>
        public string Take(string file) => Take(file, out _);

        /// <inheritdoc cref="Take(string)"/>
        /// <param name="saved">Completes once the JPEG is saved, with true, or with false when it couldn't be.</param>
        public string Take(string file, out Task<bool> saved)
        {
            var shot = new Shot();
            _due.Add(shot);
            return Save(shot, file, out saved);
        }

        /// <summary>
        /// Captures the User's view late in this frame, as <see cref="Take(string)"/> does, but keeps it, by
        /// <paramref name="number"/>, until <see cref="SaveAhead"/> saves it or <see cref="DropAhead"/> drops it.
        /// </summary>
        public void TakeAhead(int number)
        {
            var shot = new Shot();
            _due.Add(shot);
            _ahead[number] = shot;
        }

        /// <summary>Saves the capture taken ahead as <paramref name="number"/> as <paramref name="file"/>.</summary>
        /// <returns>The JPEG's full path, where it will be.</returns>
        public string SaveAhead(int number, string file)
        {
            if (_ahead.TryGetValue(number, out var shot))
            {
                _ahead.Remove(number);
                return Save(shot, file, out _);
            }

            Debug.LogError("No capture was taken ahead for " + file + ".");
            var path = FullPath(file);
            _saved[file] = Task.FromResult(false);
            return path;
        }

        /// <summary>Forgets the capture taken ahead as <paramref name="number"/>, which won't be saved.</summary>
        public void DropAhead(int number) => _ahead.Remove(number);

        /// <summary>
        /// Completes once the capture to be saved as <paramref name="file"/>, relative to the session folder, is
        /// saved, with true, or with false when it couldn't be; at once, with true, for null or a file never asked for.
        /// </summary>
        public Task<bool> Saved(string file) =>
            file != null && _saved.TryGetValue(file, out var saved) ? saved : Task.FromResult(true);

        /// <summary>Completes once every capture asked to be saved so far is saved, or couldn't be.</summary>
        public Task AllSaved => Task.WhenAll(_saved.Values);

        private string FullPath(string file) => Path.GetFullPath(Path.Combine(_folder, file));

        /// <summary>Saves a capture as <paramref name="file"/> once encoded, off the main thread.</summary>
        private string Save(Shot shot, string file, out Task<bool> saved)
        {
            var path = FullPath(file);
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
                    Debug.LogError("The view capture for " + path + " could not be saved: " + e.Message);
                    return false;
                }
            }, TaskScheduler.Default);
            _saved[file] = saved;
            shot.LeftEyePath = Path.Combine(Path.GetDirectoryName(path),
                Path.GetFileNameWithoutExtension(path) + "-left-eye.jpg");
            if (shot.LeftEye != null) File.WriteAllBytes(shot.LeftEyePath, shot.LeftEye);
            return path;
        }

        // After every Update, so the tooltip, rays and head have moved for the frame. Not at the end of the frame,
        // after the eyes render: that never comes in batch mode, where the tests run.
        private void LateUpdate()
        {
            if (_due.Count == 0) return;
            foreach (var shot in _due)
            {
                Render(shot);
                if (leftEyeCheck) StartCoroutine(SaveLeftEye(shot));
            }

            _due.Clear();
        }

        /// <summary>
        /// Renders the left eye's view and has it read back, then encoded off the main thread, giving the shot its
        /// JPEG, or null when it couldn't be read back or encoded.
        /// </summary>
        private void Render(Shot shot)
        {
            var (view, projection) = Lens();
            _camera.worldToCameraMatrix = view;
            _camera.projectionMatrix = projection;
            _camera.Render();
            var readback = AsyncGPUReadback.Request(_texture, 0, TextureFormat.RGBA32, request =>
            {
                if (request.hasError)
                {
                    Debug.LogError("A view capture could not be read back from the GPU.");
                    shot.Jpeg.SetResult(null);
                    return;
                }

                // The data lives only during this callback.
                var pixels = request.GetData<byte>().ToArray();
                Task.Run(() =>
                {
                    try
                    {
                        shot.Jpeg.SetResult(ImageConversion.EncodeArrayToJPG(pixels, GraphicsFormat.R8G8B8A8_UNorm,
                            Width, Height, 0, Quality));
                    }
                    catch (Exception e)
                    {
                        Debug.LogError("A view capture could not be encoded: " + e.Message);
                        shot.Jpeg.SetResult(null);
                    }
                });
            });
            // In batch mode, as the PlayMode tests run, no frame is ever presented, so nothing hands the GPU the
            // readback's commands and it may never complete, however many frames pass. There the capture waits for
            // it now, which runs the callback, stalling a frame no one sees. On the headset each frame is presented.
            if (Application.isBatchMode) readback.WaitForCompletion();
        }

        /// <summary>
        /// The view and projection a capture taken now renders with: the left eye's, or the head camera's with no
        /// headset, the projection cut to the frame (<see cref="Fit"/>).
        /// </summary>
        private (Matrix4x4 View, Matrix4x4 Projection) Lens() => LensOf(_eye);

        /// <summary>
        /// The view and projection a capture of <paramref name="eye"/>'s view would render with now: its left eye's,
        /// or its own with no headset, the projection cut to the capture's 16:9 frame.
        /// </summary>
        public static (Matrix4x4 View, Matrix4x4 Projection) LensOf(Camera eye)
        {
            var stereo = eye.stereoEnabled;
            return (stereo ? eye.GetStereoViewMatrix(Camera.StereoscopicEye.Left) : eye.worldToCameraMatrix,
                Fit(stereo ? eye.GetStereoProjectionMatrix(Camera.StereoscopicEye.Left) : eye.projectionMatrix));
        }

        /// <summary>
        /// The view and projection of a capture taken now, as one matrix from a point in the Space to clip space:
        /// where that point falls in its frame, as the eye stands this frame.
        /// </summary>
        public Matrix4x4 FrameMatrix
        {
            get
            {
                var (view, projection) = Lens();
                return projection * view;
            }
        }

        /// <summary>
        /// A projection cut down to the middle 16:9 band of what it sees: its full width and less of its height, or
        /// its full height and less of its width, keeping its centre, so nothing is stretched.
        /// </summary>
        private static Matrix4x4 Fit(Matrix4x4 projection)
        {
            const float aspect = (float)Width / Height;
            // m00 = 2n / (right - left) and m11 = 2n / (top - bottom), so width over height is m11 / m00; m02 and m12
            // place the centre, off-axis, and scale with them.
            if (projection.m11 / projection.m00 > aspect)
            {
                var m00 = projection.m11 / aspect;
                projection.m02 *= m00 / projection.m00;
                projection.m00 = m00;
            }
            else
            {
                var m11 = projection.m00 * aspect;
                projection.m12 *= m11 / projection.m11;
                projection.m11 = m11;
            }

            return projection;
        }

        /// <summary>
        /// Keeps what the left eye itself showed this frame, once it has rendered, read back synchronously, and saves
        /// it as <c>&lt;name&gt;-left-eye.jpg</c> beside the capture, once the capture's name is known: the check that
        /// the capture camera matches it.
        /// </summary>
        private IEnumerator SaveLeftEye(Shot shot)
        {
            yield return new WaitForEndOfFrame();
            // With no headset, the head camera's view, as the capture is.
            var image = LeftEyeImage() ??
                        ScreenCapture.CaptureScreenshotAsTexture(ScreenCapture.StereoScreenCaptureMode.LeftEye);
            try
            {
                shot.LeftEye = image.EncodeToJPG(Quality);
                if (shot.LeftEyePath != null) File.WriteAllBytes(shot.LeftEyePath, shot.LeftEye);
            }
            finally
            {
                Destroy(image);
            }
        }

        /// <summary>
        /// The left eye's own image this frame, as the headset was given it, at the size the eye renders at: read
        /// from the XR display's eye texture, not the editor's Game view, which shows only a cut of it, scaled to the
        /// window. Null with no headset.
        /// </summary>
        private Texture2D LeftEyeImage()
        {
            var displays = new List<XRDisplaySubsystem>();
            SubsystemManager.GetInstances(displays);
            var display = displays.Find(d => d.running);
            if (display == null || display.GetRenderPassCount() == 0) return null;
            var eyes = display.GetRenderTextureForRenderPass(0);
            if (eyes == null) return null;
            // The first pass renders the left eye first: its own texture, or the first slice of one both share.
            display.GetRenderPass(0, out var pass);
            pass.GetRenderParameter(_eye, 0, out var left);
            var view = left.viewport;
            var flat = RenderTexture.GetTemporary(eyes.width, eyes.height, 0, eyes.graphicsFormat);
            var active = RenderTexture.active;
            try
            {
                Graphics.CopyTexture(eyes, left.textureArraySlice, 0, flat, 0, 0);
                RenderTexture.active = flat;
                var rect = new Rect(view.x * eyes.width, view.y * eyes.height, view.width * eyes.width,
                    view.height * eyes.height);
                var image = new Texture2D((int)rect.width, (int)rect.height, TextureFormat.RGBA32, false);
                image.ReadPixels(rect, 0, 0);
                // Where textures start at the top (Direct3D), the eye's rows are read upside down.
                if (SystemInfo.graphicsUVStartsAtTop) FlipRows(image);
                image.Apply();
                return image;
            }
            finally
            {
                RenderTexture.active = active;
                RenderTexture.ReleaseTemporary(flat);
            }
        }

        private static void FlipRows(Texture2D image)
        {
            var pixels = image.GetPixels32();
            var row = new Color32[image.width];
            for (var y = 0; y < image.height / 2; y++)
            {
                var top = y * image.width;
                var bottom = (image.height - 1 - y) * image.width;
                Array.Copy(pixels, top, row, 0, image.width);
                Array.Copy(pixels, bottom, pixels, top, image.width);
                Array.Copy(row, 0, pixels, bottom, image.width);
            }

            image.SetPixels32(pixels);
        }

        private void OnDestroy()
        {
            if (_camera != null) _camera.targetTexture = null;
            if (_texture != null) _texture.Release();
            Destroy(_texture);
        }
    }
}
