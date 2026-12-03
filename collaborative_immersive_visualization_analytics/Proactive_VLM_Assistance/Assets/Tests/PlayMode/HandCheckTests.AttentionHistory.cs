using System;
using System.Collections;
using System.Globalization;
using System.IO;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;
using Object = UnityEngine.Object;

namespace ProactiveVLM.Tests
{
    /// <remarks>
    /// The hand checks of the Attention History, on the test clock (<see cref="HandClock"/>): Dwells (#51) and Chart
    /// Visits (#52), each against what <c>events.jsonl</c> and <c>attention.jsonl</c> get, as the README's "Dwells"
    /// and "Chart Visits" describe them. Every
    /// Space is cars, under the default thresholds: 0.8 s for a Dwell, a 0.3 s flicker gap, and 1.5 s facing a Chart
    /// for its Chart Visit. The User starts facing the middle Chart.
    /// </remarks>
    public partial class HandCheckTests
    {
        private AttentionHistory _history;

        /// <summary>Opens the cars Space on a clock standing at 0 until the test moves it.</summary>
        private IEnumerator OpenOnTheTestClock(params string[] args)
        {
            Clock = new HandClock();
            yield return Open(new[] { "--dataset", "cars" }.Concat(args).ToArray());
            _history = Object.FindObjectOfType<SessionLog>().Attention;
        }

        /// <summary>
        /// Lets <paramref name="seconds"/> pass a tenth of a second at a time, as the frames would, so the head is
        /// sampled ten times a second while the User holds still.
        /// </summary>
        private IEnumerator Hold(double seconds)
        {
            var tenths = (int)Math.Floor(seconds * 10 + 1e-9);
            for (var i = 0; i < tenths; i++) yield return Clock.Pass(0.1);
            var rest = seconds - tenths * 0.1;
            if (rest > 1e-9) yield return Clock.Pass(rest);
        }

        /// <summary>Stops the Space, as closing it does: its session log goes.</summary>
        private static void StopTheSpace() => Object.DestroyImmediate(Object.FindObjectOfType<SessionLog>().gameObject);

        // ---- Reading the session folder ----

        /// <summary>
        /// The records <c>attention.jsonl</c> has so far, in its order, read through the Space's Attention History
        /// after checking the file has those records' lines and no others.
        /// </summary>
        private AttentionRecord[] Written()
        {
            var records = _history.Records.ToArray();
            Assert.That(Lines("attention.jsonl"), Is.EqualTo(records.Select(r => r.ToJsonLine())),
                "attention.jsonl against the Attention History");
            return records;
        }

        private Dwell[] Dwells() => Written().OfType<Dwell>().ToArray();

        private ChartVisit[] Visits() => Written().OfType<ChartVisit>().ToArray();

        // ---- What the Space shows ----

        /// <summary>
        /// The middle of the box the Space keeps around everything a Chart draws (<see cref="HeadTracker.Box"/>),
        /// turned with the Chart, where it stands now.
        /// </summary>
        private static Vector3 MiddleOfChart(GameObject chart)
        {
            var (min, max) = HeadTracker.Box(chart);
            return chart.transform.position + chart.transform.rotation * ((min + max) / 2);
        }

        /// <summary>
        /// Moves <paramref name="chart"/> by its anchor, as a User does: grabs it once, which DXR ignores, then again,
        /// carrying the anchor to <paramref name="point"/>.
        /// </summary>
        private IEnumerator Move(Hand hand, GameObject chart, Vector3 point)
        {
            var anchor = MiddleOfAnchor(chart);
            yield return Grab(hand, chart, anchor);
            yield return Grab(hand, chart, point);
            Assert.That(Vector3.Distance(MiddleOfAnchor(chart), anchor), Is.GreaterThan(0.1f),
                chart.name + " didn't move");
        }

        // ---- Dwells (#51) ----

