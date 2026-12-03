using System.Collections;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using ProactiveVLM.SpaceModel;
using UnityEngine;
using UnityEngine.TestTools;
using UnityEngine.TestTools.Utils;
using UnityEngine.XR.Interaction.Toolkit;
using static ProactiveVLM.Tests.TestSpace;

namespace ProactiveVLM.Tests
{
    public partial class HandCheckTests
    {
        // ---- Mark hovers, Chart grabs and controller buttons (#49) ----

        /// <summary>The row index of each of a Chart's Marks, one per row of cars.csv, left to right.</summary>
        private static int[] RowsLeftToRight(GameObject chart) =>
            Enumerable.Range(0, CarsRows().Length).OrderBy(i => MiddleOf(Dxr.Charts.MarkFor(chart, i)).x).ToArray();

        [UnityTest]
        public IEnumerator SweepingARayFastAcrossAChart_LogsAHoverOfEachMarkItCrosses_HoweverBrief()
        {
            yield return Open("--dataset", "cars");
            var chart = ChartsLeftToRight()[0];
            var rows = RowsLeftToRight(chart);

            // One rig move per Mark, a frame or two each: far quicker than a tooltip can be read.
            foreach (var row in rows) yield return Rig.AimRay(Hand.Right, MiddleOf(Dxr.Charts.MarkFor(chart, row)));
            yield return Rig.AimAtNothing(Hand.Right);

            var events = Events();
            foreach (var row in rows)
            {
                bool OnIt(Hand hand, string on, int index) => (hand, on, index) == (Hand.Right, chart.name, row);
                var started = events.OfType<MarkHoverStarted>().Count(e => OnIt(e.Hand, e.Chart, e.RowIndex));
                var ended = events.OfType<MarkHoverEnded>().Count(e => OnIt(e.Hand, e.Chart, e.RowIndex));
                Assert.That(started, Is.GreaterThan(0), "row " + row + "'s hovers started");
                Assert.That(ended, Is.EqualTo(started), "row " + row + "'s hovers ended");
            }
        }

        /// <summary>The Marks each hand hovers now, as <c>events.jsonl</c> has it: each hover started and not ended.</summary>
        private HashSet<(Hand Hand, string Chart, int RowIndex)> HoversGoingOn()
        {
            var going = new HashSet<(Hand, string, int)>();
            foreach (var e in Events())
            {
                if (e is MarkHoverStarted started) going.Add((started.Hand, started.Chart, started.RowIndex));
                if (e is MarkHoverEnded ended) going.Remove((ended.Hand, ended.Chart, ended.RowIndex));
            }

            return going;
        }

        /// <summary>The Marks <paramref name="hand"/>'s ray hovers now, as XRI has it.</summary>
        private static HashSet<(Hand Hand, string Chart, int RowIndex)> HoveredBy(Hand hand) =>
            new HashSet<(Hand, string, int)>(GameObject.Find(hand + "Hand Controller").GetComponent<XRRayInteractor>()
                .interactablesHovered.Select(Dxr.Charts.ReadMark).Where(m => m != null)
                .Select(m => (hand, m.Chart, m.RowIndex)));

