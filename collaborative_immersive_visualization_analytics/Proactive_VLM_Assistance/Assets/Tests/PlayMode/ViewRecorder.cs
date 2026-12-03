using System;
using System.Collections;
using System.Collections.Generic;
using UnityEngine;
#if UNITY_EDITOR
using UnityEditor.Media;
#endif

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Records what the User sees as an H.264 MP4, a frame each frame of the test: the head camera's view rendered as
    /// a capture is (<see cref="ViewCapture.LensOf"/>), the same projection cut to the same 16:9 frame, with the rays
    /// drawn in batch mode too (<see cref="BeforeRenderInBatchMode"/>).
    /// </summary>
    /// <remarks>
    /// The video's time follows the session clock: each frame of the test adds as much time as the session clock
    /// moved, or as passed in real time, whichever is more, leaving out the recorder's own time, and at most
    /// <see cref="KeptSessions.LongestGap"/>. What the User saw at a frame is held until the next, as frames at
    /// <see cref="KeptSessions.FramesPerSecond"/>, so a <see cref="HandClock"/> moved 2 s in one frame holds the view
    /// from before it for 2 s. A view held for less than a frame, such as a Card shown and dismissed at one instant of
    /// a stopped <see cref="HandClock"/>, still gets a frame, when it differs from the last frame added, so the video
    /// drops nothing the User saw, running a frame further ahead of the clock for each.
    /// <para>
    /// In batch mode, where no frame is rendered, it renders late in the frame, after the View Capture. With the
    /// editor's window it renders at the end of the frame, after the eyes, so the eyes render whatever is new in the
    /// Space first, as without it: a mono render of an unlit material before the eyes' first, in the same frame, left
    /// them drawing it in the wrong colour on OpenXR's Mock Runtime (<see cref="LeftEyeCheckTests"/>).
    /// </para>
    /// </remarks>
    [DefaultExecutionOrder(1000)]
    public sealed class ViewRecorder : MonoBehaviour
    {
        private const int Width = KeptSessions.VideoWidth;
        private const int Height = KeptSessions.VideoHeight;
        private const int Fps = KeptSessions.FramesPerSecond;

        /// <summary>The kept test's folder name.</summary>
        public string Test { get; private set; }

        /// <summary>The clock the Space runs on: a test's <see cref="HandClock"/>, or null for the real clock.</summary>
        public HandClock Clock
        {
            set
            {
                _clock = value;
                _clockWas = value?.Elapsed ?? TimeSpan.Zero;
            }
        }

        private HandClock _clock;
        private TimeSpan _clockWas;

        /// <summary>Where the video goes: <c>view.mp4</c> in the kept test's folder.</summary>
        public string Video => _path;

        private string _path;

        /// <summary>The real time the video last moved on.</summary>
        private double _realWas;

        /// <summary>The real time the recorder has taken since, which the video leaves out.</summary>
        private double _own;

        /// <summary>The video's length so far, in seconds, from the first frame seen.</summary>
        private double _length;

        private long _frames;
        private bool _seen;

        /// <summary>Whether the view last rendered has been added to the video.</summary>
        private bool _added;

        /// <summary>A sample of the pixels of the last frame added, to tell a new view from it.</summary>
        private int[] _lastAdded;

        /// <summary>Every how many pixels <see cref="_lastAdded"/> samples.</summary>
        private const int SampleEvery = 61;

        /// <summary>Whether the video couldn't be recorded, so stopped.</summary>
        private bool _failed;
        private Camera _camera;
        private RenderTexture _texture;
        private Texture2D _frame;
#if UNITY_EDITOR
        private MediaEncoder _encoder;
#endif
        private readonly HashSet<string> _sessions = new HashSet<string>();

        public static ViewRecorder Begin(string test, string path, HandClock clock)
        {
            var go = new GameObject("View Recorder");
            DontDestroyOnLoad(go);
            go.SetActive(false);
            var recorder = go.AddComponent<ViewRecorder>();
            recorder.Test = test;
            recorder._path = path;
            recorder.Clock = clock;
            recorder._texture = new RenderTexture(Width, Height, 24, RenderTextureFormat.ARGB32) { name = "View Recorder" };
            recorder._frame = new Texture2D(Width, Height, TextureFormat.RGBA32, false);
            recorder._realWas = Time.realtimeSinceStartupAsDouble;
            go.SetActive(true);
            if (!Application.isBatchMode) recorder.StartCoroutine(recorder.RenderAfterTheEyes());
            return recorder;
        }

        /// <summary>Remembers <paramref name="sessions"/> as the test's, to keep.</summary>
        public void Note(IEnumerable<string> sessions) => _sessions.UnionWith(sessions);

        private void LateUpdate()
        {
            Note(KeptSessions.OpenSessions());
            if (_failed) return;
            var started = Time.realtimeSinceStartupAsDouble;
            try
            {
                Advance(started);
                if (Application.isBatchMode) Render();
            }
            catch (Exception e)
            {
                Fail(e);
            }

            _own += Time.realtimeSinceStartupAsDouble - started;
        }

        private IEnumerator RenderAfterTheEyes()
        {
            var endOfFrame = new WaitForEndOfFrame();
            while (true)
            {
                yield return endOfFrame;
                if (_failed) continue;
                var started = Time.realtimeSinceStartupAsDouble;
                try
                {
                    Render();
                }
                catch (Exception e)
                {
                    Fail(e);
                }

                _own += Time.realtimeSinceStartupAsDouble - started;
            }
        }

        /// <summary>
        /// Stops the video where it is, with a warning, not an error, which would fail the test: the setting is there
        /// to look at a test, not to fail it.
        /// </summary>
        private void Fail(Exception e)
        {
            _failed = true;
            Debug.LogWarning("The video of the User's view stopped at " + _path + ": " + e.Message);
        }

        /// <summary>
        /// Moves the video on for the frame, holding what the User saw at the last for the time that passed.
        /// </summary>
        private void Advance(double now)
        {
            var real = now - _realWas - _own;
            _realWas = now;
            _own = 0;
            var session = 0.0;
            if (_clock != null)
            {
                session = (_clock.Elapsed - _clockWas).TotalSeconds;
                _clockWas = _clock.Elapsed;
            }

            if (!_seen) return;
            _length += Math.Min(Math.Max(real, session), KeptSessions.LongestGap);
            while (_frames < _length * Fps) Add();
        }

        private void Add()
        {
#if UNITY_EDITOR
            if (_encoder == null)
                _encoder = new MediaEncoder(_path, new VideoTrackAttributes
                {
                    frameRate = new MediaRational(Fps),
                    width = Width,
                    height = Height,
                    includeAlpha = false,
                    bitRateMode = UnityEditor.VideoBitrateMode.Medium
                });
            if (!_encoder.AddFrame(_frame)) Debug.LogWarning("A frame couldn't be added to " + _path + ".");
#endif
            _frames++;
            if (_added) return;
            _added = true;
            _lastAdded = Sample();
        }

        /// <summary>A sample of the pixels of the view last rendered.</summary>
        private int[] Sample()
        {
            var pixels = _frame.GetRawTextureData<int>();
            var sample = new int[pixels.Length / SampleEvery];
            for (var i = 0; i < sample.Length; i++) sample[i] = pixels[i * SampleEvery];
            return sample;
        }

        /// <summary>Whether the view last rendered, not yet added, differs from the last frame that was.</summary>
        private bool UnaddedAndNew()
        {
            if (!_seen || _added) return false;
            if (_lastAdded == null) return true;
            var sample = Sample();
            for (var i = 0; i < sample.Length; i++)
                if (sample[i] != _lastAdded[i])
                    return true;
            return false;
        }

        /// <summary>Renders what the User sees now, as a capture would, when the Space's rig is there.</summary>
        private void Render()
        {
            var eye = Camera.main;
            if (eye == null || eye.transform.root.name != "XR Origin") return;
            // XRI draws each ray's line just before a frame renders, which in batch mode never comes.
            BeforeRenderInBatchMode.RunOnceUnlessRunning();
            // Made once the Space's rig is there, which destroys every other camera as it's made.
            if (_camera == null)
            {
                var camera = new GameObject("View Recorder Camera");
                camera.transform.SetParent(transform, false);
                _camera = camera.AddComponent<Camera>();
            }

            _camera.CopyFrom(eye);
            _camera.enabled = false;
            _camera.stereoTargetEye = StereoTargetEyeMask.None;
            _camera.targetTexture = _texture;
            var (view, projection) = ViewCapture.LensOf(eye);
            _camera.worldToCameraMatrix = view;
            _camera.projectionMatrix = projection;
            _camera.Render();
            // A view about to be replaced before the video reached it.
            if (UnaddedAndNew())
            {
                Add();
                _length = Math.Max(_length, (double)_frames / Fps);
            }

            var active = RenderTexture.active;
            RenderTexture.active = _texture;
            _frame.ReadPixels(new Rect(0, 0, Width, Height), 0, 0, false);
            RenderTexture.active = active;
            _seen = true;
            _added = false;
        }

        /// <summary>Finishes the video, with the last frame seen, and returns the sessions the test opened.</summary>
        public IEnumerable<string> End()
        {
            try
            {
                if (!_failed)
                {
                    Advance(Time.realtimeSinceStartupAsDouble);
                    if (_seen) Add();
                }
            }
            catch (Exception e)
            {
                Fail(e);
            }
            finally
            {
#if UNITY_EDITOR
                _encoder?.Dispose();
                _encoder = null;
#endif
                if (_camera != null) _camera.targetTexture = null;
                _texture.Release();
                Destroy(_texture);
                Destroy(_frame);
                Destroy(gameObject);
            }

            return _sessions;
        }
    }
}