        [UnityTest]
        public IEnumerator RightRayRestingOnAMark_ThenOffIntoEmptySpace_WritesOneDwell_AFlickerGapLater()
        {
            yield return OpenOnTheTestClock();
            var chart = ChartsLeftToRight()[1];
            // So the faced Chart's Visit has started, and the Dwell isn't held waiting to know its Visit.
            yield return Hold(2);

            yield return Rig.AimRay(Hand.Right, MarkOn(chart, 3));
            var shown = TooltipRow(chart);
            yield return Hold(2);
            yield return Rig.AimAtNothing(Hand.Right);
            yield return Clock.Pass(0.25);
            Assert.That(Dwells(), Is.Empty, "written before the flicker gap passed");
            yield return Clock.Pass(0.1);

            var dwell = Dwells().Single();
            Assert.That((dwell.Id, dwell.Hand, dwell.Chart, dwell.RowIndex),
                Is.EqualTo(("D1", Hand.Right, "02-cylinders-horsepower.json", 3)));
            Assert.That(shown, Is.EqualTo(CarsRows()[3]), "the row the tooltip showed");
            Assert.That(dwell.Row, Is.EqualTo(shown));
            Assert.That(dwell.Duration, Is.EqualTo(2).Within(0.05));
        }

        [UnityTest]
        public IEnumerator FastSweepAcrossSeveralMarks_WritesNoDwell_ThoughEventsJsonlHasEveryHover()
        {
            yield return OpenOnTheTestClock();
            var chart = ChartsLeftToRight()[1];
            yield return Hold(2);

            var swept = new[] { 0, 1, 3, 5 };
            foreach (var row in swept)
            {
                yield return Rig.AimRay(Hand.Right, MarkOn(chart, row));
                yield return Clock.Pass(0.05);
            }

            yield return Rig.AimAtNothing(Hand.Right);
            yield return Hold(1);

            Assert.That(Dwells(), Is.Empty);
            Assert.That(Events().OfType<MarkHoverStarted>().Select(h => (h.Hand, h.Chart, h.RowIndex)),
                Is.EqualTo(swept.Select(row => (Hand.Right, chart.name, row))));
        }

        [UnityTest]
        public IEnumerator RayJitteringOnAndOffAMarksEdge_WhileTheTooltipKeepsItsRow_WritesOneDwell()
        {
            yield return OpenOnTheTestClock();
            var chart = ChartsLeftToRight()[1];
            yield return Hold(2);
            var mark = Dxr.Charts.MarkFor(chart, 3).GetComponent<Renderer>().bounds;
            // Just past the Mark's edge, along the Chart's x axis: where nothing is drawn.
            var offTheEdge = mark.center + chart.transform.right * (mark.extents.magnitude + 0.01f);

            var start = Clock.Elapsed.TotalSeconds;
            for (var jitter = 0; jitter < 4; jitter++)
            {
                yield return Rig.AimRay(Hand.Right, mark.center);
                Assert.That(TooltipRow(chart), Is.EqualTo(CarsRows()[3]), "the tooltip, on the Mark");
                yield return Hold(0.5);
                yield return Rig.AimRay(Hand.Right, offTheEdge);
                Assert.That(TooltipRow(chart), Is.Null, "the tooltip, off the Mark's edge");
                yield return Clock.Pass(0.1);
            }

            yield return Rig.AimAtNothing(Hand.Right);
            yield return Hold(1);

            Assert.That(Events().OfType<MarkHoverStarted>().Count(), Is.EqualTo(4), "hovers");
            var dwell = Dwells().Single();
            Assert.That(dwell.RowIndex, Is.EqualTo(3));
            Assert.That(dwell.Start, Is.EqualTo(start).Within(1e-6));
            Assert.That(dwell.Duration, Is.EqualTo(4 * 0.6 - 0.1).Within(0.05));
        }