        [UnityTest]
        public IEnumerator RayThroughAClusterInA3DChart_LogsEveryMarkXriHovers_WhileTheTooltipShowsOneOfTheirRows()
        {
            yield return Open("--dataset", "cars");
            var chart = ChartsLeftToRight().Single(c => c.name.StartsWith("10-"));
            var middles = Enumerable.Range(0, CarsRows().Length)
                .Select(i => MiddleOf(Dxr.Charts.MarkFor(chart, i))).ToArray();
            // The two Marks most nearly one behind the other as the User sees them, the nearer first.
            var eye = Camera.main.transform.position;
            var (near, far) = (from a in Enumerable.Range(0, middles.Length)
                    from b in Enumerable.Range(0, middles.Length)
                    where Vector3.Distance(middles[a], eye) < Vector3.Distance(middles[b], eye)
                    orderby Vector3.Dot((middles[b] - middles[a]).normalized, (middles[a] - eye).normalized) descending
                    select (a, b)).First();

            // Stand so the right hand is 1 m before the nearer Mark, on the line through both, and aim through them.
            var handFromHead = GameObject.Find("RightHand Controller").transform.position - eye;
            var through = (middles[far] - middles[near]).normalized;
            var head = middles[near] - through - handFromHead;
            yield return Rig.WalkTo(new Vector3(head.x, 0, head.z), head.y);
            yield return Rig.AimRay(Hand.Right, middles[far]);

            var hovered = HoveredBy(Hand.Right);
            Assert.That(hovered, Is.SupersetOf(new[] { (Hand.Right, chart.name, near), (Hand.Right, chart.name, far) }),
                "the Marks XRI hovers");
            Assert.That(HoversGoingOn(), Is.EquivalentTo(hovered), "the hovers events.jsonl has going on");
            var shown = TooltipRow(chart);
            Assert.That(shown, Is.Not.Null, "no tooltip shows");
            Assert.That(hovered.Select(h => CarsRows()[h.RowIndex]), Has.Member(shown),
                "the tooltip shows a row the ray hovers");
        }

        [UnityTest]
        public IEnumerator BothRaysOnOneChart_LogBothHandsHovers_ThoughItsOneTooltipShowsOneRow()
        {
            yield return Open("--dataset", "cars");
            var chart = ChartsLeftToRight()[1];
            var rows = RowsLeftToRight(chart);
            var (left, right) = (rows.First(), rows.Last());

            yield return Rig.AimRay(Hand.Left, MiddleOf(Dxr.Charts.MarkFor(chart, left)));
            yield return Rig.AimRay(Hand.Right, MiddleOf(Dxr.Charts.MarkFor(chart, right)));

            Assert.That(HoversGoingOn(),
                Is.SupersetOf(new[] { (Hand.Left, chart.name, left), (Hand.Right, chart.name, right) }));
            Assert.That(HoversGoingOn(), Is.EquivalentTo(HoveredBy(Hand.Left).Union(HoveredBy(Hand.Right))),
                "the hovers events.jsonl has going on, against XRI's");
            var shown = TooltipRow(chart);
            Assert.That(shown, Is.Not.Null, "no tooltip shows");
            Assert.That(new[] { CarsRows()[left], CarsRows()[right] }, Has.Member(shown),
                "the tooltip shows one of the two rows");
        }

        /// <summary>Where a Chart stands, as <c>events.jsonl</c> logs it.</summary>
        private static (Vector3 Position, Quaternion Rotation) PoseOf(GameObject chart) =>
            (chart.transform.position, chart.transform.rotation);

        private static (Vector3 Position, Quaternion Rotation) PoseOf(ChartGrabEvent grab) =>
            (new Vector3((float)grab.Pose.X, (float)grab.Pose.Y, (float)grab.Pose.Z),
                new Quaternion((float)grab.Pose.Qx, (float)grab.Pose.Qy, (float)grab.Pose.Qz, (float)grab.Pose.Qw));

        private static void AssertSamePose((Vector3 Position, Quaternion Rotation) actual,
            (Vector3 Position, Quaternion Rotation) expected, string what)
        {
            Assert.That(Vector3.Distance(actual.Position, expected.Position), Is.LessThan(1e-4f), what + "'s position");
            Assert.That(Quaternion.Angle(actual.Rotation, expected.Rotation), Is.LessThan(0.01f), what + "'s rotation");
        }

        /// <summary>
        /// Grabs the middle Chart's anchor with the right grip for the first time since the Space opened, swings the
        /// ray half a metre right while holding it, and lets go.
        /// </summary>
        private IEnumerator GrabTheMiddleChartFirst(GameObject chart)
        {
            var anchor = MiddleOfAnchor(chart);
            yield return Rig.AimRay(Hand.Right, anchor);
            yield return Rig.Press(Hand.Right, TouchButton.Grip);
            yield return Rig.AimRay(Hand.Right, anchor + Vector3.right * 0.5f);
            yield return Rig.Release(Hand.Right, TouchButton.Grip);
        }

