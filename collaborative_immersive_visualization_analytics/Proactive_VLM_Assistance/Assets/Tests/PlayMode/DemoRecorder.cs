using System;
using System.IO;
using System.Text;
using NUnit.Framework;
using UnityEngine;
#if UNITY_EDITOR
using UnityEditor.Recorder;
using UnityEditor.Recorder.Encoder;
using UnityEditor.Recorder.Input;
#endif

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Records the demo's take, what the User sees, with Unity Recorder: an MP4 at <see cref="Width"/> x
    /// <see cref="Height"/> and <see cref="FramesPerSecond"/> fps, with no sound, from <see cref="Start"/> until
    /// <see cref="Stop"/>. Editor only, as Unity Recorder is.
    /// </summary>
    /// <remarks>
    /// It records the Game view. The Space destroys every camera but the head's, its View Capture's and its Chart
    /// Projections', and the last two never render to the screen, so with no headset's XR running the Game view shows
    /// the head camera's own view and nothing else: the User's first-person view, with no spectator camera. At a
    /// constant frame rate Unity Recorder moves game time on a thirtieth of a second a frame and holds the editor to 30
    /// frames a second; a frame slower than that makes the video shorter than the take, as the session's clock is real
    /// time.
    /// </remarks>
    public sealed class DemoRecorder
    {
        public const int Width = 1920;
        public const int Height = 1080;
        public const int FramesPerSecond = 30;

        /// <summary>The video's path, ending in <c>.mp4</c>.</summary>
        public string Video { get; }

#if UNITY_EDITOR
        private RecorderController _controller;
        private RecorderControllerSettings _settings;
        private MovieRecorderSettings _movie;
#endif

        private DemoRecorder(string video) => Video = video;

        /// <summary>Starts recording to <paramref name="video"/>, an <c>.mp4</c> path; fails the test if it can't.</summary>
        public static DemoRecorder Start(string video)
        {
            Assert.That(Path.GetExtension(video), Is.EqualTo(".mp4"), "the video's name");
            var recorder = new DemoRecorder(video);
#if UNITY_EDITOR
            recorder._movie = ScriptableObject.CreateInstance<MovieRecorderSettings>();
            recorder._movie.name = "Demo";
            recorder._movie.Enabled = true;
            recorder._movie.EncoderSettings = new CoreEncoderSettings
            {
                Codec = CoreEncoderSettings.OutputCodec.MP4,
                EncodingQuality = CoreEncoderSettings.VideoEncodingQuality.High,
            };
            recorder._movie.CaptureAudio = false;
            recorder._movie.ImageInputSettings = new GameViewInputSettings { OutputWidth = Width, OutputHeight = Height };
            // Unity Recorder adds the extension itself.
            recorder._movie.OutputFile = Path.ChangeExtension(video, null).Replace('\\', '/');

            recorder._settings = ScriptableObject.CreateInstance<RecorderControllerSettings>();
            recorder._settings.AddRecorderSettings(recorder._movie);
            recorder._settings.SetRecordModeToManual();
            recorder._settings.FrameRatePlayback = FrameRatePlayback.Constant;
            recorder._settings.FrameRate = FramesPerSecond;
            recorder._settings.CapFrameRate = true;

            recorder._controller = new RecorderController(recorder._settings);
            recorder._controller.PrepareRecording();
            Assert.That(recorder._controller.StartRecording(), Is.True,
                "Unity Recorder didn't start recording the take (the log says why)");
#else
            Assert.Ignore("The demo is recorded with Unity Recorder, which runs only in the editor.");
#endif
            return recorder;
        }

        /// <summary>Stops recording, which writes the video out; nothing if it already stopped.</summary>
        public void Stop()
        {
#if UNITY_EDITOR
            if (_controller == null) return;
            _controller.StopRecording();
            _controller = null;
            UnityEngine.Object.Destroy(_settings);
            UnityEngine.Object.Destroy(_movie);
#endif
        }

        // ---- Reading the video ----

        /// <summary>
        /// An MP4's length in seconds, and its first video track's frame, from its <c>moov</c> box's <c>mvhd</c> and
        /// <c>tkhd</c> boxes; fails the test when it has none, as a video not written out doesn't.
        /// </summary>
        public static (double Seconds, int Width, int Height) Probe(string path)
        {
            var bytes = File.ReadAllBytes(path);
            var moov = Box(bytes, 0, bytes.Length, "moov");
            Assert.That(moov.Start, Is.GreaterThanOrEqualTo(0), path + " has no moov box: it wasn't written out");
            var mvhd = Box(bytes, moov.Start, moov.End, "mvhd");
            Assert.That(mvhd.Start, Is.GreaterThanOrEqualTo(0), path + " has no mvhd box");
            var version = bytes[mvhd.Start];
            var at = mvhd.Start + 4 + (version == 1 ? 16 : 8);
            var timescale = BigEndian(bytes, at, 4);
            var duration = BigEndian(bytes, at + 4, version == 1 ? 8 : 4);

            var width = 0;
            var height = 0;
            for (var trak = Box(bytes, moov.Start, moov.End, "trak");
                 trak.Start >= 0;
                 trak = Box(bytes, trak.End, moov.End, "trak"))
            {
                var tkhd = Box(bytes, trak.Start, trak.End, "tkhd");
                if (tkhd.Start < 0) continue;
                // Width and height, 16.16 fixed point, end the box.
                width = (int)(BigEndian(bytes, tkhd.End - 8, 4) >> 16);
                height = (int)(BigEndian(bytes, tkhd.End - 4, 4) >> 16);
                if (width > 0 && height > 0) break;
            }

            return ((double)duration / timescale, width, height);
        }

        /// <summary>
        /// Where the contents of the first box of <paramref name="type"/> between <paramref name="from"/> and
        /// <paramref name="to"/> start and end; -1s for none.
        /// </summary>
        private static (int Start, int End) Box(byte[] bytes, int from, int to, string type)
        {
            for (var at = from; at + 8 <= to;)
            {
                var size = (long)BigEndian(bytes, at, 4);
                var header = 8;
                if (size == 1)
                {
                    size = (long)BigEndian(bytes, at + 8, 8);
                    header = 16;
                }
                else if (size == 0) size = to - at;

                if (size < header || at + size > to) break;
                if (Encoding.ASCII.GetString(bytes, at + 4, 4) == type) return (at + header, (int)(at + size));
                at += (int)size;
            }

            return (-1, -1);
        }

        private static ulong BigEndian(byte[] bytes, int at, int length)
        {
            ulong value = 0;
            for (var i = 0; i < length; i++) value = (value << 8) | bytes[at + i];
            return value;
        }
    }
}