        [UnityTest]
        public IEnumerator DwellThroughA3DCluster_HasTheRowTheTooltipShows_NotAnotherMarkTheRayPassesThrough()
        {
            yield return OpenOnTheTestClock();
            var chart = ChartsLeftToRight()[2];
            Assert.That(chart.name, Is.EqualTo("10-displacement-3d.json"));
            yield return Hold(2);

            // Two Marks, one behind the other along the Chart's depth more than any other two, and a place for the
            // right hand 1 m in front of the nearer one, on the line through both, facing straight ahead as it starts.
            var marks = Enumerable.Range(0, CarsRows().Length).Select(i => MarkOn(chart, i)).ToArray();
            var depth = chart.transform.forward;
            var (near, far) = marks.SelectMany(a => marks.Select(b => (Near: a, Far: b)))
                .Where(p => Vector3.Dot(p.Far - p.Near, depth) > 0)
                .OrderByDescending(p => Vector3.Dot((p.Far - p.Near).normalized, depth)).First();
            var hand = near - (far - near).normalized;
            var head = hand - new Vector3(0.2f, -0.35f, 0.3f);
            yield return Rig.WalkTo(new Vector3(head.x, 0, head.z), head.y);

            yield return Rig.AimRay(Hand.Right, far);
            var passedThrough = Events().OfType<MarkHoverStarted>().Count();
            Assert.That(passedThrough, Is.GreaterThanOrEqualTo(2), "the Marks the ray passes through");
            var shown = TooltipRow(chart);
            Assert.That(shown, Is.Not.Null, "no tooltip shows");
            yield return Hold(2);
            yield return Rig.AimAtNothing(Hand.Right);
            yield return Hold(1);

            var dwell = Dwells().Single();
            Assert.That(dwell.Chart, Is.EqualTo(chart.name));
            Assert.That(dwell.Row, Is.EqualTo(shown));
        }

        [UnityTest]
        public IEnumerator BothRaysOnTwoMarksOfOneChart_OneAfterTheOther_DwellIsOnTheRowTheTooltipMovedTo_WithItsHand()
        {
            yield return OpenOnTheTestClock();
            var chart = ChartsLeftToRight()[1];
            yield return Hold(2);

            yield return Rig.AimRay(Hand.Right, MarkOn(chart, 0));
            yield return Clock.Pass(0.2);
            yield return Rig.AimRay(Hand.Left, MarkOn(chart, 3));
            Assert.That(TooltipRow(chart), Is.EqualTo(CarsRows()[3]), "the row the tooltip moved to");
            yield return Hold(2);
            yield return Rig.AimAtNothing(Hand.Left);
            yield return Rig.AimAtNothing(Hand.Right);
            yield return Hold(1);

            var dwell = Dwells().Single();
            Assert.That((dwell.Hand, dwell.Chart, dwell.RowIndex), Is.EqualTo((Hand.Left, chart.name, 3)));
            Assert.That(dwell.Duration, Is.EqualTo(2).Within(0.05));
        }

        [UnityTest]
        public IEnumerator LeftRayOnOneChart_AndRightOnAnother_WritesOneDwellEach_WithItsOwnHand()
        {
            yield return OpenOnTheTestClock();
            var charts = ChartsLeftToRight();
            yield return Hold(2);

            yield return Rig.AimRay(Hand.Left, MarkOn(charts[0], 3));
            yield return Rig.AimRay(Hand.Right, MarkOn(charts[1], 0));
            yield return Hold(2);
            yield return Rig.AimAtNothing(Hand.Left);
            yield return Rig.AimAtNothing(Hand.Right);
            yield return Hold(1);

            Assert.That(Dwells().Select(d => (d.Hand, d.Chart, d.RowIndex)).OrderBy(d => d.Hand),
                Is.EqualTo(new[] { (Hand.Left, charts[0].name, 3), (Hand.Right, charts[1].name, 0) }));
        }

        /// <summary>Rests <paramref name="hand"/>'s ray on a Mark for 2 s, then aims it at nothing.</summary>
        private IEnumerator DwellOn(Hand hand, GameObject chart, int rowIndex)
        {
            yield return Rig.AimRay(hand, MarkOn(chart, rowIndex));
            yield return Hold(2);
            yield return Rig.AimAtNothing(hand);
            yield return Hold(0.5);
        }

