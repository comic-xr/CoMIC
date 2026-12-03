using System;
using System.Collections.Generic;
using System.Linq;

namespace ProactiveVLM.SpaceModel
{
    /// <summary>
    /// Where the User looked at a Chart from during a Chart Visit: the head's samples during it, each seen from the
    /// middle of the box around what the Chart draws, in the Chart's own frame, with the Chart's pose as last logged
    /// at that sample, so a Chart turned by a grab is accounted for.
    /// </summary>
    /// <remarks>
    /// The Chart's front faces its own -z, toward the User at the middle of the arc, and its +x is to the right of a
    /// User standing in front of it. Angles are in degrees and distances in metres, each to three decimals.
    /// </remarks>
    public sealed class Viewpoint
    {
        /// <summary>
        /// The least azimuth: the angle around the Chart's vertical from straight out of its front to the head,
        /// -180 to 180, growing toward the Chart's right.
        /// </summary>
        public double AzimuthMin { get; }

        /// <summary>The greatest azimuth.</summary>
        public double AzimuthMax { get; }

        /// <summary>The mean azimuth over the samples.</summary>
        public double AzimuthMean { get; }

        /// <summary>The mean elevation: the angle of the head above the Chart's middle, -90 to 90.</summary>
        public double ElevationMean { get; }

        /// <summary>The mean distance from the Chart's middle to the head.</summary>
        public double DistanceMean { get; }

        /// <summary>
        /// Which of the Chart's <c>front</c>, <c>side</c> (either) or <c>top</c> the mean direction from its middle to
        /// the head is nearest, the first of them on a tie.
        /// </summary>
        public string NearestView { get; }

        /// <summary>The angle between that mean direction and the nearest view's straight-on direction.</summary>
        public double NearestViewAngle { get; }

        private Viewpoint(double azimuthMin, double azimuthMax, double azimuthMean, double elevationMean,
            double distanceMean, string nearestView, double nearestViewAngle)
        {
            AzimuthMin = azimuthMin;
            AzimuthMax = azimuthMax;
            AzimuthMean = azimuthMean;
            ElevationMean = elevationMean;
            DistanceMean = distanceMean;
            NearestView = nearestView;
            NearestViewAngle = nearestViewAngle;
        }

        internal Json ToJson() => Json.Object(
            ("azimuth_min", Json.Of(AzimuthMin)),
            ("azimuth_max", Json.Of(AzimuthMax)),
            ("azimuth_mean", Json.Of(AzimuthMean)),
            ("elevation_mean", Json.Of(ElevationMean)),
            ("distance_mean", Json.Of(DistanceMean)),
            ("nearest_view", Json.Of(NearestView)),
            ("nearest_view_angle", Json.Of(NearestViewAngle)));

        /// <summary>The straight-on direction of each view, in the Chart's own frame; a side on either hand.</summary>
        private static readonly (string View, SpaceVector Direction)[] Views =
        {
            ("front", new SpaceVector(0, 0, -1)),
            ("side", new SpaceVector(1, 0, 0)),
            ("top", new SpaceVector(0, 1, 0)),
        };

        /// <summary>The head's samples during a Chart Visit, each as seen from the Chart's middle in its own frame.</summary>
        internal sealed class Samples
        {
            private readonly List<SpaceVector> _heads = new List<SpaceVector>();

            /// <param name="head">The head's position in the Space.</param>
            /// <param name="chart">The Chart's pose as last logged.</param>
            /// <param name="middle">The middle of the box around what the Chart draws, in its own frame.</param>
            public void Add(SpaceVector head, SpacePose chart, SpaceVector middle) =>
                _heads.Add(chart.ToLocal(head) - middle);

            /// <returns>The viewpoint over every sample; null when there were none.</returns>
            public Viewpoint ToViewpoint()
            {
                if (_heads.Count == 0) return null;
                // 0 - z, not -z, so a head straight above the middle is at azimuth 0, not 180.
                var azimuths = _heads.Select(h => Degrees(Math.Atan2(h.X, 0 - h.Z))).ToList();
                var elevations = _heads.Select(h => Degrees(Math.Atan2(h.Y, Math.Sqrt(h.X * h.X + h.Z * h.Z))));
                var direction = _heads.Where(h => h.Length > 0)
                    .Aggregate(new SpaceVector(0, 0, 0), (sum, h) => sum + (1 / h.Length) * h);
                // Either side: the side the head is on.
                var mirrored = new SpaceVector(Math.Abs(direction.X), direction.Y, direction.Z);
                var nearest = Views.Select(v => (v.View, Angle: SpaceVector.Angle(mirrored, v.Direction)))
                    .OrderBy(v => v.Angle).First();
                return new Viewpoint(Round(azimuths.Min()), Round(azimuths.Max()), Round(azimuths.Average()),
                    Round(elevations.Average()), Round(_heads.Average(h => h.Length)), nearest.View,
                    Round(nearest.Angle));
            }

            private static double Degrees(double radians) => radians * 180 / Math.PI;

            /// <summary>To three decimals, and never -0.</summary>
            private static double Round(double x) => Math.Round(x, 3) + 0.0;
        }
    }
}
