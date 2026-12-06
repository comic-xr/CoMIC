using System.Collections;
using System.Collections.Generic;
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
    /// The Quest 2 hand checks, run on a simulated headset and Touch controllers (<see cref="SimulatedRig"/>): the
    /// Space's own rig follows them, so each check goes through the controller's pose, the ray's raycast, XRI's hover
    /// and DXR's tooltip as it would on the headset.
    /// </summary>
    public partial class HandCheckTests : RigFixture
    {
        /// <summary>cars.csv's rows, each field with its value, in the CSV's order. No value in it is quoted.</summary>
        private static KeyValuePair<string, string>[][] CarsRows()
        {
            var lines = File.ReadAllLines(Path.Combine(DataRoot, "cars.csv"));
            var header = lines[0].Split(',');
            return lines.Skip(1).Select(l => l.Split(',')
                .Select((value, i) => new KeyValuePair<string, string>(header[i], value)).ToArray()).ToArray();
        }

        /// <summary>
        /// The row a Chart's DXR tooltip shows, read off its text, one <c>field: value</c> per line; null when it
        /// shows none.
        /// </summary>
        private static KeyValuePair<string, string>[] TooltipRow(GameObject chart)
        {
            // Only a showing tooltip is active; DXR's tooltip script is in Assembly-CSharp, so it's found by name.
            var shown = chart.GetComponentsInChildren<TextMesh>().Where(t => t.GetComponent("Tooltip") != null)
                .ToArray();
            Assert.That(shown.Length, Is.LessThanOrEqualTo(1), chart.name + " shows more than one tooltip");
            return shown.Length == 0
                ? null
                : shown[0].text.Split(new[] { '\n' }, System.StringSplitOptions.RemoveEmptyEntries).Select(line =>
                {
                    var colon = line.IndexOf(": ", System.StringComparison.Ordinal);
                    return new KeyValuePair<string, string>(line.Substring(0, colon), line.Substring(colon + 2));
                }).ToArray();
        }

        // ---- Mark hovers (#49) ----

        /// <summary>
        /// Aims <paramref name="hand"/>'s ray at row 2's Mark on the middle Chart, then off it at nothing, checking
        /// what <c>events.jsonl</c> logs and what the tooltip shows.
        /// </summary>
        private IEnumerator HoverAMark_ThenAimOff(Hand hand)
        {
            yield return Open("--dataset", "cars");
            var chart = ChartsLeftToRight()[1];
            var mark = Dxr.Charts.MarkFor(chart, 2);

            yield return Rig.AimRay(hand, MiddleOf(mark));

            var shown = TooltipRow(chart);
            var started = Events().OfType<MarkHoverStarted>().ToArray();
            Assert.That(started, Has.Length.EqualTo(1), "hovers started");
            Assert.That((started[0].Hand, started[0].Chart, started[0].RowIndex), Is.EqualTo((hand, chart.name, 2)));
            Assert.That(started[0].Row, Is.EqualTo(CarsRows()[2]));
            Assert.That(started[0].Identifiers,
                Is.EqualTo(new[] { new KeyValuePair<string, string>("Name", "datsun pl510") }));
            Assert.That(shown, Is.Not.Null, "no tooltip shows");
            Assert.That(started[0].Row, Is.EqualTo(shown), "the row the tooltip shows");

            yield return Rig.AimAtNothing(hand);

            Assert.That(TooltipRow(chart), Is.Null, "the tooltip still shows");
            var ended = Events().OfType<MarkHoverEnded>().ToArray();
            Assert.That(ended, Has.Length.EqualTo(1), "hovers ended");
            Assert.That((ended[0].Hand, ended[0].Chart, ended[0].RowIndex), Is.EqualTo((hand, chart.name, 2)));
            Assert.That(ended[0].Identifiers, Is.EqualTo(started[0].Identifiers));
            Assert.That(ended[0].SessionTime, Is.GreaterThan(started[0].SessionTime));
        }

        [UnityTest]
        public IEnumerator RightRayOnAMark_LogsItsHoverWithTheRowItsTooltipShows_AndAimingOffLogsTheEnd()
        {
            yield return HoverAMark_ThenAimOff(Hand.Right);
        }

        [UnityTest]
        public IEnumerator LeftRayOnAMark_LogsItsHoverWithTheRowItsTooltipShows_AndAimingOffLogsTheEnd()
        {
            yield return HoverAMark_ThenAimOff(Hand.Left);
        }
    }
}