        [UnityTest]
        public IEnumerator DwellListsTheChartsInView_AndAfterAChartIsMoved_TheNextDwellsChartsMovedNamesIt()
        {
            yield return OpenOnTheTestClock();
            var charts = ChartsLeftToRight();
            yield return Hold(2);
            var inView = Events().OfType<ChartsInView>().Last().Charts;
            Assert.That(inView, Is.Not.Empty, "Charts in view");

            yield return DwellOn(Hand.Right, charts[1], 0);
            var left = charts[0].transform;
            yield return Move(Hand.Left, charts[0], MiddleOfAnchor(charts[0]) + left.right * -0.3f);
            yield return DwellOn(Hand.Right, charts[1], 3);

            var dwells = Dwells();
            Assert.That(dwells.Select(d => d.RowIndex), Is.EqualTo(new[] { 0, 3 }));
            Assert.That(dwells[0].ChartsInView, Is.EqualTo(inView));
            Assert.That(dwells[0].ChartsMoved, Is.Empty, "the first Dwell's Charts moved");
            Assert.That(dwells[1].ChartsMoved, Is.EqualTo(new[] { charts[0].name }), "the second Dwell's Charts moved");
        }

        [UnityTest]
        public IEnumerator StoppingTheSpaceWhileATooltipShows_EndsEventsWithSessionEnded_AndAttentionWithThatDwell()
        {
            yield return OpenOnTheTestClock();
            var chart = ChartsLeftToRight()[1];
            yield return Hold(2);
            yield return Rig.AimRay(Hand.Right, MarkOn(chart, 3));
            yield return Hold(2);

            StopTheSpace();

            var ended = Events().Last();
            Assert.That(ended, Is.TypeOf<SessionEnded>(), "the last event");
            var written = Written();
            var dwell = written.OfType<Dwell>().Single();
            Assert.That((dwell.Chart, dwell.RowIndex), Is.EqualTo((chart.name, 3)));
            Assert.That(dwell.End, Is.EqualTo(ended.SessionTime).Within(1e-6), "the Dwell's end");
            // The Chart Visit going on then, on the faced Chart, follows it.
            Assert.That(written.Select(r => r.Id), Is.EqualTo(new[] { "D1", "V1" }));
            var visit = (ChartVisit)written.Last();
            Assert.That(visit.Chart, Is.EqualTo(chart.name));
            Assert.That(visit.End, Is.EqualTo(ended.SessionTime).Within(1e-6), "the Chart Visit's end");
        }

        // ---- Chart Visits (#52) ----

        /// <summary>Turns the head to look straight up, where the Space has no Chart.</summary>
        private IEnumerator LookUp() => Rig.LookAt(Camera.main.transform.position + Vector3.up * 10);

        /// <summary>
        /// Looks up, walks to <paramref name="place"/>, eyes <paramref name="eyeHeight"/> above the floor, faces the
        /// middle of <paramref name="chart"/> for 3 s, then looks up again, ending that Visit, and gives it to
        /// <paramref name="visited"/>.
        /// </summary>
        private IEnumerator VisitFrom(GameObject chart, Vector3 place, float eyeHeight, Action<ChartVisit> visited)
        {
            yield return LookUp();
            yield return Rig.WalkTo(new Vector3(place.x, 0, place.z), eyeHeight);
            yield return Rig.LookAt(MiddleOfChart(chart));
            Assert.That(Events().OfType<ChartFaced>().Last().Chart, Is.EqualTo(chart.name), "the faced Chart");
            yield return Hold(3);
            yield return LookUp();
            var visit = Visits().Last();
            Assert.That(visit.Chart, Is.EqualTo(chart.name), "the last Chart Visit's Chart");
            visited(visit);
        }

        /// <summary>
        /// A place on the floor <paramref name="distance"/> from the middle of <paramref name="chart"/>,
        /// <paramref name="azimuth"/> degrees round from straight out of its front, toward its right as a User in
        /// front of it sees it.
        /// </summary>
        private static Vector3 AroundChart(GameObject chart, float azimuth, float distance)
        {
            var a = azimuth * Mathf.Deg2Rad;
            // The Chart's front faces its own -z, and its right, seen from there, is its own +x.
            var place = MiddleOfChart(chart) +
                        chart.transform.rotation * new Vector3(Mathf.Sin(a), 0, -Mathf.Cos(a)) * distance;
            return new Vector3(place.x, 0, place.z);
        }

