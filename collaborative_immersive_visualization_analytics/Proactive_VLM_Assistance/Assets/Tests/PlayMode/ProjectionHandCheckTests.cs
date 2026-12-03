using System.Collections;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The Chart Projections a Help-Needed Moment carries under <c>--condition proactive</c>, on the simulated rig and
    /// the test clock against a <see cref="FakeSidecar"/> that stays silent: the faced Chart's front and side, rendered
    /// for the agent alone, saved before the moment is posted, and kept for the session.
    /// </summary>
    /// <remarks>
    /// In the <c>cars</c> Space the User starts facing the middle Chart, <c>C2</c>. Its Chart Visit starts at 1.5 s, an
    /// action, so with nothing more done the moment <c>H1</c> falls due at 4.5 s.
    /// </remarks>
    public class ProjectionHandCheckTests : RigFixture
    {
        private FakeSidecar _sidecar;

        [SetUp]
        public void StartTheTestClockAndTheSidecar()
        {
            Clock = new HandClock();
            _sidecar = FakeSidecar.AsUnderProactive(moment => (null, "model_silent"), Clock);
        }

        protected override void AfterTheSpaceCloses()
        {
            _sidecar?.Dispose();
            _sidecar = null;
        }

        private static GameObject Middle => ChartsLeftToRight()[1];
        private static GameObject Left => ChartsLeftToRight()[0];

        private IEnumerator OpenUnderProactive()
        {
            yield return Open("--dataset", "cars", "--condition", "proactive", "--sidecar", _sidecar.Url);
            yield return WaitFor(() => Events().OfType<ChartFaced>().Any());
        }

        /// <summary>Holds still until <c>H1</c> has fallen due, and waits for its post.</summary>
        private IEnumerator TheFirstMomentPosted()
        {
            yield return Clock.Pass(2);
            yield return Clock.Pass(3);
            yield return WaitFor(() => _sidecar.Moments.Length > 0);
            Assert.That(_sidecar.Moments, Is.Not.Empty, "no moment posted; the session logged:\n" + string.Join("\n",
                Events().Where(e => !(e is HeadSampled)).Select(e => e.ToJsonLine())));
        }

        /// <summary>
        /// How many of an image's pixels are of a magenta hue, however lit: red and blue both well above green, as no
        /// other colour in the <c>cars</c> Space is.
        /// </summary>
        private static int Magenta(CapturePixels image)
        {
            var count = 0;
            for (var y = 0; y < image.Height; y++)
            for (var x = 0; x < image.Width; x++)
            {
                var p = image.At(x, y);
                if (p.r > p.g + 60 && p.b > p.g + 60) count++;
            }

            return count;
        }

        private ProjectionTaken[] Taken() => Events().OfType<ProjectionTaken>().ToArray();

        private string PathOf(string file) => Path.Combine(SessionFolder, file);

        [UnityTest]
        public IEnumerator AMoment_RendersTheFacedChartsFrontAndSide_ForTheAgentAlone_AndPostsThemSaved()
        {
            yield return OpenUnderProactive();
            yield return TheFirstMomentPosted();

            var posted = _sidecar.Received.Single(r => r.Path == "/moment");
            Assert.That(posted.ProjectionsSavedFirst, Is.True, "the moment came before its projections were saved");
            Assert.That(FakeSidecar.Member(posted.Body, "captures"), Does.EndWith(
                "\"projections\":[{\"chart\":\"C2\",\"side\":\"front\",\"file\":\"projections/C2-front.jpg\"}," +
                "{\"chart\":\"C2\",\"side\":\"side\",\"file\":\"projections/C2-side.jpg\"}]}"));

            Assert.That(Taken().Select(t => (t.File, t.Chart, t.Side)), Is.EqualTo(new[]
            {
                ("projections/C2-front.jpg", Middle.name, ProjectionSide.Front),
                ("projections/C2-side.jpg", Middle.name, ProjectionSide.Side),
            }));
            var projections = Object.FindObjectOfType<ChartProjections>();
            foreach (var side in new[] { ProjectionSide.Front, ProjectionSide.Side })
            {
                var image = CapturePixels.Load(PathOf(new ChartProjection("C2", side).File));
                Assert.That(new Vector2Int(image.Width, image.Height), Is.EqualTo(projections.ImageSize("C2", side)));
                Assert.That(Mathf.Max(image.Width, image.Height), Is.EqualTo(ChartProjections.LongSide));
            }

            // Never for the User: its camera renders only when asked, into an image of its own, never to an eye.
            var camera = projections.GetComponent<Camera>();
            Assert.That((camera.enabled, camera.targetTexture, camera.stereoTargetEye),
                Is.EqualTo((false, (RenderTexture)null, StereoTargetEyeMask.None)));
        }

        [UnityTest]
        public IEnumerator AChartsProjections_AreKeptForTheSession_SoALaterMomentOnItRendersNoneAgain()
        {
            yield return OpenUnderProactive();
            yield return TheFirstMomentPosted();
            // A pause wakes the model once, so the next moment needs an action and another pause.
            yield return Dwell(Hand.Right, Middle, 3);
            yield return Clock.Pass(3.5);
            yield return WaitFor(() => _sidecar.Moments.Length > 1);

            Assert.That(_sidecar.Moments, Has.Length.GreaterThan(1), "no second moment posted");
            Assert.That(FakeSidecar.Member(_sidecar.Moments[1], "captures"),
                Does.Contain("projections/C2-front.jpg").And.Contain("projections/C2-side.jpg"));
            Assert.That(_sidecar.Received.Where(r => r.Path == "/moment").Select(r => r.ProjectionsSavedFirst),
                Has.All.True);
            Assert.That(Taken(), Has.Length.EqualTo(2), "a projection rendered again");
        }

        [UnityTest]
        public IEnumerator AProjectionThatFailedToSave_IsRenderedAgain_AtTheNextMomentOnItsChart()
        {
            yield return OpenUnderProactive();
            // A directory where the front projection's JPEG goes, so writing it throws.
            var front = PathOf("projections/C2-front.jpg");
            Directory.CreateDirectory(front);
            LogAssert.Expect(LogType.Error, new Regex("The Chart Projection .*C2-front\\.jpg could not be saved"));
            yield return TheFirstMomentPosted();

            Directory.Delete(front);
            yield return Dwell(Hand.Right, Middle, 3);
            yield return Clock.Pass(3.5);
            yield return WaitFor(() => _sidecar.Moments.Length > 1);

            Assert.That(_sidecar.Moments, Has.Length.GreaterThan(1), "no second moment posted");
            Assert.That(FakeSidecar.Member(_sidecar.Moments[1], "captures"), Does.Contain("projections/C2-front.jpg"));
            Assert.That(File.Exists(front), Is.True, "the front projection's JPEG");
            Assert.That(_sidecar.Received.Where(r => r.Path == "/moment").ElementAt(1).ProjectionsSavedFirst, Is.True,
                "the second moment came before its projections were saved");
            Assert.That(Taken().Select(t => t.File), Is.EqualTo(new[]
            {
                "projections/C2-front.jpg", "projections/C2-side.jpg", "projections/C2-front.jpg",
            }), "only the front, which failed, rendered again");
        }

        [UnityTest]
        public IEnumerator AProjection_ShowsItsChart_ButNotANeighbourStandingInItsLineOfSight()
        {
            yield return OpenUnderProactive();
            // The left Chart, its Marks magenta, stood square behind the middle one, a little way off: in the line the
            // front projection looks along, where its Marks would show between the middle Chart's. The User looks
            // straight at the middle of the middle Chart, so still faces it, the nearer of the two in line.
            yield return Rig.LookAt(MiddleOfChart(Middle));
            var neighbour = Left;
            var (min, max) = HeadTracker.Box(Middle);
            var (nMin, nMax) = HeadTracker.Box(neighbour);
            var turn = Middle.transform.rotation;
            var where = Middle.transform.position + turn *
                new Vector3((min.x + max.x) / 2, (min.y + max.y) / 2, max.z + 0.15f + (nMax.z - nMin.z) / 2);
            neighbour.transform.SetPositionAndRotation(where - turn * ((nMin + nMax) / 2), turn);
            var magenta = new Color32(255, 0, 255, 255);
            var marks = Enumerable.Range(0, Dxr.Charts.MarkCount(neighbour))
                .Select(row => Dxr.Charts.MarkFor(neighbour, row)).ToArray();
            foreach (var mark in marks) mark.GetComponent<Renderer>().material.color = magenta;

            yield return TheFirstMomentPosted();

            var frame = Object.FindObjectOfType<ChartProjections>().FrameMatrix("C2", ProjectionSide.Front);
            var inFrame = marks.Select(m => frame.MultiplyPoint(MiddleOf(m)))
                .Where(p => Mathf.Abs(p.x) < 1 && Mathf.Abs(p.y) < 1).ToArray();
            Assert.That(inFrame, Has.Length.GreaterThan(marks.Length / 2),
                "the neighbour's Marks fall across the front projection's frame");
            Assert.That(inFrame.Select(p => p.z), Has.All.GreaterThan(1), "and further than its far plane");

            var front = CapturePixels.Load(PathOf("projections/C2-front.jpg"));
            Assert.That(Magenta(front), Is.Zero, "pixels of the neighbour's Marks in the projection");
            var drawn = front.Width * front.Height -
                        front.Count(CapturePixels.Background, new Rect(0, 0, front.Width, front.Height));
            Assert.That(drawn, Is.GreaterThan(front.Width * front.Height / 200), "pixels of the Chart itself");
            // The probe can see the neighbour: the User's view, in perspective, shows it behind the middle Chart.
            Assert.That(Magenta(CapturePixels.Load(PathOf("captures/H1.jpg"))), Is.GreaterThan(0),
                "pixels of the neighbour's Marks in the User's view");
        }
    }
}