        [UnityTest]
        public IEnumerator FirstGrabOfAChartsAnchor_DoesntMoveIt_YetLogsTheGrabAndRelease_WithTheSamePose()
        {
            yield return Open("--dataset", "cars");
            var chart = ChartsLeftToRight()[1];
            var before = PoseOf(chart);

            yield return GrabTheMiddleChartFirst(chart);

            AssertSamePose(PoseOf(chart), before, "the Chart, after DXR ignored the grab,");
            var grabs = Events().OfType<ChartGrabEvent>().ToArray();
            Assert.That(grabs.Select(g => g.GetType()), Is.EqualTo(new[] { typeof(ChartGrabbed), typeof(ChartReleased) }));
            foreach (var grab in grabs)
            {
                Assert.That((grab.Hand, grab.Chart), Is.EqualTo((Hand.Right, chart.name)));
                AssertSamePose(PoseOf(grab), before, grab.Type);
            }
        }

        [UnityTest]
        public IEnumerator SecondGrab_MovingAChart1mRightAndTurningIt_LogsItsPoseBeforeAtTheGrab_AndAfterAtTheRelease()
        {
            yield return Open("--dataset", "cars");
            var chart = ChartsLeftToRight()[1];
            yield return GrabTheMiddleChartFirst(chart);
            var before = PoseOf(chart);

            yield return Rig.AimRay(Hand.Right, MiddleOfAnchor(chart));
            yield return Rig.Press(Hand.Right, TouchButton.Grip);
            // DXR keeps the anchor where the ray was when it grabbed, as far along it as it hit; so to carry the anchor
            // 1 m right with the ray turned 20 degrees right, the User steps to where the turned ray reaches it there.
            var controller = GameObject.Find("RightHand Controller").transform;
            Assert.That(controller.GetComponent<XRRayInteractor>().TryGetCurrent3DRaycastHit(out var hit), Is.True,
                "the ray isn't on the anchor");
            var to = AnchorOf(chart).position + Vector3.right;
            var turned = Quaternion.Euler(0, 20, 0) * controller.forward;
            var hand = to - turned * hit.distance;
            var head = hand - (controller.position - Camera.main.transform.position);
            yield return Rig.WalkTo(new Vector3(head.x, 0, head.z), head.y);
            yield return Rig.AimRay(Hand.Right, hand + turned * (hit.distance + 1));
            // DXR turns the Chart after moving it each frame, which shifts the anchor a little till the next.
            yield return null;
            yield return null;
            var after = PoseOf(chart);
            yield return Rig.Release(Hand.Right, TouchButton.Grip);

            Assert.That(after.Position.x - before.Position.x, Is.EqualTo(1).Within(0.05), "how far right it moved");
            Assert.That(Quaternion.Angle(after.Rotation, before.Rotation), Is.EqualTo(20).Within(1), "how far it turned");
            AssertSamePose(PoseOf(chart), after, "the Chart, let go,");
            var grabs = Events().OfType<ChartGrabEvent>().ToArray();
            Assert.That(grabs.Select(g => g.GetType()),
                Is.EqualTo(new[] { typeof(ChartGrabbed), typeof(ChartReleased), typeof(ChartGrabbed), typeof(ChartReleased) }));
            Assert.That(grabs.Select(g => (g.Hand, g.Chart)), Has.All.EqualTo((Hand.Right, chart.name)));
            AssertSamePose(PoseOf(grabs[2]), before, "the second chart_grabbed");
            AssertSamePose(PoseOf(grabs[3]), after, "the second chart_released");
        }

        // ---- Controller buttons (#49) ----

        /// <summary>The trigger and grip presses and releases logged so far, as (type, hand, button).</summary>
        private (string Type, Hand Hand, ControllerButton Button)[] ButtonEvents() =>
            Events().OfType<ButtonEvent>().Select(e => (e.Type, e.Hand, e.Button)).ToArray();

