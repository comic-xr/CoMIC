using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// Where one Chart stands on the arc, seen from above with the user at the origin looking along +z.
    /// </summary>
    public readonly struct ChartPlace
    {
        /// <summary>
        /// Degrees around the user from straight ahead; negative is to their left. It is also how far to turn
        /// the Chart clockwise, seen from above, so its front faces the user: unturned, a Chart's front faces
        /// -z, toward a user straight ahead of it.
        /// </summary>
        public float Angle { get; }

        /// <summary>The middle of the Chart's front, on the arc.</summary>
        public float X { get; }

        public float Z { get; }

        public ChartPlace(float angle, float x, float z)
        {
            Angle = angle;
            X = x;
            Z = z;
        }
    }

    /// <summary>The arc the Charts stand on: its radius and each Chart's place, in Spec order.</summary>
    public sealed class ChartArc
    {
        public float Radius { get; }
        public IReadOnlyList<ChartPlace> Charts { get; }

        /// <summary>The middle of the arc, straight ahead of the user.</summary>
        public ChartPlace Middle => new ChartPlace(0f, 0f, Radius);

        public ChartArc(float radius, IReadOnlyList<ChartPlace> charts)
        {
            Radius = radius;
            Charts = charts;
        }
    }

    /// <summary>Arrange Charts: stands the Charts in an arc around the user, in Spec order.</summary>
    public static class ChartArranger
    {
        /// <summary>How far out the arc stands, in metres, unless the Charts need it further out to fit in 180 degrees.</summary>
        public const float MinRadius = 2.2f;

        /// <summary>The space between neighbouring Charts, in metres of arc.</summary>
        public const float Gap = 0.3f;

        /// <param name="widths">Each Chart's measured width in metres, in Spec order.</param>
        public static ChartArc Arrange(IReadOnlyList<float> widths)
        {
            var total = widths.Sum(w => (double)w) + Math.Max(0, widths.Count - 1) * Gap;
            // Past half a turn a Chart would stand beside or behind the user, so the arc widens instead.
            var radius = Math.Max(MinRadius, total / Math.PI);

            var places = new List<ChartPlace>();
            var start = -total / 2;
            foreach (var width in widths)
            {
                var angle = (start + width / 2.0) / radius;
                start += width + Gap;
                places.Add(new ChartPlace((float)(angle * 180 / Math.PI), (float)(radius * Math.Sin(angle)),
                    (float)(radius * Math.Cos(angle))));
            }

            return new ChartArc((float)radius, places);
        }
    }
}
