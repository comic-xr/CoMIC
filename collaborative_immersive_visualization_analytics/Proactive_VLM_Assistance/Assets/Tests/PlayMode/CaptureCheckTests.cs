using System;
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
    /// The Quest 2 hand checks of the captures of the User's view (#53), run on the simulated rig with the test clock:
    /// which moments are captured, as what, and what each capture shows, found by projecting what the test knows is in
    /// the Space into the capture's frame and probing its pixels there (<see cref="CaptureFrame"/>,
    /// <see cref="CapturePixels"/>). They render, so they can't run with <c>-nographics</c>.
    /// </summary>
    public class CaptureCheckTests : RigFixture
    {
        /// <summary>The least dark pixels a tooltip's text puts in the box around it, in a capture.</summary>
        private const int TooltipTextPixels = 40;

        /// <summary>The asymmetric marker's colour: a pure green, which no Mark, text or ray in the Space is.</summary>
        private static readonly Color32 MarkerColour = new Color32(0, 255, 0, 255);

        private BeforeRenderInBatchMode _beforeRender;

        [SetUp]
        public void StartTheTestClock_AndDrawTheRaysInBatchMode()
        {
            Clock = new HandClock();
            _beforeRender = BeforeRenderInBatchMode.Begin();
        }

        protected override void AfterTheSpaceCloses()
        {
            if (_beforeRender != null) _beforeRender.End();
        }

        /// <summary>Opens the fixture Space on the test clock, and returns once its session has begun.</summary>
        private IEnumerator OpenAndBegin(params string[] args)
        {
            yield return Open(args);
            yield return WaitFor(() => Object.FindObjectOfType<ViewCapture>() != null);
            Assert.That(Object.FindObjectOfType<ViewCapture>(), Is.Not.Null, "the session didn't begin");
            yield return null;
        }

        /// <summary>Each <c>capture_taken</c> so far, as its <c>file</c>, <c>chart_visit</c> and <c>dwell</c>.</summary>
        private string[] CapturesTaken() => Events().OfType<CaptureTaken>()
            .Select(c => c.File + " " + (c.ChartVisit ?? "null") + " " + (c.Dwell ?? "null")).ToArray();

        /// <summary>The JPEGs in the session's <c>captures/</c>, by name.</summary>
        private string[] CaptureFiles() => Directory.GetFiles(Path.Combine(SessionFolder, "captures"))
            .Select(Path.GetFileName).OrderBy(f => f, StringComparer.Ordinal).ToArray();

        /// <summary>Waits for the capture logged as <paramref name="file"/> to be saved, and reads it.</summary>
        private IEnumerator Load(string file, Action<CapturePixels> read)
        {
            yield return Captures.Saved(file);
            read(CapturePixels.Load(Path.Combine(SessionFolder, file)));
        }

        /// <summary>A point above a Chart where nothing is, for a ray to point at after it leaves a Mark.</summary>
        internal static Vector3 AboveChart(GameObject chart)
        {
            var bounds = BoundsOf(chart);
            return new Vector3(bounds.center.x, bounds.max.y + 0.3f, bounds.center.z);
        }

        /// <summary>The text of the tooltip a Chart shows; fails the test when it shows none.</summary>
        private static Renderer Tooltip(GameObject chart)
        {
            var shown = chart.GetComponentsInChildren<TextMesh>().Where(t => t.GetComponent("Tooltip") != null)
                .ToArray();
            Assert.That(shown, Has.Length.EqualTo(1), chart.name + "'s tooltip");
            return shown[0].GetComponent<Renderer>();
        }

        private static Vector3 HandPosition(Hand hand) => GameObject.Find(hand + "Hand Controller").transform.position;

        /// <summary>
        /// What a capture taken now should show of a ray resting on a Mark and its Chart's tooltip: the box around the
        /// tooltip's text, and points along the ray's last stretch before the Mark, in the frame.
        /// </summary>
        internal static (Rect Tooltip, Vector2[] Ray) RayOnMark(CaptureFrame frame, GameObject chart, Hand hand,
            GameObject mark)
        {
            var ray = frame.Along(HandPosition(hand), MiddleOf(mark), 0.5f, 0.9f);
            Assert.That(ray, Has.Length.GreaterThan(5), "too little of the ray to the Mark is in the frame");
            return (frame.Around(Tooltip(chart)), ray);
        }

        /// <summary>Points along the ray from a hand toward a point it's aimed at, in the frame.</summary>
        private static Vector2[] RayTo(CaptureFrame frame, Hand hand, Vector3 point)
        {
            var ray = frame.Along(HandPosition(hand), point, 0.4f, 0.9f);
            Assert.That(ray, Has.Length.GreaterThan(5), "too little of the ray to " + point + " is in the frame");
            return ray;
        }

        private static void AssertShowsTooltipAndBlueRay(CapturePixels capture, (Rect Tooltip, Vector2[] Ray) expected)
        {
            Assert.That(capture.Count(CapturePixels.Text, expected.Tooltip), Is.GreaterThanOrEqualTo(TooltipTextPixels),
                capture + " shows no tooltip text in " + expected.Tooltip);
            Assert.That(capture.ShareOfLine(CapturePixels.RayOverMark, expected.Ray), Is.GreaterThanOrEqualTo(0.8f),
                capture + " shows no blue ray to the Mark");
            Assert.That(capture.ShareOfLine(CapturePixels.RayOverNothing, expected.Ray), Is.LessThan(0.2f),
                capture + " shows the ray to the Mark red");
        }

        /// <summary>Rests <paramref name="hand"/>'s ray on a Mark for some seconds, then moves it off, above the Chart.</summary>
        private IEnumerator Dwell(Hand hand, GameObject chart, GameObject mark, double seconds)
        {
            yield return Rig.AimRay(hand, MiddleOf(mark));
            yield return Clock.Pass(seconds);
            yield return Rig.AimRay(hand, AboveChart(chart));
            // Past the flicker gap, so the Dwell is written.
            yield return Clock.Pass(PastTheFlickerGap);
        }

        /// <summary>Faces the middle Chart for 2 s, so its Chart Visit, V1, has started.</summary>
        private IEnumerator VisitTheMiddleChart()
        {
            yield return Rig.LookAt(MiddleOfChart(ChartsLeftToRight()[1]));
            yield return Clock.Pass(2);
        }

        [UnityTest]
        public IEnumerator FacingAChartAbout2s_WritesItsVisitsStartCapture_LoggedAsCaptureTaken()
        {
            yield return OpenAndBegin("--dataset", "cars");

            yield return VisitTheMiddleChart();

            Assert.That(CapturesTaken(), Is.EqualTo(new[] { "captures/V1-start.jpg V1 null" }));
            CapturePixels capture = null;
            yield return Load("captures/V1-start.jpg", c => capture = c);
            Assert.That((capture.Width, capture.Height), Is.EqualTo((ViewCapture.Width, ViewCapture.Height)));
        }

        [UnityTest]
        public IEnumerator ACapture_IsUpright_AndNotMirrored()
        {
            yield return OpenAndBegin("--dataset", "cars");
            yield return Rig.LookAt(MiddleOfChart(ChartsLeftToRight()[1]));
            // A green block up and to the left of where the User looks, nearer than the Charts, with nothing like it
            // anywhere else in the frame.
            var head = Camera.main.transform;
            var marker = GameObject.CreatePrimitive(PrimitiveType.Cube);
            Object.DestroyImmediate(marker.GetComponent<Collider>());
            marker.transform.position = head.position + head.forward * 1.2f - head.right * 0.45f + head.up * 0.2f;
            marker.transform.rotation = head.rotation;
            marker.transform.localScale = Vector3.one * 0.12f;
            marker.GetComponent<Renderer>().material = new Material(Shader.Find("Unlit/Color")) { color = MarkerColour };
            var at = CaptureFrame.Now().InFrame(marker.transform.position, "the marker");
            Assert.That(at.x, Is.LessThan(ViewCapture.Width / 2f), "the marker is left of the middle");
            Assert.That(at.y, Is.LessThan(ViewCapture.Height / 2f), "the marker is above the middle");

            yield return Clock.Pass(2);
            CapturePixels capture = null;
            yield return Load("captures/V1-start.jpg", c => capture = c);

            Assert.That(capture.Shows(MarkerColour, at), Is.True, "the marker isn't where it should be in " + capture);
            var mirrored = new Vector2(ViewCapture.Width - at.x, at.y);
            var flipped = new Vector2(at.x, ViewCapture.Height - at.y);
            var turned = new Vector2(ViewCapture.Width - at.x, ViewCapture.Height - at.y);
            Assert.That(capture.Shows(MarkerColour, mirrored), Is.False, "the capture is mirrored");
            Assert.That(capture.Shows(MarkerColour, flipped), Is.False, "the capture is upside down");
            Assert.That(capture.Shows(MarkerColour, turned), Is.False, "the capture is turned half round");
        }

        [UnityTest]
        public IEnumerator TurningToAChart_WithARayAlreadyOnOneOfItsMarks_StartsTheVisitWithACaptureOfTheTooltipAndBlueRay()
        {
            yield return OpenAndBegin("--dataset", "cars");
            yield return VisitTheMiddleChart();
            var chart = ChartsLeftToRight()[2];
            var mark = Dxr.Charts.MarkFor(chart, 2);
            yield return Rig.AimRay(Hand.Right, MiddleOf(mark));

            yield return Rig.LookAt(MiddleOfChart(chart));
            var expected = RayOnMark(CaptureFrame.Now(), chart, Hand.Right, mark);
            yield return Clock.Pass(2);

            Assert.That(CapturesTaken(), Does.Contain("captures/V2-start.jpg V2 null"));
            CapturePixels capture = null;
            yield return Load("captures/V2-start.jpg", c => capture = c);
            AssertShowsTooltipAndBlueRay(capture, expected);
        }

        [UnityTest]
        public IEnumerator ADwellOfAbout2s_IsCapturedAsItWas0Point8sIn_NotWhereTheRayPointedAfterwards()
        {
            yield return OpenAndBegin("--dataset", "cars");
            yield return VisitTheMiddleChart();
            var chart = ChartsLeftToRight()[1];
            var mark = Dxr.Charts.MarkFor(chart, 2);
            yield return Rig.AimRay(Hand.Right, MiddleOf(mark));
            var frame = CaptureFrame.Now();
            var expected = RayOnMark(frame, chart, Hand.Right, mark);
            var afterwards = RayTo(frame, Hand.Right, AboveChart(chart));

            yield return Clock.Pass(2);
            yield return Rig.AimRay(Hand.Right, AboveChart(chart));
            yield return Clock.Pass(PastTheFlickerGap);

            Assert.That(CapturesTaken(),
                Is.EqualTo(new[] { "captures/V1-start.jpg V1 null", "captures/V1-D1.jpg V1 D1" }));
            CapturePixels capture = null;
            yield return Load("captures/V1-D1.jpg", c => capture = c);
            AssertShowsTooltipAndBlueRay(capture, expected);
            Assert.That(capture.ShareOfLine(CapturePixels.RayOverNothing, afterwards), Is.EqualTo(0),
                capture + " shows the red ray where it pointed after the Dwell");
            // The probe would have seen the red ray, had it been there: a capture now shows it, and no tooltip.
            Object.FindObjectOfType<ViewCapture>().Take("captures/now.jpg");
            CapturePixels now = null;
            yield return Load("captures/now.jpg", c => now = c);
            Assert.That(now.ShareOfLine(CapturePixels.RayOverNothing, afterwards), Is.GreaterThanOrEqualTo(0.8f),
                "a capture after the Dwell shows no red ray");
            Assert.That(now.Count(CapturePixels.Text, expected.Tooltip), Is.LessThan(TooltipTextPixels / 4),
                "a capture after the Dwell still shows the tooltip");
        }

        [UnityTest]
        public IEnumerator AFlickAcrossAMark_IsNotCaptured_AndDwellsOfDifferentLengths_EachGetTheirOwnShowingTheirTooltip()
        {
            yield return OpenAndBegin("--dataset", "cars");
            yield return VisitTheMiddleChart();
            var chart = ChartsLeftToRight()[1];

            yield return Dwell(Hand.Right, chart, Dxr.Charts.MarkFor(chart, 1), 0.3);

            Assert.That(CapturesTaken(), Is.EqualTo(new[] { "captures/V1-start.jpg V1 null" }));
            yield return Captures.Saved("captures/V1-start.jpg");
            Assert.That(CaptureFiles(), Is.EqualTo(new[] { "V1-start.jpg" }));

            var expected = new (Rect Tooltip, Vector2[] Ray)[2];
            var marks = new[] { Dxr.Charts.MarkFor(chart, 3), Dxr.Charts.MarkFor(chart, 5) };
            var seconds = new[] { 1.0, 2.5 };
            for (var i = 0; i < 2; i++)
            {
                yield return Rig.AimRay(Hand.Right, MiddleOf(marks[i]));
                expected[i] = RayOnMark(CaptureFrame.Now(), chart, Hand.Right, marks[i]);
                yield return Clock.Pass(seconds[i]);
                yield return Rig.AimRay(Hand.Right, AboveChart(chart));
                yield return Clock.Pass(PastTheFlickerGap);
            }

            Assert.That(CapturesTaken(), Is.EqualTo(new[]
            {
                "captures/V1-start.jpg V1 null", "captures/V1-D1.jpg V1 D1", "captures/V1-D2.jpg V1 D2",
            }));
            for (var i = 0; i < 2; i++)
            {
                CapturePixels capture = null;
                yield return Load("captures/V1-D" + (i + 1) + ".jpg", c => capture = c);
                AssertShowsTooltipAndBlueRay(capture, expected[i]);
            }
        }

        [UnityTest]
        public IEnumerator OnTurning_AVisitsRecord_NamesItsLongestDwellsCapture_OrItsStartsWithNoDwell()
        {
            yield return OpenAndBegin("--dataset", "cars");
            yield return VisitTheMiddleChart();
            var chart = ChartsLeftToRight()[1];
            yield return Dwell(Hand.Right, chart, Dxr.Charts.MarkFor(chart, 1), 1.0);
            yield return Dwell(Hand.Right, chart, Dxr.Charts.MarkFor(chart, 3), 2.5);
            yield return Dwell(Hand.Right, chart, Dxr.Charts.MarkFor(chart, 5), 1.2);

            yield return Rig.LookAt(MiddleOfChart(ChartsLeftToRight()[2]));
            yield return Clock.Pass(2);
            // Down at the floor, facing no Chart, which ends the second Visit.
            yield return Rig.LookAt(Camera.main.transform.position + new Vector3(0, -1.5f, 0.3f));
            yield return Clock.Pass(0.1);

            var visits = Lines("attention.jsonl").Where(l => l.StartsWith("{\"type\":\"chart_visit\""))
                .Select(l => Regex.Match(l, "\"id\":\"(V[0-9]+)\".*\"capture\":(null|\"[^\"]*\")"))
                .Select(m => m.Groups[1].Value + " " + m.Groups[2].Value);
            Assert.That(visits, Is.EqualTo(new[]
                { "V1 \"captures/V1-D2.jpg\"", "V2 \"captures/V2-start.jpg\"" }));
        }

        [UnityTest]
        public IEnumerator ADwellHeldAcrossATurn_IsStillCaptured_NamedForTheFirstVisit_ShowingItsTooltipOnTheFirstChart()
        {
            yield return OpenAndBegin("--dataset", "cars");
            yield return VisitTheMiddleChart();
            var chart = ChartsLeftToRight()[1];
            var mark = Dxr.Charts.MarkFor(chart, 2);
            yield return Rig.AimRay(Hand.Right, MiddleOf(mark));
            var expected = RayOnMark(CaptureFrame.Now(), chart, Hand.Right, mark);
            yield return Clock.Pass(1);

            yield return Rig.LookAt(MiddleOfChart(ChartsLeftToRight()[2]));
            yield return Clock.Pass(2);
            yield return Rig.AimRay(Hand.Right, AboveChart(chart));
            yield return Clock.Pass(PastTheFlickerGap);

            Assert.That(CapturesTaken(), Does.Contain("captures/V1-D1.jpg V1 D1"));
            CapturePixels capture = null;
            yield return Load("captures/V1-D1.jpg", c => capture = c);
            AssertShowsTooltipAndBlueRay(capture, expected);
        }

        [UnityTest]
        public IEnumerator ADwellWhileFacingNoChart_IsCapturedUnderItsOwnName_InNoVisit()
        {
            yield return OpenAndBegin("--dataset", "cars");
            yield return Rig.LookAt(Camera.main.transform.position + new Vector3(0, -1.5f, 0.3f));
            var chart = ChartsLeftToRight()[1];

            yield return Dwell(Hand.Right, chart, Dxr.Charts.MarkFor(chart, 2), 2);

            Assert.That(CapturesTaken(), Is.EqualTo(new[] { "captures/D1.jpg null D1" }));
            yield return Captures.Saved("captures/D1.jpg");
            Assert.That(CaptureFiles(), Is.EqualTo(new[] { "D1.jpg" }));
        }

        [UnityTest]
        public IEnumerator EachRay_IsCapturedBlueOverAMark_AndRedOverNothing()
        {
            yield return OpenAndBegin("--dataset", "cars");
            yield return VisitTheMiddleChart();
            var chart = ChartsLeftToRight()[1];
            var mark = MarkOn(chart, 2);
            var view = Object.FindObjectOfType<ViewCapture>();

            foreach (var hand in new[] { Hand.Left, Hand.Right })
            {
                yield return Rig.AimRay(hand, mark);
                var overMark = RayTo(CaptureFrame.Now(), hand, mark);
                var overMarkFile = "captures/" + hand + "-over-a-mark.jpg";
                view.Take(overMarkFile);
                yield return Rig.AimRay(hand, AboveChart(chart));
                var overNothing = RayTo(CaptureFrame.Now(), hand, AboveChart(chart));
                var overNothingFile = "captures/" + hand + "-over-nothing.jpg";
                view.Take(overNothingFile);
                yield return Rig.AimAtNothing(hand);

                CapturePixels blue = null, red = null;
                yield return Load(overMarkFile, c => blue = c);
                yield return Load(overNothingFile, c => red = c);
                Assert.That(blue.ShareOfLine(CapturePixels.RayOverMark, overMark), Is.GreaterThanOrEqualTo(0.8f),
                    blue + " shows no blue ray over the Mark");
                Assert.That(blue.ShareOfLine(CapturePixels.RayOverNothing, overMark), Is.LessThan(0.2f),
                    blue + " shows the ray over the Mark red");
                Assert.That(red.ShareOfLine(CapturePixels.RayOverNothing, overNothing), Is.GreaterThanOrEqualTo(0.8f),
                    red + " shows no red ray over nothing");
                Assert.That(red.ShareOfLine(CapturePixels.RayOverMark, overNothing), Is.LessThan(0.2f),
                    red + " shows the ray over nothing blue");
            }
        }
    }
}