        [UnityTest]
        public IEnumerator HeadSampledLines_MatchHeadCsvRows_AndSpaceOpenedGivesEachChartABoundsBoxAsBigAsItDraws()
        {
            yield return OpenOnTheTestClock();
            var charts = ChartsLeftToRight();
            yield return Hold(0.5);
            yield return Rig.LookAt(MiddleOfChart(charts[0]));
            yield return Hold(0.5);
            yield return Rig.WalkTo(new Vector3(0.5f, 0, 0.3f));
            yield return Hold(0.5);

            var sampled = Events().OfType<HeadSampled>().ToArray();
            var rows = Lines("head.csv").Skip(1)
                .Select(l => l.Split(',').Select(v => double.Parse(v, CultureInfo.InvariantCulture)).ToArray())
                .ToArray();
            Assert.That(sampled.Select(s => s.SessionTime),
                Is.EqualTo(Enumerable.Range(0, 16).Select(k => k / 10.0)).Within(1e-6),
                "head samples, one each tenth of a second from 0 to 1.5 s");
            Assert.That(sampled.Length, Is.EqualTo(rows.Length), "head_sampled lines against head.csv rows");
            for (var i = 0; i < rows.Length; i++)
            {
                var p = sampled[i].Pose;
                Assert.That(new[] { sampled[i].SessionTime, p.X, p.Y, p.Z, p.Qx, p.Qy, p.Qz, p.Qw },
                    Is.EqualTo(rows[i]).Within(1e-6), "head_sampled " + i + " against head.csv");
            }

            var last = sampled.Last().Pose;
            Assert.That(new[] { last.X, last.Y, last.Z }, Is.EqualTo(new[] { 0.5, SimulatedRig.EyeHeight, 0.3 })
                .Within(1e-4), "the last head sample, where the User walked to");

            // No Spec sets a width or height, so each Chart plots on DXR's default 0.5 m by 0.5 m, its axes' labels and
            // titles beyond that: a little for a flat Chart, and up to about 0.6 m more across for the 3D one, whose
            // third axis has labels and a title of its own.
            var opened = (SpaceOpened)Events().First();
            Assert.That(opened.Charts.Select(c => c.Spec), Is.EqualTo(charts.Select(c => c.name)));
            foreach (var chart in opened.Charts)
            {
                var flat = chart.Spec != "10-displacement-3d.json";
                Assert.That(chart.Max.X - chart.Min.X, Is.InRange(0.5, flat ? 0.8 : 1.2), chart.Spec + "'s width");
                Assert.That(chart.Max.Y - chart.Min.Y, Is.InRange(0.5, 0.8), chart.Spec + "'s height");
            }
        }

        [UnityTest]
        public IEnumerator FacingTheMiddleChartAbout5s_ThenTurning_WritesOneChartVisit_V1_LastingAbout5s()
        {
            yield return OpenOnTheTestClock();
            var charts = ChartsLeftToRight();
            yield return Hold(5);
            Assert.That(Visits(), Is.Empty, "written before turning");

            yield return Rig.LookAt(MiddleOfChart(charts[2]));

            var visit = Visits().Single();
            Assert.That((visit.Id, visit.Chart), Is.EqualTo(("V1", charts[1].name)));
            Assert.That(visit.Duration, Is.EqualTo(5).Within(0.05));
        }

        [UnityTest]
        public IEnumerator HeadSweepAcrossAChart_WritesNoChartVisitForIt_ThoughItsChartFacedIsLogged()
        {
            yield return OpenOnTheTestClock();
            var charts = ChartsLeftToRight();

            yield return Rig.LookAt(MiddleOfChart(charts[0]));
            yield return Hold(2);
            yield return Rig.LookAt(MiddleOfChart(charts[1]));
            yield return Clock.Pass(0.3);
            yield return Rig.LookAt(MiddleOfChart(charts[2]));
            yield return Hold(2);
            yield return LookUp();

            Assert.That(Events().OfType<ChartFaced>().Select(f => f.Chart),
                Is.EqualTo(new[] { charts[1].name, charts[0].name, charts[1].name, charts[2].name, null }));
            Assert.That(Visits().Select(v => v.Chart), Is.EqualTo(new[] { charts[0].name, charts[2].name }));
        }

