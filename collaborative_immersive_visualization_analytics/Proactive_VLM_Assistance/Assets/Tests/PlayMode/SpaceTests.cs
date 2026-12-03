using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using UnityEngine.XR.Interaction.Toolkit;
using static ProactiveVLM.Tests.TestSpace;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Launching the Space scene against the fixture Spec folders and checking what the user would see: which
    /// DXR Charts stand in the Space, left to right, or the error text.
    /// </summary>
    public class SpaceTests
    {
        /// <summary>
        /// This test's own temporary folder. Session folders go in its <c>default</c> folder unless a test gives
        /// <c>--recordings</c>, so tests never write to the real <c>Recordings/</c>.
        /// </summary>
        private string _testFolder;

        private string DefaultRecordings => Path.Combine(_testFolder, "default");

        [SetUp]
        public void MakeTestFolder()
        {
            _testFolder = TestSpace.NewRecordingsFolder();
        }

        [UnityTearDown]
        public IEnumerator RestoreLaunch_AndDeleteTheTestFolder()
        {
            yield return Close();
            Directory.Delete(_testFolder, true);
        }

        private IEnumerator Launch(params string[] args)
        {
            SpaceLaunch.DefaultRecordings = DefaultRecordings;
            return Open(null, null, args);
        }

        private static string[] ShownText() =>
            Object.FindObjectsOfType<TextMesh>().Select(t => t.text.Replace('\n', ' ')).ToArray();

        /// <summary>A colour written as RGB components, so a failing assertion reads as numbers.</summary>
        private static Vector3 Rgb(Color c) => new Vector3(c.r, c.g, c.b);

        [UnityTest]
        public IEnumerator AnySpace_OpensOnANearWhiteBackground()
        {
            yield return Launch("--dataset", "cars");

            var camera = Camera.main;
            Assert.That(camera.clearFlags, Is.EqualTo(CameraClearFlags.SolidColor));
            Assert.That(Vector3.Distance(Rgb(camera.backgroundColor), new Vector3(0.94f, 0.94f, 0.95f)),
                Is.LessThan(0.005f), "background " + Rgb(camera.backgroundColor));
        }

        [UnityTest]
        public IEnumerator GoodSpace_OpensOneChartPerSpec_InFilenameOrder_WithTheGUIOff()
        {
            var specFolder = Path.Combine(SpecsRoot, "cars");
            var specsBefore = Directory.GetFiles(specFolder).ToDictionary(p => p, File.ReadAllText);

            yield return Launch("--dataset", "cars");

            var charts = ChartsLeftToRight();
            Assert.That(charts.Select(c => c.name),
                Is.EqualTo(new[] { "01-horsepower-mpg.json", "02-cylinders-horsepower.json", "10-displacement-3d.json" }));
            foreach (var chart in charts)
                Assert.That(chart.transform.Find("DxRGUI").gameObject.activeSelf, Is.False, chart.name + "'s GUI");
            foreach (var spec in specsBefore)
                Assert.That(File.ReadAllText(spec.Key), Is.EqualTo(spec.Value), spec.Key + " was rewritten");
            Assert.That(Directory.GetFiles(specFolder), Is.EquivalentTo(specsBefore.Keys));
        }

        /// <summary>The corners of everything a Chart draws, in the Space.</summary>
        private static Vector3[] DrawnCorners(GameObject chart) =>
            chart.GetComponentsInChildren<Renderer>().SelectMany(r =>
            {
                var b = r.localBounds;
                return new[] { -1, 1 }.SelectMany(x => new[] { -1, 1 }.SelectMany(y => new[] { -1, 1 }.Select(z =>
                    r.transform.TransformPoint(b.center + Vector3.Scale(b.extents, new Vector3(x, y, z))))));
            }).ToArray();

        /// <summary>How far round from straight ahead a point in the Space is, seen from above the user.</summary>
        private static float Bearing(Vector3 point) => Mathf.Atan2(point.x, point.z) * Mathf.Rad2Deg;

        [UnityTest]
        public IEnumerator GoodSpace_ChartsStandOnTheArc_EachFacingTheUser()
        {
            yield return Launch("--dataset", "cars");

            foreach (var chart in ChartsLeftToRight())
            {
                // The middle of the Chart's front, measured in the Chart's own frame.
                var t = chart.transform;
                var local = DrawnCorners(chart).Select(t.InverseTransformPoint).ToArray();
                var front = t.TransformPoint(new Vector3(
                    (local.Min(p => p.x) + local.Max(p => p.x)) / 2, 0f, local.Min(p => p.z)));
                var outward = new Vector3(front.x, 0f, front.z);

                Assert.That(outward.magnitude, Is.EqualTo(ChartArranger.MinRadius).Within(0.01f),
                    chart.name + "'s distance");
                Assert.That(Vector3.Angle(t.forward, outward), Is.LessThan(0.5f),
                    chart.name + " doesn't face the user");
            }
        }

        [UnityTest]
        public IEnumerator GoodSpace_NoTwoChartsOverlap_AndNoneStandsBehindTheUser()
        {
            yield return Launch("--dataset", "cars");

            // Seen from the user, each Chart spans a range of directions; neighbours' ranges must not meet.
            var spans = ChartsLeftToRight().Select(c =>
            {
                var bearings = DrawnCorners(c).Select(Bearing).ToArray();
                return (name: c.name, from: bearings.Min(), to: bearings.Max());
            }).ToArray();

            Assert.That(spans.Length, Is.EqualTo(3));
            Assert.That(spans.First().from, Is.GreaterThan(-90f), spans.First().name + " stands behind");
            Assert.That(spans.Last().to, Is.LessThan(90f), spans.Last().name + " stands behind");
            for (var i = 1; i < spans.Length; i++)
                Assert.That(spans[i].from, Is.GreaterThan(spans[i - 1].to),
                    spans[i - 1].name + " overlaps " + spans[i].name);
        }

        [UnityTest]
        public IEnumerator SpecTheChecksReject_OpensNoChart_AndShowsTheError()
        {
            // 01-mpg-cylinders.json is fine on its own, but one bad Spec keeps the whole Space closed.
            const string error = "02-horsepower-mpg.json: Horsepower is blank on line 4 of cars-blank.csv";
            LogAssert.Expect(LogType.Error, error);

            yield return Launch("--dataset", "cars-blank");

            Assert.That(ChartsLeftToRight(), Is.Empty);
            Assert.That(ShownText(), Does.Contain(error));
        }

        /// <summary>The Space error's colour must read against the near-white background: dark red, #B02020.</summary>
        private static void AssertTheErrorIsDarkRed()
        {
            var shown = Object.FindObjectsOfType<TextMesh>();
            Assert.That(shown, Is.Not.Empty, "no error shown");
            foreach (var text in shown)
                Assert.That(Vector3.Distance(Rgb(text.color), new Vector3(0xB0, 0x20, 0x20) / 255f), Is.LessThan(0.005f),
                    "error colour " + Rgb(text.color));
        }

        [UnityTest]
        public IEnumerator SpecTheChecksReject_ShowsTheErrorInDarkRed()
        {
            LogAssert.Expect(LogType.Error, "02-horsepower-mpg.json: Horsepower is blank on line 4 of cars-blank.csv");

            yield return Launch("--dataset", "cars-blank");

            AssertTheErrorIsDarkRed();
        }

        [UnityTest]
        public IEnumerator SpecDxrRejects_ShowsTheErrorInDarkRed()
        {
            LogAssert.Expect(LogType.Exception, "Exception: Cannot load mark pyramid");
            LogAssert.Expect(LogType.Error, "02-pyramid.json: Cannot load mark pyramid");

            yield return Launch("--dataset", "unknown-mark");

            AssertTheErrorIsDarkRed();
        }

        // ---- Every Chart darkened to read against the near-white background (#42) ----

        /// <summary>Whether a colour is within rounding of the RGB components given in 0-255.</summary>
        private static bool IsRgb(Color c, int r, int g, int b) =>
            Vector3.Distance(Rgb(c), new Vector3(r, g, b) / 255f) < 0.005f;

        [UnityTest]
        public IEnumerator GoodSpace_EveryChartText_IsNearBlack_IncludingTheHiddenTooltipAndTheLegend()
        {
            yield return Launch("--dataset", "cars");

            var charts = ChartsLeftToRight();
            Assert.That(charts, Is.Not.Empty);
            foreach (var chart in charts)
            {
                var texts = chart.GetComponentsInChildren<TextMesh>(true);
                // The tooltip is built hidden, so it must be among the inactive texts.
                Assert.That(texts.Any(t => !t.gameObject.activeInHierarchy), chart.name + " has no hidden text");
                foreach (var text in texts)
                    Assert.That(IsRgb(text.color, 0x22, 0x22, 0x22),
                        chart.name + "/" + text.name + " \"" + text.text + "\" is " + Rgb(text.color));
            }

            // 01 colours its Marks by Origin, so it has a legend.
            var legendTexts = charts.First(c => c.name == "01-horsepower-mpg.json")
                .GetComponentsInChildren<TextMesh>(true).Select(t => t.text).ToArray();
            Assert.That(legendTexts, Does.Contain("USA"), "01's legend text");
        }

        /// <summary>The line of each of a Chart's axes, as DXR draws it.</summary>
        private static Renderer[] AxisLines(GameObject chart) =>
            chart.GetComponentsInChildren<Renderer>(true).Where(r => r.name == "AxisLine").ToArray();

        private static void AssertTheAxisLinesAreMidDarkGrey(GameObject chart)
        {
            var lines = AxisLines(chart);
            Assert.That(lines, Is.Not.Empty, chart.name + " has no axis line");
            foreach (var line in lines)
                Assert.That(IsRgb(line.sharedMaterial.color, 0x55, 0x55, 0x55),
                    chart.name + "'s axis line is " + Rgb(line.sharedMaterial.color));
        }

        [UnityTest]
        public IEnumerator GoodSpace_EveryAxisLine_IsMidDarkGrey()
        {
            yield return Launch("--dataset", "cars");

            var charts = ChartsLeftToRight();
            Assert.That(charts, Is.Not.Empty);
            foreach (var chart in charts) AssertTheAxisLinesAreMidDarkGrey(chart);
            // The 3D Chart has its z axis too.
            Assert.That(AxisLines(charts.First(c => c.name == "10-displacement-3d.json")), Has.Length.EqualTo(3));
        }

        [UnityTest]
        public IEnumerator SpecWithItsOwnAxisColor_StillGetsMidDarkGreyAxisLines()
        {
            // 02 asks for a red y axis; every Chart's axes must still look the same.
            const string spec = "02-cylinders-horsepower.json";
            Assert.That(File.ReadAllText(Path.Combine(SpecsRoot, "cars", spec)),
                Does.Contain("\"axis\": { \"color\": \"#ff0000\" }"), "the fixture no longer sets axis.color");

            yield return Launch("--dataset", "cars");

            AssertTheAxisLinesAreMidDarkGrey(ChartsLeftToRight().Single(c => c.name == spec));
        }

        /// <summary>The colours of a Chart's Marks, as #rrggbb, one per Mark.</summary>
        private static string[] MarkColors(GameObject chart) =>
            chart.transform.Find("DxRView/DxRMarks").GetComponentsInChildren<Renderer>(true)
                .Select(r => "#" + ColorUtility.ToHtmlStringRGB(r.sharedMaterial.color).ToLowerInvariant()).ToArray();

        [UnityTest]
        public IEnumerator GoodSpace_MarkColors_StayTheSpecs()
        {
            yield return Launch("--dataset", "cars");

            var charts = ChartsLeftToRight();
            // 01 colours by Origin, three values, so DXR's default category scheme (tableau10) gives its first three.
            var colored = MarkColors(charts.Single(c => c.name == "01-horsepower-mpg.json"));
            Assert.That(colored, Is.Not.Empty);
            Assert.That(colored.Distinct(), Is.EquivalentTo(new[] { "#4c78a8", "#f58518", "#e45756" }));
            // 10 has no color channel, so its Marks keep DXR's default white.
            var plain = MarkColors(charts.Single(c => c.name == "10-displacement-3d.json"));
            Assert.That(plain, Is.Not.Empty);
            Assert.That(plain.Distinct(), Is.EqualTo(new[] { "#ffffff" }));
        }

        [UnityTest]
        public IEnumerator SpecWithAFilter_ShowsItsFilterTextNearBlack()
        {
            // 10 declares a toggle Filter on Origin, which DXR draws beside the Chart: its label and a box per value.
            const string spec = "10-displacement-3d.json";
            Assert.That(File.ReadAllText(Path.Combine(SpecsRoot, "cars", spec)),
                Does.Contain("\"type\": \"toggleFilter\", \"field\": \"Origin\""), "the fixture no longer has a Filter");

            yield return Launch("--dataset", "cars");

            var texts = ChartsLeftToRight().Single(c => c.name == spec).GetComponentsInChildren<TextMesh>();
            foreach (var shown in new[] { "Origin:", "USA", "Europe", "Japan" })
            {
                var text = texts.FirstOrDefault(t => t.text == shown);
                Assert.That(text, Is.Not.Null, spec + " shows no \"" + shown + "\"");
                Assert.That(IsRgb(text.color, 0x22, 0x22, 0x22), "\"" + shown + "\" is " + Rgb(text.color));
            }
        }

        /// <summary>The tick marks along each of a Chart's axes, as DXR draws them.</summary>
        private static Renderer[] TickMarks(GameObject chart) =>
            chart.GetComponentsInChildren<Renderer>().Where(r => r.name == "TickMark").ToArray();

        [UnityTest]
        public IEnumerator GoodSpace_EveryTickMark_IsMidDarkGrey_LikeTheAxisLines()
        {
            // 02 asks for a red y axis, so its tick marks are checked too.
            yield return Launch("--dataset", "cars");

            var charts = ChartsLeftToRight();
            Assert.That(charts, Is.Not.Empty);
            foreach (var chart in charts)
            {
                var ticks = TickMarks(chart);
                Assert.That(ticks, Is.Not.Empty, chart.name + " shows no tick mark");
                foreach (var tick in ticks)
                    Assert.That(IsRgb(tick.sharedMaterial.color, 0x55, 0x55, 0x55),
                        chart.name + "'s tick mark is " + Rgb(tick.sharedMaterial.color));
            }
        }

        [UnityTest]
        public IEnumerator GoodSpace_EveryChartAnchor_IsNearBlack_AndItsWhiteMarksStayWhite()
        {
            yield return Launch("--dataset", "cars");

            var charts = ChartsLeftToRight();
            Assert.That(charts, Is.Not.Empty);
            foreach (var chart in charts)
            {
                var anchor = chart.transform.Find("DxRAnchor").GetComponent<Renderer>();
                Assert.That(IsRgb(anchor.sharedMaterial.color, 0x22, 0x22, 0x22),
                    chart.name + "'s anchor is " + Rgb(anchor.sharedMaterial.color));
            }
            // The anchor and 10's uncoloured Marks start on the same DXR material; darkening one mustn't darken both.
            Assert.That(MarkColors(charts.Single(c => c.name == "10-displacement-3d.json")).Distinct(),
                Is.EqualTo(new[] { "#ffffff" }));
        }

        [UnityTest]
        public IEnumerator UnknownDataset_ShowsTheSpecFolders_AndNoChart()
        {
            const string error =
                "There is no Spec folder named \"trucks\". The Spec folders are: cars, cars-blank, unknown-id, unknown-mark.";
            LogAssert.Expect(LogType.Error, error);

            yield return Launch("--dataset", "trucks");

            Assert.That(ChartsLeftToRight(), Is.Empty);
            Assert.That(ShownText(), Does.Contain(error));
        }

        [UnityTest]
        public IEnumerator IdentifierFieldThatIsNotAColumn_OpensNoChart_AndShowsTheError()
        {
            // The Spec is fine; _settings.json names Model, which cars has no column for.
            const string error = "_settings.json: the Identifier Field Model is not a column of unknown-id.csv, " +
                                 "whose columns are Name, Origin, Cylinders, Horsepower, Miles_per_Gallon, Displacement.";
            LogAssert.Expect(LogType.Error, error);

            yield return Launch("--dataset", "unknown-id");

            Assert.That(ChartsLeftToRight(), Is.Empty);
            Assert.That(ShownText(), Is.EqualTo(new[] { error }));
        }

        [UnityTest]
        public IEnumerator SpecDxrRejects_AmongGoodSpecs_OpensNoChart_AndNamesTheSpec()
        {
            // 01 builds before DXR rejects 02's mark, and 03 would build after it; neither may be left standing.
            const string error = "02-pyramid.json: Cannot load mark pyramid";
            LogAssert.Expect(LogType.Exception, "Exception: Cannot load mark pyramid");
            LogAssert.Expect(LogType.Error, error);

            yield return Launch("--dataset", "unknown-mark");

            Assert.That(ChartsLeftToRight(), Is.Empty);
            Assert.That(ShownText(), Is.EqualTo(new[] { error }));
        }

        // ---- Every session leaves a folder of logs (#47) ----

        /// <summary>A new, empty folder for session folders, other than the default; deleted after the test.</summary>
        private string NewRecordingsFolder()
        {
            var folder = Path.Combine(_testFolder, "flag");
            Directory.CreateDirectory(folder);
            return folder;
        }

        [UnityTest]
        public IEnumerator GoodSpace_LeavesANewSessionFolder_NamedByItsStartAndDataset()
        {
            var recordings = NewRecordingsFolder();

            yield return Launch("--dataset", "cars", "--recordings", recordings);

            var folder = Path.GetFileName(Directory.GetDirectories(recordings).Single());
            Assert.That(folder, Does.Match(@"^\d{4}-\d\d-\d\dT\d\d-\d\d-\d\dZ_cars$"));
            Assert.That(Directory.GetFiles(Path.Combine(recordings, folder)).Select(Path.GetFileName),
                Is.EquivalentTo(new[] { "session.json", "events.jsonl", "head.csv", "attention.jsonl" }));
            Assert.That(Directory.Exists(DefaultRecordings), Is.False, "--recordings was ignored");
        }

        [UnityTest]
        public IEnumerator WithoutRecordingsFlag_TheSessionFolderGoesInTheDefaultFolder()
        {
            yield return Launch("--dataset", "cars");

            Assert.That(Directory.GetDirectories(DefaultRecordings).Select(Path.GetFileName).Single(),
                Does.EndWith("_cars"));
        }

        [UnityTest]
        public IEnumerator SessionJson_NamesTheThreeSpecs_AndTheLaunchFlags()
        {
            var recordings = NewRecordingsFolder();

            yield return Launch("--dataset", "cars", "--recordings", recordings, "--session", "T1",
                "--condition", "none", "--dwell-threshold", "1.1");

            var json = File.ReadAllText(Path.Combine(Directory.GetDirectories(recordings).Single(), "session.json"));
            Assert.That(json, Does.Contain("\"session_id\": \"T1\""));
            Assert.That(json, Does.Contain("\"dataset\": \"cars\""));
            Assert.That(json, Does.Contain("\"condition\": \"none\""));
            Assert.That(json, Does.Contain("\"dwell_seconds\": 1.1"));
            Assert.That(json, Does.Match("\"app_commit\": \"[0-9a-f]{40}(-dirty)?\""));
            var specs = new[] { "01-horsepower-mpg.json", "02-cylinders-horsepower.json", "10-displacement-3d.json" };
            foreach (var spec in specs) Assert.That(json, Does.Contain("\"file\": \"" + spec + "\""));
            Assert.That(json.IndexOf(specs[0]), Is.LessThan(json.IndexOf(specs[1])));
            Assert.That(json.IndexOf(specs[1]), Is.LessThan(json.IndexOf(specs[2])));
        }

        [UnityTest]
        public IEnumerator EventsJsonl_StartsWithTheSpaceOpening_EachChartsPoseBoundsAndMarks()
        {
            var recordings = NewRecordingsFolder();

            yield return Launch("--dataset", "cars", "--recordings", recordings);

            var lines = ReadShared(Path.Combine(Directory.GetDirectories(recordings).Single(), "events.jsonl"))
                .Split('\n');
            var opened = (SpaceOpened)SessionEvent.Parse(lines[0]);
            Assert.That(opened.SessionTime, Is.GreaterThanOrEqualTo(0).And.LessThan(1));
            Assert.That((System.DateTime.UtcNow - opened.Utc).TotalSeconds, Is.GreaterThanOrEqualTo(0).And.LessThan(60));
            var charts = ChartsLeftToRight();
            Assert.That(opened.Charts.Select(c => c.Spec), Is.EqualTo(charts.Select(c => c.name)));
            for (var i = 0; i < charts.Length; i++)
            {
                var pose = opened.Charts[i].Pose;
                var t = charts[i].transform;
                Assert.That(Vector3.Distance(new Vector3((float)pose.X, (float)pose.Y, (float)pose.Z), t.position),
                    Is.LessThan(1e-5f), charts[i].name + "'s position");
                Assert.That(Quaternion.Angle(
                    new Quaternion((float)pose.Qx, (float)pose.Qy, (float)pose.Qz, (float)pose.Qw), t.rotation),
                    Is.LessThan(0.01f), charts[i].name + "'s rotation");
                // The box around what it draws, in its own frame, as the head tracker measures it.
                var (min, max) = HeadTracker.Box(charts[i]);
                var bounds = opened.Charts[i];
                Assert.That(Vector3.Distance(new Vector3((float)bounds.Min.X, (float)bounds.Min.Y,
                    (float)bounds.Min.Z), min), Is.LessThan(1e-5f), charts[i].name + "'s least corner");
                Assert.That(Vector3.Distance(new Vector3((float)bounds.Max.X, (float)bounds.Max.Y,
                    (float)bounds.Max.Z), max), Is.LessThan(1e-5f), charts[i].name + "'s greatest corner");
                Assert.That(max.x - min.x, Is.GreaterThan(0.1f), charts[i].name + "'s width");
                // cars.csv has six rows, one Mark each.
                Assert.That(opened.Charts[i].Marks, Is.EqualTo(6), charts[i].name + "'s Marks");
            }
        }

        // ---- Head pose, Charts in view and the faced Chart (#50) ----

        [UnityTest]
        public IEnumerator EventsJsonl_ThenSaysWhichChartsAreInView_AndWhichIsFaced()
        {
            var recordings = NewRecordingsFolder();

            yield return Launch("--dataset", "cars", "--recordings", recordings);

            var lines = ReadShared(Path.Combine(Directory.GetDirectories(recordings).Single(), "events.jsonl"))
                .Split(new[] { '\n' }, System.StringSplitOptions.RemoveEmptyEntries)
                .Where(l => !(SessionEvent.Parse(l) is HeadSampled)).ToArray();
            // With no headset the head stays still, so the view never changes after the first frame.
            Assert.That(lines.Length, Is.EqualTo(3), string.Join("\n", lines));
            var inView = (ChartsInView)SessionEvent.Parse(lines[1]);
            var faced = (ChartFaced)SessionEvent.Parse(lines[2]);
            var specs = ChartsLeftToRight().Select(c => c.name).ToList();
            Assert.That(inView.Charts, Is.EqualTo(specs.Where(inView.Charts.Contains)), "in arc order");
            if (faced.Chart != null) Assert.That(specs, Does.Contain(faced.Chart));
            Assert.That(faced.SessionTime, Is.EqualTo(inView.SessionTime));
            Assert.That(inView.SessionTime, Is.GreaterThanOrEqualTo(SessionEvent.Parse(lines[0]).SessionTime));
        }

        [UnityTest]
        public IEnumerator HeadCsv_HasAHeader_ThenAboutTenRowsASecond_OnTheSessionClock()
        {
            var recordings = NewRecordingsFolder();

            yield return Launch("--dataset", "cars", "--recordings", recordings);
            yield return new WaitForSecondsRealtime(0.6f);

            var lines = ReadShared(Path.Combine(Directory.GetDirectories(recordings).Single(), "head.csv"))
                .Split(new[] { '\n' }, System.StringSplitOptions.RemoveEmptyEntries);
            Assert.That(lines[0], Is.EqualTo("session_time,x,y,z,qx,qy,qz,qw"));
            var rows = lines.Skip(1).Select(l => l.Split(',')).ToArray();
            Assert.That(rows.Select(r => r.Length), Is.All.EqualTo(8));
            var times = rows.Select(r => double.Parse(r[0], System.Globalization.CultureInfo.InvariantCulture))
                .ToArray();
            // One a tenth of a second, at most, over the 0.6 s waited and the frames before.
            Assert.That(times.Length, Is.InRange(5, 9), string.Join(", ", times));
            Assert.That(times.Select(t => System.Math.Floor(t * 10)), Is.Unique.And.Ordered, string.Join(", ", times));
            var opened = SessionEvent.Parse(ReadShared(Path.Combine(Directory.GetDirectories(recordings).Single(),
                "events.jsonl")).Split('\n')[0]);
            Assert.That(times[0], Is.GreaterThanOrEqualTo(opened.SessionTime).And.LessThan(1));
            // The head's pose as the camera holds it.
            var head = Camera.main.transform;
            var last = rows.Last().Skip(1).Select(v => float.Parse(v, System.Globalization.CultureInfo.InvariantCulture))
                .ToArray();
            Assert.That(Vector3.Distance(new Vector3(last[0], last[1], last[2]), head.position), Is.LessThan(1e-5f));
            Assert.That(Quaternion.Angle(new Quaternion(last[3], last[4], last[5], last[6]), head.rotation),
                Is.LessThan(0.01f));
            // Each sample is logged to events.jsonl too, so Chart Visits' viewpoints rebuild from it alone.
            var logged = Lines(recordings, "events.jsonl").Select(SessionEvent.Parse).OfType<HeadSampled>().ToArray();
            Assert.That(logged.Select(s => s.SessionTime.ToString("R", System.Globalization.CultureInfo.InvariantCulture)),
                Is.EqualTo(rows.Select(r => r[0])));
            Assert.That(logged.Select(s => HeadSamples.Row(s.SessionTime, s.Pose)), Is.EqualTo(lines.Skip(1)));
        }

        [UnityTest]
        public IEnumerator TestClock_TimesEventsJsonlAndHeadCsv_OnOneClock_AsTheTestAdvancesIt()
        {
            var recordings = NewRecordingsFolder();
            var clock = new HandClock();
            SpaceLaunch.Clock = clock;

            yield return Launch("--dataset", "cars", "--recordings", recordings);
            for (var i = 0; i < 4; i++) yield return clock.Pass(0.25);

            var times = new[] { 0, 0.25, 0.5, 0.75, 1 };
            var events = Lines(recordings, "events.jsonl").Select(SessionEvent.Parse).ToArray();
            Assert.That(events.Select(e => e.SessionTime).Distinct(), Is.SubsetOf(times));
            Assert.That(events[0].SessionTime, Is.EqualTo(0), "the Space opening");
            foreach (var e in events)
                Assert.That((e.Utc - events[0].Utc).TotalSeconds, Is.EqualTo(e.SessionTime).Within(1e-6),
                    e.GetType().Name + "'s utc");
            // The head is sampled on the first frame at each time, being due every tenth of a second.
            var rows = Lines(recordings, "head.csv").Skip(1).ToArray();
            Assert.That(rows.Select(r => double.Parse(r.Split(',')[0],
                System.Globalization.CultureInfo.InvariantCulture)), Is.EqualTo(times));
            Assert.That(events.OfType<HeadSampled>().Select(s => HeadSamples.Row(s.SessionTime, s.Pose)),
                Is.EqualTo(rows));
        }

        [UnityTest]
        public IEnumerator ConditionNone_OpensTheSpaceAsBefore_WithNoSidecar()
        {
            var recordings = NewRecordingsFolder();

            yield return Launch("--dataset", "cars", "--recordings", recordings, "--condition", "none");

            Assert.That(ChartsLeftToRight().Select(c => c.name),
                Is.EqualTo(new[] { "01-horsepower-mpg.json", "02-cylinders-horsepower.json", "10-displacement-3d.json" }));
            Assert.That(GameObject.Find("Space Error"), Is.Null, "an error is shown");
            Assert.That(Directory.GetDirectories(recordings), Has.Length.EqualTo(1));
        }

        [UnityTest]
        public IEnumerator BadFlag_OpensNoChart_ShowsTheError_AndLeavesNoSessionFolder()
        {
            var recordings = NewRecordingsFolder();
            const string error = "--condition must be none or proactive, not \"template\".";
            LogAssert.Expect(LogType.Error, error);

            yield return Launch("--dataset", "cars", "--recordings", recordings, "--condition", "template");

            Assert.That(ChartsLeftToRight(), Is.Empty);
            Assert.That(ShownText(), Does.Contain(error));
            Assert.That(Directory.GetDirectories(recordings), Is.Empty);
        }

        [UnityTest]
        public IEnumerator SpaceThatFailsToOpen_LeavesNoSessionFolder()
        {
            var recordings = NewRecordingsFolder();
            LogAssert.Expect(LogType.Error, "02-horsepower-mpg.json: Horsepower is blank on line 4 of cars-blank.csv");

            yield return Launch("--dataset", "cars-blank", "--recordings", recordings);

            Assert.That(Directory.GetDirectories(recordings), Is.Empty);
        }

        [UnityTest]
        public IEnumerator SessionJson_RecordsTheSettingsFile_AndTheIdentifierFields()
        {
            var recordings = NewRecordingsFolder();

            yield return Launch("--dataset", "cars", "--recordings", recordings);

            var json = File.ReadAllText(Path.Combine(Directory.GetDirectories(recordings).Single(), "session.json"));
            Assert.That(json, Does.Match(
                "\"dataset_settings\": \\{\n    \"file\": \"_settings.json\",\n    \"sha256\": \"[0-9a-f]{64}\"\n  \\}"));
            Assert.That(json, Does.Contain("\"identifier_fields\": [\"Name\"]"));
            Assert.That(json, Does.Contain("\"analysis_goal\": \"Look for what sets fast cars apart from slow ones.\""));
        }

        // ---- What the User does with their hands is logged (#49) ----

        /// <summary>A Chart's Marks, in the order DXR made them, one per row of cars.csv.</summary>
        private static XRBaseInteractable[] MarksOf(GameObject chart) =>
            chart.transform.Find("DxRView/DxRMarks").Cast<Transform>()
                .Select(m => m.GetComponent<XRBaseInteractable>()).ToArray();

        private static XRBaseInteractable AnchorOf(GameObject chart) =>
            chart.transform.Find("DxRAnchor").GetComponent<XRBaseInteractable>();

        /// <summary>cars.csv's rows, each field with its value, in the CSV's order. No value in it is quoted.</summary>
        private static KeyValuePair<string, string>[][] CarsRows()
        {
            var lines = File.ReadAllLines(Path.Combine(DataRoot, "cars.csv"));
            var header = lines[0].Split(',');
            return lines.Skip(1).Select(l => l.Split(',')
                .Select((value, i) => new KeyValuePair<string, string>(header[i], value)).ToArray()).ToArray();
        }

        /// <summary>The hand events logged so far: not the Space opening, nor what the head sees.</summary>
        private static SessionEvent[] HandEvents(string recordings) =>
            ReadShared(Path.Combine(Directory.GetDirectories(recordings).Single(), "events.jsonl"))
                .Split(new[] { '\n' }, System.StringSplitOptions.RemoveEmptyEntries)
                .Select(SessionEvent.Parse)
                .Where(e => e is MarkHoverStarted || e is MarkHoverEnded || e is ChartGrabEvent || e is ButtonEvent)
                .ToArray();

        [UnityTest]
        public IEnumerator DxrSeam_ReadsEveryMark_AsItsSpecFile_RowIndex_AndRowAsTheTooltipShowsIt()
        {
            yield return Launch("--dataset", "cars", "--recordings", NewRecordingsFolder());

            var rows = CarsRows();
            foreach (var chart in ChartsLeftToRight())
            {
                var marks = MarksOf(chart).Select(Dxr.Charts.ReadMark).ToArray();
                Assert.That(marks.Select(m => m.Chart), Has.All.EqualTo(chart.name));
                Assert.That(marks.Select(m => m.RowIndex), Is.EqualTo(Enumerable.Range(0, rows.Length)), chart.name);
                for (var i = 0; i < rows.Length; i++)
                    Assert.That(marks[i].Row, Is.EqualTo(rows[i]), chart.name + "'s row " + i);
            }
        }

        [UnityTest]
        public IEnumerator DxrSeam_FindsTheMarkForEachRowIndex_AsReadMarkReadsIt_AndNonePastTheLast()
        {
            yield return Launch("--dataset", "cars", "--recordings", NewRecordingsFolder());

            var rows = CarsRows().Length;
            foreach (var chart in ChartsLeftToRight())
            {
                var found = Enumerable.Range(0, rows).Select(i => Dxr.Charts.MarkFor(chart, i)).ToArray();
                Assert.That(found.Select(m => Dxr.Charts.ReadMark(m.GetComponent<XRBaseInteractable>()).RowIndex),
                    Is.EqualTo(Enumerable.Range(0, rows)), chart.name);
                Assert.That(Dxr.Charts.MarkFor(chart, rows), Is.Null, chart.name + " past its last row");
                Assert.That(Dxr.Charts.MarkFor(chart, -1), Is.Null, chart.name + " before its first row");
            }
        }

        [UnityTest]
        public IEnumerator DxrSeam_RecognisesEachChartsAnchor_AndNoMark()
        {
            yield return Launch("--dataset", "cars", "--recordings", NewRecordingsFolder());

            foreach (var chart in ChartsLeftToRight())
            {
                Assert.That(Dxr.Charts.AnchoredChart(AnchorOf(chart)), Is.SameAs(chart), chart.name + "'s anchor");
                Assert.That(Dxr.Charts.ReadMark(AnchorOf(chart)), Is.Null, chart.name + "'s anchor read as a Mark");
                Assert.That(MarksOf(chart).Select(Dxr.Charts.AnchoredChart), Has.All.Null, chart.name + "'s Marks");
            }
        }

        [UnityTest]
        public IEnumerator RayHoveringAMark_LogsHoverStartAndEnd_WithHandChartRowIndexAndIdentifierValues()
        {
            var recordings = NewRecordingsFolder();
            yield return Launch("--dataset", "cars", "--recordings", recordings);
            var manager = Object.FindObjectOfType<XRInteractionManager>();
            var ray = GameObject.Find("LeftHand Controller").GetComponent<XRRayInteractor>();
            var chart = ChartsLeftToRight()[1];
            var mark = MarksOf(chart)[2];

            manager.HoverEnter(ray, mark);
            manager.HoverExit(ray, mark);

            var events = HandEvents(recordings);
            Assert.That(events, Has.Length.EqualTo(2));
            var started = (MarkHoverStarted)events[0];
            var ended = (MarkHoverEnded)events[1];
            Assert.That((started.Hand, started.Chart, started.RowIndex), Is.EqualTo((Hand.Left, chart.name, 2)));
            Assert.That(started.Identifiers,
                Is.EqualTo(new[] { new KeyValuePair<string, string>("Name", "datsun pl510") }));
            Assert.That(started.Row, Is.EqualTo(CarsRows()[2]));
            Assert.That((ended.Hand, ended.Chart, ended.RowIndex), Is.EqualTo((Hand.Left, chart.name, 2)));
            Assert.That(ended.Identifiers, Is.EqualTo(started.Identifiers));
            Assert.That(ended.SessionTime, Is.GreaterThanOrEqualTo(started.SessionTime));
        }

        [UnityTest]
        public IEnumerator RayGrabbingAnAnchor_LogsTheGrabAndRelease_WithTheChartsPose()
        {
            var recordings = NewRecordingsFolder();
            yield return Launch("--dataset", "cars", "--recordings", recordings);
            var manager = Object.FindObjectOfType<XRInteractionManager>();
            var ray = GameObject.Find("RightHand Controller").GetComponent<XRRayInteractor>();
            var chart = ChartsLeftToRight()[0];

            manager.SelectEnter(ray, AnchorOf(chart));
            manager.SelectExit(ray, AnchorOf(chart));

            var events = HandEvents(recordings);
            Assert.That(events.Select(e => e.GetType()), Is.EqualTo(new[] { typeof(ChartGrabbed), typeof(ChartReleased) }));
            foreach (var grab in events.Cast<ChartGrabEvent>())
            {
                Assert.That((grab.Hand, grab.Chart), Is.EqualTo((Hand.Right, chart.name)));
                var p = grab.Pose;
                Assert.That(Vector3.Distance(new Vector3((float)p.X, (float)p.Y, (float)p.Z), chart.transform.position),
                    Is.LessThan(1e-5f));
                Assert.That(Quaternion.Angle(new Quaternion((float)p.Qx, (float)p.Qy, (float)p.Qz, (float)p.Qw),
                    chart.transform.rotation), Is.LessThan(0.01f));
            }
        }

        // ---- Dwells are written to attention.jsonl as they finish (#51) ----

        /// <summary>
        /// Points a ray at a Mark, as a hand would: it hovers the Mark from the next frame, until it's pointed away.
        /// With no headset, nothing else moves the controller.
        /// </summary>
        private static void Aim(XRRayInteractor ray, Component mark) => ray.transform.LookAt(mark.transform.position);

        /// <summary>Points a ray straight up, at nothing: it lets go of what it hovers from the next frame.</summary>
        private static void AimAway(XRRayInteractor ray) => ray.transform.rotation = Quaternion.Euler(-90, 0, 0);

        [UnityTest]
        public IEnumerator FinishedDwell_IsWrittenToAttentionJsonl_AsItFinishes_AndRebuildsTheSameFromEventsJsonl()
        {
            var recordings = NewRecordingsFolder();
            // The default thresholds, on a clock the test moves: 0.8 s for a Dwell, a 0.3 s flicker gap, and 1.5 s
            // facing a Chart for its Chart Visit.
            var clock = new HandClock();
            SpaceLaunch.Clock = clock;
            yield return Launch("--dataset", "cars", "--recordings", recordings);
            var ray = GameObject.Find("RightHand Controller").GetComponent<XRRayInteractor>();
            var chart = ChartsLeftToRight()[0];
            // So the faced Chart's Visit has started, and the Dwell isn't held waiting to know its Visit.
            yield return clock.Pass(2);

            // The ray rests on the Mark from the next frame, past the Dwell threshold: a hover of exactly 0.8 s may
            // fall short of it by a rounding error.
            Aim(ray, MarksOf(chart)[4]);
            yield return null;
            yield return clock.Pass(1);
            AimAway(ray);
            yield return null;
            yield return clock.Pass(0.25);
            Assert.That(Lines(recordings, "attention.jsonl"), Is.Empty, "finished before the flicker gap passed");
            yield return clock.Pass(0.25);

            var written = Lines(recordings, "attention.jsonl");
            Assert.That(written, Has.Length.EqualTo(1));
            Assert.That(written[0],
                Does.StartWith("{\"type\":\"dwell\",\"id\":\"D1\",\"start\":2,\"end\":3,\"duration\":1,"));
            Assert.That(written[0], Does.Contain("\"hand\":\"right\",\"chart\":\"" + chart.name + "\",\"row_index\":4,"));

            // Closing the session ends the Chart Visit going on, which holds the Dwell if it's on the faced Chart.
            Object.DestroyImmediate(Object.FindObjectOfType<SessionLog>().gameObject);
            written = Lines(recordings, "attention.jsonl");
            Assert.That(written.Count(l => l.StartsWith("{\"type\":\"chart_visit\",")), Is.LessThanOrEqualTo(1));
            var settings = SessionSettings.FromArgs(SpaceLaunch.Args).Thresholds;
            var rebuilt = AttentionHistory.Rebuild(
                ReadShared(Path.Combine(Directory.GetDirectories(recordings).Single(), "events.jsonl")), settings);
            Assert.That(rebuilt.Records.Select(r => r.ToJsonLine()), Is.EqualTo(written));
        }

        [UnityTest]
        public IEnumerator SessionEnding_LogsSessionEnded_AndWritesTheDwellOfATooltipStillShowing()
        {
            var recordings = NewRecordingsFolder();
            yield return Launch("--dataset", "cars", "--recordings", recordings, "--dwell-threshold", "0");
            var manager = Object.FindObjectOfType<XRInteractionManager>();
            var ray = GameObject.Find("LeftHand Controller").GetComponent<XRRayInteractor>();

            manager.HoverEnter(ray, MarksOf(ChartsLeftToRight()[0])[1]);
            Object.DestroyImmediate(Object.FindObjectOfType<SessionLog>().gameObject);

            var events = Lines(recordings, "events.jsonl");
            Assert.That(SessionEvent.Parse(events.Last()), Is.TypeOf<SessionEnded>());
            Assert.That(events.Count(l => l.Contains("\"type\":\"session_ended\"")), Is.EqualTo(1));
            // A Chart faced for the Chart Visit threshold by now would also be written, as a Chart Visit.
            var written = Lines(recordings, "attention.jsonl").Where(l => l.StartsWith("{\"type\":\"dwell\",")).ToArray();
            Assert.That(written, Has.Length.EqualTo(1));
            Assert.That(written[0], Does.Contain("\"hand\":\"left\",\"chart\":\"01-horsepower-mpg.json\",\"row_index\":1,"));
            // Nothing more is logged as the rays let go of the Mark.
            manager.HoverExit(ray, MarksOf(ChartsLeftToRight()[0])[1]);
            Assert.That(Lines(recordings, "events.jsonl"), Has.Length.EqualTo(events.Length));
        }

        // ---- Help-Needed Moments are logged (#79) ----

        [UnityTest]
        public IEnumerator APause_LogsAHelpNeededMoment_UnderConditionNone_AndReplayingTheLogGivesTheSame()
        {
            var recordings = NewRecordingsFolder();
            var clock = new HandClock();
            SpaceLaunch.Clock = clock;
            yield return Launch("--dataset", "cars", "--recordings", recordings, "--condition", "none",
                "--pause-threshold", "2");
            var ray = GameObject.Find("RightHand Controller").GetComponent<XRRayInteractor>();
            var chart = ChartsLeftToRight()[0];

            // A long pause: past the Chart Visit threshold too, should the still head face a Chart.
            yield return clock.Pass(5);
            yield return clock.Pass(5);
            var pause = Lines(recordings, "events.jsonl").Select(SessionEvent.Parse).OfType<HelpNeededMoment>()
                .ToArray();
            Assert.That(pause.Select(m => m.Kind), Is.EqualTo(new[] { HelpNeededKind.Pause }));
            Assert.That(pause[0].SessionTime, Is.EqualTo(pause[0].Since + 2).Within(1e-9));
            Assert.That(pause[0].Sustained, Is.Null);

            // A hover held past the threshold, with its own moment about its row, on a frame after the time it fell due.
            Aim(ray, MarksOf(chart)[4]);
            yield return null;
            yield return clock.Pass(3);
            AimAway(ray);
            yield return null;
            Object.DestroyImmediate(Object.FindObjectOfType<SessionLog>().gameObject);

            var json = File.ReadAllText(Path.Combine(Directory.GetDirectories(recordings).Single(), "session.json"));
            Assert.That(json, Does.Contain("\"pause_seconds\": 2"));
            var events = Lines(recordings, "events.jsonl");
            var logged = events.Where(l => l.Contains("\"type\":\"help_needed_moment\"")).ToArray();
            var hover = logged.Select(SessionEvent.Parse).Cast<HelpNeededMoment>().Single(m => m.Sustained != null);
            Assert.That((hover.Sustained, hover.Chart, hover.RowIndex), Is.EqualTo(("hover", chart.name, (int?)4)));

            var times = events.Select(l => SessionEvent.Parse(l).SessionTime).ToArray();
            Assert.That(times, Is.Ordered, "the log stays in time order, moments timed when they fell due included");
            Assert.That(SessionEvent.Parse(events.Last()), Is.TypeOf<SessionEnded>());
            var replayed = HelpNeededMoments.Replay(
                ReadShared(Path.Combine(Directory.GetDirectories(recordings).Single(), "events.jsonl")),
                SessionSettings.FromArgs(SpaceLaunch.Args).Thresholds);
            Assert.That(replayed.Select(m => m.ToJsonLine()), Is.EqualTo(logged));
        }

        /// <summary>Every colour along a ray's gradient, so a failing assertion names the one that's off.</summary>
        private static void AssertTheGradientIs(Gradient gradient, Vector3 expected, string what)
        {
            Assert.That(gradient.colorKeys, Is.Not.Empty, what);
            foreach (var key in gradient.colorKeys)
                Assert.That(Vector3.Distance(Rgb(key.color), expected), Is.LessThan(0.005f),
                    what + " at " + key.time + ": " + Rgb(key.color));
        }

        [UnityTest]
        public IEnumerator AnySpace_EachControllerRay_IsBlueOverAMark_AndRedOverNothing()
        {
            yield return Launch("--dataset", "cars");

            var rays = Object.FindObjectsOfType<UnityEngine.XR.Interaction.Toolkit.XRInteractorLineVisual>();
            Assert.That(rays.Length, Is.EqualTo(2), "one ray per controller");
            foreach (var ray in rays)
            {
                Assert.That(ray.setLineColorGradient, Is.True, ray.name + " doesn't colour its line");
                // Saturated blue, #1E5AFF, reads against the near-white background where XRI's white wouldn't.
                AssertTheGradientIs(ray.validColorGradient, new Vector3(0x1E, 0x5A, 0xFF) / 255f,
                    ray.name + "'s ray over a Mark");
                AssertTheGradientIs(ray.invalidColorGradient, new Vector3(1f, 0f, 0f), ray.name + "'s ray over nothing");
            }
        }
    }
}
