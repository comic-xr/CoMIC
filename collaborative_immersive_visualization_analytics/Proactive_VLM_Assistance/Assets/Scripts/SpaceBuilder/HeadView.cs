using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// A point or direction in the Space, or in something's own frame, in metres: Unity's axes, x right, y up, z ahead.
    /// </summary>
    public readonly struct SpaceVector
    {
        public double X { get; }
        public double Y { get; }
        public double Z { get; }

        public SpaceVector(double x, double y, double z)
        {
            X = x;
            Y = y;
            Z = z;
        }

        /// <summary>Straight ahead, along +z: where an unturned head or Chart faces.</summary>
        public static SpaceVector Forward => new SpaceVector(0, 0, 1);

        public double Length => Math.Sqrt(Dot(this, this));

        public static SpaceVector operator +(SpaceVector a, SpaceVector b) => new SpaceVector(a.X + b.X, a.Y + b.Y, a.Z + b.Z);
        public static SpaceVector operator -(SpaceVector a, SpaceVector b) => new SpaceVector(a.X - b.X, a.Y - b.Y, a.Z - b.Z);
        public static SpaceVector operator *(double s, SpaceVector v) => new SpaceVector(s * v.X, s * v.Y, s * v.Z);

        public static double Dot(SpaceVector a, SpaceVector b) => a.X * b.X + a.Y * b.Y + a.Z * b.Z;

        public static SpaceVector Cross(SpaceVector a, SpaceVector b) =>
            new SpaceVector(a.Y * b.Z - a.Z * b.Y, a.Z * b.X - a.X * b.Z, a.X * b.Y - a.Y * b.X);

        /// <summary>The angle between two directions, in degrees, 0 to 180; 0 when either has no length.</summary>
        public static double Angle(SpaceVector a, SpaceVector b)
        {
            var lengths = a.Length * b.Length;
            if (lengths == 0) return 0;
            return Math.Acos(Math.Max(-1, Math.Min(1, Dot(a, b) / lengths))) * 180 / Math.PI;
        }
    }

    /// <summary>A pose as a frame: turning directions by its rotation, and moving points into and out of it.</summary>
    public sealed partial class SpacePose
    {
        public SpaceVector Position => new SpaceVector(X, Y, Z);

        /// <summary>Where it faces, in the Space: its own +z, turned by its rotation.</summary>
        public SpaceVector Forward => Rotate(SpaceVector.Forward);

        /// <summary>A direction in its own frame, turned into the Space, as Unity's <c>rotation * v</c>.</summary>
        public SpaceVector Rotate(SpaceVector v) => Turn(new SpaceVector(Qx, Qy, Qz), Qw, v);

        /// <summary>A direction in the Space, turned into its own frame, as Unity's <c>Inverse(rotation) * v</c>.</summary>
        public SpaceVector Unrotate(SpaceVector v) => Turn(new SpaceVector(-Qx, -Qy, -Qz), Qw, v);

        /// <summary>A point in the Space, in its own frame: metres along its own axes from its position.</summary>
        public SpaceVector ToLocal(SpaceVector point) => Unrotate(point - Position);

        /// <summary>A point in its own frame, in the Space.</summary>
        public SpaceVector ToSpace(SpaceVector local) => Position + Rotate(local);

        /// <summary>v turned by the unit quaternion (u, w): v + 2w(u × v) + 2u × (u × v).</summary>
        private static SpaceVector Turn(SpaceVector u, double w, SpaceVector v)
        {
            var uv = SpaceVector.Cross(u, v);
            return v + (2 * w) * uv + 2 * SpaceVector.Cross(u, uv);
        }
    }

    /// <summary>
    /// A Chart as the head sees it: its Spec file, its pose in the Space, and the box around everything it draws, in
    /// its own frame (metres along its own axes from its position), so the box turns and moves with the Chart.
    /// </summary>
    public sealed class ChartBounds
    {
        public string Spec { get; }
        public SpacePose Pose { get; }

        /// <summary>The box's least corner, in the Chart's own frame.</summary>
        public SpaceVector Min { get; }

        /// <summary>The box's greatest corner, in the Chart's own frame.</summary>
        public SpaceVector Max { get; }

        public ChartBounds(string spec, SpacePose pose, SpaceVector min, SpaceVector max)
        {
            Spec = spec;
            Pose = pose;
            Min = min;
            Max = max;
        }

        /// <summary>The box's middle, in the Chart's own frame.</summary>
        public SpaceVector Centre => 0.5 * (Min + Max);

        /// <summary>The nearest point of the box to a point in the Chart's own frame, itself when it's inside.</summary>
        internal SpaceVector Clamp(SpaceVector local) => new SpaceVector(
            Math.Max(Min.X, Math.Min(Max.X, local.X)),
            Math.Max(Min.Y, Math.Min(Max.Y, local.Y)),
            Math.Max(Min.Z, Math.Min(Max.Z, local.Z)));

        /// <summary>Whether the ray from <paramref name="origin"/> along <paramref name="direction"/> passes through the box.</summary>
        internal bool IsHitBy(SpaceVector origin, SpaceVector direction)
        {
            double near = 0, far = double.PositiveInfinity;
            return Slab(origin.X, direction.X, Min.X, Max.X, ref near, ref far)
                   && Slab(origin.Y, direction.Y, Min.Y, Max.Y, ref near, ref far)
                   && Slab(origin.Z, direction.Z, Min.Z, Max.Z, ref near, ref far);
        }

        private static bool Slab(double origin, double direction, double min, double max, ref double near,
            ref double far)
        {
            if (direction == 0) return origin >= min && origin <= max;
            var a = (min - origin) / direction;
            var b = (max - origin) / direction;
            near = Math.Max(near, Math.Min(a, b));
            far = Math.Min(far, Math.Max(a, b));
            return near <= far;
        }
    }

    /// <summary>
    /// Which Charts are in view and which one Chart is faced, from the head's pose against each Chart's bounds.
    /// </summary>
    /// <remarks>
    /// Both rest on one measure, how far the head direction (where the head points, not the eyes) misses a Chart, as
    /// an angle seen from the head: 0 when the head direction passes through the Chart's box; otherwise the angle
    /// between the head direction and the nearest point of the box to where the head direction reaches the box's depth
    /// (the point along it as far ahead as the box's middle). That point stands in for the box's nearest point to the
    /// whole of the head direction, which needs no search and is close for boxes as flat as Charts.
    /// <list type="bullet">
    /// <item><b>In view</b>: the Chart misses the head direction by at most <see cref="ViewHalfAngle"/>, so some of it
    /// lies in a cone about the size of the Quest 2's field of view. A Chart behind the head is never in view.</item>
    /// <item><b>Faced</b>: of the Charts that miss the head direction by at most <see cref="FacingMargin"/>, the one
    /// that misses it least; when several are hit, the nearest, then the first in arc order. So the head faces a Chart
    /// its direction is on, or just off its edge, as when the User reads a Chart's axis with their eyes and not their
    /// head; and between two Charts the faced one changes where the head direction is equally far from both. No Chart
    /// is faced when the head direction is further than <see cref="FacingMargin"/> from every Chart.</item>
    /// </list>
    /// </remarks>
    public sealed class HeadView
    {
        /// <summary>
        /// Degrees from the head direction within which a Chart is in view: half the Quest 2's field of view, about 90.
        /// </summary>
        public const double ViewHalfAngle = 45;

        /// <summary>Degrees the head direction may miss a Chart by and still face it.</summary>
        public const double FacingMargin = 10;

        /// <summary>The Spec files of the Charts in view, in arc order, left to right.</summary>
        public IReadOnlyList<string> ChartsInView { get; }

        /// <summary>The Spec file of the faced Chart, or null when none is.</summary>
        public string FacedChart { get; }

        public HeadView(IReadOnlyList<string> chartsInView, string facedChart)
        {
            ChartsInView = chartsInView;
            FacedChart = facedChart;
        }

        /// <param name="head">The head's pose in the Space.</param>
        /// <param name="charts">Every Chart in the Space, in arc order, left to right.</param>
        public static HeadView Of(SpacePose head, IReadOnlyList<ChartBounds> charts)
        {
            var seen = charts.Select(chart => (chart, miss: Miss(head, chart),
                distance: (chart.Pose.ToSpace(chart.Centre) - head.Position).Length)).ToList();
            var faced = seen.Where(s => s.miss <= FacingMargin)
                .OrderBy(s => s.miss).ThenBy(s => s.distance)
                .Select(s => s.chart.Spec).FirstOrDefault();
            return new HeadView(seen.Where(s => s.miss <= ViewHalfAngle).Select(s => s.chart.Spec).ToList(), faced);
        }

        /// <summary>
        /// How far the head direction misses a Chart, in degrees: 0 when it passes through the Chart's box.
        /// </summary>
        private static double Miss(SpacePose head, ChartBounds chart)
        {
            // In the Chart's own frame, where its box lines up with the axes.
            var eye = chart.Pose.ToLocal(head.Position);
            var direction = chart.Pose.Unrotate(head.Forward);
            if (chart.IsHitBy(eye, direction)) return 0;
            var depth = Math.Max(0,
                SpaceVector.Dot(chart.Centre - eye, direction) / SpaceVector.Dot(direction, direction));
            return SpaceVector.Angle(direction, chart.Clamp(eye + depth * direction) - eye);
        }
    }
}