        [UnityTest]
        public IEnumerator FacingAChartFromTheMiddleOfTheArc_ItsViewpointIsFront_AtAboutTheArcsRadius()
        {
            yield return OpenOnTheTestClock();
            var chart = ChartsLeftToRight()[1];
            ChartVisit visit = null;

            yield return VisitFrom(chart, SimulatedRig.StartingPlace, SimulatedRig.EyeHeight, v => visit = v);

            var viewpoint = visit.Viewpoint;
            Assert.That(viewpoint.NearestView, Is.EqualTo("front"));
            Assert.That(viewpoint.AzimuthMean, Is.EqualTo(0).Within(10));
            // The arc's radius is 2.2 m, or a little more for wide Charts.
            Assert.That(viewpoint.DistanceMean, Is.InRange(2.2, 2.6));
        }

        [UnityTest]
        public IEnumerator FacingAChartFromItsRightSide_AzimuthIsBetween45And90_OnTheSide_AndFromItsLeftNegative()
        {
            yield return OpenOnTheTestClock();
            var charts = ChartsLeftToRight();
            ChartVisit right = null, left = null;

            // The end Charts, whose sides away from the arc have nothing beside them.
            yield return VisitFrom(charts[2], AroundChart(charts[2], 70, 1.5f), SimulatedRig.EyeHeight, v => right = v);
            yield return VisitFrom(charts[0], AroundChart(charts[0], -70, 1.5f), SimulatedRig.EyeHeight, v => left = v);

            Assert.That(right.Viewpoint.AzimuthMean, Is.InRange(45.0, 90.0), "from the right");
            Assert.That(right.Viewpoint.NearestView, Is.EqualTo("side"), "from the right");
            Assert.That(left.Viewpoint.AzimuthMean, Is.Negative, "from the left");
        }

        [UnityTest]
        public IEnumerator CrouchedBelowAChart_ElevationIsNegative_AndStandingTallCloseToIt_Positive()
        {
            yield return OpenOnTheTestClock();
            var chart = ChartsLeftToRight()[1];
            ChartVisit crouched = null, tall = null;

            yield return VisitFrom(chart, AroundChart(chart, 0, 1), 0.6f, v => crouched = v);
            yield return VisitFrom(chart, AroundChart(chart, 0, 0.8f), 2.1f, v => tall = v);

            Assert.That(crouched.Viewpoint.ElevationMean, Is.Negative, "crouched");
            Assert.That(tall.Viewpoint.ElevationMean, Is.Positive, "standing tall");
        }

        [UnityTest]
        public IEnumerator AfterAChartIsTurnedAQuarterTurnByItsAnchor_FacingItsFrontFromWhereItNowPoints_IsFront()
        {
            yield return OpenOnTheTestClock();
            var chart = ChartsLeftToRight()[1];
            var anchor = MiddleOfAnchor(chart);
            // Close to the anchor, so the Chart swings round near the User, not into the next Chart.
            var front = chart.transform.rotation * Vector3.back;
            yield return Rig.WalkTo(new Vector3(anchor.x, 0, anchor.z) + front * 0.8f);
            var hand = GameObject.Find("RightHand Controller").transform.position;
            var turnedFrom = chart.transform.rotation;

            // A ray turned a quarter turn about the vertical, at the same tilt, turns the Chart with it.
            yield return Move(Hand.Right, chart, hand + Quaternion.Euler(0, 90, 0) * (anchor - hand));
            Assert.That(Quaternion.Angle(chart.transform.rotation, turnedFrom), Is.EqualTo(90).Within(5),
                "how far the Chart turned");

            ChartVisit visit = null;
            yield return VisitFrom(chart, AroundChart(chart, 0, 1.5f), SimulatedRig.EyeHeight, v => visit = v);

            Assert.That(visit.Viewpoint.NearestView, Is.EqualTo("front"));
        }

