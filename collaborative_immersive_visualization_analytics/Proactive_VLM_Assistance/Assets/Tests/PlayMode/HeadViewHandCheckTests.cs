using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using static ProactiveVLM.Tests.TestSpace;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// The Quest 2 hand checks of the head's pose, the Charts in view and the faced Chart (#50), run on the simulated
    /// headset (<see cref="SimulatedRig"/>): the Space's own camera follows it, so each check goes through the head's
    /// tracked pose into <c>events.jsonl</c> and <c>head.csv</c> as it would on the headset.
    /// </summary>
    public class HeadViewHandCheckTests : RigFixture
    {
        /// <summary>The cars Space's Charts, left to right along the arc.</summary>
        private static readonly string[] CarsCharts =
            { "01-horsepower-mpg.json", "02-cylinders-horsepower.json", "10-displacement-3d.json" };

        /// <summary>Every Chart the faced Chart changed to, in order: its Spec file, or null for none.</summary>
        private string[] FacedCharts() => Events().OfType<ChartFaced>().Select(f => f.Chart).ToArray();

        /// <summary><c>head.csv</c>'s rows: the session time, and the head's position and rotation.</summary>
        private (double Time, Vector3 Position, Quaternion Rotation)[] HeadRows()
        {
            var lines = Lines("head.csv");
            Assert.That(lines[0], Is.EqualTo(HeadSamples.Header));
            return lines.Skip(1).Select(line =>
            {
                var v = line.Split(',').Select(n => double.Parse(n, CultureInfo.InvariantCulture)).ToArray();
                return (v[0], new Vector3((float)v[1], (float)v[2], (float)v[3]),
                    new Quaternion((float)v[4], (float)v[5], (float)v[6], (float)v[7]));
            }).ToArray();
        }

        /// <summary>The corners of the boxes around each thing a Chart draws, in the Space.</summary>
        private static IEnumerable<Vector3> Corners(GameObject chart) =>
            chart.GetComponentsInChildren<Renderer>().SelectMany(r => new[] { -1, 1 }.SelectMany(x =>
                new[] { -1, 1 }.SelectMany(y => new[] { -1, 1 }.Select(z =>
                    r.bounds.center + Vector3.Scale(r.bounds.extents, new Vector3(x, y, z))))));

        private static Vector3 Head => Camera.main.transform.position;

        /// <summary>
        /// Degrees about the vertical from straight ahead (+z) to <paramref name="direction"/>: negative to the left,
        /// positive to the right.
        /// </summary>
        private static float Yaw(Vector3 direction) => Mathf.Atan2(direction.x, direction.z) * Mathf.Rad2Deg;

        /// <summary>
        /// Degrees about the vertical from straight ahead to <paramref name="point"/>, seen from the head.
        /// </summary>
        private static float YawTo(Vector3 point) => Yaw(point - Head);

        /// <summary>
        /// Turns the head to <paramref name="yaw"/> degrees right of straight ahead, looking at the height of
        /// <paramref name="chartMiddle"/> where the Charts stand.
        /// </summary>
        private IEnumerator LookAlong(float yaw, Vector3 chartMiddle)
        {
            var ahead = Vector3.ProjectOnPlane(chartMiddle - Head, Vector3.up).magnitude;
            var turned = Quaternion.Euler(0, yaw, 0) * Vector3.forward * ahead;
            yield return Rig.LookAt(new Vector3(Head.x + turned.x, chartMiddle.y, Head.z + turned.z));
        }

        // ---- At the start ----

        [UnityTest]
        public IEnumerator FacingStraightAheadAtTheStart_LogsTheChartsInViewLeftToRight_ThenTheMiddleChartFaced()
        {
            yield return Open("--dataset", "cars");

            // Leaving out the head samples, which go to head.csv too.
            var events = Events().Where(e => !(e is HeadSampled)).ToArray();
            Assert.That(events[0], Is.InstanceOf<SpaceOpened>());
            Assert.That(events[1], Is.InstanceOf<ChartsInView>());
            Assert.That(((ChartsInView)events[1]).Charts, Is.EqualTo(CarsCharts), "the Charts in view");
            Assert.That(events[2], Is.InstanceOf<ChartFaced>());
            Assert.That(((ChartFaced)events[2]).Chart, Is.EqualTo(CarsCharts[1]), "the faced Chart");
        }

        // ---- Turning along the arc ----

        /// <summary>
        /// Turns to the leftmost Chart, then slowly, two degrees a tenth of a second, to the rightmost, resting on each
        /// Chart's middle a while with the head wavering by a degree or so, as a reader's does.
        /// </summary>
        /// <param name="clock">The session's clock, which the turn moves on.</param>
        /// <param name="looked">Filled with each time on the clock and the yaw the head turned to then.</param>
        private IEnumerator TurnFromLeftmostToRightmost(HandClock clock, List<(double Time, float Yaw)> looked)
        {
            var middles = ChartsLeftToRight().Select(c => BoundsOf(c).center).ToArray();
            IEnumerator Look(float yaw)
            {
                yield return LookAlong(yaw, middles[1]);
                looked.Add((clock.Elapsed.TotalSeconds, yaw));
                yield return clock.Pass(0.1);
            }

            for (var i = 0; i < middles.Length; i++)
            {
                var middle = YawTo(middles[i]);
                for (var rest = 0; rest < 6; rest++) yield return Look(middle + (rest % 2 == 0 ? 1.2f : -0.8f));
                if (i == middles.Length - 1) break;
                for (var yaw = middle + 2; yaw < YawTo(middles[i + 1]); yaw += 2) yield return Look(yaw);
            }
        }

        [UnityTest]
        public IEnumerator TurningSlowlyLeftToRight_FacesEachChartOnceInArcOrder_SwitchingInTheGapsBetweenThem()
        {
            Clock = new HandClock();
            yield return Open("--dataset", "cars");
            var looked = new List<(double Time, float Yaw)>();

            yield return TurnFromLeftmostToRightmost(Clock, looked);

            // Facing the middle Chart at the start, then each in turn, with none back and forth in between.
            var faced = Events().OfType<ChartFaced>().ToArray();
            Assert.That(faced.Select(f => f.Chart), Is.EqualTo(new[] { CarsCharts[1] }.Concat(CarsCharts)));
            var charts = ChartsLeftToRight();
            for (var i = 1; i < charts.Length; i++)
            {
                // Where the head crosses the gap: from the right edge of what one Chart draws to the left edge of the
                // next's, give or take a degree for the slack in the boxes around what each draws.
                var gap = (From: Corners(charts[i - 1]).Max(YawTo), To: Corners(charts[i]).Min(YawTo));
                var switched = looked.Single(l => l.Time == faced[i + 1].SessionTime).Yaw;
                Assert.That(switched, Is.InRange(gap.From - 1, gap.To + 1),
                    "where " + charts[i].name + " came to be faced, the gap being " + gap);
            }
        }

        [UnityTest]
        public IEnumerator EachChartFaced_FallsAmongTheHeadCsvRows_WhereTheHeadWasTurningTowardIt()
        {
            Clock = new HandClock();
            yield return Open("--dataset", "cars");
            var looked = new List<(double Time, float Yaw)>();

            yield return TurnFromLeftmostToRightmost(Clock, looked);

            var rows = HeadRows();
            var middles = ChartsLeftToRight().Select(c => YawTo(BoundsOf(c).center)).ToArray();
            var faced = Events().OfType<ChartFaced>().Skip(2).ToArray();
            Assert.That(faced.Select(f => f.Chart), Is.EqualTo(CarsCharts.Skip(1)));
            for (var i = 0; i < faced.Length; i++)
            {
                var before = rows.Last(r => r.Time <= faced[i].SessionTime);
                var after = rows.First(r => r.Time > faced[i].SessionTime);
                var yaws = (Before: Yaw(before.Rotation * Vector3.forward),
                    After: Yaw(after.Rotation * Vector3.forward));
                // Between the Chart turned from and the Chart turned to, and turning toward the latter.
                var description = faced[i].Chart + " faced at " + faced[i].SessionTime + ", the head turning from " +
                                  yaws.Before + " at " + before.Time + " to " + yaws.After + " at " + after.Time;
                Assert.That(yaws.Before, Is.InRange(middles[i], middles[i + 1]), description);
                Assert.That(yaws.After, Is.InRange(middles[i], middles[i + 1]), description);
                Assert.That(yaws.After, Is.GreaterThan(yaws.Before), description);
            }
        }

        // ---- Looking up, down and away ----

        [UnityTest]
        public IEnumerator TiltingDownToReadTheXAxis_KeepsTheChartFaced_AndTheCeilingOrFloorFacesNone()
        {
            yield return Open("--dataset", "cars");
            var chart = ChartsLeftToRight()[1];
            var drawn = BoundsOf(chart);

            // To the x axis along the bottom of what the Chart draws, and a little past it, as eyes reading its labels
            // leave the head just off the edge.
            var bottom = new Vector3(drawn.center.x, drawn.min.y, drawn.center.z);
            yield return Rig.LookAt(bottom);
            var below = bottom - Head;
            yield return Rig.LookAt(Head + Quaternion.AngleAxis(5, Vector3.Cross(Vector3.up, below)) * below);
            Assert.That(FacedCharts(), Is.EqualTo(new[] { chart.name }), "reading the x axis");

            yield return Rig.LookAt(Head + new Vector3(0, 2, 0.5f));
            Assert.That(FacedCharts(), Is.EqualTo(new[] { chart.name, null }), "looking at the ceiling");

            yield return Rig.LookAt(drawn.center);
            yield return Rig.LookAt(new Vector3(Head.x, 0, Head.z + 0.5f));
            Assert.That(FacedCharts(), Is.EqualTo(new[] { chart.name, null, chart.name, null }),
                "looking at the floor");
        }

        [UnityTest]
        public IEnumerator TurningTheBackOnTheArc_LeavesNoChartInView_AndTurningBackListsThemAgain()
        {
            yield return Open("--dataset", "cars");
            var middle = BoundsOf(ChartsLeftToRight()[1]).center;
            ChartsInView Last() => Events().OfType<ChartsInView>().Last();

            for (var yaw = 30; yaw <= 180; yaw += 30) yield return LookAlong(yaw, middle);
            Assert.That(Last().Charts, Is.Empty, "with the back on the arc");
            Assert.That(FacedCharts().Last(), Is.Null, "the faced Chart with the back on the arc");

            for (var yaw = 150; yaw >= 0; yaw -= 30) yield return LookAlong(yaw, middle);
            Assert.That(Last().Charts, Is.EqualTo(CarsCharts), "turned back");
            Assert.That(FacedCharts().Last(), Is.EqualTo(CarsCharts[1]), "the faced Chart turned back");
        }

        // ---- A Chart carried somewhere new ----

        [UnityTest]
        public IEnumerator ChartCarriedSomewhereNew_IsFacedAtItsNewPlace_AndNotAtItsOld()
        {
            yield return Open("--dataset", "cars");
            var chart = ChartsLeftToRight()[0];
            var anchor = chart.transform.Find("DxRAnchor").GetComponent<Renderer>();
            var oldPlace = BoundsOf(chart).center;

            // DXR ignores the first grab after the Space opens, so the User grabs twice, then sweeps the ray round to
            // their left, the anchor following along it.
            yield return Rig.LookAt(oldPlace);
            yield return Rig.AimRay(Hand.Right, anchor.bounds.center);
            yield return Rig.Press(Hand.Right, TouchButton.Grip);
            yield return Rig.Release(Hand.Right, TouchButton.Grip);
            yield return Rig.Press(Hand.Right, TouchButton.Grip);
            var hand = GameObject.Find("RightHand Controller").transform.position;
            var reach = anchor.bounds.center - hand;
            for (var turn = 10; turn <= 60; turn += 10)
                yield return Rig.AimRay(Hand.Right, hand + Quaternion.Euler(0, -turn, 0) * reach);
            yield return Rig.Release(Hand.Right, TouchButton.Grip);
            yield return Rig.AimAtNothing(Hand.Right);
            var newPlace = BoundsOf(chart).center;
            Assert.That(Vector3.Distance(newPlace, oldPlace), Is.GreaterThan(1), "how far the Chart was carried");

            yield return Rig.LookAt(newPlace);
            Assert.That(FacedCharts().Last(), Is.EqualTo(chart.name), "facing its new place");
            yield return Rig.LookAt(oldPlace);
            Assert.That(FacedCharts().Last(), Is.Not.EqualTo(chart.name), "facing its old place");
        }

        // ---- head.csv ----

        [UnityTest]
        public IEnumerator HeadCsv_HasAboutTenRowsASecond_EachInALaterTenth_FollowingTheHeadAsItWalks()
        {
            Clock = new HandClock();
            yield return Open("--dataset", "cars");
            // Where the head stood as the clock moved on from each time: the User walks 1.5 m to the right and
            // 1.5 m back over 3 s, at 20 frames a second.
            var stood = new List<(double Time, Vector3 Head)>();
            for (var step = 1; step <= 60; step++)
            {
                var place = SimulatedRig.StartingPlace + new Vector3(step * 0.025f, 0, -step * 0.025f);
                yield return Rig.WalkTo(place);
                stood.Add((Clock.Elapsed.TotalSeconds, place + Vector3.up * SimulatedRig.EyeHeight));
                yield return Clock.Pass(0.05);
            }

            var rows = HeadRows();
            Assert.That(rows.Length, Is.InRange(29, 32), "rows over 3 s");
            // Each row's tenth of a second, its time read to the microsecond, as a time a rounding error short of a
            // tenth is that tenth.
            var tenths = rows.Select(r => System.Math.Floor(System.Math.Round(r.Time * HeadSamples.PerSecond, 5)))
                .ToArray();
            Assert.That(tenths, Is.Unique.And.Ordered, string.Join(", ", rows.Select(r => r.Time)));
            foreach (var row in rows)
            {
                var head = stood.Where(s => s.Time < row.Time).Select(s => s.Head)
                    .DefaultIfEmpty(SimulatedRig.StartingPlace + Vector3.up * SimulatedRig.EyeHeight).Last();
                Assert.That(Vector3.Distance(row.Position, head), Is.LessThan(1e-4f), "the head at " + row.Time);
            }

            Assert.That(rows.Last().Position.y, Is.EqualTo(SimulatedRig.EyeHeight).Within(1e-4f), "eye height");
        }
    }
}