        [UnityTest]
        public IEnumerator TriggerAndGripOnEachHand_LogTheirPressAndRelease_WhetherTheRayIsOnAMarkOrOnNothing()
        {
            yield return Open("--dataset", "cars");
            var mark = MiddleOf(Dxr.Charts.MarkFor(ChartsLeftToRight()[1], 2));
            var expected = new List<(string, Hand, ControllerButton)>();

            foreach (var onAMark in new[] { false, true })
            foreach (var hand in new[] { Hand.Left, Hand.Right })
            {
                if (onAMark) yield return Rig.AimRay(hand, mark);
                else yield return Rig.AimAtNothing(hand);
                foreach (var (button, logged) in new[]
                         { (TouchButton.Trigger, ControllerButton.Trigger), (TouchButton.Grip, ControllerButton.Grip) })
                {
                    yield return Rig.Press(hand, button);
                    yield return Rig.Release(hand, button);
                    expected.Add(("button_pressed", hand, logged));
                    expected.Add(("button_released", hand, logged));
                }

                yield return Rig.AimAtNothing(hand);
            }

            Assert.That(ButtonEvents(), Is.EqualTo(expected));
        }

        [UnityTest]
        public IEnumerator HoldingATriggerFor3s_LogsItsPressAndRelease_3sApartOnTheSessionClock()
        {
            Clock = new HandClock();
            yield return Open("--dataset", "cars");

            yield return Rig.Press(Hand.Right, TouchButton.Trigger);
            yield return Clock.Pass(3);
            yield return Rig.Release(Hand.Right, TouchButton.Trigger);

            var presses = Events().OfType<ButtonEvent>().ToArray();
            Assert.That(presses.Select(e => (e.Type, e.Hand, e.Button)), Is.EqualTo(new[]
            {
                ("button_pressed", Hand.Right, ControllerButton.Trigger),
                ("button_released", Hand.Right, ControllerButton.Trigger),
            }));
            Assert.That(presses[1].SessionTime - presses[0].SessionTime, Is.EqualTo(3).Within(1e-3));
        }

        // ---- As in #38 ----

        /// <summary>The colour a controller's ray draws now, from the first key of the gradient its line takes.</summary>
        /// <remarks>
        /// XRI colours the line just before the frame renders, which batchmode never does, so this reads the gradient
        /// off what XRI decides it by: valid where the ray finds a target it can hover, unless it can select none of
        /// what it hovers (blocked), and invalid where it finds none.
        /// </remarks>
        private static Color RayColour(Hand hand)
        {
            var controller = GameObject.Find(hand + "Hand Controller");
            var ray = controller.GetComponent<XRRayInteractor>();
            var line = controller.GetComponentInChildren<XRInteractorLineVisual>();
            ray.TryGetHitInfo(out _, out _, out _, out var valid);
            var selectable = ray.interactablesHovered.OfType<IXRSelectInteractable>()
                .Any(i => ray.interactionManager.IsSelectPossible(ray, i));
            var gradient = !valid ? line.invalidColorGradient
                : selectable ? line.validColorGradient : line.blockedColorGradient;
            return gradient.colorKeys[0].color;
        }

        [UnityTest]
        public IEnumerator EachRay_DrawsBlueOnAMark_AndRedOnNothing()
        {
            yield return Open("--dataset", "cars");
            var mark = MiddleOf(Dxr.Charts.MarkFor(ChartsLeftToRight()[1], 2));
            // Saturated blue, #1E5AFF, over a Mark; red over nothing.
            var blue = new Color(0x1E / 255f, 0x5A / 255f, 1f);

            foreach (var hand in new[] { Hand.Left, Hand.Right })
            {
                yield return Rig.AimRay(hand, mark);
                Assert.That(RayColour(hand), Is.EqualTo(blue).Using(ColourWithin), hand + " ray on a Mark");
                yield return Rig.AimAtNothing(hand);
                Assert.That(RayColour(hand), Is.EqualTo(Color.red).Using(ColourWithin), hand + " ray on nothing");
            }
        }

        private static readonly ColorEqualityComparer ColourWithin = new ColorEqualityComparer(0.005f);
    }
}