        [UnityTest]
        public IEnumerator VisitListsItsDwells_EachNamingIt_AndSweptRowsAreInItsSkims_NotItsDwells()
        {
            yield return OpenOnTheTestClock();
            var charts = ChartsLeftToRight();
            yield return Hold(2);

            yield return DwellOn(Hand.Right, charts[1], 0);
            yield return DwellOn(Hand.Right, charts[1], 3);
            yield return Rig.AimRay(Hand.Right, MarkOn(charts[1], 1));
            yield return Clock.Pass(0.05);
            yield return Rig.AimRay(Hand.Right, MarkOn(charts[1], 5));
            yield return Clock.Pass(0.05);
            yield return Rig.AimAtNothing(Hand.Right);
            yield return Hold(0.5);
            yield return Rig.LookAt(MiddleOfChart(charts[0]));

            var visit = Visits().Single();
            Assert.That(visit.Dwells, Is.EqualTo(new[] { "D1", "D2" }));
            Assert.That(Dwells().Select(d => (d.Id, d.RowIndex, d.ChartVisit)),
                Is.EqualTo(new[] { ("D1", 0, "V1"), ("D2", 3, "V1") }));
            Assert.That(visit.Skims.Select(s => (s.Chart, s.RowIndex, s.Hovers)),
                Is.EqualTo(new[] { (charts[1].name, 1, 1), (charts[1].name, 5, 1) }));
            Assert.That(visit.Skims.Select(s => s.Seconds), Has.All.EqualTo(0.05).Within(0.01));
        }

        [UnityTest]
        public IEnumerator DwellHeldWhileTurningToTheNextChart_NamesTheFirstVisit_WrittenOnlyAfterTheDwell()
        {
            yield return OpenOnTheTestClock();
            var charts = ChartsLeftToRight();
            yield return Hold(2);

            yield return Rig.AimRay(Hand.Right, MarkOn(charts[1], 3));
            yield return Hold(1);
            yield return Rig.LookAt(MiddleOfChart(charts[0]));
            yield return Hold(2);
            Assert.That(Written(), Is.Empty, "written while the Dwell went on");
            yield return Rig.AimAtNothing(Hand.Right);
            yield return Hold(0.5);

            var written = Written();
            Assert.That(written.Select(r => r.Id), Is.EqualTo(new[] { "D1", "V1" }));
            Assert.That(((Dwell)written[0]).ChartVisit, Is.EqualTo("V1"));
            Assert.That(((ChartVisit)written[1]).Chart, Is.EqualTo(charts[1].name));
        }

        [UnityTest]
        public IEnumerator StoppingTheSpaceWhileFacingAChart_EndsAttentionWithItsVisit_EndingAtSessionEnded()
        {
            yield return OpenOnTheTestClock();
            var chart = ChartsLeftToRight()[1];
            yield return Hold(3);

            StopTheSpace();

            var ended = Events().Last();
            Assert.That(ended, Is.TypeOf<SessionEnded>(), "the last event");
            var visit = (ChartVisit)Written().Last();
            Assert.That((visit.Id, visit.Chart), Is.EqualTo(("V1", chart.name)));
            Assert.That(visit.End, Is.EqualTo(ended.SessionTime).Within(1e-6));
        }

        [UnityTest]
        public IEnumerator StoppingTheSpaceWhileARayRestsOnAMark_FinishesItsDwell_BeforeSessionEndedComesLast()
        {
            yield return OpenOnTheTestClock("--condition", "none");
            var chart = ChartsLeftToRight()[1];
            yield return Hold(2);
            yield return Rig.AimRay(Hand.Right, MarkOn(chart, 3));
            yield return Hold(2);

            StopTheSpace();

            Assert.That(Events().Last(), Is.TypeOf<SessionEnded>(), "the last event");
            Assert.That(Dwells().Select(d => d.Id), Is.EqualTo(new[] { "D1" }), "the Dwell the session's end finished");
        }
    }
}
