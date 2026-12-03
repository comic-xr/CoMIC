using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Keeping a test's session folder, and a video of the User's view, when <c>KEEP_TEST_SESSIONS</c> names a folder
    /// (<see cref="KeptSessions"/>), and keeping nothing when it doesn't. Each test points the setting at a folder of its
    /// own, whatever the run's is, and puts it back after.
    /// </summary>
    public class KeptSessionsTests : RigFixture
    {
        private string _runsFolder;
        private string _kept;
        private FileStream _held;

        /// <summary>What a test checks once the fixture's teardown has reached past the rig's disconnecting.</summary>
        private Action _onceTheRigDisconnects;

        /// <summary>Where this fixture's tests keep sessions: a temporary folder of their own.</summary>
        private string Kept => Path.Combine(_kept,
            KeptSessions.FolderName(nameof(KeptSessionsTests), TestContext.CurrentContext.Test.Name));

        [SetUp]
        public void PointTheSettingAtAFolderOfItsOwn()
        {
            _runsFolder = KeptSessions.Folder;
            _kept = NewRecordingsFolder();
            Clock = new HandClock();
        }

        protected override void AfterTheSpaceCloses()
        {
            _held?.Dispose();
            _held = null;
            KeptSessions.Folder = _runsFolder;
            Directory.Delete(_kept, true);
            var check = _onceTheRigDisconnects;
            _onceTheRigDisconnects = null;
            check?.Invoke();
        }

        /// <summary>A file held open against every other opening, as a video player holds a video.</summary>
        private static FileStream Held(string path) =>
            new FileStream(path, FileMode.Create, FileAccess.ReadWrite, FileShare.None);

        /// <summary>Opens the fixture <c>cars</c> Space on the test clock, and returns once its session has begun.</summary>
        private IEnumerator OpenAndBegin()
        {
            yield return Open("--dataset", "cars");
            yield return WaitFor(() => Object.FindObjectOfType<ViewCapture>() != null);
            Assert.That(Object.FindObjectOfType<ViewCapture>(), Is.Not.Null, "the session didn't begin");
        }

        /// <summary>A file's size in bytes; 0 when there's none.</summary>
        private static long SizeOf(string path) => File.Exists(path) ? new FileInfo(path).Length : 0;

        [UnityTest]
        public IEnumerator WithTheSettingOn_ATestKeepsItsSessionFolder_AndA30FpsVideoOfTheView_AsLongAsTheSessionClockRan()
        {
            KeptSessions.Folder = _kept;
            var started = Time.realtimeSinceStartupAsDouble;
            yield return OpenAndBegin();
            // Facing the middle Chart past the Chart Visit threshold, so its start is captured; then a long jump.
            yield return Clock.Pass(2);
            yield return Clock.Pass(4);
            yield return CapturesSaved();
            yield return Close();
            var realTime = Time.realtimeSinceStartupAsDouble - started;

            foreach (var file in new[] { "session.json", "events.jsonl", "head.csv", "attention.jsonl",
                         "captures/V1-start.jpg", "view.mp4" })
                Assert.That(SizeOf(Path.Combine(Kept, file)), Is.GreaterThan(0), file + " in " + Kept);
            Assert.That(ReadShared(Path.Combine(Kept, "events.jsonl")), Does.Contain("\"type\":\"session_ended\""),
                "events.jsonl was kept before the session ended");

            var video = Mp4.Read(Path.Combine(Kept, "view.mp4"));
            Assert.That(video.Codec, Is.EqualTo("avc1"), "the video isn't H.264");
            Assert.That(new Vector2Int(video.Width, video.Height),
                Is.EqualTo(new Vector2Int(KeptSessions.VideoWidth, KeptSessions.VideoHeight)));
            // The 6 s the clock was moved, held, and no more than the real time the test took on top.
            Assert.That(video.Seconds, Is.GreaterThanOrEqualTo(6).And.LessThanOrEqualTo(6 + realTime + 0.1),
                "the video's length, with the test taking " + realTime + " s in real time");
            Assert.That(video.Frames / video.Seconds, Is.EqualTo(KeptSessions.FramesPerSecond).Within(0.5),
                "frames a second");
        }

        [UnityTest]
        public IEnumerator AClockSetOnSpaceLaunch_WithNoneGivenToOpen_StillTimesTheVideo()
        {
            KeptSessions.Folder = _kept;
            SpaceLaunch.Clock = Clock;
            yield return TestSpace.Open(Recordings, null, "--dataset", "cars");
            yield return WaitFor(() => Object.FindObjectOfType<ViewCapture>() != null);
            // Far longer than the test takes in real time, which is all the video would have without the clock.
            yield return Clock.Pass(8);
            yield return Clock.Pass(8);
            yield return Close();

            Assert.That(Mp4.Read(Path.Combine(Kept, "view.mp4")).Seconds, Is.GreaterThanOrEqualTo(16));
        }

        [UnityTest]
        public IEnumerator AKeptFolderThatCantBeReplaced_GetsAWarning_AndTheTestGoesOnUnrecorded()
        {
            KeptSessions.Folder = _kept;
            Directory.CreateDirectory(Kept);
            // An earlier run's video, open in a player.
            _held = Held(Path.Combine(Kept, KeptSessions.VideoFile));

            LogAssert.Expect(LogType.Warning, new Regex("won't be kept"));
            yield return OpenAndBegin();
            yield return Clock.Pass(2);

            Assert.That(KeptSessions.Recording, Is.False, "a video is recording");
        }

        [UnityTest]
        public IEnumerator ASessionThatCantBeCopied_GetsAWarning_AndTheRigStillDisconnects()
        {
            KeptSessions.Folder = _kept;
            yield return OpenAndBegin();
            yield return Clock.Pass(2);
            _held = Held(Path.Combine(Kept, "session.json"));

            // The teardown closes the Space, and copies the session, where nothing can expect a log.
            var warnings = new List<string>();
            void NoteWarning(string message, string stack, LogType type)
            {
                if (type == LogType.Warning) warnings.Add(message);
            }

            Application.logMessageReceived += NoteWarning;
            var rig = Rig;
            _onceTheRigDisconnects = () =>
            {
                Application.logMessageReceived -= NoteWarning;
                Assert.That(warnings, Has.Some.Contains("couldn't all be kept"));
                Assert.That(InputSystem.devices, Has.No.Member(rig.Headset), "the Input System wasn't given back");
            };
        }

        [UnityTest]
        public IEnumerator WithTheSettingOff_NothingIsKept_AndNothingRecords()
        {
            KeptSessions.Folder = null;
            yield return OpenAndBegin();
            yield return Clock.Pass(2);
            yield return CapturesSaved();

            Assert.That(KeptSessions.Recording, Is.False, "a video is recording");
            var sessionFolder = SessionFolder;
            yield return Close();

            Assert.That(Directory.GetFileSystemEntries(_kept), Is.Empty);
            Assert.That(Directory.GetFiles(sessionFolder, "*.mp4", SearchOption.AllDirectories), Is.Empty);
        }

        [Test]
        public void TheSetting_IsOffByDefault_AndReadFromKEEP_TEST_SESSIONS()
        {
            Assert.That(KeptSessions.FromSetting(null), Is.Null);
            Assert.That(KeptSessions.FromSetting(""), Is.Null);
            Assert.That(KeptSessions.FromSetting("  "), Is.Null);
            Assert.That(KeptSessions.FromSetting(" C:\\runs\\a "), Is.EqualTo(Path.GetFullPath("C:\\runs\\a")));
            Assert.That(KeptSessions.Variable, Is.EqualTo("KEEP_TEST_SESSIONS"));
        }

        [Test]
        public void AKeptTestsFolder_IsNamedForItsFixtureAndTest_CutTo100Characters_WithAHashOfTheWhole()
        {
            Assert.That(KeptSessions.FolderName("SpaceTests", "Good(\"cars\")"), Is.EqualTo("SpaceTests.Good(_cars_)"));

            var a = KeptSessions.FolderName("LeftEyeCheckTests", new string('a', 120) + "One");
            var b = KeptSessions.FolderName("LeftEyeCheckTests", new string('a', 120) + "Two");
            Assert.That(a, Has.Length.EqualTo(100).And.StartWith("LeftEyeCheckTests.aaaa").And.Match("~[0-9a-f]{8}$"));
            Assert.That(b, Has.Length.EqualTo(100).And.Not.EqualTo(a));
            Assert.That(KeptSessions.FolderName("LeftEyeCheckTests", new string('a', 120) + "One"), Is.EqualTo(a));
        }
    }

    /// <summary>
    /// What an MP4's boxes say of its first video track: its codec, frame size, length and number of frames.
    /// </summary>
    internal sealed class Mp4
    {
        public string Codec;
        public int Width, Height;
        public double Seconds;
        public int Frames;

        public static Mp4 Read(string path)
        {
            var bytes = File.ReadAllBytes(path);
            var mp4 = new Mp4();
            Assert.That(Find(bytes, 0, bytes.Length, "ftyp").HasValue, Is.True, path + " has no ftyp box");
            var moov = Find(bytes, 0, bytes.Length, "moov");
            Assert.That(moov.HasValue, Is.True, path + " has no moov box: it wasn't finished");
            var (mStart, mEnd) = moov.Value;
            var mvhd = Find(bytes, mStart, mEnd, "mvhd").Value.Start;
            var v1 = bytes[mvhd] == 1;
            var timescale = UInt(bytes, mvhd + (v1 ? 20 : 12));
            var duration = v1 ? (double)ULong(bytes, mvhd + 24) : UInt(bytes, mvhd + 16);
            mp4.Seconds = duration / timescale;
            var trak = Find(bytes, mStart, mEnd, "trak").Value;
            var tkhd = Find(bytes, trak.Start, trak.End, "tkhd").Value.Start;
            // After the version, flags, times, track ID and duration, reserved, layer, group, volume and matrix.
            var size = tkhd + (bytes[tkhd] == 1 ? 88 : 76);
            mp4.Width = (int)(UInt(bytes, size) >> 16);
            mp4.Height = (int)(UInt(bytes, size + 4) >> 16);
            var mdia = Find(bytes, trak.Start, trak.End, "mdia").Value;
            var minf = Find(bytes, mdia.Start, mdia.End, "minf").Value;
            var stbl = Find(bytes, minf.Start, minf.End, "stbl").Value;
            var stsd = Find(bytes, stbl.Start, stbl.End, "stsd").Value.Start;
            mp4.Codec = Encoding.ASCII.GetString(bytes, stsd + 12, 4);
            var stsz = Find(bytes, stbl.Start, stbl.End, "stsz").Value.Start;
            mp4.Frames = (int)UInt(bytes, stsz + 8);
            return mp4;
        }

        /// <summary>The contents of the first box of <paramref name="type"/> among those from start to end.</summary>
        private static (int Start, int End)? Find(byte[] bytes, int start, int end, string type)
        {
            var at = start;
            while (at + 8 <= end)
            {
                long size = UInt(bytes, at);
                var header = 8;
                if (size == 1)
                {
                    size = (long)ULong(bytes, at + 8);
                    header = 16;
                }
                else if (size == 0) size = end - at;

                if (size < header) return null;
                if (Encoding.ASCII.GetString(bytes, at + 4, 4) == type) return (at + header, (int)(at + size));
                at += (int)size;
            }

            return null;
        }

        private static uint UInt(byte[] b, int at) =>
            (uint)(b[at] << 24 | b[at + 1] << 16 | b[at + 2] << 8 | b[at + 3]);

        private static ulong ULong(byte[] b, int at) => (ulong)UInt(b, at) << 32 | UInt(b, at + 4);
    }
}
